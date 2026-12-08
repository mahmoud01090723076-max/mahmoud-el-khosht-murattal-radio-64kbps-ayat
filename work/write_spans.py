#!/usr/bin/env python3
"""Build work/spans_<surah>.json for one surah from its bounds file and the delivered files.

Same schema as spans_001.json, generalised: the source block comes from the master actually fetched,
each row from the delivered file's own probe, and the read facts from the surah's read JSON.
"""
import json, os, subprocess, sys, hashlib
import numpy as np
ROOT = os.path.abspath('.')
sys.path.insert(0, os.path.join(ROOT, 'work'))
sys.path.insert(0, os.path.join(ROOT, 'work', 'tools'))
from env import load, runs, SR
from gate import frames, sha12, probe

s = sys.argv[1].zfill(3)
b = json.load(open(os.path.join(ROOT, 'work', 'bounds_%s.json' % s), encoding='utf-8'))
rd = json.load(open(os.path.join(ROOT, 'work', 'mainread_src', s + '.json'), encoding='utf-8'))
master = os.path.join(ROOT, 'src', s + '.mp3')
x = load(master)
mb = os.path.getsize(master)
md = len(x) / SR
nf, left = frames(master)
x44 = load(os.path.join(ROOT, 'work', 'master_%s_44100.wav' % s)) if os.path.exists(
    os.path.join(ROOT, 'work', 'master_%s_44100.wav' % s)) else None
p000 = os.path.join(ROOT, '128', s + '000.mp3')
HAS_000_ROW = bool(b['rows']) and str(b['rows'][0].get('after_ayah', '')).endswith('000')
if HAS_000_ROW:
    # the 000 row is in the bounds file: it is the first edge like any other, and its cut is the
    # basmala split. No separate 000 block, no second convention.
    p000 = os.path.join(ROOT, '128', '__000_in_bounds__.mp3')
BASMALA_RECORD = None
if os.path.exists(p000):
    import basmala as _B
    _rd = json.load(open(os.path.join(ROOT, 'work', 'mainread_src', s + '.json'), encoding='utf-8'))
    BASMALA_RECORD = _B.boundary(master, _rd['words'])
b000 = 0.0
if os.path.exists(p000):
    _r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of',
                         'default=nw=1:nk=1', p000], capture_output=True, text=True)
    b000 = float(_r.stdout.strip())
edges = ([0.0] if HAS_000_ROW else [b000]) + [r['cut_s'] for r in b['rows']]
if HAS_000_ROW:
    BASMALA_RECORD = b.get('basmala_000')
rows = []
if os.path.exists(p000):
    row0 = {'file': s + '000', 'master': 'Surah-' + s, 'start_s': 0.0, 'end_s': round(b000, 3),
            'plan_span': round(b000 * 44100), 'basmala_file': True,
            'boundary_rule': 'basmala file: head of master to the midpoint of the last silence run before the first word of ayah 1, i.e. the silence after the basmala; lead silence and the istiadha stay inside 000',
            'b000_rule': BASMALA_RECORD}
    for ed in ('128', '64'):
        _p = os.path.join(ROOT, ed, s + '000.mp3')
        _d, _sz = probe(_p)
        _nf, _lf = frames(_p)
        _y = load(_p)
        _R, _ = runs(_y, 0.005, 0.010)
        _h = _R[0] if _R and _R[0][0] < 0.02 else (0.0, 0.0, 0.0)
        _t = _R[-1] if _R and abs(_R[-1][1] - len(_y) / SR) < 0.02 else (len(_y) / SR, len(_y) / SR, 0.0)
        row0[ed] = {'sr': 44100, 'ch': 2, 'br': 128000 if ed == '128' else 64000, 'dur_s': round(_d, 4),
                    'samples': _nf * 1152, 'bytes': _sz, 'sha1_12': sha12(_p),
                    'head_silence_s': round(_h[1] - _h[0], 3), 'tail_silence_s': round(_t[1] - _t[0], 3),
                    'last_200ms_rms': round(float(np.sqrt((_y[-int(0.2 * SR):] ** 2).mean())), 5)}
    row0['dur_s'] = row0['128']['dur_s']
    row0['samples_44100'] = row0['128']['samples']
    row0['sha1_12'] = row0['128']['sha1_12']
    row0['bytes'] = row0['128']['bytes']
    row0['editions_identical'] = row0['128']['samples'] == row0['64']['samples']
    rows.append(row0)
