import json, glob, zipfile, os, sys
sys.path.insert(0, 'work')

# 1. aggregate the 1.0 s floor classification
agg = {}
for p in sorted(glob.glob('work/floor1s_*.json')):
    d = json.load(open(p))
    for s, rows in d['per_surah'].items():
        agg[s] = rows
counts = {}
for s, rows in agg.items():
    c = {}
    for r in rows:
        c[r['class']] = c.get(r['class'], 0) + 1
    counts[s] = {'stretches': len(rows), 'classes': c,
                 'real_or_open': [(r['gap'], r['class'], r['why']) for r in rows
                                  if r['class'] in ('real dropped word', 'OPEN')]}
json.dump({'floor_s': 1.0, 'per_surah': counts, 'detail': agg},
          open('work/floor1s_033_041_all.json', 'w'), ensure_ascii=False, indent=1)
for s in sorted(counts):
    print(s, counts[s]['stretches'], counts[s]['classes'])

# 2. rebuild the four records-only packages with the restoration record
rec = {'restored_tokens': json.load(open('work/read_diff_033_041.json')),
       'note': 'seven tokens deleted by repair_holes.py before the predicate fix, restored at their '
               'recorded intervals; no audio changed, no cut moved'}
json.dump(rec, open('work/restoration_033_041.json', 'w'), ensure_ascii=False, indent=1)
for s, name in [('035', '035-fatir'), ('036', '036-yasin'), ('039', '039-zumar'), ('041', '041-fussilat')]:
    z = 'work/dist/%s.zip' % s
    with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as f:
        for path in ['work/bounds_%s.json' % s, 'work/spans_%s.json' % s, 'work/gate_%s.txt' % s,
                     'work/plan%s.json' % s, 'work/holes_033_041.json',
                     'work/restoration_033_041.json']:
            if os.path.exists(path):
                f.write(path, os.path.basename(path))
    print('built', z, os.path.getsize(z))
