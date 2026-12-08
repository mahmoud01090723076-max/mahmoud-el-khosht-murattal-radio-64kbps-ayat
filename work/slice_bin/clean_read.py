#!/usr/bin/env python3
"""Remove artifacts of the chunked read before alignment, and record every removal.

Two classes only, both artifacts of reading the file in chunks and neither a judgement about the
recitation:
  duplicate   the same word heard twice at the same instant (chunk seam, or a repeated token)
  degenerate  a token with no audible duration (<= 0.05 s) or a bare number/symbol

Nothing else is touched: every real word stays with its heard start and end, so the aligner still places
each boundary from the measured silence runs. Every dropped token is written into the read with its
reason, so the change is visible in the artifact.
"""
import argparse, json, re, sys

NUMERIC = re.compile(r'^[\s\d\-\.,،؛:()\[\]/\\|+%]+$')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--surah', required=True)
    ap.add_argument('--root', default='.')
    ap.add_argument('--in-suffix', default='')
    ap.add_argument('--out-suffix', default='.clean')
    a = ap.parse_args()
    s = a.surah.zfill(3)
    src = '%s/work/mainread_src/%s001%s.json' % (a.root, s, a.in_suffix)
    dst = '%s/work/mainread_src/%s001%s.json' % (a.root, s, a.out_suffix)
    d = json.load(open(src, encoding='utf-8'))
    words = sorted(d['words'], key=lambda w: w['s'])
    keep, dropped = [], []
    for w in words:
        txt = w['w'].strip()
        dur = w['e'] - w['s']
        reason = None
        if dur <= 0.05:
            reason = 'degenerate: duration %.3f s' % dur
        elif NUMERIC.match(txt):
            reason = 'degenerate: bare number or symbol'
        elif keep and keep[-1]['w'].strip() == txt and abs(keep[-1]['s'] - w['s']) < 0.15:
            reason = 'duplicate: same word heard again at the same instant'
        if reason:
            dropped.append({'w': w['w'], 's': w['s'], 'e': w['e'], 'reason': reason})
        else:
            keep.append(w)
    d['words'] = keep
    d['dropped_tokens'] = dropped
    d['read_mode'] = d.get('read_mode', '') + '; cleaned before alignment: %d tokens dropped as artifacts (see dropped_tokens)' % len(dropped)
    json.dump(d, open(dst, 'w', encoding='utf-8'), ensure_ascii=False)
    from collections import Counter
    print('words %d -> %d, dropped %d' % (len(words), len(keep), len(dropped)))
    for k, v in Counter(x['reason'].split(':')[0] for x in dropped).items():
        print('  %s %d' % (k, v))
    for x in dropped:
        print('   %8.2f-%8.2f %-12s %s' % (x['s'], x['e'], x['w'][:12], x['reason']))


main()
