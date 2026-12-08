#!/usr/bin/env python3
"""gate_census.py --root DIR --ledger FILE [--budget SECONDS] [--only NNN,...]

Runs work/gate.py once per surah that has a record, and appends one ledger row
per surah per edition. One gate run covers both editions at once (the gate reads
ROOT/<file>.mp3 and ROOT/64/<file>.mp3 in the same run), so both rows carry that
run's exit code and failing checks; what differs per edition is the file count
against the reference and, for 64, the editions check.

Row fields: date, commit, surah, edition, status (pass|fail|died), exit,
checks, failure_lines, files_in_edition, files_expected, seconds, note.

Resumable: a surah already recorded at the same commit is skipped. Writes each
row the moment it is known, so a kill leaves the ledger usable.
"""
import argparse, json, os, re, resource, subprocess, sys, time, datetime

ap = argparse.ArgumentParser()
ap.add_argument('--root', required=True)
ap.add_argument('--ledger', required=True)
ap.add_argument('--budget', type=float, default=100.0)
ap.add_argument('--only', default='')
ap.add_argument('--commit', default='')
a = ap.parse_args()

recs = sorted(re.search(r'spans_(\d{3})\.json$', f).group(1)
              for f in os.listdir(os.path.join(a.root, 'work'))
              if re.match(r'spans_\d{3}\.json$', f))
if a.only:
    want = set(a.only.split(','))
    recs = [s for s in recs if s in want]

done = set()
if os.path.exists(a.ledger):
    for line in open(a.ledger, encoding='utf-8'):
        line = line.strip()
        if not line:
            continue
        r = json.loads(line)
        if r.get('commit') == a.commit:
            done.add(r['surah'])

start = time.time()
ran = 0
for s in recs:
    if s in done:
        continue
    if time.time() - start > a.budget:
        break
    t0 = time.time()
    try:
        p = subprocess.run([sys.executable, os.path.join(a.root, 'work', 'gate.py'),
                            '--root', a.root, '--surah', s],
                           capture_output=True, text=True, timeout=600)
        out, err, code = p.stdout, p.stderr, p.returncode
        died = False
    except subprocess.TimeoutExpired as e:
        out, err, code, died = (e.stdout or ''), (e.stderr or ''), -1, True
    secs = round(time.time() - t0, 1)
    text = (out or '') + (err or '')
    m = re.search(r'COUNT %s files 128 (\d+), 64 (\d+), in the table (\d+), reference (\d+) ayahs' % s, text)
    n128, n64, exp = (int(m.group(1)), int(m.group(2)), int(m.group(4))) if m else (None, None, None)
    fm = re.search(r'GATE FAIL \[([^\]]*)\]', text)
    checks = [c.strip() for c in fm.group(1).split(',')] if fm else []
    if 'GATE PASS' in text:
        status, checks = 'pass', []
    elif died or code < 0 or (not fm and 'Traceback' in text):
        # a negative exit is a signal, not a verdict: the gate never reached one. The
        # file count and the peak RSS go in the same row, because the sizing is the point.
        status = 'died'
    else:
        status = 'fail'
    peak_kb = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    fail_lines = [l.strip() for l in text.splitlines() if '-> FAIL' in l or l.startswith('Traceback') or 'Error' in l][:6]
    if died:
        fail_lines = ['killed or timed out after %ss (exit %s)' % (secs, code)] + fail_lines
    date = datetime.datetime.now().strftime('%Y-%m-%d')
    for ed, n in (('128', n128), ('64', n64)):
        row = {'date': date, 'commit': a.commit, 'surah': s, 'edition': ed,
               'status': status, 'exit': code, 'checks': checks,
               'failure_lines': fail_lines, 'files_in_edition': n,
               'files_expected': exp, 'seconds': secs,
               'files_in_surah': exp, 'peak_rss_kb': peak_kb,
               'note': 'one gate run covers both editions'}
        with open(a.ledger, 'a', encoding='utf-8') as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + '\n')
    ran += 1
    print('%s %s exit=%s %.1fs' % (s, status, code, secs), flush=True)

print('ran %d this call, %d of %d recorded at this commit' % (ran, len(done) + ran, len(recs)))
