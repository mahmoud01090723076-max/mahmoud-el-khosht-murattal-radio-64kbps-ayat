"""Re-run find_holes at the 1.0 s floor over the delivered reads, classify every stretch, and for a
candidate real dropped word re-read the window at pad 6 s, beam 1 then beam 5, without writing anything.

Classes (main, 8 Dec 2026): held madd / stretched end / carried in another form / real dropped word.
Anything that fits none of them is OPEN until decoded twice, beam 1 and beam 5.
"""
import json, subprocess, sys
sys.path.insert(0, 'work')
import numpy as np
from find_holes import holes
from onset_probe_033_041 import onsets
from env import load
from faster_whisper import WhisperModel

SUHAS = sys.argv[1:] or ['033', '034', '035', '036', '037', '038', '039', '040', '041']
SRC = json.load(open('work/src_033_041.json'))
FLOOR = 1.0
m = WhisperModel('small', device='cpu', compute_type='int8')


def norm(w):
    import re
    return re.sub(r'[^\u0621-\u064A]', '', w or '')


def classify(words, a, b, path):
    covering = [w for w in words if w['s'] <= a + 0.06 and w['e'] >= b - 0.06]
    if covering:
        w = max(covering, key=lambda x: x['e'] - x['s'])
        return 'stretched end', 'token %s %s-%s covers it' % (w['w'].strip(), w['s'], w['e']), None
    prev = [w for w in words if 0 < a - w['e'] <= 0.45]
    nxt = [w for w in words if 0 < w['s'] - b <= 0.45]
    if prev and nxt and norm(prev[-1]['w']) and norm(prev[-1]['w']) == norm(nxt[0]['w']):
        return 'carried in another form', 'same word either side: %s' % prev[-1]['w'].strip(), None
    n, frames, lo, hi = onsets(path, a, b)
    rate = 100.0 * n / max(frames, 1)
    if rate <= 5.0:
        return 'held madd', 'onset rate %.1f%% (%d/%d)' % (rate, n, frames), rate
    if rate >= 8.0:
        return 'real dropped word', 'onset rate %.1f%% (%d/%d)' % (rate, n, frames), rate
    return 'OPEN', 'onset rate %.1f%% (%d/%d) between 5 and 8' % (rate, n, frames), rate


def reread(path, a, b, pad=6.0):
    w0, w1 = max(0.0, a - pad), b + pad
    tmp = '/tmp/floor_%.3f.wav' % a
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', path, '-ss', '%.3f' % w0, '-t', '%.3f' % (w1 - w0),
                    '-ac', '1', '-ar', '16000', '-c:a', 'pcm_s16le', tmp], check=True, capture_output=True)
    out = {}
    for beam in (1, 5):
        segs, _ = m.transcribe(tmp, language='ar', beam_size=beam, condition_on_previous_text=False,
                               word_timestamps=True, vad_filter=False)
        allw, got = [], []
        for sg in segs:
            for w in (sg.words or []):
                st, en = w.start + w0, w.end + w0
                allw.append((round(st, 2), round(en, 2), w.word.strip()))
                if (st + en) / 2 < a - 0.25 or (st + en) / 2 > b + 0.25:
                    continue
                got.append((round(st, 2), round(en, 2), w.word.strip()))
        out[beam] = {'in_gap': got, 'all': allw}
    subprocess.run(['rm', '-f', tmp])
    return out


rec = {}
for s in SUHAS:
    path = SRC[s]['path']
    d = json.load(open('work/mainread_src/%s001.json' % s))
    words = d['words']
    h = holes(path, words, minlen=FLOOR)
    print('== %s: %d stretch(es) at the %.1f s floor' % (s, len(h), FLOOR))
    rec[s] = []
    for a, b, peak in h:
        cls, why, rate = classify(words, a, b, path)
        line = '   %.3f-%.3f (%.2f s) peak %.3f | %s | %s' % (a, b, b - a, peak, cls, why)
        if cls in ('real dropped word', 'OPEN'):
            rr = reread(path, a, b)
            line += ' | reread beam1 in-gap %d %s | beam5 in-gap %d %s' % (
                len(rr[1]['in_gap']), rr[1]['in_gap'][:6], len(rr[5]['in_gap']), rr[5]['in_gap'][:6])
            line += '\n      window beam1 all: %s' % (rr[1]['all'][:12],)
            rec[s].append({'gap': [a, b], 'dur': round(b - a, 3), 'peak': peak, 'class': cls, 'why': why,
                           'reread': {str(k): v for k, v in rr.items()}})
        else:
            rec[s].append({'gap': [a, b], 'dur': round(b - a, 3), 'peak': peak, 'class': cls, 'why': why})
        print(line)

json.dump({'floor_s': FLOOR, 'classes': ['held madd', 'stretched end', 'carried in another form',
                                         'real dropped word', 'OPEN'], 'per_surah': rec},
          open('work/floor1s_%s.json' % ('_'.join(SUHAS)), 'w'), ensure_ascii=False, indent=1)
print('wrote work/floor1s_%s.json' % ('_'.join(SUHAS)))
