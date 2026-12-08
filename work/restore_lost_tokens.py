"""Restore the seven tokens that repair_holes.py deleted without re-inserting.

They were lost because the delete test used a word's START inside the window while the insert test
used its MIDPOINT: a word starting inside the window with its midpoint outside was deleted and never
put back. Intervals below come from work/read_diff_033_041.json, measured against the pre-repair chunks.

No audio changes. Each restored token is recorded in the read under 'restored' with the reason.
"""
import json, sys
sys.path.insert(0, 'work')
from find_holes import holes

LOST = {
    '035': [(' فأدق', 767.67, 768.37, 758.648, 767.670)],
    '036': [(' أراد', 1190.53, 1191.39, 1184.433, 1190.350)],
    '039': [(' وإنما', 1023.67, 1025.07, 1021.262, 1023.670)],
    '041': [(' هدار', 624.74, 626.22, 615.167, 624.740),
            (' وكسته', 1169.09, 1170.03, 1158.143, 1169.090),
            (' مكفرت', 1248.90, 1250.30, 1241.425, 1248.900),
            (' محيط', 1308.66, 1310.06, 1301.923, 1308.660)],
}
SRC = json.load(open('work/src_033_041.json'))

for s, items in LOST.items():
    p = 'work/mainread_src/%s001.json' % s
    d = json.load(open(p))
    before = len(d['words'])
    restored = d.get('restored', [])
    for w, st, en, g0, g1 in items:
        if any(abs(x['s'] - st) < 0.01 and x['w'] == w for x in d['words']):
            print('%s %s already present' % (s, w.strip()))
            continue
        d['words'].append({'w': w, 's': st, 'e': en})
        restored.append({'word': w, 's': st, 'e': en, 'window': [g0, g1],
                         'why': 'deleted by repair_holes.py: its start fell inside the window and its '
                                'midpoint outside, so the insert pass did not put it back'})
    d['words'].sort(key=lambda x: x['s'])
    d['restored'] = restored
    json.dump(d, open(p, 'w'), ensure_ascii=False)
    h = holes(SRC[s]['path'], d['words'], minlen=1.0)
    print('%s words %d -> %d, restored %d, stretches at 1.0 s floor: %d'
          % (s, before, len(d['words']), len(restored), len(h)))
