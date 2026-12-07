#!/usr/bin/env python3
"""Leading silence of every surah's own source file, first N seconds only.

Same instrument as the Fatiha build: 1 ms RMS frames at 16 kHz mono, a silence run is a stretch at
or below 0.003 RMS (-50 dB) lasting 0.30 s or more. The head silence is the run that starts at the
file's first sample. Only the first 16 s of each file is fetched (HTTP range), which is far more
than any head silence seen so far.

Resumable: work/headsil.json is rewritten after every surah.
"""
import json, os, subprocess, sys
import numpy as np

ROOT = os.path.abspath(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CAT = json.load(open(os.path.join(ROOT, 'work', 'catalogue_reader14.json'), encoding='utf-8'))['rows']
OUT = os.path.join(ROOT, 'work', 'headsil.json')
BYTES = 256000          # 16 s at 128 kbps
THR = 0.003
MINLEN = 0.30

def measure(path):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-ac', '1', '-ar', '16000', '-f', 'f32le', '-'],
                       capture_output=True)
    x = np.frombuffer(r.stdout, dtype=np.float32).astype(np.float64)
    if len(x) < 16000:
        return None, len(x) / 16000
    hop = 16
    n = len(x) // hop
    rms = np.sqrt((x[:n * hop].reshape(n, hop) ** 2).mean(axis=1))
    i = 0
    while i < n and rms[i] < THR:
        i += 1
    head = i * hop / 16000
    dur = len(x) / 16000
    if head >= dur - 0.05:
        return None, dur          # still silent at the end of the fetched window
    return round(head, 3), round(dur, 3)

def main():
    done = json.load(open(OUT, encoding='utf-8')) if os.path.exists(OUT) else {}
    todo = [r for r in CAT if str(r['order']) not in done]
    print('%d to measure' % len(todo), flush=True)
    for r in todo:
        o = str(r['order'])
        part = os.path.join('/tmp', 'hs_%03d.mp3' % r['order'])
        subprocess.run(['curl', '-sS', '-r', '0-%d' % (BYTES - 1), '-o', part, r['url']], check=False)
        head, dur = measure(part)
        done[o] = {'order': r['order'], 'name': r['name'], 'bytes': r['content_length'],
                   'nominal_s': r['nominal_s'], 'head_silence_s': head, 'window_s': dur}
        json.dump(done, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print('%3d %-12s head %s' % (r['order'], r['name'], head), flush=True)
        os.remove(part)
    vals = [v['head_silence_s'] for v in done.values() if v['head_silence_s'] is not None]
    vals.sort()
    print('measured %d, none-silent %d' % (len(vals), len(done) - len(vals)))

if __name__ == '__main__':
    main()
