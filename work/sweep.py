import json, os, subprocess
import numpy as np

repo = '/home/sandbox/repo'
os.chdir(repo)
SUHAS = ['033', '034', '035', '036', '037', '038', '039', '040', '041']
SR, HOP, THR, MINLEN = 16000, 16, 0.003, 0.30
src = json.load(open('work/src_033_041.json'))
reads = {s: json.load(open('work/mainread_src/%s001.json' % s))['words'] for s in SUHAS}


def run_of(r):
    """the run recorded anywhere in the row"""
    if isinstance(r.get('run'), list) and len(r['run']) == 2:
        return r['run'], 'run'
    vs = r.get('voiced_seam') or {}
    if isinstance(vs.get('run'), list) and len(vs['run']) == 2:
        return vs['run'], 'voiced_seam.run'
    sr = r.get('segment_resolve') or {}
    rb = sr.get('runs_between') or []
    if rb:
        k = sr.get('run_choice', 0) or 0
        if k < len(rb):
            return rb[k], 'segment_resolve.runs_between[%d]' % k
    return None, None


rows_out = []
for s in SUHAS:
    d = json.load(open('work/bounds_%s.json' % s))
    toks = reads[s]
    for r in d['rows']:
        cut = r['cut_s']
        run, where = run_of(r)
        # the read's last token ending at or before the cut (+100 ms tolerance)
        cand = [w for w in toks if w['e'] <= cut + 0.100]
        last = max(cand, key=lambda w: w['e']) if cand else None
        edge = last['e'] if last else None
        dur = (last['e'] - last['s']) if last else None
        if run is None:
            rows_out.append({'surah': s, 'boundary': r['boundary'], 'cut_s': cut, 'run': None,
                             'clip_s': None, 'word_end': edge, 'word_s': dur,
                             'frac': None, 'verdict': 'no run recorded'})
            continue
        clip = round(run[0] - cut, 3)
        frac = round(clip / dur, 4) if (dur and clip > 0) else (0.0 if clip <= 0 else None)
        rows_out.append({'surah': s, 'boundary': r['boundary'], 'cut_s': cut, 'run': run,
                         'run_from': where, 'clip_s': clip, 'word_end': edge, 'word_s': dur,
                         'frac': frac, 'verdict': 'truncates' if clip > 0.05 else 'clean'})

trunc = sorted([r for r in rows_out if r['verdict'] == 'truncates'], key=lambda r: -r['clip_s'])
clean = [r for r in rows_out if r['verdict'] == 'clean']
norec = [r for r in rows_out if r['verdict'] == 'no run recorded']
flagged = 0
for s in SUHAS:
    d = json.load(open('work/bounds_%s.json' % s))
    flagged += sum(1 for r in d['rows'] if r.get('voiced_cut') or r.get('cut_kind') == 'voiced_word_edge')

print('rows total %d | clip > 0.05 s %d | clip <= 0.05 s %d | no run recorded %d'
      % (len(rows_out), len(trunc), len(clean), len(norec)))
print('string-keyed count (voiced_cut flag or voiced status):', flagged)
print('largest clip %.3f s | smallest clip %.3f s' % (trunc[0]['clip_s'] if trunc else 0.0,
                                                      min([r['clip_s'] for r in clean]) if clean else 0.0))
for r in trunc:
    print('  %s b%-3d cut %.3f run %s clip %+.3f word_end %s word %.3f frac %s'
          % (r['surah'], r['boundary'], r['cut_s'], r['run'], r['clip_s'],
             ('%.3f' % r['word_end']) if r['word_end'] else 'n/a',
             r['word_s'] or 0.0, r['frac']))
by_src = {}
for r in rows_out:
    k = r.get('run_from') or 'none'
    by_src[k] = by_src.get(k, 0) + 1
zero = sum(1 for r in rows_out if r.get('clip_s') == 0.0)
pos = sum(1 for r in rows_out if r.get('clip_s') is not None and r['clip_s'] > 0)
neg = sum(1 for r in rows_out if r.get('clip_s') is not None and r['clip_s'] < 0)
print('run recorded from:', json.dumps(by_src, sort_keys=True))
print('clip == 0 exactly %d | clip > 0 %d | clip < 0 %d' % (zero, pos, neg))
near = sorted([r for r in rows_out if r.get('clip_s') is not None], key=lambda r: -r['clip_s'])[:8]
for r in near:
    print('  near %s b%-3d cut %.3f run %s clip %+.3f word_end %.3f word %.3f' %
          (r['surah'], r['boundary'], r['cut_s'], r['run'], r['clip_s'], r['word_end'] or 0.0, r['word_s'] or 0.0))
json.dump({'method': 'clip_s = run_start - published_cut, measured for every row that has a run recorded anywhere '
                     'in it; positive clip means the cut fell before the pause and that much of the last word is in '
                     'the next file. Fraction of the word is clip / duration of the read token ending at or before '
                     'the cut, from this lane\'s own whole-file read.',
           'totals': {'rows': len(rows_out), 'truncates': len(trunc), 'clean': len(clean),
                      'no_run_recorded': len(norec), 'string_keyed': flagged},
           'run_from': by_src, 'clip_zero': zero, 'clip_pos': pos, 'clip_neg': neg,
           'truncating': trunc, 'no_run': norec, 'rows': rows_out},
          open('work/voiced_sweep_033_041.json', 'w'), ensure_ascii=False, indent=1)
