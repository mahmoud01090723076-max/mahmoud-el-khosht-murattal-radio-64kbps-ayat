#!/usr/bin/env python3
"""Measure every boundary a bounds table marks as a voiced cut, and say whether the cut is right.

A row carrying `voiced_cut: true` was placed at the read's word edge because the aligner found no
silence run between the ayah's last word and the next ayah's first word at any step of the threshold
ladder. That status is either a genuine contiguous join or a reader-induced segment merge: a false
onset from the reader puts the next word before the pause, both words then overlap one speech
segment, and stepping the threshold up only merges more segments, so a row in that shape can never
resolve at any step. The two are told apart by a run search after the last word's onset, never by a
segment comparison, which is what this script does.

WHERE THE AUDIO COMES FROM, and why both routes are the same measurement
-----------------------------------------------------------------------
1. The master, `work/master_<surah>_44100.wav`, when the lane has it. This is the thing that gets
   cut, so its numbers are the ones a re-cut should use.
2. Otherwise the two published files either side of the cut, which tile the master exactly: file N
   runs to the cut and file N+1 starts at it. Decoding file N's tail and file N+1's head and joining
   them at the cut reproduces the master across that boundary sample for sample.

   Rebuilding is not a workaround, it is the better input for a pause that straddles a cut. A pause
   inside one file is broken by the encoder at the file edge: the mp3 leaves a few milliseconds of
   ringing either side of the boundary. A pause rebuilt across the cut is continuous, because each
   file is decoded on its own and the two decoded halves are joined with nothing in between.

   The route was validated on the only two rows where both exist, 003074 and 003179, by reproducing
   the master's runs to the millisecond - 2034.098-2035.131 and 4956.477-4957.623 - in both the 128
   and the 64 edition. Any lane without a master should use this route rather than invent its own.

WHAT IS MEASURED
----------------
The published run search: 16 kHz mono, 16-sample frames, thr 0.003 with the ladder at 0.006 and
0.012, sub-threshold pieces closer than 0.05 s merged into one run, runs shorter than 0.30 s ignored.

For each row the script reports the run at each ladder step, the run at the build threshold, its
length, its midpoint, the published cut, the move (midpoint minus cut, signed), the clip (the audio
of an ayah that sits on the wrong side of the cut, signed) and a verdict:

  cut_ok          a run at the build threshold contains the published cut: nothing is truncated.
  cut_truncates   no run contains the cut, and the audio on the wrong side of it is one word's worth:
                  the cut is inside a word and that word is truncated.
  plan_defect     no run contains the cut, and the audio on the wrong side holds two or more heard
                  tokens: the cut is not at a word edge at all, so the boundary plan is wrong and the
                  fix is a re-derived plan, not a moved boundary. 030 boundary 1 is the case: the cut
                  at 14.260 falls between ألف and لا inside الم, the ayah-1/2 pause is 5.948 s later,
                  and the published boundary 2 already stands on that pause, so a row is missing.
  unmeasurable    no run within the search window, or no audio to measure.

The clip is also given as a fraction of the word it truncates when a read is available, because 0.075 s
off a 0.4 s word and 0.518 s off a held madd are different amounts of loss and the batch order should
follow the loss rather than the row count.

A `warning` is added when the nearest run is not obviously the ayah pause, which is what a boundary
plan missing a row looks like: on 030 boundary 1 the nearest run before the cut is the basmala pause
0.431 s away and the ayah-1/2 pause is 5.948 s after it, so the nearest run gives a small, plausible,
wrong clip.

    python3 work/voiced_cut_sweep.py --root . --repo /path/to/published/128 --out work/voiced_cut_sweep.json
"""
import argparse, glob, json, os, re, subprocess, sys

import numpy as np

SR, HOP, THR, MINLEN, GAP = 16000, 16, 0.003, 0.30, 0.05
LADDER = (('build', THR), ('double', 2 * THR), ('quadruple', 4 * THR))
WINDOW = 12.0      # s either side of the cut, so a pause 6 s away is still seen
READ_OVERRIDE = {}


def _decode(args):
    r = subprocess.run(['ffmpeg', '-v', 'error'] + args + ['-ac', '1', '-ar', str(SR), '-f', 'f32le', '-'],
                       capture_output=True)
    return np.frombuffer(r.stdout, dtype=np.float32).astype(np.float64)


def audio_around_master(path, cut):
    x = _decode(['-ss', '%.3f' % max(0.0, cut - WINDOW), '-t', '%.3f' % (2 * WINDOW), '-i', path])
    return x, cut - max(0.0, cut - WINDOW), 'master'


