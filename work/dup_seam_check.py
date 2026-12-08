import json, glob, os, re, subprocess, sys
sys.path.insert(0, 'work')

SUHAS = ['033', '034', '035', '036', '037', '038', '039', '040', '041']
SRC = json.load(open('work/src_033_041.json'))


def norm(w):
    return re.sub(r'[^\u0621-\u064A]', '', w or '')


def dups(words):
    out = []
    for i in range(len(words) - 1):
        a, b = words[i], words[i + 1]
        if norm(a['w']) and norm(a['w']) == norm(b['w']) and b['s'] < a['e'] - 0.001:
            out.append(i)
    return out


report = {}
for s in SUHAS:
    parts = sorted(glob.glob('work/mainread_src/%s_parts/c*.json' % s))
    seams = [json.load(open(p))['core'][0] for p in parts][1:]
    d = json.load(open('work/mainread_src/%s001.json' % s))
    idx = dups(d['words'])
    near = [i for i in idx if any(abs(d['words'][i]['s'] - t) <= 12 for t in seams)]
    report[s] = {'dups': len(idx), 'near_seam_12s': len(near), 'seams': [round(x, 1) for x in seams]}
    print('%s chunks %d seams %s | adjacent dup pairs %d | within 12 s of a seam %d'
          % (s, len(parts), [round(x, 1) for x in seams][:6], len(idx), len(near)))

# strip only the seam duplicates in 033 and re-run the pairing
s = '033'
d = json.load(open('work/mainread_src/%s001.json' % s))
parts = sorted(glob.glob('work/mainread_src/%s_parts/c*.json' % s))
seams = [json.load(open(p))['core'][0] for p in parts][1:]
words = d['words']
keep, dropped, i = [], [], 0
while i < len(words):
    a = words[i]
    if i + 1 < len(words):
        b = words[i + 1]
        if (norm(a['w']) and norm(a['w']) == norm(b['w']) and b['s'] < a['e'] - 0.001
                and any(abs(a['s'] - t) <= 12 for t in seams)):
            better = a if (a['e'] - a['s']) >= (b['e'] - b['s']) else b
            other = b if better is a else a
            keep.append(better)
            dropped.append({'word': other['w'], 'span': [other['s'], other['e']], 'kept': better['w']})
            i += 2
            continue
    keep.append(a)
    i += 1
out = dict(d)
out['words'] = keep
out['seam_stripped'] = {'dropped': dropped, 'rule': 'adjacent same-word overlapping pairs within 12 s of a chunk seam, longer copy kept'}
os.makedirs('work/mainread_seamstrip', exist_ok=True)
json.dump(out, open('work/mainread_seamstrip/%s001.json' % s, 'w'), ensure_ascii=False)
print('%s seam-stripped: dropped %d words, kept %d' % (s, len(dropped), len(keep)))
subprocess.run([sys.executable, 'work/align_boundaries.py', '--surah', s, '--read',
                'work/mainread_seamstrip/%s001.json' % s, '--audio', SRC[s]['path'],
                '--out', 'work/bounds_seamstrip_%s.json' % s], check=True,
               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
a = json.load(open('work/bounds_seamstrip_%s.json' % s))['rows']
m = {r['boundary']: r for r in json.load(open('work/bounds_%s.json' % s))['rows']}
moved, stat = [], []
for r in a:
    if r['status'] != 'cut':
        if m[r['boundary']].get('cut_kind') == 'silence' and m[r['boundary']].get('placed_by') is None:
            stat.append((r['boundary'], r['after_ayah'], r['status']))
        continue
    d0 = round(r['cut_s'] - m[r['boundary']]['cut_s'], 3)
    if abs(d0) > 0.001:
        moved.append((r['boundary'], r['after_ayah'], m[r['boundary']]['cut_s'], r['cut_s'], d0))
print('%s cuts moved %d %s | rows unpaired now that were plain words cuts %d %s'
      % (s, len(moved), moved[:8], len(stat), stat[:6]))
json.dump({'per_surah': report, 'seamstrip_033': {'dropped': len(dropped), 'moved': moved,
                                                  'unpaired_now': stat}},
          open('work/dup_seams_033_041.json', 'w'), ensure_ascii=False, indent=1)
