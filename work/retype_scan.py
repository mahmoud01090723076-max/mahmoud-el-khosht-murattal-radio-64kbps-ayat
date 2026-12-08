#!/usr/bin/env python3
"""retype_scan.py - list every row whose cut_kind the current derive_routes would change.

This is the input to a declared patch: it reads, it derives, and it prints the transition and the row so a
human can see what would move and why. It writes nothing.

    python3 work/retype_scan.py --tree .
    python3 work/retype_scan.py --tree . --surahs 042-058
    python3 work/retype_scan.py --tree . --json /tmp/retype.json
"""
import argparse, collections, glob, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import derive_routes as D

ap = argparse.ArgumentParser()
ap.add_argument('--tree', default='.')
ap.add_argument('--surahs', default='')
ap.add_argument('--json')
a = ap.parse_args()

lo = hi = None
if a.surahs:
    lo, hi = [int(x) for x in a.surahs.split('-')]

rows = []
trans = collections.Counter()
for f in sorted(glob.glob(os.path.join(a.tree, 'work', 'bounds_*.json'))):
    m = re.search(r'bounds_(\d{3})\.json$', f)
    if not m:
        continue
    s = m.group(1)
    if lo is not None and not (lo <= int(s) <= hi):
        continue
    for r in json.load(open(f, encoding='utf-8'))['rows']:
        cur = r.get('cut_kind')
        val, meta, how = D.derive_bounds_row(r)
        if cur in D.KINDS and val != cur:
            run = r.get('run') or []
            pause = (run[1] - run[0]) if len(run) == 2 else None
            rows.append({'surah': s, 'boundary': r.get('boundary'), 'from': cur, 'to': val,
                         'run': run, 'pause_s': None if pause is None else round(pause, 3),
                         'cut_s': r.get('cut_s'), 'segments': r.get('segments'),
                         'placed_by': r.get('placed_by'), 'why': meta})
            trans['%s -> %s' % (cur, val)] += 1

print('rows whose cut_kind would change: %d' % len(rows))
for k in sorted(trans):
    print('  %-40s %d' % (k, trans[k]))
for r in rows:
    print('  %s b%-4s %-22s -> %-16s pause %-6s cut %-9s segments %s'
          % (r['surah'], r['boundary'], r['from'], r['to'], r['pause_s'], r['cut_s'], r['segments']))
if a.json:
    json.dump(rows, open(a.json, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('written %s' % a.json)
