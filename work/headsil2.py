#!/usr/bin/env python3
"""Two instruments on the head of every surah's published file.

head_run : same as headsil.py - 1 ms RMS frames, <=0.003 (-50 dB), run >=0.30 s.
onset    : first time 100 ms of RMS >= 0.01 (-40 dB) - where the reciter's voice actually starts.
lead_peak: max |sample| in the first 0.5 s - catches a click inside the digital-zero lead.

The head_run instrument is kept because it is what the Fatiha build used, but it is sensitive to
low-level noise at the very start of a file: a 250 ms burst at about -60 dB breaks the run at once
and reports a near-zero head. onset is the instrument that answers "where does the voice start".
"""
import json, os, subprocess
import numpy as np

ROOT = os.path.abspath(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CAT = json.load(open(os.path.join(ROOT, 'work', 'catalogue_reader14.json'), encoding='utf-8'))['rows']
OUT = os.path.join(ROOT, 'work', 'headsil2.json')
BYTES = 256000

def rms_frames(x):
    hop = 16
    n = len(x) // hop
    return np.sqrt((x[:n * hop].reshape(n, hop) ** 2).mean(axis=1)), hop, n

def head_run(x):
    rms, hop, n = rms_frames(x)
    i = 0
    while i < n and rms[i] < 0.003:
        i += 1
    return round(i * hop / 16000, 3)

def onset(x):
    rms, hop, n = rms_frames(x)
    need = int(0.10 * 16000 / hop)
    for i in range(0, n - need):
        if (rms[i:i + need] >= 0.01).all():
            return round(i * hop / 16000, 3)
    return None

def main():
    done = json.load(open(OUT, encoding='utf-8')) if os.path.exists(OUT) else {}
    for r in CAT:
        if str(r['order']) in done:
            continue
        p = '/tmp/h2_%03d.mp3' % r['order']
        subprocess.run(['curl', '-sS', '-r', '0-%d' % (BYTES - 1), '-o', p, r['url']], check=False)
        d = subprocess.run(['ffmpeg', '-v', 'error', '-i', p, '-ac', '1', '-ar', '16000', '-f', 'f32le', '-'],
                           capture_output=True)
        x = np.frombuffer(d.stdout, dtype=np.float32).astype(np.float64)
        os.remove(p)
        if len(x) < 32000:
            print('%3d SHORT %d samples' % (r['order'], len(x)), flush=True)
            continue
        done[str(r['order'])] = {
            'order': r['order'], 'name': r['name'], 'bytes': r['content_length'],
            'nominal_s': r['nominal_s'],
            'head_run_s': head_run(x),
            'onset_s': onset(x),
            'lead_peak_500ms': float(np.abs(x[:8000]).max()),
            'first_sample': float(x[0]),
        }
        json.dump(done, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('measured', len(done))

if __name__ == '__main__':
    main()
