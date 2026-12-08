#!/usr/bin/env python3
"""segment_pair_audit.py - how many run_in_token rows rest on a segment pair that spans a real pause.

The segment pair [n, n] is evidence that one speech segment carries both words. The owner's ruling of
8 Dec 2026 narrows it: a segment pair is refused as evidence when a measured run longer than PAUSE_FLOOR
lies between the two words, because a real pause that long means the words are in different segments and
the [n, n] is the segmenter having swallowed the pause it was looking for.

This reports, per row, the run length behind every run_in_token row, so the size of that narrowing can be
read before anything is re-typed.

    python3 work/segment_pair_audit.py --tree .
"""
import argparse, collections, glob, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import derive_routes as D

PAUSE_FLOOR = 0.1

ap = argparse.ArgumentParser()
ap.add_argument('--tree', default='.')
ap.add_argument('--floor', type=float, default=PAUSE_FLOOR)
a = ap.parse_args()

rows = []
for f in sorted(glob.glob(os.path.join(a.tree, 'work', 'bounds_*.json'))):
    m = re.search(r'bounds_(\d{3})\.json$', f)
    if not m:
        continue
    s = m.group(1)
    for r in json.load(open(f, encoding='utf-8'))['rows']:
        if not D.run_inside_token(r):
            continue
        run = r.get('run')
        dur = (run[1] - run[0]) if isinstance(run, list) and len(run) == 2 else None
        rows.append((s, r.get('boundary'), r.get('cut_kind'), dur, r.get('segments'),
                     str(r.get('placed_by') or r.get('placed_by_note') or '')[:44], r.get('cut_s')))

over = [x for x in rows if x[3] is not None and x[3] > a.floor]
under = [x for x in rows if x[3] is not None and x[3] <= a.floor]
none_ = [x for x in rows if x[3] is None]
print('rows resting on a segment pair (or the merged-token family): %d' % len(rows))
print('  run longer than %.3f s - the pair would be refused as evidence: %d' % (a.floor, len(over)))
print('  run at or under %.3f s - the pair stands: %d' % (a.floor, len(under)))
print('  no measured run on the row: %d' % len(none_))
print('  by current cut_kind: %s' % dict(collections.Counter(x[2] for x in rows)))
if rows:
    ds = sorted(x[3] for x in rows if x[3] is not None)
    print('  run length s: min %.3f median %.3f max %.3f' % (ds[0], ds[len(ds) // 2], ds[-1]))
for x in over:
    print('   refused %s b%s cut_kind %s run %.3f s segments %s cut %s  <- %s'
          % (x[0], x[1], x[2], x[3], x[4], x[6], x[5]))
for x in under:
    print('   stands  %s b%s cut_kind %s run %.3f s segments %s cut %s' % (x[0], x[1], x[2], x[3], x[4], x[6]))