def audio_around_files(dirpath, surah, ayah, cut):
    p1 = os.path.join(dirpath, '%s%03d.mp3' % (surah, ayah))
    p2 = os.path.join(dirpath, '%s%03d.mp3' % (surah, ayah + 1))
    if not (os.path.exists(p1) and os.path.exists(p2)):
        return None, None, None
    tail = _decode(['-sseof', '-%.3f' % WINDOW, '-i', p1])
    head = _decode(['-t', '%.3f' % WINDOW, '-i', p2])
    if not len(tail) or not len(head):
        return None, None, None
    return np.concatenate([tail, head]), len(tail) / SR, 'published files across the cut'


def runs_of(rms, thr):
    q = rms < thr
    raw, s = [], None
    for i, v in enumerate(q):
        if v and s is None:
            s = i
        if not v and s is not None:
            raw.append((s, i)); s = None
    if s is not None:
        raw.append((s, len(q)))
    raw = [(a * HOP / SR, b * HOP / SR) for a, b in raw]
    clusters, cur = [], []
    for a, b in raw:
        if cur and a - cur[-1][1] >= GAP:
            clusters.append(cur); cur = []
        cur.append((a, b))
    if cur:
        clusters.append(cur)
    return [(c[0][0], c[-1][1]) for c in clusters if c[-1][1] - c[0][0] >= MINLEN]


def load_read(root, surah, override=None):
    if override and surah in override:
        return json.load(open(override[surah], encoding='utf-8')).get('words', [])
    for name in ('%s001.clean.json' % surah, '%s001.restored.json' % surah, '%s001.json' % surah, '%s.json' % surah):
        p = os.path.join(root, 'work', 'mainread_src', name)
        if os.path.exists(p):
            try:
                return json.load(open(p, encoding='utf-8')).get('words', [])
            except Exception:
                pass
    return []


