#!/usr/bin/env python3
"""Write read_chunked.py's chunk plan with the envelope decoded in blocks.

read_chunked.plan() decodes the whole master to float64 (1.19 GB for البقرة) and is killed on this box
before the first chunk. Only the decode is replaced here, with the same per-16-sample-frame RMS taken in
blocks, so the silence runs, the seams and the chunk list are the ones the published planner produces.

    python3 bin/mkplan.py --surah 002 --audio src/002.mp3 --chunk 480 --overlap 8
"""
import argparse, os, subprocess, sys
import numpy as np

TREE = '/home/sandbox/work/tree'
sys.path.insert(0, os.path.join(TREE, 'work'))
import read_chunked as RC


def silence_runs(path):
    SR, HOP, THR, MINLEN = RC.SR, RC.HOP, RC.THR, RC.MINLEN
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
    q = rms < THR
    runs, s = [], None
    for i, v in enumerate(q):
        if v and s is None:
            s = i
        if not v and s is not None:
            runs.append((s * HOP / SR, i * HOP / SR)); s = None
    if s is not None:
        runs.append((s * HOP / SR, len(rms) * HOP / SR))
    dur = (total + len(carry) // 4) / SR
    return [(a, b) for a, b in runs if b - a >= MINLEN], dur


RC.silence_runs = silence_runs
ap = argparse.ArgumentParser()
ap.add_argument('--surah', required=True)
ap.add_argument('--audio', required=True)
ap.add_argument('--chunk', type=float, default=480.0)
ap.add_argument('--overlap', type=float, default=8.0)
a = ap.parse_args()
s = a.surah.zfill(3)
pdir = os.path.join(TREE, 'work', 'mainread_src', s + '_parts')
os.makedirs(pdir, exist_ok=True)
pl = RC.plan(a.audio, a.chunk, a.overlap, os.path.join(pdir, 'plan.json'))
print('chunks %d, dur %.3f, runs %d' % (len(pl['chunks']), pl['dur_s'], pl['runs']))
