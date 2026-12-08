#!/usr/bin/env python3
"""Restore the tokens the splice deleted, strip the duplicate copies it inserted, and report.

The splice deleted a word whose start fell inside the window band and inserted only words whose midpoint
fell in it, so a word straddling the right edge was deleted and never put back, and a word straddling the
left edge got a second copy beside the surviving original. Both are fixed in the code; this repairs the
two reads that were built before the fix.

    python3 bin/restore_tokens.py --surah 002 --root . --restore restore_002.json --out-suffix .restored
"""
import argparse, json, sys

DUP_OVERLAP = 0.5   # a second copy is the same word overlapping an earlier one by more than half


def load(p):
    return json.load(open(p, encoding='utf-8'))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--surah', required=True)
    ap.add_argument('--root', default='.')
    ap.add_argument('--restore', required=True)
    ap.add_argument('--out-suffix', default='.restored')
    a = ap.parse_args()
    s = a.surah.zfill(3)
    cur = load('%s/work/mainread_src/%s001.clean.json' % (a.root, s))
    want = load(a.restore)
    words = list(cur['words'])

    restored = []
    for r in want:
        w = {'w': r['w'], 's': round(float(r['s']), 2), 'e': round(float(r['e']), 2)}
        present = any(o['w'].strip() == w['w'].strip() and o['s'] < w['e'] and w['s'] < o['e'] for o in words)
        if present:
            print('  already present, not restored: %s %.2f-%.2f' % (w['w'], w['s'], w['e']))
            continue
        words.append(w)
        restored.append(w)
    words.sort(key=lambda w: w['s'])

    dups = []
    kept = []
    for w in words:
        hit = None
        for o in kept:
            if o['w'].strip() == w['w'].strip():
                ov = min(o['e'], w['e']) - max(o['s'], w['s'])
                if ov > 0 and ov > DUP_OVERLAP * min(o['e'] - o['s'], w['e'] - w['s']):
                    hit = o
                    break
        if hit:
            dups.append({'kept': hit, 'dropped': w})
        else:
            kept.append(w)

    print('%s: restored %d, duplicates removed %d, words %d -> %d'
          % (s, len(restored), len(dups), len(cur['words']), len(kept)))
    for d in dups:
        print('   duplicate %-12s kept %.2f-%.2f, dropped %.2f-%.2f'
              % (d['dropped']['w'].strip()[:12], d['kept']['s'], d['kept']['e'], d['dropped']['s'], d['dropped']['e']))
    for w in restored:
        print('   restored %-12s %.2f-%.2f' % (w['w'].strip()[:12], w['s'], w['e']))

    cur['words'] = kept
    cur['restored_tokens'] = restored
    cur['duplicates_removed'] = dups
    cur['read_mode'] = cur.get('read_mode', '') + '; %d tokens restored at their recorded intervals and %d duplicate copies removed after the splice predicate fix' % (len(restored), len(dups))
    out = '%s/work/mainread_src/%s001%s.json' % (a.root, s, a.out_suffix)
    json.dump(cur, open(out, 'w', encoding='utf-8'), ensure_ascii=False)
    print('wrote %s' % out)


main()
