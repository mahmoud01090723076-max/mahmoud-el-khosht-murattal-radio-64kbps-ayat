#!/usr/bin/env python3
"""Audit one surah's read: uncovered stretches at a 1.0 s floor, and tokens lost since the pre-repair read.

Two questions, both on files that already exist:

1. Uncovered stretches. find_holes with the floor at 1.0 s instead of the standing 2.0 s, because a
   1.29 s dropped word is invisible at 2.0 s.
2. Lost tokens. Diff the current read against the pre-repair read by interval: a token present before
   with the same text and an overlapping interval, absent now, is a loss if it sits inside a repair
   window and a shift otherwise. Tokens removed by the read cleaning are separated out, since those are
   recorded with their reason.

    python3 bin/hole_audit.py --surah 002 --root .
"""
import argparse, json, os, subprocess, sys
import numpy as np

TREE = '/home/sandbox/work/tree'
sys.path.insert(0, os.path.join(TREE, 'work'))
import reread_gaps as RG

SR, HOP, THR, MINLEN = RG.SR, RG.HOP, RG.THR, RG.MINLEN


def segments(path):
    p = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', path, '-ac', '1', '-ar', str(SR),
                          '-f', 'f32le', '-'], stdout=subprocess.PIPE)
    fs, carry, acc = HOP * 4, b'', []
    while True:
        b = p.stdout.read(1 << 22)
        if not b:
            break
        carry += b
        n = len(carry) // fs
        if n:
            a = np.frombuffer(carry[:n * fs], dtype=np.float32).astype(np.float64).reshape(n, HOP)
            acc.append(np.sqrt((a * a).mean(axis=1)))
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


def pre_read(s, root):
    """The read as it stood before the hole repairs: a saved copy when there is one, otherwise the
    per-chunk reads merged, which is exactly what read_chunked writes before any hole pass."""
    saved = '%s/work/mainread_src/%s001.before_gaps.json' % (root, s)
    if os.path.exists(saved):
        return saved, json.load(open(saved, encoding='utf-8'))['words']
    pdir = '%s/work/mainread_src/%s_parts' % (root, s)
    if os.path.isdir(pdir):
        parts = sorted(os.path.join(pdir, f) for f in os.listdir(pdir) if f.startswith('c') and f.endswith('.json'))
        if parts:
            words = []
            for p in parts:
                words += json.load(open(p, encoding='utf-8'))['words']
            words.sort(key=lambda w: w['s'])
            return 'merged %d chunk reads in %s' % (len(parts), pdir), words
    return None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--surah', required=True)
    ap.add_argument('--root', default='.')
    a = ap.parse_args()
    s = a.surah.zfill(3)
    audio = '%s/src/%s.mp3' % (a.root, s)
    cur = json.load(open('%s/work/mainread_src/%s001.clean.json' % (a.root, s), encoding='utf-8'))
    words = cur['words']

    print('== %s uncovered stretches at a 1.0 s floor ==' % s)
    h = FH.holes(audio, words, minlen=1.0)
    print('%d stretches, %.2f s total' % (len(h), sum(b - x for x, b, _ in h)))
    for x, b, m in h:
        print('  %.3f-%.3f (%.2f s) peak rms %.3f' % (x, b, b - x, m))

    print('== %s tokens lost since the pre-repair read ==' % s)
    src, pre = pre_read(s, a.root)
    if pre is None:
        print('  no pre-repair read available')
        return
    print('  pre-repair source: %s (%d words), current %d words' % (src, len(pre), len(words)))
    dropped = {(round(d['s'], 2), d['w'].strip()) for d in cur.get('dropped_tokens', [])}
    lost, cleaned = [], []
    for w in pre:
        key = (round(w['s'], 2), w['w'].strip())
        hit = any(o['w'].strip() == w['w'].strip() and o['s'] < w['e'] and w['s'] < o['e'] for o in words)
        if hit:
            continue
        if key in dropped or any(abs(d['s'] - w['s']) < 0.06 and d['w'].strip() == w['w'].strip()
                                 for d in cur.get('dropped_tokens', [])):
            cleaned.append(w)
        else:
            lost.append(w)
    print('  removed by the read cleaning (recorded): %d' % len(cleaned))
    print('  LOST, not recorded as a cleaning removal: %d' % len(lost))
    for w in lost:
        inwin = [x for x in cur.get('spliced', []) if x['gap'][0] - 0.5 <= w['s'] <= x['gap'][1] + 0.5]
        print('   %8.2f-%8.2f %-14s %s' % (w['s'], w['e'], w['w'], 'inside repair window %s' % inwin[0]['gap'] if inwin else 'shifted, not inside a repair window'))


main()
