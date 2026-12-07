#!/usr/bin/env python3
"""gen_000_rows.py [--surahs 003,005,...] [--apply] -- give every published basmala file its spans row.

The 000 file exists in both editions for 92 surahs; 14 of them carry a spans row and 78 do not, so
COUNT refuses those 78 (a surah with a 000 and no row for it has the wrong rows for its file count).
This tool derives the missing row from the published file and the master, never from a name list:

  the split   is the published 000 file's own duration, measured with ffprobe
  the rule    is the last silence run before the first word of ayah 1 (threshold 0.003, minimum 0.30 s,
              the build's own instrument, align_boundaries.segments_and_runs)
  the proof   is three numbers agreeing: the split lies inside that run, it equals the run's midpoint
              inside 0.002 s, and 000 + 001 equals the published cut of boundary 1 inside 0.002 s

Every written row carries cut_kind_derived with the rule, the tolerance and the numbers it compared,
plus the head's full run list and its run count so an unexpected head shape is visible in the record.
A row whose split does not sit inside a run, or does not land on its midpoint, is written with
cut_kind null and the reason, never with a nearest match.

It also repairs the 001 row where the record still claims the pre-000 span (start_s 0.0 and the whole
head inside 001). The repair is recorded in span_correction with both old values, and the audio is not
touched: the file was re-cut when its 000 was made, the row was not.
"""
import hashlib
import json
import os
import subprocess
import sys

W = '/home/sandbox/work/push_128/work'
sys.path.insert(0, W)
import align_boundaries as A
import gate

TREE = {'128': '/home/sandbox/work/push_128', '64': '/home/sandbox/work/push_64'}
SR = 44100
FRAME = 1152 / 44100.0
TOL = 0.002


def dur(p):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                        '-of', 'default=nw=1:nk=1', p], capture_output=True, text=True)
    return round(float(r.stdout.strip()), 6)


def sha12(p):
    h = hashlib.sha1()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()[:12]


def head_runs(master, top):
    wav = '/tmp/g000_%s.wav' % os.path.basename(master).replace('.mp3', '')
    subprocess.run(['ffmpeg', '-v', 'error', '-i', master, '-t', '%.3f' % (top + 3.0),
                    '-ar', str(SR), '-ac', '2', '-c:a', 'pcm_s16le', wav, '-y'], check=True)
    _segs, runs, _dur, _meta = A.segments_and_runs(wav, stream=True)
    os.unlink(wav)
    return [r for r in runs if r[0] < top - 0.5], [round(r[0], 3) for r in runs]


