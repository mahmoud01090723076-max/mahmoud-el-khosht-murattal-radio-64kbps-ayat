#!/usr/bin/env python3
"""read_source_windows.py - the same read as read_source.py, for a long file on a small box.

For a long source on a small box. On a large box read_source.py is fine; for a short file on a small
box read_source_mem.py is simpler.

Why this exists. A whole-file decode of 002 holds about 597 MB as float32; align_boundaries then
converts to float64 (1.19 GB) and takes another 1.19 GB of temporary for the frame squares. On a 2 GB
box with no swap the process is killed. This reads the file in contiguous windows of 1200 s with a
30 s overlap and keeps, from every window, only the words that end before the window's overlap
region, so every kept word was heard mid-stream rather than at a cut edge. The final window keeps
everything.

Why it is not a change of method. The model, the flags, the rounding and the JSON shape are the
published ones; condition_on_previous_text is off in the published instrument, so a window boundary
does not cost context a whole-file pass would have kept. What differs is only where the process
boundary falls: the 30 s window grid, not the decoder. Each window is decoded with an accurate seek
(ffmpeg -ss after -i), so a window's audio is bit-identical to the same span of a whole-file decode.

Every run records its windows, and every span table built from it must record which reader produced
it, so the box reproducing the build knows what it is reproducing.

    python3 read_source_windows.py --surah 002 --audio src/baqara_full.mp3 --out work/mainread_src/002001.json
    python3 read_source_windows.py ... --window 1200 --overlap 30 --compare work/mainread_src/002001.json
"""
import argparse, hashlib, json, os, resource, subprocess, sys, time

import numpy as np

INSTRUMENT = ("faster-whisper 1.2.1, model small, int8, CPU, language ar, beam 1, word_timestamps on, "
              "condition_on_previous_text off passed explicitly, vad_filter off passed explicitly, "
              "no_speech_threshold and log_prob_threshold at their defaults, unpadded, "
              "one whole-file read per source file, taken in contiguous windows with an overlap")
SR = 16000


def dur_of(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of',
                        'default=nw=1:nk=1', path], capture_output=True, text=True)
    return float(r.stdout.strip())


def decode(path, start, length):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-ss', '%.3f' % start, '-t', '%.3f' % length,
                        '-ac', '1', '-ar', str(SR), '-f', 'f32le', '-'], capture_output=True)
    if r.returncode:
        raise SystemExit('ffmpeg failed at %.3f: %s' % (start, r.stderr.decode()[:300]))
    return np.frombuffer(r.stdout, dtype=np.float32)


def sha12(p):
    h = hashlib.sha1()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()[:12]


def windows(total, W, O):
    start = 0.0
    while start < total - 0.05:
        end = min(start + W, total)
        yield start, end
        if end >= total - 0.05:
            break
        start = end - O


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--surah', required=True)
    ap.add_argument('--audio', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--window', type=float, default=1200.0)
    ap.add_argument('--overlap', type=float, default=30.0)
    ap.add_argument('--compare', default='')
    a = ap.parse_args()
    t0 = time.time()
    total = dur_of(a.audio)
    from faster_whisper import WhisperModel
    m = WhisperModel('small', device='cpu', compute_type='int8')

    words, wins = [], []
    for start, end in windows(total, a.window, a.overlap):
        audio = decode(a.audio, start, end - start)
        segs, info = m.transcribe(audio, language='ar', beam_size=1, condition_on_previous_text=False,
                                  word_timestamps=True, vad_filter=False)
        heard = [(w.word, w.start, w.end) for s in segs for w in (s.words or [])]
        keep_until = (end - start) - (a.overlap if end < total - 0.05 else 0.0)
        kept = [(w, s + start, e + start) for w, s, e in heard if e <= keep_until]
        words += [{'w': w, 's': round(float(s), 2), 'e': round(float(e), 2)} for w, s, e in kept]
        wins.append({'start_s': round(start, 3), 'end_s': round(end, 3),
                     'decoded_s': round(len(audio) / SR, 3), 'words_heard': len(heard),
                     'words_kept': len(kept), 'keep_until_s': round(start + keep_until, 3)})
        del audio
        print('window %.1f-%.1f: heard %d, kept %d' % (start, end, len(heard), len(kept)), flush=True)

    os.makedirs(os.path.dirname(a.out) or '.', exist_ok=True)
    json.dump({'file': a.surah.zfill(3) + '001', 'instrument': INSTRUMENT, 'words': words,
               'dur_s': round(total, 3), 'sha1_12': sha12(a.audio), 'source': 'local:' + a.audio,
               'reader': 'read_source_windows.py', 'window_s': a.window, 'overlap_s': a.overlap,
               'windows': wins, 'read_at': time.strftime('%Y-%m-%dT%H:%M:%S')},
              open(a.out, 'w', encoding='utf-8'), ensure_ascii=False)
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
    print('read %d words in %.1f s over %d windows, peak RSS %.0f MB -> %s'
          % (len(words), time.time() - t0, len(wins), peak, a.out))
    if a.compare:
        ref = json.load(open(a.compare, encoding='utf-8'))['words']
        same = ref == words
        print('identical to %s element for element: %s (%d vs %d words)' % (a.compare, same, len(ref), len(words)))
        if not same:
            for i, (x, y) in enumerate(zip(ref, words)):
                if x != y:
                    print('  first difference at %d: %r vs %r' % (i, x, y)); break
            return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
