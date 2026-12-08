import json, subprocess, sys, gc
import numpy as np
SR = 16000
THR = 0.003
MINPAUSE = 0.30

def load(p):
    r = subprocess.run(['ffmpeg','-v','error','-i',p,'-ac','1','-ar',str(SR),'-f','f32le','-'],
                       capture_output=True)
    assert r.returncode == 0, r.stderr[:300]
    return np.frombuffer(r.stdout, dtype=np.float32).astype(np.float64)

def frame_rms(x):
    hop = int(0.001*SR); n = len(x)//hop
    return np.sqrt((x[:n*hop].reshape(n,hop)**2).mean(axis=1))

def runs_vec(rms, thr, minlen):
    q = rms < thr
    if not q.any():
        return []
    d = np.diff(q.astype(np.int8))
    starts = list(np.flatnonzero(d == 1) + 1)
    ends = list(np.flatnonzero(d == -1) + 1)
    if q[0]: starts = [0] + starts
    if q[-1]: ends = ends + [len(q)]
    out = [(a/1000.0, b/1000.0, float(rms[a:b].max()) if b > a else 0.0) for a, b in zip(starts, ends)
           if (b-a)/1000.0 >= minlen]
    return out

SUHAS = ['033','034','035','036','037','038','039','040','041']
rows_all = []
for s in SUHAS:
    x = load('work/master_%s_44100.wav' % s)
    rms = frame_rms(x)
    dur = len(x)/SR
    del x; gc.collect()
    q_runs = runs_vec(rms, THR, MINPAUSE)          # the pause rule: silence >= 0.30 s
    any_runs = runs_vec(rms, THR, 0.010)           # diagnostic: any sub-threshold stretch >= 10 ms
    starts = [r[0] for r in q_runs]
    astarts = [r[0] for r in any_runs]
    d = json.load(open('work/bounds_%s.json' % s))
    ntrunc = 0
    for r in d['rows']:
        cut = r['cut_s']
        rec_run = r.get('run')
        rec_clip = round(rec_run[0]-cut, 3) if rec_run else None
        # containing qualifying pause
        i = np.searchsorted(starts, cut, side='right') - 1
        cont = q_runs[i] if i >= 0 and q_runs[i][0] <= cut <= q_runs[i][1] else None
        if cont is not None:
            a_run, where, clip = cont, 'contains_cut', round(cont[0]-cut, 3)
        else:
            j = np.searchsorted(starts, cut, side='left')
            if j < len(q_runs):
                a_run, where, clip = q_runs[j], 'first_run_after_cut', round(q_runs[j][0]-cut, 3)
            else:
                a_run, where, clip = None, 'no_run_after_cut', None
        # diagnostic: is the cut inside any sub-threshold audio at all
        k = np.searchsorted(astarts, cut, side='right') - 1
        in_any = any_runs[k] if k >= 0 and any_runs[k][0] <= cut <= any_runs[k][1] else None
        verdict = 'truncates' if (clip is not None and clip > 0.05) else ('clean' if clip is not None else 'unreached')
        if verdict == 'truncates': ntrunc += 1
        rows_all.append({'surah': s, 'boundary': r['boundary'], 'cut_s': cut,
                         'record_run': rec_run, 'record_clip': rec_clip,
                         'audio_run': [round(a_run[0],3), round(a_run[1],3)] if a_run else None,
                         'audio_run_len': round(a_run[1]-a_run[0],3) if a_run else None,
                         'audio_where': where, 'audio_clip': clip,
                         'short_gap_at_cut': ([round(in_any[0],3), round(in_any[1],3), round(in_any[1]-in_any[0],3)] if in_any else None),
                         'cut_kind': r.get('cut_kind'), 'voiced_cut': bool(r.get('voiced_cut')),
                         'verdict': verdict})
    print('%s dur %.3f  pauses>=0.30 %d  truncating %d  unreached %d'
          % (s, dur, len(q_runs), ntrunc, sum(1 for r in rows_all if r['surah']==s and r['verdict']=='unreached')))
    del rms, q_runs, any_runs; gc.collect()

tr = sorted([r for r in rows_all if r['verdict']=='truncates'], key=lambda r: -r['audio_clip'])
un = [r for r in rows_all if r['verdict']=='unreached']
cl = [r for r in rows_all if r['verdict']=='clean']
rec_tr = [r for r in rows_all if r['record_clip'] is not None and r['record_clip'] > 0.05]
rec_norun = [r for r in rows_all if r['record_clip'] is None]
print()
print('AUDIO PASS  rows %d | clip > 0.05 %d | clip <= 0.05 %d | unreached %d' % (len(rows_all), len(tr), len(cl), len(un)))
print('RECORD PASS rows %d | clip > 0.05 %d | clip <= 0.05 %d | no run %d' % (len(rows_all), len(rec_tr), len(rows_all)-len(rec_tr)-len(rec_norun), len(rec_norun)))
print('string-keyed voiced_cut rows %d' % sum(1 for r in rows_all if r['voiced_cut']))
for r in tr:
    print('  TRUNC %s b%-3d cut %.3f audio_run %s clip %+.3f record %s' %
          (r['surah'], r['boundary'], r['cut_s'], r['audio_run'], r['audio_clip'], r['record_run']))
json.dump({'thr_rms': THR, 'min_pause_s': MINPAUSE, 'rows': rows_all}, open('work/audio_pass_033_041.json','w'), ensure_ascii=False, indent=1)
print('wrote work/audio_pass_033_041.json')