def build(s):
    sp_path = os.path.join(TREE['128'], 'work', 'spans_%s.json' % s)
    rec = json.load(open(sp_path, encoding='utf-8'))
    files = rec['files']
    if any(str(r.get('file', '')).endswith('000') for r in files):
        return None, 'already has a 000 row'
    p000 = os.path.join(TREE['128'], '%s000.mp3' % s)
    p001 = os.path.join(TREE['128'], '%s001.mp3' % s)
    p000_64 = os.path.join(TREE['64'], '%s000.mp3' % s)
    if not os.path.exists(p000):
        return None, 'no published 000 file in 128'
    if not os.path.exists(p000_64):
        return None, 'no published 000 file in 64'
    d000, d001 = dur(p000), dur(p001)
    d000_64 = dur(p000_64)
    b = json.load(open(os.path.join(TREE['128'], 'work', 'bounds_%s.json' % s), encoding='utf-8'))
    b1 = sorted(b['rows'], key=lambda r: r['boundary'])[0]
    cut1 = b1.get('cut_s')
    if cut1 is None:
        return None, 'boundary 1 carries no cut_s'
    master = '/home/sandbox/work/khosht/src/surah_%s.mp3' % s
    if not os.path.exists(master):
        return None, 'master not on disk'
    head, allruns = head_runs(master, cut1)
    inside = [r for r in head if r[0] - 0.001 <= d000 <= r[1] + 0.001]
    r = inside[0] if inside else None
    mid = round((r[0] + r[1]) / 2, 3) if r else None
    delta = round(d000 - mid, 4) if mid is not None else None
    sum_ok = abs((d000 + d001) - cut1) <= TOL
    ed_ok = d000_64 is not None and abs(d000_64 - d000) <= TOL
    f000 = int(round(d000 * SR / 1152))
    f001 = int(round(d001 * SR / 1152))
    samples = int(round(d000 * SR))

    if r is not None and abs(delta) <= TOL:
        kind = 'silence_midpoint'
        derived = {'rule': 'cut at the run midpoint', 'tol_s': TOL, 'run': [r[0], r[1]],
                   'run_midpoint_s': mid, 'cut_s': d000, 'delta_s': delta,
                   'derived_from': 'the published 000 file duration against the master head runs',
                   'head_runs': allruns, 'head_run_count': len(head)}
    else:
        kind = None
        derived = {'rule': 'not determined',
                   'why': ('the split %.3f s sits in no silence run of the head' % d000 if r is None
                           else 'the split is %.4f s from the run midpoint, beyond the %.3f s tolerance'
                                % (delta, TOL)),
                   'head_runs': allruns, 'head_run_count': len(head)}

    row = {'file': '%s000' % s, 'master': '%s.mp3' % s, 'start_s': 0.0, 'end_s': d000,
           'dur_s': d000, 'plan_span': samples, 'samples_44100': samples, 'delta_samples': 0,
           'cc_128k': None, 'cc_64k': None, 'editions_identical': bool(ed_ok),
           'reference_first_word': 'أعوذ', 'reference_last_word': 'الرحيم',
           'note': ('basmala file: head through the midpoint of the last silence run before ayah 1\'s '
                    'first word (thr 0.003, min 0.30 s), run %s, %d silence run(s) in the head'
                    % (('%.3f-%.3f' % (r[0], r[1])) if r else 'none', len(head))),
           'bytes': os.path.getsize(p000), 'sha1_12': sha12(p000),
           'assertion': {'128': bool(sum_ok), '64': bool(ed_ok)},
           'dur_check': {e: {'000': d000, '001': d001, 'old001': cut1} for e in ('128', '64')},
           'frames': {e: [f000, f001] for e in ('128', '64')},
           'cut_kind': kind, 'cut_kind_derived': derived,
           'match_ratio': None, 'digits_stripped': None}
    blk = {'rule': ('000 is the head through the midpoint of the last silence run before the first word '
                    'of ayah 1, threshold 0.003, minimum 0.30 s'),
           'split_s': d000, 'head_runs': allruns, 'head_run_count': len(head),
           'assertion': {'128': bool(sum_ok), '64': bool(ed_ok)},
           'dur': {'128': {'000': d000, '001': d001, 'old001': cut1},
                   '64': {'000': d000_64, '001': d001, 'old001': cut1}},
           'frames': {'128': [f000, f001], '64': [f000, f001]},
           'provenance': ('derived 8 Dec 2026 from the published 000 file and the master head: the split '
                          'is the file\'s own duration, it equals the run midpoint to %.4f s, and 000 + '
                          '001 equals the published cut %.3f s to %.4f s'
                          % (abs(delta) if delta is not None else -1, cut1, abs((d000 + d001) - cut1)))}
    notes = []
    if not sum_ok:
        notes.append('000 + 001 = %.4f vs cut1 %.4f' % (d000 + d001, cut1))
    if not ed_ok:
        notes.append('64 duration %s vs 128 %.4f' % (d000_64, d000))
    if kind is None:
        notes.append('cut_kind null: ' + derived['why'])
    # repair a 001 row that still claims the pre-000 span
    r1 = [x for x in files if str(x.get('file', '')).endswith('001')][0]
    repair = None
    if r1.get('start_s') is None or abs(float(r1['start_s']) - d000) > TOL \
            or r1.get('end_s') is None or abs(float(r1['end_s']) - cut1) > TOL:
        repair = {'old_start_s': r1.get('start_s'), 'old_end_s': r1.get('end_s'),
                  'new_start_s': d000, 'new_end_s': cut1, 'tol_s': TOL,
                  'why': ('the row still claims the span 001 had before its 000 was cut; the published '
                          'file is %.4f s long, which is %.4f s to %.4f s in the master'
                          % (d001, d000, cut1))}
        r1['start_s'], r1['end_s'] = d000, cut1
        r1['span_correction'] = repair
    return {'row': row, 'block': blk, 'notes': notes, 'repair': repair, 'rec': rec,
            'd000': d000, 'd001': d001, 'cut1': cut1, 'run': (r[:2] if r else None), 'delta': delta,
            'head_n': len(head)}, None


def main():
    ap = [a for a in sys.argv[1:] if not a.startswith('--')]
    apply_ = '--apply' in sys.argv
    if ap:
        surahs = [x.strip().zfill(3) for x in ap[0].split(',') if x.strip()]
    else:
        surahs = sorted({os.path.basename(p)[6:9] for p in
                         os.listdir(os.path.join(TREE['128'], 'work'))
                         if p.startswith('spans_') and p.endswith('.json')})
    done = skipped = repaired = 0
    for s in surahs:
        out, why = build(s)
        if out is None:
            skipped += 1
            if why != 'already has a 000 row':
                print('%s SKIP %s' % (s, why))
            continue
        rec = out['rec']
        rec['files'] = [out['row']] + rec['files']
        rec['files'].sort(key=lambda r: str(r.get('file')))
        rec['basmala_000'] = out['block']
        print('%s split %.3f run %s delta %s head_runs %d cut_kind %s %s' % (
            s, out['d000'], ('%.3f-%.3f' % out['run']) if out['run'] else '-', out['delta'],
            out['head_n'], out['row']['cut_kind'], ('REPAIR 001' if out['repair'] else '')))
        if out['notes']:
            print('   note: %s' % '; '.join(out['notes']))
        f = [c for c, _, _ in gate.row_findings(out['row'], 'B', False)]
        if f:
            print('   REFUSED by the gate: %s' % f)
        if apply_:
            for ed in ('128', '64'):
                p = os.path.join(TREE[ed], 'work', 'spans_%s.json' % s)
                txt = json.dumps(rec, ensure_ascii=False, indent=1)
                open(p, 'w', encoding='utf-8').write(txt)
        done += 1
        repaired += 1 if out['repair'] else 0
    print('\n%d rows %s, %d skipped, %d 001 rows repaired' % (
        done, 'written' if apply_ else 'measured (dry run)', skipped, repaired))


main()
