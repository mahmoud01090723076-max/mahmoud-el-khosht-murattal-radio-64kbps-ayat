#!/usr/bin/env python3
"""clean_read.py -- drop degenerate and exact-duplicate tokens from a chunked read.

The chunked read carries two defects at its seams:

  * degenerate tokens: zero-length or negative-length, e - s <= 0.
  * exact duplicates: the same word heard twice with overlapping intervals, e.g.
    033 «للكافرين» 232.480-234.560 then 233.160-234.560. The aligner can pair one
    copy as the last word of one ayah and the other as the first of the next, and
    both copies then sit in a single speech segment, so no silence run exists
    between them at any ladder step and the row falls to a word edge while the
    master holds a pause. That is the false voiced cut found at 040 b15.

Every dropped token is recorded with its reason and both intervals, so the
cleaning is auditable and the raw read is left untouched.

Usage:
  python3 work/clean_read.py --read work/mainread_src/040001.json --out work/mainread_clean/040001.json
"""
import argparse, json, os, re

ARABIC = re.compile(r'[\u0621-\u064A]')


def norm(w):
    return re.sub(r'[^\u0621-\u064A]', '', w or '')


def clean(words):
    out, dropped = [], []
    i = 0
    while i < len(words):
        w = words[i]
        span = w['e'] - w['s']
        if span <= 0:
            dropped.append({'word': w['w'], 'span': [w['s'], w['e']],
                            'reason': 'zero_length'})
            i += 1
            continue
        if i + 1 < len(words):
            n = words[i + 1]
            same = norm(w['w']) and norm(w['w']) == norm(n['w'])
            overlaps = n['s'] < w['e'] - 0.001
            if same and overlaps:
                keep, drop = (w, n) if span >= (n['e'] - n['s']) else (n, w)
                dropped.append({'word': drop['w'], 'span': [drop['s'], drop['e']],
                                'kept': [keep['w'], keep['s'], keep['e']],
                                'reason': 'exact_duplicate_overlapping'})
                out.append(keep)
                i += 2
                continue
        out.append(w)
        i += 1
    return out, dropped


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--read', required=True)
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    d = json.load(open(a.read))
    words, dropped = clean(d['words'])
    d['words'] = words
    d['cleaned'] = {'dropped': len(dropped), 'dropped_detail': dropped,
                    'rule': 'zero-length dropped; consecutive same-word tokens with overlapping '
                            'intervals collapsed to the longer one'}
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    json.dump(d, open(a.out, 'w'), ensure_ascii=False)
    kinds = {}
    for x in dropped:
        kinds[x['reason']] = kinds.get(x['reason'], 0) + 1
    print('%s: kept %d of %d words, dropped %d %s'
          % (a.out, len(words), len(words) + len(dropped), len(dropped), kinds))


if __name__ == '__main__':
    main()
