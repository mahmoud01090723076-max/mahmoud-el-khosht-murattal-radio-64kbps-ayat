#!/usr/bin/env python3
"""Write the read's repair record into the shipped bounds and span tables.

read_chunked.py records every region it re-read (per-chunk coverage guard) and every interior-hole
window in the read's `spliced` list. The bounds and span tables are what a rebuild reads, so a repair
that lives only in the read record is a repair in the audio and not in the record. This copies the
spliced list, the holes still open, and the read-cleaning counts into both tables.

    python3 bin/write_repairs.py --surah 003 --root .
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--surah', required=True)
    ap.add_argument('--root', default='.')
    a = ap.parse_args()
    s = a.surah.zfill(3)
    read = json.load(open('%s/work/mainread_src/%s001.clean.json' % (a.root, s), encoding='utf-8'))
    audio = '%s/src/%s.mp3' % (a.root, s)
    spliced = read.get('spliced', [])
    holes = FH.holes(audio, read['words'])
    block = {
        'read_record': 'work/mainread_src/%s001.clean.json' % s,
        'read_cleaned': {'dropped_tokens': len(read.get('dropped_tokens', [])),
                         'reasons': {}},
        'spliced': spliced,
        'spliced_count': len(spliced),
        'spliced_words': sum(int(x.get('words', 0)) for x in spliced),
        'holes_open': [{'from_s': round(x[0], 3), 'to_s': round(x[1], 3), 'seconds': round(x[1] - x[0], 3),
                        'peak_rms': round(float(x[2]), 5),
                        'note': 'voiced stretch inside a segment with no heard word after repair; no cut lies inside it'}
                       for x in holes],
        'holes_open_count': len(holes),
        'holes_open_seconds': round(sum(x[1] - x[0] for x in holes), 3),
    }
    from collections import Counter
    block['read_cleaned']['reasons'] = dict(Counter(x['reason'].split(':')[0] for x in read.get('dropped_tokens', [])))
    for name in ('bounds', 'spans'):
        p = '%s/work/%s_%s.json' % (a.root, name, s)
        d = json.load(open(p, encoding='utf-8'))
        d.update(block)
        json.dump(d, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print('%s: spliced %d (%d words), holes open %d (%.2f s) -> %s' % (
            name, block['spliced_count'], block['spliced_words'], block['holes_open_count'],
            block['holes_open_seconds'], p))
    for h in block['holes_open']:
        print('  open %.3f-%.3f (%.2f s) peak rms %.3f' % (h['from_s'], h['to_s'], h['seconds'], h['peak_rms']))


main()
