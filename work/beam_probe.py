#!/usr/bin/env python3
"""Measure one audio window at several beams. No placement, no writes: a probe only.

usage: beam_probe.py <audio> <t0> <t1> [pad] [beams,comma]
Prints every heard word with its window-relative start/end, per beam.
"""
import json, subprocess, sys
a0, a1 = float(sys.argv[2]), float(sys.argv[3])
PAD = float(sys.argv[4]) if len(sys.argv) > 4 else 3.0
beams = [int(b) for b in (sys.argv[5] if len(sys.argv) > 5 else '1,5').split(',')]
w0, w1 = max(0.0, a0 - PAD), a1 + PAD
tmp = '/tmp/beam_probe.wav'
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', sys.argv[1], '-ss', '%.3f' % w0, '-t', '%.3f' % (w1 - w0),
                '-ac', '1', '-ar', '16000', '-c:a', 'pcm_s16le', tmp], check=True, capture_output=True)
from faster_whisper import WhisperModel
m = WhisperModel('small', device='cpu', compute_type='int8')
out = {'audio': sys.argv[1], 'window': [round(w0, 3), round(w1, 3)], 'beams': {}}
for beam in beams:
    segs, _i = m.transcribe(tmp, language='ar', beam_size=beam, condition_on_previous_text=False,
                            word_timestamps=True, vad_filter=False)
    words = []
    for sg in segs:
        for w in (sg.words or []):
            words.append({'w': w.word, 's': round(w.start + w0, 3), 'e': round(w.end + w0, 3)})
    out['beams'][str(beam)] = words
    print('--- beam %d: %d words' % (beam, len(words)))
    for w in words:
        print('    %8.3f - %8.3f  %s' % (w['s'], w['e'], w['w']))
json.dump(out, open('/tmp/beam_probe_%.3f.json' % a0, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
