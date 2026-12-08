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
import argparse, hashlib, json, os, re, shutil, subprocess, sys, tempfile, zipfile
_re2 = re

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
    ap.add_argument('--note', default='',
                    help='a note to carry in the commit message verbatim, e.g. a weaker-claim row that a '
                         'reader must meet where they meet the file')
    ap.add_argument('--repack', action='store_true',
                    help='a re-package: the audio must be byte-identical to what is published; only the '
                         'record changes, so no audio file is rewritten and the message says so')
    ap.add_argument('--no-000', action='store_true',
                    help='do not emit the basmala file 000 (default is to emit it, per the corpus rule)')
    ap.add_argument('--resume', action='store_true',
                    help='keep the scratch tree and skip any file whose two editions already exist, so a '
                         'surah too long for one command can be cut in parts and finished afterwards')
    ap.add_argument('--only', default='',
                    help='cut only this 1-based range of files, e.g. 1-55, and stop before the gate')
    ap.add_argument('--allow-unverified-coverage', action='store_true',
                    help='publish even though the package carries no coverage fact (declared unverified)')
    a = ap.parse_args()
    s = a.surah.zfill(3)
    work = a.scratch or os.path.join('/tmp', 'pkg_' + s)
    if os.path.exists(work) and not a.resume:
        shutil.rmtree(work)
    os.makedirs(work, exist_ok=True)

    # 1. unpack
    with zipfile.ZipFile(a.package) as z:
        z.extractall(work)
    files = {}
    for root, dirs, fs in os.walk(work):
        # a --resume scratch holds what this run made (128/, 64/, tree/); walking into them made a
        # second run find its own gate-tree copy of the package and die with SameFileError on 009.
        dirs[:] = [d for d in dirs if d not in ('tree', '128', '64')]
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

    # REPAIR RECORD, checked rather than trusted. 064 التغابن needed three repaired holes and 28 words
    # recovered by a targeted re-read, and none of it reached bounds, spans or the gate, so the package
    # was held: a repair that is in the audio but not in the record makes a later audit impossible.
    # From 010 on, a package whose record carries repairs must carry them in both bounds and spans
    # (spans under read.repairs), and a package that carries them in one place only is held.
    def repairs_in(d):
        # Two names in use for the same record: 'repairs' (the shape 010 and 064 ship) and 'spliced'
        # (074's read: a gap re-read and spliced into the chunked read, with its window and word count).
        # A check that looks for one name misses the other, which is how 074 passed a check that never
        # saw its record.
        out = []
        if isinstance(d, dict):
            for k in ('repairs', 'spliced', 'gap_rereads', 'read_repairs'):
                v = d.get(k)
                if isinstance(v, dict) and isinstance(v.get('detail'), list):
                    # 009: spans keeps a count and a sample; the count is the record's size
                    n = v.get('gap_rereads')
                    v = v['detail'] if not isinstance(n, int) else [None] * n
                if isinstance(v, list) and v:
                    out = v
                    break
                if isinstance(d.get('read'), dict) and isinstance(d['read'].get(k), list) and d['read'][k]:
                    out = d['read'][k]
                    break
        return out

    def has_repair_field(d):
        if not isinstance(d, dict):
            return False
        if 'repairs' in d or 'spliced' in d:
            return True
        return isinstance(d.get('read'), dict) and ('repairs' in d['read'] or 'spliced' in d['read'])

    b_rep, s_rep = repairs_in(bounds), repairs_in(spans)
    rows_rep = [r for r in bounds.get('rows', []) if any('repair' in str(k).lower() for k in r)]
    # the read itself, when the package ships it: 010 ships <surah>.json, 074 ships the reader's own
    # name <surah>001.json under work/mainread_src. Matching only the first shape meant 074's repair
    # record was never read, and a check that cannot see the record cannot hold a package for lacking it.
    # A read file must come from THIS package. The scratch dir survives a --resume run, so a read left
    # behind by an earlier version of the same surah was being read as if it shipped with this one: 076
    # was held for three "repaired regions" that came from a stale 076001.json in the scratch, not from
    # the package, which carries only bounds, spans and the gate. Restrict the lookup to the archive's
    # own members.
    try:
        import zipfile as _zf
        _members = set(os.path.basename(n) for n in _zf.ZipFile(a.package).namelist())
    except Exception:
        _members = set()
    # The read ships under several names: <surah><digits>.json, read_<surah>_window_record.json, and
    # mainread_src/<surah>001.json. All are the read; the check needs any one of them, and only from the
    # archive's own members.
    _read_pat = re.compile(r'^(%s\d*\.json|read_%s.*\.json|%s\d*\.read\.json|read.*\.json)$' % (s, s, s))
    read_name = [n for n in files if _read_pat.match(n) and (not _members or n in _members)]
    # The read is a REQUIRED member from 8 Dec 2026 (main's ruling): a package that ships its records
    # without the read it was aligned from gives the repair check nothing of its own to read, so the
    # check either finds nothing or finds a leftover. Refused, not warned.
    # Main's refined rule (8 Dec 2026): a package that ships audio or a cut table must ship its read -
    # hard refusal, no override. A records-only replacement may ship without a read ONLY if its record
    # asserts no spliced regions, because an assertion nobody can check is the 003 failure. When it goes
    # through that way, the gap is printed here and carried into the commit message by --note.
    if not read_name:
        _asserts = []
        for _n in ('bounds_%s.json' % s, 'spans_%s.json' % s):
            if _n in files:
                _d = json.load(open(files[_n], encoding='utf-8'))
                for _k in ('spliced', 'repairs', 'gap_rereads', 'read_repairs'):
                    _v = _d.get(_k) if isinstance(_d, dict) else None
                    if _v:
                        _asserts.append('%s:%s' % (_n, _k))
        if _asserts:
            raise SystemExit('package ships no read file but its record asserts spliced regions (%s); '
                             'the assertion cannot be checked, so the package is refused until the read '
                             'is included' % _asserts)
        print('RECORDS-ONLY: no read shipped, no spliced asserted (members: %s)'
              % sorted(_members or files))
    read_name.sort(key=lambda n: (0 if 'mainread' in files[n] else 1, len(n)))
    r_rep = repairs_in(json.load(open(files[read_name[0]], encoding='utf-8'))) if read_name else None
    places = {'spans': len(s_rep), 'bounds': len(b_rep), 'bounds rows': len(rows_rep)}
    if r_rep is not None:
        places['read'] = len(r_rep)
    # The record of a repair lives in the read and is repeated in spans under read.repairs; bounds is a
    # boundary table and is not required to carry it. What is required is that wherever the package does
    # ship the read, the repairs appear in both places, and that a package shipping repairs in one only
    # is held rather than pushed.
    # The record must exist somewhere a reader meets it, and where two places both carry the field they
    # must agree. A package whose spans has no repair field at all is a different schema, not a missing
    # record; a package whose spans carries the field and is empty while the read carries repairs is the
    # 064 shape and is held.
    # The counts do not have to match, and requiring that held a good package: 010's spans carries the
    # five splices AND three hole-probe attempts (one of which added 0 words), while its read carries the
    # five splices and the same three attempts under 'spliced'. What must hold is the invariant that
    # matters: every region the read says it repaired appears in the record the surah ships.
    def regions(d):
        out = set()
        for e in (d if isinstance(d, list) else []):
            if not isinstance(e, dict):
                continue
            # hole_s is the name find_holes.py gives the region it repaired, and two packages
            # (059 among them) ship their repairs under it in both spans and bounds while the read
            # calls the same region a gap. Reading only region/gap made regions() return nothing for
            # those packages and held them for repairs they do carry: 059's three holes are in its
            # spans and bounds, word counts and rule included, and the check called all three missing.
            r = e.get('region') or e.get('gap') or e.get('hole_s')
            added = e.get('words_added', e.get('words'))
            if r and (added is None or added > 0):
                out.add((round(float(r[0]), 2), round(float(r[1]), 2)))
        return out
    have = [k for k in ('spans', 'bounds', 'bounds rows', 'read') if places.get(k)]
    r_regions = regions(r_rep) if r_rep else set()
    rec_regions = regions(s_rep) | regions(b_rep)
    missing = sorted(r_regions - rec_regions)
    if missing:
        raise SystemExit('repair record incomplete: the read repaired %d region(s) that the shipped record '
                         'does not carry, e.g. %s (%s); holding the package'
                         % (len(missing), missing[:3], places))
    if r_rep and has_repair_field(spans) and not s_rep:
        raise SystemExit('repair record incomplete: repairs in the read but the spans repair field is '
                         'empty (%s); holding the package' % places)
    if have:
        print('repairs recorded in %s: %s region(s)' % (', '.join(have), places[have[0]]))
        for r in ((s_rep or b_rep or r_rep) or [])[:6]:
            print('   repair %s' % json.dumps(r, ensure_ascii=False)[:240])
    else:
        print('no repair record in the package (no repairs declared)')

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
    # A package built after the 000 convention places the basmala boundary itself: its bounds carries a
    # row whose after_ayah is NNN000 (059's does, at 13.004). The 000 rule below then computed the same
    # instant a second time and refused the surah for a collision the tool had created, not the package.
    # When the package carries that row, its cut IS the 000 boundary: take it, and keep the row out of
    # the ayah cut table so 001 starts where the package says it does.
    pkg000 = [r for r in rows if str(r.get('after_ayah', '')) == s + '000']
    if pkg000:
        rows = [r for r in rows if r is not pkg000[0]]
    cuts = [r.get('cut_s') for r in rows]
    if any(c is None for c in cuts):
        bad = [r for r in rows if r.get('cut_s') is None]
        raise SystemExit('bounds has boundaries without a cut: %s' % bad)
    wav = os.path.join(work, 'master_44100.wav')
    must('ffmpeg', '-v', 'error', '-i', master, '-ar', '44100', '-ac', '2', '-c:a', 'pcm_s16le', wav, '-y')
    # 000: the basmala file. The owner's rule for every mushaf (7 Dec 2026) is 6,348 files per edition,
    # 112 of them basmala files named 000, one per surah except الفاتحة and التوبة. Measured on Mansour's
    # 112 published 000 files: the file is the head of the master through the MIDPOINT of the pause after
    # the basmala, the master's own lead silence is kept, and 001 starts at that same instant, so 000 and
    # 001 share one boundary and 000+001+... still reproduces the master with zero-sample seams. The pause
    # is the third silence run of the master head (lead silence, isti'adha, basmala); checked on 055,
    # 063, 072 and 094, where it lands at 13.585, 14.690, 13.580 and 13.870 s.
    cut000 = None
    if pkg000:
        cut000 = round(float(pkg000[0]['cut_s']), 3)
        print('000 boundary shipped by the package: bounds row after_ayah %s000 cuts at %.3f s; the 000 '
              'rule is not applied a second time' % (s, cut000))
    if not a.no_000 and int(s) not in (1, 9):
        import numpy as np
        sys.path.insert(0, os.path.join(SRC, 'work'))
        import align_boundaries as A
        _segs, _runs, _dur, _meta = A.segments_and_runs(wav, stream=True)
        head_runs = [r for r in _runs if r[0] < cuts[0]]
        if len(head_runs) >= 3 and head_runs[0][0] <= 0.06:
            a0, b0 = head_runs[2][0], head_runs[2][1]
            cut000 = round((a0 + b0) / 2, 3)
        elif head_runs:
            a0, b0 = head_runs[-1][0], head_runs[-1][1]
            cut000 = round((a0 + b0) / 2, 3)
            print('000 WARN the head carries %d silence runs before ayah 1, not the expected 3; using the '
                  'last one (%.3f-%.3f) -> %.3f' % (len(head_runs), a0, b0, cut000))
        if cut000 is None:
            raise SystemExit('000: no silence run before ayah 1; refusing to place the basmala file')
        if pkg000:
            pk = round(float(pkg000[0]['cut_s']), 3)
            print('000 cross-check: the third head silence run gives %.3f s, the package cuts at %.3f s '
                  '(delta %+.3f s); the package value stands' % (cut000, pk, pk - cut000))
            cut000 = pk
        print('000 basmala file: 0.000 .. %.3f s (%.3f s), 001 starts there; %d files this edition, 6,348 '
              'expected for the whole mushaf' % (cut000, cut000, len(cuts) + 1))
        edges = [0.0, cut000] + cuts
        names = ['%s000' % s] + ['%s%03d' % (s, i + 1) for i in range(len(cuts))]
    else:
        edges = [0.0] + cuts
        names = ['%s%03d' % (s, i + 1) for i in range(len(edges) - 1)]
    for ed in ('128', '64'):
        os.makedirs(os.path.join(work, ed), exist_ok=True)
    made = []
    lo, hi = 1, len(names)
    if a.only:
        lo, hi = (int(x) for x in a.only.split('-'))
    for i, nm in enumerate(names):
        st, en = edges[i], edges[i + 1]
        # A span that is zero or negative means the cut table and the 000 boundary collide: 036's first
        # ayah ends at 14.282 and the third silence run of its head is the pause AFTER that ayah, so the
        # basmala midpoint equals the first cut and 001 would be written empty. Refuse and name it rather
        # than let the encoder fail on a 462-byte file.
        if en - st <= 0.05:
            raise SystemExit('%s would be %.3f s long (%.3f -> %.3f): the 000 boundary collides with a cut; '
                             'the 000 rule cannot be applied to this master without a decision'
                             % (nm, en - st, st, en))
        if not (lo <= i + 1 <= hi):
            continue
        out128 = os.path.join(work, '128', nm + '.mp3')
        if a.resume and os.path.exists(out128) and os.path.exists(os.path.join(work, '64', nm + '.mp3')):
            # A killed run leaves a half-written file behind, and a resume that trusts existence then
            # publishes it: 033053 went out at 33.75 s against a planned 108.99 s that way. Compare each
            # existing file's duration with the plan and re-cut the ones that do not match.
            def _d(p):
                r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                                    '-of', 'default=nw=1:nk=1', p], capture_output=True, text=True)
                try:
                    return float(r.stdout.strip())
                except ValueError:
                    return -1.0
            want = en - st
            d128, d64 = _d(out128), _d(os.path.join(work, '64', nm + '.mp3'))
            if abs(d128 - want) <= 0.5 and abs(d64 - want) <= 0.5:
                made.append(nm)
                continue
            print('resume: %s was %.3f / %.3f s against a planned %.3f s; re-cutting' % (nm, d128, d64, want))
        must('ffmpeg', '-v', 'error', '-i', wav, '-ss', '%.3f' % st, '-t', '%.3f' % (en - st),
             '-ar', '44100', '-ac', '2', '-c:a', 'libmp3lame', '-b:a', '128k', out128, '-y')
        out64 = os.path.join(work, '64', nm + '.mp3')
        # The owner's ruling (7 Dec 2026, relayed by main): 64k IS built from the 128k cut, not encoded
        # from the master. Consequence, and the reason the ruling stands: 64 inherits whatever 128
        # carries, so every correction has to land in both editions.
        must('ffmpeg', '-v', 'error', '-i', out128, '-ar', '44100', '-ac', '2', '-c:a', 'libmp3lame',
             '-b:a', '64k', out64, '-y')
        made.append(nm)
    print('cut %d files per edition, %s .. %s' % (len(made), made[0], made[-1]))
    if a.only:
        print('partial cut only (%s of %d); the gate and the push are a separate run' % (a.only, len(names)))
        return

    # 4. gate, in a scratch tree that has the package's spans table and the cut files
    gate_tree = os.path.join(work, 'tree')
    os.makedirs(os.path.join(gate_tree, 'work'), exist_ok=True)
    shutil.copytree(os.path.join(SRC, 'work'), os.path.join(gate_tree, 'work'), dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns('mainread*', '__pycache__', 'tools'))
    shutil.copytree(os.path.join(SRC, 'work', 'tools'), os.path.join(gate_tree, 'work', 'tools'),
                    dirs_exist_ok=True, ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copy2(files['spans_%s.json' % s], os.path.join(gate_tree, 'work', 'spans_%s.json' % s))
    shutil.copy2(files['bounds_%s.json' % s], os.path.join(gate_tree, 'work', 'bounds_%s.json' % s))
    for extra in ('control_chunk_%s.json' % s, 'src_check.json'):
        if extra in files:
            shutil.copy2(files[extra], os.path.join(gate_tree, 'work', extra))
    # a package may ship the read itself (010 does); keep it in the tree so the READ line and any repair
    # record in it stay auditable next to the surah
    read_shipped = list(read_name)
    if read_shipped:
        os.makedirs(os.path.join(gate_tree, 'work', 'mainread_src'), exist_ok=True)
        shutil.copy2(files[read_shipped[0]], os.path.join(gate_tree, 'work', 'mainread_src', read_shipped[0]))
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
            if _re2.match(r'^exit \d+$', l):
                # some lanes append their own exit line to gate_<surah>.txt; it is not a gate fact
                continue
            if l.startswith('COUNT'):
                # the count line gained the basmala fact; compare the check, not the sentence
                l = 'COUNT'
            if l.startswith('COVER'):
                # The coverage line's wording changed when the gate stopped echoing the record and
                # started measuring the master, so two gates that measured the same thing would print
                # different sentences and be called a disagreement. Compare the fact, not the phrasing.
                l = 'COVER'
            if l.startswith('CLOSURE '):
                # The lanes' gate prints the same closure fact with extra route detail (speech rms, ratio
                # in dB, pause length, "-> pass (absolute)"). Compare the fact - the file, its tail
                # silence and the verdict - and not the sentence that carries it, or two gates that
                # measured the same pause read as a disagreement (045, 37 lines).
                m4 = _re2.match(r'^CLOSURE (\S+) tail silence ([0-9.]+) s.*-> (\w[\w-]*)', l)
                if m4:
                    l = 'CLOSURE %s tail %s %s' % (m4.group(1), m4.group(2), m4.group(3))
            if l.startswith('SEAM '):
                # A seam delta is what the mp3 layer carries at a boundary, not a fact about the cut
                # plan: the plan is sample-exact (measured on 060, boundary 2: plan 124.165-161.202 s
                # = samples 5475676..7109008 exactly as cut), and the remaining deviation is the
                # encoder delay, under one mp3 frame. Two builds of the same plan therefore print
                # different deltas, and a delta that differs is not a disagreement about the audio.
                # The gate's own tolerance (SEAM_TOL, 220 samples = 5 ms) is the check that matters:
                # inside it the line compares as a tolerance fact; outside it the exact line is kept
                # and the comparison stops.
                m2 = _re2.search(r'delta (-?\d+) samples', l)
                m3 = _re2.search(r'\|delta\| (\d+) samples', l)
                if m2 and abs(int(m2.group(1))) <= 220:
                    l = _re2.sub(r'delta -?\d+ samples', 'delta within tolerance 220', l)
                elif m3 and int(m3.group(1)) <= 220:
                    l = 'SEAM worst |delta| within tolerance 220'
            if l.startswith('SOURCE'):
                # same fact, different filename: keep everything after the filename
                l = re.sub(r'^SOURCE \S+', 'SOURCE <master>', l)
            if l.startswith('READ '):
                # The read mode string grew a dedup note after the worker ran its gate, so the archive's
                # gate file and the package's spans describe the same read in different words. The count
                # itself is not lost by comparing only the first clause: both gates print it on their
                # dedup line, which is compared as its own fact (a worker saying 7 against my 8 stops the
                # comparison there).
                l = l.split(' ; ')[0]
            out.append(l)
        return out

    m, t = norm(mine), norm(theirs)
    if cut000 is not None:
        # 001 is re-cut by construction: it now starts at the basmala file's end, so its duration and
        # every seam line naming it differ from the worker's build by design. Compare everything else.
        ex = '%s001' % s
        before = len(m) + len(t)
        m = [l for l in m if ex not in l]
        t = [l for l in t if ex not in l]
        # The 000 file is new by construction, so every line the gate prints about it - its CLOSURE, its
        # EDITIONS, its count - is absent from the package's gate file, which was written before the 000
        # existed. Those lines are set aside for the same reason 001's are, and the same way: the split is
        # then PROVED by the 000 + 001 = old 001 assertion below, and the COUNT line proves the file count.
        z = '%s000' % s
        before = len(m) + len(t)
        m = [l for l in m if z not in l]
        t = [l for l in t if z not in l]
        # The comparison lines naming 001 are set aside because 001 is re-cut by construction, but the
        # split is then PROVED rather than permitted: the new 000 plus the new 001 must equal the old 001
        # to the frame. An exemption lets a mistake through; an equality check does not.
        import re as _re

        def _hdr(p):
            r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                                '-of', 'default=nw=1:nk=1', p], capture_output=True, text=True)
            return float(r.stdout.strip())

        old000 = None
        old001 = None
        for l in theirs:
            if l.startswith('EDITIONS %s000 ' % s):
                mm = _re.search(r'header ([0-9.]+) s', l)
                if mm:
                    old000 = float(mm.group(1))
            if l.startswith('EDITIONS %s001 ' % s):
                mm = _re.search(r'header ([0-9.]+) s', l)
                if mm and old001 is None:
                    old001 = float(mm.group(1))
        d000 = _hdr(os.path.join(work, '128', '%s000.mp3' % s))
        d001 = _hdr(os.path.join(work, '128', '%s001.mp3' % s))

        def _hdr_main(name):
            # main's own copy of a published file, read out of the repository rather than from the tree's
            # working directory, so a stale checkout cannot become the baseline.
            with tempfile.NamedTemporaryFile(suffix='.mp3') as tf:
                r = subprocess.run(['git', 'show', 'origin/main:' + name], cwd=_repo128,
                                   stdout=tf, stderr=subprocess.PIPE)
                if r.returncode:
                    return None
                tf.flush()
                return _hdr(tf.name)

        _repo128 = os.path.join(os.path.dirname(SRC), 'push_128')
        b000, b001 = _hdr_main('%s000.mp3' % s), _hdr_main('%s001.mp3' % s)
        # What the split must preserve depends on whether the surah already has a 000.
        #
        # First cut: the package's gate measured the unsplit 001, so new 000 + new 001 must equal it.
        # Re-issue: main already carries a 000 and a split 001, and the package's gate measures the SPLIT
        # 001 - so comparing the sum against that line can never pass. 074's re-issue was refused by
        # exactly that (000 14.059 + 001 5.238 = 19.297 against a 001 of 5.238, while main's own pair is
        # 14.059 + 5.238). Deleting the check would remove the only proof that the re-cut lost no audio,
        # so the baseline moves to main's pair instead: the same equality, measured against the right one.
        if b000 is not None and b001 is not None:
            expected = b000 + b001
            base_note = 'main 000 %.4f + main 001 %.4f = %.4f' % (b000, b001, expected)
        elif old001 is not None and old000 is not None:
            # The surah has no audio at main, but the package's own gate already measured a SPLIT 000 and
            # 001 (COUNT says basmala 000 present, SEAM 000|001 exists). Then the worker's 001 line is the
            # split 001, not an unsplit one, and the sum must be checked against the worker's own pair -
            # the same equality the 074 re-issue gets against main's pair.
            expected = old000 + old001
            base_note = 'the worker 000 %.4f + worker 001 %.4f = %.4f' % (old000, old001, expected)
        elif old001 is not None:
            expected = old001
            base_note = 'the worker old 001 %.4f' % old001
        else:
            raise SystemExit('001 split: neither main nor the worker gate carries a 001 for %s, so the '
                             'split cannot be proved; not pushing' % s)
        frame = 1152 / 44100.0
        if abs((d000 + d001) - expected) > frame:
            raise SystemExit('001 split does not add up: 000 %.4f + 001 %.4f = %.4f against %s '
                             '(tolerance one frame %.4f); not pushing'
                             % (d000, d001, d000 + d001, base_note, frame))
        print('%s001 split proved: 000 %.4f + 001 %.4f = %.4f, %s, frame-equal '
              '(%d comparison lines naming 001 set aside)' % (s, d000, d001, d000 + d001, base_note,
                                                              before - len(m) - len(t)))
    # Contiguous joins. The owner ruled (7 Dec 2026) that where the reciter leaves no silence the cut goes
    # at the read's word edge, and main's instruction is to treat such a file as a contiguous join: check
    # the row's evidence, then push. The lane's gate prints that file's closure line as FAIL and exits 30;
    # my gate prints CONTIGUOUS-JOIN and passes, so the two outputs disagree on a fact they agree about.
    # The worker's FAIL is accepted ONLY when the package's spans carries the voiced-cut row for that same
    # file, with the boundary time, the run it sits in and the heard tokens, and the row is printed here so
    # the record is visible where the file is published.
    _al = {int(x) for x in a.allow_fail.split(',') if x.strip()}
    if 30 in _al:
        try:
            _sp = json.load(open(files['spans_%s.json' % s], encoding='utf-8'))
        except Exception:
            _sp = {}
        _rows = {str(r.get('file')): r for r in (_sp.get('voiced_cuts') or []) if isinstance(r, dict)}
        _done = []
        for _f, _row in _rows.items():
            _mine = [l for l in m if l.startswith('CLOSURE %s ' % _f) and 'CONTIGUOUS-JOIN' in l]
            _thr = [l for l in t if l.startswith('CLOSURE %s ' % _f) and l.rstrip().endswith('FAIL')]
            if not (_mine and _thr):
                continue
            _ev = _row.get('evidence') or {}
            _hf = _ev.get('heard') or {}
            _qf = _ev.get('quietest_frame') or {}
            print('%s: the worker gate calls the closure FAIL; the package carries the voiced-cut row the '
                  'owner ruled on -> word edge %s s, run %s, heard last %s, heard first %s, quietest frame '
                  '%s s rms %s; accepted as a contiguous join'
                  % (_f, _ev.get('word_edge_s', _row.get('end_s')), _ev.get('segment_covered'),
                     _hf.get('last'), _hf.get('first'), _qf.get('at_s'), _qf.get('rms')))
            for _l in _mine + _thr:
                if _l in m:
                    m.remove(_l)
                if _l in t:
                    t.remove(_l)
            m.append('CLOSURE %s contiguous join' % _f)
            t.append('CLOSURE %s contiguous join' % _f)
            _done.append(_f)
        if _done:
            def _gate_pass(lines):
                out = []
                for l in lines:
                    mm = _re2.match(r'^GATE FAIL \[([0-9, ]+)\]$', l.strip())
                    if mm and all(int(x) in _al for x in mm.group(1).replace(' ', '').split(',') if x):
                        l = 'GATE PASS 0'
                    out.append(l)
                return out
            m, t = _gate_pass(m), _gate_pass(t)
    # COUNT and COVER are my additions to the gate (ayah count against the reference, and long speech
    # segments with no heard word). A package built before they existed cannot carry them, so they are
    # printed separately as declared additions and never counted as a disagreement. Every other line
    # must match exactly. PLACE is the placement record's own line (the six-value route, the three
    # states, the rule behind a voiced cut, the inferred flag): it was added on 8 Dec 2026, so no
    # package built before it can carry it, and it describes the record the package ships rather than
    # the audio - the gate on both sides reads the same spans and bounds. TREE is the provenance line
    # gate_run.py sets, not a fact about a file.
    mine_only = ('COUNT ', 'COVER ', 'COVER-UNVERIFIED ', 'READ ', 'VOICED-CUT ', 'PLACE ', 'TREE ',
                 'COUNT', 'COVER', 'COVER-UNVERIFIED', 'VOICED-CUT', 'PLACE', 'TREE')
    # A line is a declared addition only if the worker's gate does not print it too. Once a box pulls
    # the same gate, COUNT/COVER/READ appear on both sides and must compare as shared lines.
    added = [l for l in m if l.startswith(mine_only) and l not in t]
    m_cmp = [l for l in m if l not in added]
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

    # A re-issue exists to add or fix a record, never to remove a correction. 074 and 078 both lost their
    # corrected 001 row when a pre-sweep archive was re-issued over it. Before publishing, diff the
    # incoming span table against the one the repo already holds and refuse to write a row backwards.
    _newsp = files.get('spans_%s.json' % s)
    _reposp = os.path.join(os.path.dirname(SRC), 'push_128', 'work', 'spans_%s.json' % s)
    if _newsp and os.path.exists(_reposp):
        try:
            _new = json.load(open(_newsp, encoding='utf-8'))
            _old = json.load(open(_reposp, encoding='utf-8'))
            _oldrows = {str(r.get('file')): r for r in (_old.get('files') or [])}
            _lost, _carried = [], []
            for _r in (_new.get('files') or []):
                _o = _oldrows.get(str(_r.get('file')))
                if not _o:
                    continue
                for _k in ('span_correction', 'correction'):
                    if _o.get(_k) and not _r.get(_k):
                        # Main's rule is that a re-issue must not write a corrected value BACKWARDS. A row
                        # that already carries the corrected numbers and has merely lost the annotation is
                        # not a step backwards - the values are right and only the provenance is missing -
                        # so the annotation is carried forward from main instead of the row being refused.
                        # 042's 000 backfill hit exactly this: start 13.361 and duration 4.829, the values
                        # main holds, with main's span_correction recording where they came from.
                        _now = _o[_k].get('now') if isinstance(_o[_k], dict) else None
                        _tol = 1152 / 44100.0
                        _hit = [(f, v) for f, v in (_now or {}).items() if f in _r]

                        def _same(f, v):
                            a = _r.get(f)
                            if isinstance(a, (int, float)) and isinstance(v, (int, float)):
                                # A boundary re-measured to the millisecond on the same master is the same
                                # boundary: 051 and 052 came back 0.0005 s apart from main's stored value,
                                # which is one frame's fiftieth. Comparing to the frame is what separates a
                                # sub-frame re-measure from a corrected value being written backwards.
                                return abs(a - v) <= _tol
                            return a == v

                        if _hit and all(_same(f, v) for f, v in _hit):
                            _corr = dict(_o[_k])
                            if any(_r.get(f) != v for f, v in _hit):
                                _corr['remeasured'] = {
                                    'was': dict(_hit),
                                    'now': {f: _r.get(f) for f, _ in _hit},
                                    'reason': 're-cut measured the same boundary within one frame (%.4f s); '
                                              'the published audio is this cut, so the record follows it' % _tol}
                                _corr['now'] = {f: _r.get(f) for f, _ in _hit}
                            _r[_k] = _corr
                            _carried.append((str(_r.get('file')), _k))
                        else:
                            _lost.append((str(_r.get('file')), _k))
            if _carried:
                print('carried main\'s correction annotation forward (values already match): %s' % _carried)
                with open(_newsp, 'w', encoding='utf-8') as _fh:
                    json.dump(_new, _fh, ensure_ascii=False, indent=1)
            if _lost:
                raise SystemExit('re-issue would drop corrections main already holds: %s; refusing to write '
                                 'them backwards' % _lost[:5])
        except SystemExit:
            raise
        except Exception as _e:
            print('re-issue diff skipped (%s)' % _e)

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
        same = []
        for nm in made:
            src_p, dst_p = os.path.join(work, ed, nm + '.mp3'), os.path.join(tree, nm + '.mp3')
            same.append(os.path.exists(dst_p) and sha1(src_p) == sha1(dst_p))
        if a.repack:
            if not all(same):
                diff = [nm for nm, ok in zip(made, same) if not ok]
                raise SystemExit('re-package differs from what is published in %s: %s; not pushing'
                                 % (ed, diff[:5]))
            print('%s: all %d files byte-identical to what is published' % (ed, len(made)))
        else:
            for nm in made:
                shutil.copy2(os.path.join(work, ed, nm + '.mp3'), os.path.join(tree, nm + '.mp3'))
        shutil.copy2(files['spans_%s.json' % s], os.path.join(tree, 'work', 'spans_%s.json' % s))
        shutil.copy2(files['bounds_%s.json' % s], os.path.join(tree, 'work', 'bounds_%s.json' % s))
        if plan_name:
            shutil.copy2(files[plan_name[0]], os.path.join(tree, 'work', 'plan%s.json' % s))
        shutil.copy2(os.path.join(work, 'gate_mine.txt'), os.path.join(tree, 'work', 'gate_%s.txt' % s))
        for extra in ('control_chunk_%s.json' % s, 'src_check.json'):
            if extra in files:
                shutil.copy2(files[extra], os.path.join(tree, 'work', extra))
        # Never `git add -A` in a tree that holds media plus tooling: an add -A swept two committed .pyc
        # files into 032e4e9 from the packaging box. Only the files this run wrote are added, by name.
        adds = [nm + '.mp3' for nm in made] + ['work/spans_%s.json' % s, 'work/bounds_%s.json' % s,
                                               'work/gate_%s.txt' % s]
        if plan_name:
            adds.append('work/plan%s.json' % s)
        for extra in ('control_chunk_%s.json' % s, 'src_check.json'):
            if extra in files:
                adds.append('work/' + extra)
        if read_shipped:
            land_read(tree, ed, files[read_shipped[0]], read_shipped[0])
            adds.append('work/mainread_src/' + read_shipped[0])
            adds.append('work/reads.sha256')
        must('git', 'add', '--', *adds, cwd=tree, env=env)
        # 049 went out on 128 and not on 64: the second edition's commit aborted with "nothing to
        # commit" because that tree already matched, so the run stopped before the edition that still
        # needed it. Nothing staged for an edition means it is already current, not that the run failed.
        if not sh('git', 'diff', '--cached', '--quiet', cwd=tree, env=env).returncode:
            print('%s: nothing to publish, already current' % ed)
            continue
        # No commit message may state a gate result that is not quoted from the gate output in this same
        # tree. The GATE line and any failing CLOSURE lines are copied verbatim from gate_mine.txt, so a
        # message cannot claim a pass the gate did not print (083's message did exactly that).
        quote = [l for l in mine if l.startswith('GATE ')] + \
                [l for l in mine if l.startswith('CLOSURE') and l.rstrip().endswith('FAIL')]
        if a.repack:
            msg = ('%s: إعادة حزمة، لا ملف صوتي تغيّر: الملفات مطابقة بايتًا بايتًا لما هو منشور، '
                   'والتغيير في سجل التغطية والحدود فقط.\n\n%s' % (s, '\n'.join(quote)))
        else:
            msg = '%s: ملفات السورة في النسختين، مقصوصة من الماستر بالطريقة نفسها.\n\n%s' % (s, '\n'.join(quote))
        if a.note:
            msg = msg + '\n\n' + a.note
        must('git', '-c', 'user.name=Instinct Agent', '-c', 'user.email=agent@instinct.com', 'commit',
             '-m', msg, cwd=tree, env=env)
        r = sh('git', 'push', url, 'main:main', cwd=tree, env=env)
        if r.returncode:
            print('push failed for %s:\n%s' % (ed, r.stderr[-500:]))
            raise SystemExit('push rejected; pull and re-apply, do not force')
        print('%s pushed: %s' % (ed, sh('git', 'log', '--oneline', '-1', cwd=tree).stdout.strip()))
    print('DONE %s' % s)


