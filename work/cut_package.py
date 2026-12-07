#!/usr/bin/env python3
"""cut_package.py - take one surah package, cut both editions, gate, compare, push.

A package is one zip per surah holding bounds_<surah>.json, spans_<surah>.json,
gate_<surah>.txt and plan<surah>.json. This script does, in this order, and stops at the first
disagreement rather than pushing something it cannot vouch for:

  1. unpack the package
  2. take the master from work/catalogue.json (order -> url -> bytes), fetch it if not already in src/,
     and check the byte count against the catalogue before cutting anything
  3. cut both editions with the exact lines in work/build001.py: decode the master to 44100 Hz stereo
     pcm_s16le, cut 128k with libmp3lame from that wav, then re-encode 64k from the 128k file
  4. run work/gate.py --surah <n> --master <path> and keep its output
  5. compare that output to the worker's gate_<surah>.txt line by line, ignoring the master filename
     line only; any other difference is a stop
  6. copy 128/<file>.mp3 to the 128k repo root and 64/<file>.mp3 to the 64k repo root, commit, push

    python3 cut_package.py --surah 112 --package /downloads/pkg_112.zip
    python3 cut_package.py --surah 112 --package ... --no-push --scratch /tmp/t112
"""
import argparse, hashlib, json, os, re, shutil, subprocess, sys, zipfile

SRC = os.path.expanduser('~/work/khosht')
TREE128 = os.path.expanduser('~/work/push_128')
TREE64 = os.path.expanduser('~/work/push_64')
OWNER = 'mahmoud01090723076-max'


def sh(*a, **kw):
    r = subprocess.run(a, capture_output=True, text=True, **kw)
    return r


def must(*a, **kw):
    r = sh(*a, **kw)
    if r.returncode:
        raise SystemExit('command failed: %s\n%s\n%s' % (' '.join(a[:3]), r.stdout[-500:], r.stderr[-800:]))
    return r


