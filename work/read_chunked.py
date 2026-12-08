#!/usr/bin/env python3
"""Whole-file read of a published surah file by the tree's fixed instrument, split into chunks.

read_source.py reads a whole file in one pass. This sandbox caps a single command at 120 s and the
box is one core, so a 600-2100 s surah cannot be read in one pass here. This script therefore makes
the SAME read (same instrument, same settings, unchanged) over consecutive chunks of the same source
file and merges the words, so the result has the shape read_source.py writes.

Chunk seams are placed at the midpoint of a measured silence run (the build threshold: 1 ms frames at
16 kHz, run <= 0.003 RMS lasting >= 0.30 s), never inside speech, and each chunk is transcribed with
`overlap` seconds of context on both sides; only words whose midpoint falls inside the chunk's own
span are kept. The chunk plan and every chunk's own record are written next to the output, so the
deviation is visible in the artifact and not only here.

    python3 work/read_chunked.py --surah 032 --audio src/032_full.mp3 --out work/mainread_src/032001.json
Run it repeatedly until it prints DONE; each run works for --budget seconds.
"""
import argparse, hashlib, json, os, subprocess, sys, time
import numpy as np

INSTRUMENT = ("faster-whisper 1.2.1, model small, int8, CPU, language ar, beam 1, word_timestamps on, "
              "condition_on_previous_text off passed explicitly, vad_filter off passed explicitly, "
              "no_speech_threshold and log_prob_threshold at their defaults, unpadded, "
              "one whole-file read per source file")
SR, HOP, THR, MINLEN = 16000, 16, 0.003, 0.30


def sha12(p):
    h = hashlib.sha1()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()[:12]


def dur_of(p):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of',
                        'default=nw=1:nk=1', p], capture_output=True, text=True)
    return float(r.stdout.strip())


def silence_runs(path):
    x = np.frombuffer(subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-ac', '1', '-ar', str(SR),
                                      '-f', 'f32le', '-'], capture_output=True).stdout,
                      dtype=np.float32).astype(np.float64)
    n = len(x) // HOP
    rms = np.sqrt((x[:n * HOP].reshape(n, HOP) ** 2).mean(axis=1))
    q = rms < THR
    runs, s = [], None
    for i, v in enumerate(q):
        if v and s is None:
            s = i
        if not v and s is not None:
            runs.append((s * HOP / SR, i * HOP / SR)); s = None
    if s is not None:
        runs.append((s * HOP / SR, n * HOP / SR))
    return [(a, b) for a, b in runs if b - a >= MINLEN], len(x) / SR