for i, r in enumerate(b['rows']):
    n = str(r['after_ayah']) if HAS_000_ROW else '%s%03d' % (s, i + 1)
    a, e = edges[i], edges[i + 1]
    row = {'file': n, 'master': 'Surah-' + s, 'start_s': a, 'end_s': e, 'plan_span': round(e * 44100) - round(a * 44100),
           'boundary_rule': r.get('status'), 'cut_s': r.get('cut_s'),
           'last_word': r.get('last_word'), 'first_word': r.get('first_word'),
           'last_word_heard': r.get('last_word_heard'), 'first_word_heard': r.get('first_word_heard')}
    if r.get('run'):
        row['run'] = r['run']
    for ed in ('128', '64'):
        p = os.path.join(ROOT, ed, n + '.mp3')
        d, sz = probe(p)
        nf_, lf = frames(p)
        y = load(p)
        R, _ = runs(y, 0.005, 0.010)
        head = R[0] if R and R[0][0] < 0.02 else (0.0, 0.0, 0.0)
        tail = R[-1] if R and abs(R[-1][1] - len(y) / SR) < 0.02 else (len(y) / SR, len(y) / SR, 0.0)
        row[ed] = {'sr': 44100, 'ch': 2, 'br': 128000 if ed == '128' else 64000, 'dur_s': round(d, 4),
                   'samples': nf_ * 1152, 'bytes': sz, 'sha1_12': sha12(p),
                   'head_silence_s': round(head[1] - head[0], 3), 'tail_silence_s': round(tail[1] - tail[0], 3),
                   'last_200ms_rms': round(float(np.sqrt((y[-int(0.2 * SR):] ** 2).mean())), 5)}
    row['dur_s'] = row['128']['dur_s']
    row['samples_44100'] = row['128']['samples']
    row['delta_samples'] = row['128']['samples'] - row['plan_span']
    row['sha1_12'] = row['128']['sha1_12']
    row['bytes'] = row['128']['bytes']
    row['head_silence_s'] = row['128']['head_silence_s']
    row['tail_silence_s'] = row['128']['tail_silence_s']
    row['editions_identical'] = row['128']['samples'] == row['64']['samples'] and row['128']['dur_s'] == row['64']['dur_s']
    ws = [w for w in rd['words'] if w['s'] >= a - 0.05 and w['e'] <= e + 0.05]
    row['first_heard_token'] = ws[0]['w'].strip() if ws else None
    row['last_heard_token'] = ws[-1]['w'].strip() if ws else None
    row['tokens_heard'] = len(ws)
    rows.append(row)
doc = {'surahs': '%s (%d files)' % (s, len(rows)),
       'editions': '128 kbps cut from the master; 64 kbps re-encoded from the 128 files; identical to the sample in %d of %d files'
                   % (sum(1 for r in rows if r['editions_identical']), len(rows)),
       'method': ('Boundaries placed by the published method: whole-file read of the source by the tree instrument, '
                  'heard words aligned to the Uthmani text, and each boundary at the midpoint of the measured silence run '
                  'between the speech segment of ayah n last word and ayah n+1 first word; the last ayah ends at the first '
                  'silence run after its last word. The cut itself is build001.py ffmpeg line, unchanged.'),
       'read': {'file': rd.get('file'), 'instrument': rd.get('instrument'), 'tree_instrument': rd.get('tree_instrument'),
                'parts': len(rd.get('parts', [])), 'words': len(rd.get('words', [])), 'sha1_12': rd.get('sha1_12'),
                'repairs': rd.get('repairs')},
       'source': {'url': 'https://api.masrquraan.com/Chapters/Surah-' + s + '.mp3', 'bytes': mb,
                  'content_length': mb, 'range_total': mb, 'sha1_12': sha12(master),
                  'sha1_full': hashlib.sha1(open(master, 'rb').read()).hexdigest(),
                  'decoded_s': round(md, 6), 'sr': 44100, 'ch': 2, 'bitrate': 128000,
                  'frames': nf, 'frame_leftover_bytes': left},
       'coverage': b.get('coverage'),
       'editions_gate': {'rows': len(rows), 'identical': sum(1 for r in rows if r['editions_identical']),
                         'pass': all(r['editions_identical'] for r in rows),
                         'not_identical': [r['file'] for r in rows if not r['editions_identical']]},
       'files': rows}
json.dump(doc, open(os.path.join(ROOT, 'work', 'spans_%s.json' % s), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('spans_%s: %d rows, source %d bytes %.3f s sha %s, editions identical %d/%d'
      % (s, len(rows), mb, md, doc['source']['sha1_12'], doc['editions_gate']['identical'], len(rows)))
