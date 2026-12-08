#!/usr/bin/env python3
"""find_holes.py with the envelope decoded in blocks (the published segments() decodes 1.19 GB)."""
import json, os, subprocess, sys
import numpy as np

TREE = '/home/sandbox/work/tree'
sys.path.insert(0, os.path.join(TREE, 'work'))
import reread_gaps as RG

def segments(path):
    SR, HOP, THR, MINLEN = RG.SR, RG.HOP, RG.THR, RG.MINLEN
    p = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', path, '-ac', '1', '-ar', str(SR),
                          '-f', 'f32le', '-'], stdout=subprocess.PIPE)
    fs, carry, acc, total = HOP * 4, b'', [], 0
    while True:
        b = p.stdout.read(1 << 22)
        if not b:
            break
        carry += b
        n = len(carry) // fs
        if n:
            a = np.frombuffer(carry[:n * fs], dtype=np.float32).astype(np.float64).reshape(n, HOP)
            acc.append(np.sqrt((a * a).mean(axis=1)))
            total += n * HOP
            carry = carry[n * fs:]
    p.wait()
    rms = np.concatenate(acc)
    n = len(rms)
    q = rms < THR
    runs, s = [], None
    for i, v in enumerate(q):
        if v and s is None:
            s = i
        if not v and s is not None:
            runs.append((s * HOP / SR, i * HOP / SR)); s = None
    if s is not None:
        runs.append((s * HOP / SR, n * HOP / SR))
    runs = [(a, b) for a, b in runs if b - a >= MINLEN]
    segs, prev = [], 0.0
    for a, b in runs:
        if a > prev:
            segs.append((prev, a, float(rms[int(prev * SR / HOP):int(a * SR / HOP)].max())))
        prev = b
    if prev < n * HOP / SR:
        segs.append((prev, n * HOP / SR, float(rms[int(prev * SR / HOP):].max())))
    return segs



RG.segments = segments
import find_holes as FH

audio, read = sys.argv[1], sys.argv[2]
d = json.load(open(read, encoding='utf-8'))
h = FH.holes(audio, d['words'])
print('%d holes, %.1f s total' % (len(h), sum(b - a for a, b, _ in h)))
for a, b, m in h:
    print('  %.3f-%.3f (%.2f s) peak rms %.3f' % (a, b, b - a, m))