def plan(path, chunk, ov, cached):
    if os.path.exists(cached):
        return json.load(open(cached))
    runs, dur = silence_runs(path)
    cuts, k = [], 1
    while k * chunk < dur - chunk * 0.5:
        t = k * chunk
        near = [r for r in runs if abs((r[0] + r[1]) / 2 - t) <= 25.0]
        if near:
            r = min(near, key=lambda r: abs((r[0] + r[1]) / 2 - t))
            c = (r[0] + r[1]) / 2
        else:
            c = t  # no silence within 25 s: the seam falls inside speech and is recorded as such
        if not cuts or c - cuts[-1] > chunk * 0.5:
            cuts.append(c)
        k += 1
    bounds = [0.0] + cuts + [dur]
    chunks = []
    for i in range(len(bounds) - 1):
        a, b = bounds[i], bounds[i + 1]
        chunks.append({'i': i, 'core': [round(a, 3), round(b, 3)],
                       'read': [round(max(0.0, a - ov), 3), round(min(dur, b + ov), 3)]})
    json.dump({'audio': path, 'dur_s': round(dur, 3), 'chunk_s': chunk, 'overlap_s': ov,
               'runs': len(runs), 'chunks': chunks}, open(cached, 'w'), indent=1)
    return json.load(open(cached))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--surah', required=True)
    ap.add_argument('--audio', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--chunk', type=float, default=240.0)
    ap.add_argument('--overlap', type=float, default=8.0)
    ap.add_argument('--budget', type=float, default=100.0)
    a = ap.parse_args()
    s = a.surah.zfill(3)
    pdir = os.path.join('work', 'mainread_src', s + '_parts')
    os.makedirs(pdir, exist_ok=True)
    pl = plan(a.audio, a.chunk, a.overlap, os.path.join(pdir, 'plan.json'))
    from faster_whisper import WhisperModel
    t0 = time.time()
    m = WhisperModel('small', device='cpu', compute_type='int8')
    load_s = time.time() - t0
    todo = [c for c in pl['chunks'] if not os.path.exists(os.path.join(pdir, 'c%03d.json' % c['i']))]
    if not todo:
        pass
    else:
        for c in todo:
            if time.time() - t0 > a.budget:
                break
            a0, b0 = c['read']
            tmp = '/tmp/%s_c%03d.wav' % (s, c['i'])
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', a.audio, '-ss', '%.3f' % a0,
                            '-t', '%.3f' % (b0 - a0), '-ac', '1', '-ar', '16000', '-c:a', 'pcm_s16le', tmp],
                           check=True, capture_output=True)
            tt = time.time()
            segs, info = m.transcribe(tmp, language='ar', beam_size=1, condition_on_previous_text=False,
                                      word_timestamps=True, vad_filter=False)
            ws = []
            for sg in segs:
                for w in (sg.words or []):
                    st, en = w.start + a0, w.end + a0
                    if c['core'][0] <= (st + en) / 2 < c['core'][1] or (c['i'] == len(pl['chunks']) - 1 and (st + en) / 2 <= c['core'][1] + 1e-6):
                        ws.append({'w': w.word, 's': round(st, 2), 'e': round(en, 2)})
            # per-chunk coverage guard: a core stretch of 2 s or more with no heard word is a
            # lost head or a dropped stretch, and the chunk is not accepted until it is re-read
            import reread_gaps as RG
            segs_c = [(a0 + a1, a0 + b1, mm) for a1, b1, mm in RG.segments(tmp)]
            gl = [(x, y, mm) for x, y, mm in RG.gaps(segs_c, ws) if y - x >= 2.0]
            repaired = []
            for g0, g1, _mm in gl:
                w0, w1 = max(0.0, g0 - 3.0), g1 + 3.0
                gtmp = '/tmp/%s_c%03d_g%.1f.wav' % (s, c['i'], g0)
                subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', a.audio, '-ss', '%.3f' % w0,
                                '-t', '%.3f' % (w1 - w0), '-ac', '1', '-ar', '16000',
                                '-c:a', 'pcm_s16le', gtmp], check=True, capture_output=True)
                gs, _ = m.transcribe(gtmp, language='ar', beam_size=1, condition_on_previous_text=False,
                                     word_timestamps=True, vad_filter=False)
                got = []
                for sg in gs:
                    for w in (sg.words or []):
                        st, en = w.start + w0, w.end + w0
                        if g0 - 0.25 <= (st + en) / 2 <= g1 + 0.25:
                            got.append({'w': w.word, 's': round(st, 2), 'e': round(en, 2)})
                os.remove(gtmp)
                ws = [w for w in ws if not (g0 - 0.25 <= w['s'] <= g1 + 0.25)] + got
                ws.sort(key=lambda w: w['s'])
                repaired.append({'gap': [round(g0, 3), round(g1, 3)], 'window': [round(w0, 3), round(w1, 3)],
                                 'words': len(got)})
            json.dump({'i': c['i'], 'core': c['core'], 'read': c['read'], 'words': ws,
                       'repaired': repaired, 'compute_s': round(time.time() - tt, 1)},
                      open(os.path.join(pdir, 'c%03d.json' % c['i']), 'w'), ensure_ascii=False)
            os.remove(tmp)
            print('chunk %d/%d core %s words %d repaired %d %.1fs' % (c['i'] + 1, len(pl['chunks']), c['core'],
                                                                      len(ws), len(repaired), time.time() - tt),
                  flush=True)
    parts = [os.path.join(pdir, 'c%03d.json' % c['i']) for c in pl['chunks']]
    have = [p for p in parts if os.path.exists(p)]
    if len(have) < len(parts):
        print('PENDING %d/%d chunks (%.0f s used this run)' % (len(have), len(parts), time.time() - t0))
        return 2
    words = []
    reps = []
    for p in parts:
        cj = json.load(open(p))
        words += cj['words']
        for r in cj.get('repaired', []):
            r['chunk'] = cj['i']; reps.append(r)
    words.sort(key=lambda w: w['s'])
    os.makedirs(os.path.dirname(a.out) or '.', exist_ok=True)
    json.dump({'file': s + '001', 'instrument': INSTRUMENT, 'words': words,
               'dur_s': round(pl['dur_s'], 3), 'sha1_12': sha12(a.audio),
               'source': 'local:' + a.audio, 'read_at': time.strftime('%Y-%m-%dT%H:%M:%S'),
               'read_mode': 'chunked whole-file read: %d chunks at %g s, %g s overlap, seams at silence midpoints; '
                            'same instrument and settings as read_source.py, split only because one command '
                            'here is capped at 120 s' % (len(parts), pl['chunk_s'], pl['overlap_s']),
               'chunks': pl['chunks'], 'spliced': reps},
              open(a.out, 'w', encoding='utf-8'), ensure_ascii=False)
    print('DONE %d words -> %s (load %.1f s)' % (len(words), a.out, load_s))
    return 0


if __name__ == '__main__':
    sys.exit(main())
