#!/usr/bin/env python3
"""Run the published gate.py with the master loaded as float32, then add the VOICED check.

gate.py's source and seam gates load the master at 16 kHz through env.load, which returns float64:
1.19 GB for البقرة, plus the 597 MB of decoded bytes alive during the cast. The box has 2 GB and no
swap, so that is killed. Only the dtype of the loaded master changes here; every check, tolerance and
print in gate.py is the published code, and the cross-correlation it measures is unaffected at 0.999.

VOICED is the check gate.py does not make: it measures the envelope at every cut position and asks
whether each cut lies inside silence at the build threshold. A cut that does not lie in silence is only
credible when the row itself says it is a voiced cut, so a row that was labelled a join while the audio
under it holds a second of silence is caught here by measurement rather than by reading the row's own
facts. The line also records whether the read behind the bounds was cleaned of chunk-seam artifacts.

    TREE=$PWD/tree python3 bin/gate_run.py --surah 003 --root tree
"""
import json, os, subprocess, sys
from collections import Counter
import numpy as np

TREE = os.environ.get('TREE', os.path.abspath('.'))
sys.path.insert(0, os.path.join(TREE, 'work'))
sys.path.insert(0, os.path.join(TREE, 'work', 'tools'))
import env


CACHE = '/tmp/master16k_%s.f32'
SR, HOP, THR = 16000, 16, 0.003


def load32(p):
    """Decode to a cached raw f32 file and map it, instead of holding 597 MB of decoded bytes in the
    process. The samples are the same; only where they live changes, which is what keeps the gate under
    the box's memory when it walks a 9324 s master."""
    import hashlib
    # the key carries the file's size and mtime: gate.py calls env.load on every cut file too, and a
    # cache keyed on the path alone hands back the decode of the file that used to be there, which
    # made a re-cut surah gate on its own old audio
    try:
        st = os.stat(p)
        ident = '%s|%d|%d' % (p, st.st_size, int(st.st_mtime))
    except OSError:
        ident = p
    key = hashlib.sha1(ident.encode()).hexdigest()[:10]
    out = CACHE % key
    if not os.path.exists(out):
        r = subprocess.run(['ffmpeg', '-v', 'error', '-i', p, '-ac', '1', '-ar', str(env.SR),
                            '-f', 'f32le', out, '-y'], capture_output=True)
        if r.returncode != 0:
            raise SystemExit(p + ': ' + r.stderr.decode()[:300])
    return np.memmap(out, dtype=np.float32, mode='r')


env.load = load32


def rms_series(path):
    pr = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', path, '-ac', '1', '-ar', str(SR), '-f', 'f32le', '-'],
                          stdout=subprocess.PIPE)
    fs, carry, acc = HOP * 4, b'', []
    while True:
        b = pr.stdout.read(1 << 22)
        if not b:
            break
        carry += b
        n = len(carry) // fs
        if n:
            a = np.frombuffer(carry[:n * fs], dtype=np.float32).astype(np.float64).reshape(n, HOP)
            acc.append(np.sqrt((a * a).mean(axis=1)))
            carry = carry[n * fs:]
    pr.wait()
    return np.concatenate(acc)


def voiced_check(s, root):
    bpath = os.path.join(root, 'work', 'bounds_%s.json' % s)
    audio = os.path.join(root, 'src', '%s.mp3' % s)
    if not (os.path.exists(bpath) and os.path.exists(audio)):
        print('VOICED %s no bounds or no master -> not checked' % s)
        return None
    b = json.load(open(bpath, encoding='utf-8'))
    rows = [r for r in b['rows'] if r.get('cut_s') is not None]
    r = rms_series(audio)
    outside, unexplained = [], []
    for row in rows:
        i = int(row['cut_s'] * SR / HOP)
        w = r[max(0, i - 30):i + 30]
        mn = float(w.min()) if len(w) else -1.0
        if mn >= THR:
            outside.append((row.get('after_ayah') or row.get('boundary'), row['cut_s'], round(mn, 5),
                            bool(row.get('voiced_cut')), row.get('cut_kind')))
            if not row.get('voiced_cut'):
                unexplained.append(outside[-1])
    clean = os.path.join(root, 'work', 'mainread_src', '%s001.clean.json' % s)
    if os.path.exists(clean):
        cj = json.load(open(clean, encoding='utf-8'))
        d = cj.get('dropped_tokens', [])
        cnt = Counter(x['reason'].split(':')[0] for x in d)
        note = 'read cleaned (%s), %d artifact tokens dropped (%s)' % (
            os.path.basename(clean), len(d), ', '.join('%d %s' % (v, k) for k, v in sorted(cnt.items())))
    else:
        note = 'read NOT cleaned -> every voiced or join row is unverified'
    detail = '; '.join('%s %.3f rms %.5f %s' % (x[0], x[1], x[2],
                                                'voiced-cut' if x[3] else 'NOT RECORDED AS A VOICED CUT')
                       for x in outside) or 'none'
    ok = not unexplained
    print('VOICED %s %d of %d cuts outside silence at thr %g: %s | %s -> %s'
          % (s, len(outside), len(rows), THR, detail, note, 'pass' if ok else 'FAIL'))
    return ok


def main():
    code = 0
    try:
        gate.main()
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else 0
    s = None
    argv = sys.argv
    for i, x in enumerate(argv):
        if x == '--surah' and i + 1 < len(argv):
            s = argv[i + 1].zfill(3)
    root = os.path.abspath('.')
    for i, x in enumerate(argv):
        if x == '--root' and i + 1 < len(argv):
            root = os.path.abspath(argv[i + 1])
    ok = voiced_check(s, root) if s else None
    if ok is False and code == 0:
        code = 30
    sys.exit(code)


import gate
main()