def measure(bounds_path, root, repo):
    b = json.load(open(bounds_path, encoding='utf-8'))
    surah = b['surah'].zfill(3) if isinstance(b.get('surah'), str) else '%03d' % b['surah']
    master = os.path.join(root, 'work', 'master_%s_44100.wav' % surah)
    words = load_read(root, surah, READ_OVERRIDE)
    rows = []
    for r in b.get('rows', []):
        if not (r.get('voiced_cut') or (r.get('status') or '').lower().startswith('voiced-cut')):
            continue
        cut = r.get('cut_s')
        ayah = r.get('after_ayah')
        if cut is None or not ayah or not ayah.endswith('%03d' % r['boundary']):
            continue
        if os.path.exists(master):
            x, junction, source = audio_around_master(master, cut)
        elif repo:
            x, junction, source = audio_around_files(repo, surah, r['boundary'], cut)
        else:
            x, junction, source = None, None, None
        rec = {'surah': surah, 'boundary': r['boundary'], 'after_ayah': ayah,
               'status_as_published': r.get('status'), 'cut_s': cut, 'source': source}
        if x is None or not len(x):
            rec.update({'verdict': 'unmeasurable', 'reason': 'no master and no published files across this cut'})
            rows.append(rec); continue
        n = len(x) // HOP
        rms = np.sqrt((x[:n * HOP].reshape(n, HOP) ** 2).mean(axis=1))
        ladder = {}
        for name, thr in LADDER:
            ladder[name] = [[round(a - junction + cut, 3), round(bb - junction + cut, 3)]
                            for a, bb in runs_of(rms, thr)]
        build = [tuple(v) for v in ladder['build']]
        rec['ladder'] = ladder
        if not build:
            rec.update({'verdict': 'unmeasurable', 'reason': 'no run of 0.30 s or more within %.0f s' % WINDOW})
            rows.append(rec); continue
        inside = [p for p in build if p[0] <= cut <= p[1]]
        if inside:
            a, bb = inside[0]
            verdict = 'cut_ok'
            clip = 0.0
        else:
            def dist(p):
                return (p[0] - cut) if p[0] > cut else (cut - p[1])
            a, bb = min(build, key=lambda p: abs(dist(p)))
            verdict = 'cut_truncates'
            clip = round((a - cut), 3) if cut < a else round(-(cut - bb), 3)
            # PLAN DEFECT. A cut that is not at a word edge leaves a whole word AND another word before
            # any pause: count the heard tokens between the cut and the next run after it. One is a
            # truncated word; two or more means the boundary plan itself is wrong. 030 boundary 1 has
            # لا and ميم in that stretch because the cut falls inside الم.
            nxt = [p[0] for p in build if p[0] > cut]
            stretch = (cut, min(nxt)) if nxt else None
            inside_tokens = ([w for w in words if stretch[0] <= (w['s'] + w['e']) / 2 <= stretch[1]]
                             if stretch else [])
            lo, hi = (cut, a) if clip > 0 else (bb, cut)
            if len(inside_tokens) >= 2:
                verdict = 'plan_defect'
                rec['tokens_before_any_pause'] = [{'heard': w['w'].strip(), 's': w['s'], 'e': w['e']}
                                                  for w in inside_tokens]
            elif not words and (hi - lo) > 2.0:
                verdict = 'plan_defect'
                rec['plan_defect_note'] = ('geometry only: %.3f s of voiced audio on the wrong side of the cut and '
                                           'no read in this tree to count the words in it' % (hi - lo))
        mid = round((a + bb) / 2, 3)
        if verdict == 'cut_truncates' and words:
            if clip > 0:
                cand = [w for w in words if w['e'] <= a + 0.05 and w['e'] > a - 3.0]
            else:
                cand = [w for w in words if w['s'] >= bb - 0.05 and w['s'] < bb + 3.0]
            if cand:
                w = min(cand, key=lambda w: abs(w['e'] - a) if clip > 0 else abs(w['s'] - bb))
                dur = round(w['e'] - w['s'], 3)
                rec['truncated_word'] = {'heard': w['w'].strip(), 's': w['s'], 'e': w['e'], 'seconds': dur}
                rec['clip_fraction'] = round(abs(clip) / dur, 3) if dur > 0 else None
        rec.update({'run': [a, bb], 'run_seconds': round(bb - a, 3), 'midpoint': mid,
                    'correct_cut': mid, 'move_s': round(mid - cut, 3), 'clip_s': clip, 'verdict': verdict,
                    'clip_direction': ('none, the cut is inside the pause' if clip == 0 else
                                       ("previous ayah's word tail is in the next file" if clip > 0 else
                                        "next ayah's head is in the previous file")),
                    'runs_in_window': ladder['build']})
        others = [p for p in build if p != (a, bb)]
        if others:
            far = min(others, key=lambda p: abs((p[0] - cut) if p[0] > cut else (cut - p[1])))
            d = (far[0] - cut) if far[0] > cut else (cut - far[1])
            if abs(d) < abs(clip) + 1e-9 and verdict == 'cut_truncates' and abs(d) > 0:
                rec['warning'] = ('another pause %.3f s %s the cut: the nearest run is not necessarily the ayah '
                                  'pause, and a plan missing a row looks exactly like this' %
                                  (abs(d), 'after' if far[0] > cut else 'before'))
        rows.append(rec)
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--root', default='.', help='tree root holding work/bounds_<surah>.json and work/master_<surah>_44100.wav')
    ap.add_argument('--surah', default='', help='comma-separated surahs; default every bounds file in the root')
    ap.add_argument('--repo', default='', help='directory of published per-ayah mp3s named <surah><ayah>.mp3, used when a master is absent')
    ap.add_argument('--out', default='', help='write the rows as JSON here')
    ap.add_argument('--read', action='append', default=[], metavar='SURAH=PATH',
                    help='use this read for a surah instead of the one in work/mainread_src')
    a = ap.parse_args()
    for spec in a.read:
        k, _, v = spec.partition('=')
        READ_OVERRIDE[k.zfill(3)] = v
    root = os.path.abspath(a.root)
    if a.surah:
        paths = [os.path.join(root, 'work', 'bounds_%s.json' % s.strip().zfill(3)) for s in a.surah.split(',')]
    else:
        paths = sorted(glob.glob(os.path.join(root, 'work', 'bounds_[0-9][0-9][0-9].json')))
    rows = []
    for p in paths:
        if os.path.exists(p):
            rows += measure(p, root, a.repo)
    print('%-5s %-4s %11s %-23s %7s %11s %9s %8s %s'
          % ('surah', 'b', 'cut', 'run at build', 'secs', 'midpoint', 'move', 'clip', 'verdict'))
    for r in rows:
        if 'run' in r:
            print('%-5s %-4d %11.3f %-23s %7.3f %11.3f %+9.3f %+8.3f %-13s %s'
                  % (r['surah'], r['boundary'], r['cut_s'], '%.3f-%.3f' % tuple(r['run']),
                     r['run_seconds'], r['midpoint'], r['move_s'], r['clip_s'], r['verdict'],
                     ('%s %s of a %.3f s word' % (r.get('truncated_word', {}).get('heard', ''),
                                                  ('%.0f%%' % (100 * r['clip_fraction'])) if r.get('clip_fraction') else '',
                                                  r.get('truncated_word', {}).get('seconds', 0)))
                     if r.get('truncated_word') else ''))
            if r.get('warning'):
                print('      warning: %s' % r['warning'])
        else:
            print('%-5s %-4d %11.3f %-23s %7s %11s %9s %8s %s'
                  % (r['surah'], r['boundary'], r['cut_s'], '-', '-', '-', '-', '-', r['verdict']))
    print('%d rows: %d cut_ok, %d cut_truncates, %d plan_defect, %d unmeasurable'
          % (len(rows), sum(r['verdict'] == 'cut_ok' for r in rows),
             sum(r['verdict'] == 'cut_truncates' for r in rows),
             sum(r['verdict'] == 'plan_defect' for r in rows),
             sum(r['verdict'] == 'unmeasurable' for r in rows)))
    if a.out:
        json.dump(rows, open(a.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print('wrote %s' % a.out)


if __name__ == '__main__':
    main()
