#!/usr/bin/env python3
"""Find stretches of voiced audio with no heard word INSIDE a speech segment, not just whole segments.

reread_gaps.gaps() flags a speech segment only when no word starts inside it, so a segment whose first
0.2 s carries a word and whose remaining 14 s were dropped reads as covered. This subtracts the union
of heard-word intervals from each segment and calls any remaining stretch of 2 s or more a hole.
"""
import json, sys
sys.path.insert(0, 'work')
from reread_gaps import segments


def holes(path, words, minlen=2.0):
    out = []
    for a, b, m in segments(path):
        if b - a < minlen:
            continue
        iv = sorted((max(a, w['s']), min(b, w['e'])) for w in words if w['e'] > a and w['s'] < b)
        cur = a
        for s, e in iv:
            if s - cur >= minlen:
                out.append((round(cur, 3), round(s, 3), m))
            cur = max(cur, e)
        if b - cur >= minlen:
            out.append((round(cur, 3), round(b, 3), m))
    return out


if __name__ == '__main__':
    audio, read = sys.argv[1], sys.argv[2]
    d = json.load(open(read, encoding='utf-8'))
    h = holes(audio, d['words'])
    print('%d holes, %.1f s total' % (len(h), sum(b - a for a, b, _ in h)))
    for a, b, m in h:
        print('  %.3f-%.3f (%.2f s) peak rms %.3f' % (a, b, b - a, m))