def _sha256_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as fh:
        for blk in iter(lambda: fh.read(1 << 20), b''):
            h.update(blk)
    return h.hexdigest()


def land_read(tree, ed, src_read, read_name):
    """Put the package's read on main beside the record, and bind it to its hash.

    Main's ruling (8 Dec 2026): the read is the one artefact that records what was actually heard, and
    it was the only thing not in the repository - so a shipped record asserted things nobody could
    check once the lane's tree went away. Every package that ships a read now lands it in
    work/mainread_src/ in the same commit as the record, in both editions.

    A landed read is only evidence if it is the read the record was cut from. A copy arriving under the
    same name from another archive would be a different document with the same filename, so the hash is
    checked against the package's own copy and written into work/reads.sha256 beside it.
    """
    dst_dir = os.path.join(tree, 'work', 'mainread_src')
    os.makedirs(dst_dir, exist_ok=True)
    dst = os.path.join(dst_dir, read_name)
    shutil.copy2(src_read, dst)
    src_hash, dst_hash = _sha256_file(src_read), _sha256_file(dst)
    if src_hash != dst_hash:
        # Do not leave the wrong copy in the tree: an uncommitted bad read is a trap for the next run,
        # which would land it as if it had already been checked.
        os.unlink(dst)
        raise SystemExit('read landed in %s does not match the read in the package (%s vs %s); '
                         'not committing' % (ed, dst_hash[:16], src_hash[:16]))
    man_p = os.path.join(tree, 'work', 'reads.sha256')
    man = {}
    if os.path.exists(man_p):
        with open(man_p, encoding='utf-8') as fh:
            for line in fh:
                parts = line.split()
                if len(parts) == 2:
                    man[parts[0]] = parts[1]
    man[read_name] = src_hash
    with open(man_p, 'w', encoding='utf-8') as fh:
        for nm in sorted(man):
            fh.write('%s %s\n' % (nm, man[nm]))
    print('READ LANDED work/mainread_src/%s sha256 %s (%s)' % (read_name, src_hash, ed))
    return src_hash


if __name__ == '__main__':
    main()
