#!/usr/bin/env python3
"""Record the measured facts behind every voiced cut in a surah's bounds file.

For each row the aligner marked voiced-cut, measure the stretch between the last heard word of the ayah
and the first heard word of the next one: the word gap, and the quietest 10 ms frame inside it at the
read's own threshold. Write cut_kind and those facts into the row so the gate and the pusher can see
what was done without re-deriving it.
"""
import argparse, json, subprocess, sys
import numpy as np

SR = 16000
HOP = 160
THR = 0.003


def profile(path, t0, t1):
    p = subprocess.Popen(['ffmpeg', '-v', 'error', '-ss', '%.3f' % t0, '-i', path, '-t', '%.3f' % max(0.01, t1 - t0),
                          '-ac', '1', '-ar', str(SR), '-f', 'f32le', '-'], stdout=subprocess.PIPE)
    buf = p.stdout.read()
    p.wait()
    a = np.frombuffer(buf[:len(buf) // 4 * 4], dtype=np.float32).astype(np.float64)
    n = len(a) // HOP
    if n == 0:
        return None
    r = np.sqrt((a[:n * HOP].reshape(n, HOP) ** 2).mean(axis=1))
    return {'frames': int(n), 'min_rms': float(r.min()), 'max_rms': float(r.max()),
            'frames_below_thr': int((r < THR).sum()), 'thr': THR}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--surah', required=True)
    ap.add_argument('--root', default='.')
    a = ap.parse_args()
    s = a.surah.zfill(3)
    b = json.load(open('%s/work/bounds_%s.json' % (a.root, s), encoding='utf-8'))
    d = json.load(open('%s/work/mainread_src/%s001.json' % (a.root, s), encoding='utf-8'))
    w = d['words']
    audio = '%s/src/%s.mp3' % (a.root, s)
    for r in b['rows']:
        if not r.get('voiced_cut'):
            continue
        cut = r['cut_s']
        prev = [x for x in w if x['e'] <= cut + 0.30]
        nxt = [x for x in w if x['s'] >= cut - 0.30]
        prev_end = max((x['e'] for x in prev), default=None)
        next_start = min((x['s'] for x in nxt), default=None)
        gap = round(next_start - prev_end, 3) if (prev_end is not None and next_start is not None) else None
        pr = profile(audio, cut, next_start) if (next_start and next_start > cut) else None
        if gap is not None and gap <= 0.05:
            kind = 'contiguous_join'
        else:
            kind = 'voiced_cut_word_edge'
        r['cut_kind'] = kind
        r['facts'] = {
            'prev_word_end_s': prev_end, 'next_word_start_s': next_start, 'word_gap_s': gap,
            'silence_run_at_any_ladder_step': False,
            'cut_s': cut, 'cut_placement': 'start of the gap, at the previous ayah last word edge',
            'gap_profile': pr,
            'rule': 'published align_boundaries.py: no pause at any ladder step -> voiced cut at the read word edge, flagged not guessed',
        }
        print('%s %s cut %.3f gap %s min_rms %s frames_below_thr %s' % (
            s, r['boundary'], cut, gap, (pr or {}).get('min_rms'), (pr or {}).get('frames_below_thr')))
    json.dump(b, open('%s/work/bounds_%s.json' % (a.root, s), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('marked %d rows' % sum(1 for r in b['rows'] if r.get('voiced_cut')))


main()