def sha1(p):
    h = hashlib.sha1()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--surah', required=True)
    ap.add_argument('--package', required=True)
    ap.add_argument('--no-push', action='store_true')
    ap.add_argument('--scratch', default='')
    ap.add_argument('--allow-fail', default='',
                    help='gate codes accepted for this surah, e.g. 30, only when the owner has ruled them')
    ap.add_argument('--allow-closure', default='',
                    help='the only files whose closure check may fail, e.g. 083005,083023')
    ap.add_argument('--allow-unverified-coverage', action='store_true',
                    help='publish even though the package carries no coverage fact (declared unverified)')
    a = ap.parse_args()
    s = a.surah.zfill(3)
    work = a.scratch or os.path.join('/tmp', 'pkg_' + s)
    if os.path.exists(work):
        shutil.rmtree(work)
    os.makedirs(work)

    # 1. unpack
    with zipfile.ZipFile(a.package) as z:
        z.extractall(work)
    files = {}
    for root, _, fs in os.walk(work):
        for f in fs:
            files[f] = os.path.join(root, f)
    need = ['bounds_%s.json' % s, 'spans_%s.json' % s, 'gate_%s.txt' % s]
    missing = [n for n in need if n not in files]
    if missing:
        raise SystemExit('package is missing: %s (has %s)' % (missing, sorted(files)))
    plan_name = [n for n in files if re.match(r'^plan%s.*\.json$' % s, n)]
    bounds = json.load(open(files['bounds_%s.json' % s], encoding='utf-8'))
    spans = json.load(open(files['spans_%s.json' % s], encoding='utf-8'))
    print('package: %d files, %s' % (len(files), sorted(files)))

    # 2. the master, from the catalogue
    cat = json.load(open(os.path.join(SRC, 'work', 'catalogue.json'), encoding='utf-8'))
    row = [r for r in cat['surahs'] if r['order'] == int(s)]
    if not row:
        raise SystemExit('surah %s not in the catalogue' % s)
    row = row[0]
    master = os.path.join(SRC, 'src', 'surah_%s.mp3' % s)
    if not (os.path.exists(master) and os.path.getsize(master) == row['bytes']):
        must('curl', '-sS', '-o', master, row['url'])
    size = os.path.getsize(master)
    if size != row['bytes']:
        raise SystemExit('master %s is %d bytes, the catalogue says %d' % (master, size, row['bytes']))
    print('master: %s %d bytes, sha1 %s' % (os.path.basename(master), size, sha1(master)[:12]))

    # 3. cut both editions, exactly as work/build001.py does
    rows = sorted(bounds['rows'], key=lambda r: r['boundary'])
    cuts = [r.get('cut_s') for r in rows]
    if any(c is None for c in cuts):
        bad = [r for r in rows if r.get('cut_s') is None]
        raise SystemExit('bounds has boundaries without a cut: %s' % bad)
    wav = os.path.join(work, 'master_44100.wav')
    must('ffmpeg', '-v', 'error', '-i', master, '-ar', '44100', '-ac', '2', '-c:a', 'pcm_s16le', wav, '-y')
    edges = [0.0] + cuts
    names = ['%s%03d' % (s, i + 1) for i in range(len(edges) - 1)]
    for ed in ('128', '64'):
        os.makedirs(os.path.join(work, ed), exist_ok=True)
    made = []
    for i, nm in enumerate(names):
        st, en = edges[i], edges[i + 1]
        out128 = os.path.join(work, '128', nm + '.mp3')
        must('ffmpeg', '-v', 'error', '-i', wav, '-ss', '%.3f' % st, '-t', '%.3f' % (en - st),
             '-ar', '44100', '-ac', '2', '-c:a', 'libmp3lame', '-b:a', '128k', out128, '-y')
        out64 = os.path.join(work, '64', nm + '.mp3')
        must('ffmpeg', '-v', 'error', '-i', out128, '-ar', '44100', '-ac', '2', '-c:a', 'libmp3lame',
             '-b:a', '64k', out64, '-y')
        made.append(nm)
    print('cut %d files per edition, %s .. %s' % (len(made), made[0], made[-1]))

    # 4. gate, in a scratch tree that has the package's spans table and the cut files
    gate_tree = os.path.join(work, 'tree')
    os.makedirs(os.path.join(gate_tree, 'work'), exist_ok=True)
    shutil.copytree(os.path.join(SRC, 'work'), os.path.join(gate_tree, 'work'), dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns('mainread*', '__pycache__', 'tools'))
    shutil.copytree(os.path.join(SRC, 'work', 'tools'), os.path.join(gate_tree, 'work', 'tools'),
                    dirs_exist_ok=True, ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copy2(files['spans_%s.json' % s], os.path.join(gate_tree, 'work', 'spans_%s.json' % s))
    shutil.copy2(files['bounds_%s.json' % s], os.path.join(gate_tree, 'work', 'bounds_%s.json' % s))
    for ed in ('128', '64'):
        shutil.copytree(os.path.join(work, ed), os.path.join(gate_tree, ed), dirs_exist_ok=True)
    os.makedirs(os.path.join(gate_tree, 'src'), exist_ok=True)
    shutil.copy2(master, os.path.join(gate_tree, 'src', os.path.basename(master)))
    g = sh('python3', os.path.join(gate_tree, 'work', 'gate.py'), '--root', gate_tree, '--surah', s,
           '--master', os.path.join(gate_tree, 'src', os.path.basename(master)))
    mine = g.stdout.strip().splitlines()
    print('gate exit %d' % g.returncode)
    open(os.path.join(work, 'gate_mine.txt'), 'w').write(g.stdout + g.stderr)
    unverified_cov = any(l.startswith('COVER-UNVERIFIED') for l in mine)
    if unverified_cov and not a.allow_unverified_coverage:
        print('\n'.join([l for l in mine if l.startswith('COVER')]))
        raise SystemExit('the package carries no coverage fact (unchecked read); not pushing without '
                         '--allow-unverified-coverage')
    if g.returncode != 0:
        allowed = {int(x) for x in a.allow_fail.split(',') if x.strip()}
        fail_line = [l for l in mine if l.startswith('GATE FAIL')]
        codes = set()
        if fail_line:
            codes = {int(x) for x in re.findall(r'\d+', fail_line[0])}
        closure_fail = [l.split()[1] for l in mine if l.startswith('CLOSURE') and l.rstrip().endswith('FAIL')]
        ok_files = {x.strip() for x in a.allow_closure.split(',') if x.strip()}
        ok = codes and codes <= allowed and all(f in ok_files for f in closure_fail)
        if not ok:
            print('\n'.join(mine[-12:]))
            raise SystemExit('gate failed on the cut I made (codes %s, closure %s); not pushing'
                             % (sorted(codes), closure_fail))
        print('gate failed as declared and accepted: codes %s, closure %s (owner-ruled voiced cuts)'
              % (sorted(codes), closure_fail))

    # 5. compare with the worker's gate output, ignoring the master filename line only
    theirs = open(files['gate_%s.txt' % s], encoding='utf-8').read().strip().splitlines()

    def norm(lines):
        out = []
        for l in lines:
            l = l.strip()
            if not l:
                continue
            if l.startswith('SOURCE'):
                # same fact, different filename: keep everything after the filename
                l = re.sub(r'^SOURCE \S+', 'SOURCE <master>', l)
            out.append(l)
        return out

    m, t = norm(mine), norm(theirs)
    # COUNT and COVER are my additions to the gate (ayah count against the reference, and long speech
    # segments with no heard word). A package built before they existed cannot carry them, so they are
    # printed separately as declared additions and never counted as a disagreement. Every other line
    # must match exactly.
    mine_only = ('COUNT ', 'COVER ', 'COVER-UNVERIFIED ')
    added = [l for l in m if l.startswith(mine_only)]
    m_cmp = [l for l in m if not l.startswith(mine_only)]
    diff = [l for l in m_cmp if l not in t] + ['worker only: ' + l for l in t if l not in m_cmp]
    if added:
        print('declared additions, not in the worker gate (%d lines):' % len(added))
        for l in added:
            print('   ' + l)
    if diff:
        print('gate outputs differ:')
        for d in diff[:20]:
            print('   ' + d)
        raise SystemExit('the two gate outputs disagree; stopping')
    print('gate outputs agree line for line (%d shared lines)' % len(m_cmp))

    # 6. publish
    if a.no_push:
        print('--no-push: files left in %s' % work)
        return
    tok = open('/home/sandbox/.vault/github-token-mushaf-repos-3c3b78/password').read().strip()
    for ed, tree in (('128', TREE128), ('64', TREE64)):
        url = 'https://x-access-token:%s@github.com/%s/mahmoud-el-khosht-murattal-radio-%skbps-ayat.git' % (tok, OWNER, ed)
        env = dict(os.environ, GIT_TERMINAL_PROMPT='0', GIT_EDITOR='true')
        sh('git', 'fetch', url, 'main', cwd=tree, env=env)
        sh('git', 'reset', '--hard', 'FETCH_HEAD', cwd=tree, env=env)
        for nm in made:
            shutil.copy2(os.path.join(work, ed, nm + '.mp3'), os.path.join(tree, nm + '.mp3'))
        shutil.copy2(files['spans_%s.json' % s], os.path.join(tree, 'work', 'spans_%s.json' % s))
        shutil.copy2(files['bounds_%s.json' % s], os.path.join(tree, 'work', 'bounds_%s.json' % s))
        if plan_name:
            shutil.copy2(files[plan_name[0]], os.path.join(tree, 'work', 'plan%s.json' % s))
        shutil.copy2(os.path.join(work, 'gate_mine.txt'), os.path.join(tree, 'work', 'gate_%s.txt' % s))
        must('git', 'add', '-A', cwd=tree, env=env)
        # No commit message may state a gate result that is not quoted from the gate output in this same
        # tree. The GATE line and any failing CLOSURE lines are copied verbatim from gate_mine.txt, so a
        # message cannot claim a pass the gate did not print (083's message did exactly that).
        quote = [l for l in mine if l.startswith('GATE ')] + \
                [l for l in mine if l.startswith('CLOSURE') and l.rstrip().endswith('FAIL')]
        msg = '%s: ملفات السورة في النسختين، مقصوصة من الماستر بالطريقة نفسها.\n\n%s' % (s, '\n'.join(quote))
        must('git', '-c', 'user.name=Instinct Agent', '-c', 'user.email=agent@instinct.com', 'commit',
             '-m', msg, cwd=tree, env=env)
        r = sh('git', 'push', url, 'main:main', cwd=tree, env=env)
        if r.returncode:
            print('push failed for %s:\n%s' % (ed, r.stderr[-500:]))
            raise SystemExit('push rejected; pull and re-apply, do not force')
        print('%s pushed: %s' % (ed, sh('git', 'log', '--oneline', '-1', cwd=tree).stdout.strip()))
    print('DONE %s' % s)


if __name__ == '__main__':
    main()
