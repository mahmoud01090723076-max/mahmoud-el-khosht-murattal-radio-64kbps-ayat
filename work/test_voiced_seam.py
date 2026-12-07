#!/usr/bin/env python3
"""The segment route must win over the word edge. Built from the eight 050 rows the 042-058 box sent.

Shown red on the old behaviour (cut at the word edge, cut_s in the row) and green on choose_cut.
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import voiced_seam as V
rows = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'voiced_seam_050_rows.json'), encoding='utf-8'))['rows']
bad_old = bad_new = 0
skipped = []
for r in rows:
    if not r.get('run'):
        skipped.append(r['boundary'])
        print('050 b%-2d the row carries no run or segments (cut %.3f); needs the master to decide, not counted' % (r['boundary'], r['cut_s']))
        continue
    mid = r.get('run_midpoint_s') or round((r['run'][0] + r['run'][1]) / 2, 3)
    old = r['cut_s']
    kind, cut, why = V.choose_cut(r, [], old)
    ok_old = abs(old - mid) < 0.002
    ok_new = kind == 'silence' and abs(cut - mid) < 0.002
    bad_old += not ok_old
    bad_new += not ok_new
    print('050 b%-2d run %s old word edge %.3f (%.3f early) -> new %s %.3f %s' % (r['boundary'], r['run'], old, mid - old, kind, cut, 'ok' if ok_new else 'WRONG'))
# and no run, same segment: the word edge stays
k, c, w = V.choose_cut({'segments': [5, 5], 'status': 'flagged: seam inside voiced audio'}, [], 12.34)
print('same segment, no run ->', k, c)
assert (k, c) == ('voiced_word_edge', 12.34)
print('old rule wrong on %d of %d rows with a run; new rule wrong on %d; undecidable from the row: %s' % (bad_old, len(rows) - len(skipped), bad_new, skipped))
sys.exit(1 if bad_new or not bad_old else 0)
