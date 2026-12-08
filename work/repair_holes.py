#!/usr/bin/env python3
"""Re-read the voiced stretches a read dropped inside a segment, and splice the recovered words in.

Same instrument and window padding as reread_gaps.py; the difference is the hole test (find_holes.py),
which finds an uncovered stretch inside a segment instead of only whole uncovered segments. Every
spliced region is written into the read with its window, so the record shows what was repaired.
"""
import json, os, subprocess, sys
sys.path.insert(0, 'work')
from splice_rule import in_window, splice_words
from find_holes import holes
import numpy as np

PAD = 3.0
MIN_WIN = 16.0   # a hole window narrower than this returns nothing at all on some passages
a_surah, audio, read = sys.argv[1], sys.argv[2], sys.argv[3]
d = json.load(open(read, encoding='utf-8'))
h = holes(audio, d['words'])
print('holes before: %d (%.1f s)' % (len(h), sum(b - a for a, b, _ in h)))
if not h:
    print('nothing to repair')
    sys.exit(0)
from faster_whisper import WhisperModel
m = WhisperModel('small', device='cpu', compute_type='int8')
spliced = d.get('spliced', [])
for a0, b0, _m in h:
    pad = max(PAD, (MIN_WIN - (b0 - a0)) / 2.0)
    w0, w1 = max(0.0, a0 - pad), b0 + pad
    tmp = '/tmp/%s_hole_%.1f.wav' % (a_surah, a0)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', audio, '-ss', '%.3f' % w0, '-t', '%.3f' % (w1 - w0),
                    '-ac', '1', '-ar', '16000', '-c:a', 'pcm_s16le', tmp], check=True, capture_output=True)
    got, used_beam = [], 1
    for beam in (1, 5):
        segs, _i = m.transcribe(tmp, language='ar', beam_size=beam, condition_on_previous_text=False,
                                word_timestamps=True, vad_filter=False)
        got = []
        for sg in segs:
            for w in (sg.words or []):
                st, en = w.start + w0, w.end + w0
                if (st + en) / 2 < a0 - 0.25 or (st + en) / 2 > b0 + 0.25:
                    continue
                got.append({'w': w.word, 's': round(st, 2), 'e': round(en, 2)})
        used_beam = beam
        if got:
            break
    os.remove(tmp)
    print('  %.3f-%.3f (%.2f s): %d words from window %.3f-%.3f at beam %d' % (a0, b0, b0 - a0, len(got), w0, w1, used_beam))
    if not got:
        print('  EMPTY pass at %.3f-%.3f: read left untouched, pass logged' % (a0, b0))
        spliced.append({'gap': [round(a0, 3), round(b0, 3)], 'window': [round(w0, 3), round(w1, 3)],
                        'words': 0, 'audio': audio, 'empty_pass': True, 'beam': used_beam,
                        'rule': 'empty re-read: nothing heard, nothing written'})
        continue
    d['words'], wrote = splice_words(d['words'], a0, b0, got)
    spliced.append({'gap': [round(a0, 3), round(b0, 3)], 'window': [round(w0, 3), round(w1, 3)],
                    'words': len(got), 'audio': audio, 'rule': 'hole inside a segment (find_holes.py)',
                    'beam': used_beam,
                    'instrument': 'same as the read: faster-whisper small int8, ar, beam %d, word_timestamps, '
                                  'condition_on_previous_text off, vad off; window >= %.0f s' % (used_beam, MIN_WIN)})
d['words'].sort(key=lambda w: w['s'])
d['spliced'] = spliced
d['read_mode'] = d.get('read_mode', '') + '; %d interior holes re-read as windows and spliced (find_holes.py)' % len(h)
json.dump(d, open(read, 'w', encoding='utf-8'), ensure_ascii=False)
h2 = holes(audio, d['words'])
print('holes after: %d (%.1f s)' % (len(h2), sum(b - a for a, b, _ in h2)))
for a0, b0, mm in h2:
    print('  STILL OPEN %.3f-%.3f (%.2f s) peak rms %.3f' % (a0, b0, b0 - a0, mm))
