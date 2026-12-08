#!/usr/bin/env python3
"""head_test.py - does an ayah file start in speech instead of in the silence before it?

The test, as the owner set it: decode the first 50 ms of the file at 8 kHz mono, take the RMS
of the first 10 ms. Under 500 is a pass.

  head_test.py <dir-or-glob> [more...]        e.g. head_test.py /tmp/t012c/128
  head_test.py --self-check <file>            proves the test can go red

The self-check trims 1.2 s into the file (past the lead-in silence, inside speech) and asserts
the same measurement then reads over 500. A check nobody has seen fail is not a check.
"""
import glob, math, os, struct, subprocess, sys

LIMIT = 500.0

def first10(p):
    d = subprocess.run(['ffmpeg', '-v', 'error', '-i', p, '-t', '0.05', '-ac', '1', '-ar', '8000',
                        '-f', 's16le', '-'], capture_output=True).stdout
    n = min(80, len(d) // 2)
    if n == 0:
        return None
    xs = struct.unpack('<%dh' % n, d[:2 * n])
    return math.sqrt(sum(float(x) * x for x in xs) / n)

def lead_in(p):
    d = subprocess.run(['ffmpeg', '-v', 'error', '-i', p, '-t', '1.0', '-ac', '1', '-ar', '8000',
                        '-f', 's16le', '-'], capture_output=True).stdout
    xs = struct.unpack('<%dh' % (len(d) // 2), d[:2 * (len(d) // 2)])
    i = next((k for k, x in enumerate(xs) if abs(x) > 50), None)
    return None if i is None else i / 8.0

def self_check(p):
    out = subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', '1.2', '-i', p, '-t', '0.05',
                          '-ac', '1', '-ar', '8000', '-f', 's16le', '/tmp/.head_ctl.raw'],
                         capture_output=True)
    if out.returncode:
        raise SystemExit('self-check: could not trim %s: %s' % (p, out.stderr.decode()[:200]))
    d = open('/tmp/.head_ctl.raw', 'rb').read()
    xs = struct.unpack('<%dh' % min(80, len(d) // 2), d[:160])
    v = math.sqrt(sum(float(x) * x for x in xs) / max(1, len(xs)))
    print('self-check: 1.2 s into %s the same measure reads %.1f -> %s'
          % (os.path.basename(p), v, 'goes red as it must' if v >= LIMIT else 'DID NOT GO RED'))
    return v >= LIMIT

def main(argv):
    if argv and argv[0] == '--self-check':
        ok = self_check(argv[1])
        return 0 if ok else 2
    files = []
    for a in argv:
        files += sorted(glob.glob(os.path.join(a, '*.mp3')) if os.path.isdir(a) else sorted(glob.glob(a)))
    if not files:
        raise SystemExit('head_test: no files matched %r' % (argv,))
    rows = [(os.path.basename(f), first10(f), lead_in(f)) for f in files]
    over = [(n, round(v, 1)) for n, v, _ in rows if v is not None and v >= LIMIT]
    und = [n for n, v, _ in rows if v is None]
    leads = [l for _, _, l in rows if l is not None]
    print('files %d | over %g: %d | undecodable: %d | highest first-10ms rms %.1f | shortest lead-in %.1f ms'
          % (len(rows), LIMIT, len(over), len(und), max([v for _, v, _ in rows if v is not None] or [0]),
             (min(leads) if leads else -1)))
    if over:
        print('failing:', over[:20])
    return 1 if over or und else 0

if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
