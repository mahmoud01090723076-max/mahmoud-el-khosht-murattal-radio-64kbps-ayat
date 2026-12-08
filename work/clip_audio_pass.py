"""Clip, measured on the master for every row of a range, not on the record.

For each boundary row: the recorded run gives a record-pass clip (run_start - published cut).
The master gives the measure: the nearest silence run on the far side of the published cut,
clip = that run's start - the cut. A row with no run recorded is measured the same way, which is
where a lane that cut at a word edge hides: it had no run to write down.
"""
import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tools'))
import align_boundaries as A

THR = 0.003
FLOOR = 0.02          # a fiftieth of a second, the threshold the sweep reports against
FAR = 3.0             # how far past the cut a run may start and still be the far-side run

def far_run(cut, runs):
    for a, b in runs:
        if a <= cut <= b:
            return a, b, 'cut_inside_run'
    best = None
    for a, b in runs:
        if a > cut and a - cut <= FAR:
            if best is None or a < best[0]:
                best = (a, b)
    return (best[0], best[1], 'run_after_cut') if best else (None, None, 'no_run_within_%.0fs' % FAR)

def word_at(read, cut):
    ws = read.get('words') or []
    prev = None
    for w in ws:
        e = float(w.get('e', 0)); s = float(w.get('s', 0))
        if e <= cut + 0.05 and s < cut:
            if prev is None or e > float(prev.get('e', 0)):
                prev = w
    if prev is None:
        return None
    return {'w': prev.get('w'), 's': float(prev['s']), 'e': float(prev['e'])}

def main(surahs):
    out = {'rows': [], 'per_surah': {}}
    for s in surahs:
        master = 'src/%s.mp3' % s
        b = json.load(open('work/bounds_%s.json' % s, encoding='utf-8'))
        rp = b.get('read')
        read = json.load(open(rp, encoding='utf-8')) if rp and os.path.exists(rp) else None
        segs, runs, dur, meta = A.segments_and_runs(master, stream=True, thr=THR)
        runs = [(float(a), float(bb)) for a, bb in runs]
        n_rec_above = n_rec_leq = n_rec_none = 0
        n_aud_above = n_aud_leq = n_aud_none = 0
        for r in b['rows']:
            cut = float(r['cut_s'])
            rec = r.get('run')
            rec_start = None
            if isinstance(rec, (list, tuple)) and rec and isinstance(rec[0], (int, float)):
                rec_start = float(rec[0])
            rec_clip = None if rec_start is None else round(rec_start - cut, 3)
            a, bb, how = far_run(cut, runs)
            aud_clip = None if a is None else round(a - cut, 3)
            w = word_at(read, cut) if read else None
            frac = None
            if w and aud_clip is not None and w['e'] > w['s']:
                frac = round(max(0.0, aud_clip) / (w['e'] - w['s']), 3)
            if rec_clip is None:
                n_rec_none += 1
            elif rec_clip > FLOOR:
                n_rec_above += 1
            else:
                n_rec_leq += 1
            if aud_clip is None:
                n_aud_none += 1
            elif aud_clip > FLOOR:
                n_aud_above += 1
            else:
                n_aud_leq += 1
            out['rows'].append({'surah': s, 'boundary': r.get('boundary'), 'file': r.get('after_ayah'),
                                'status': r.get('status'), 'published_cut': round(cut, 3),
                                'record_run': [round(x, 3) for x in rec[:2]] if isinstance(rec, (list, tuple)) and rec and isinstance(rec[0], (int, float)) else None,
                                'record_clip': rec_clip, 'audio_run': [a, bb], 'audio_clip': aud_clip,
                                'how': how, 'word': w, 'word_frac_lost': frac,
                                'word_end_vs_cut': None if not w else round(w['e'] - cut, 3)})
        out['per_surah'][s] = {'rows': len(b['rows']), 'master_dur': round(dur, 3), 'runs': len(runs),
                               'record_pass': {'above': n_rec_above, 'leq': n_rec_leq, 'none': n_rec_none},
                               'audio_pass': {'above': n_aud_above, 'leq': n_aud_leq, 'none': n_aud_none}}
        print(s, 'rows %d' % len(b['rows']), 'record', n_rec_above, n_rec_leq, n_rec_none,
              '| audio', n_aud_above, n_aud_leq, n_aud_none, '| read', 'yes' if read else 'no')
    json.dump(out, open('work/clip_audio_pass_010_015.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('rows total', len(out['rows']))

if __name__ == '__main__':
    main(sys.argv[1:] or ['010', '011', '012', '013', '014', '015'])
