#!/usr/bin/env python3
"""Read a whole source file with the tree's fixed instrument.

readfile.py reads delivered files (one ayah per file). Boundaries have to be found before anything is
delivered, so this reads the whole published surah file with the identical instrument and writes the
same JSON shape, with the source recorded so a row always names the bytes it came from.

    python3 read_source.py --surah 001 --audio src/fatiha_full.mp3 --out work/mainread_src/001001.json
"""
import argparse, hashlib, json, os, sys, time

INSTRUMENT = ("faster-whisper 1.2.1, model small, int8, CPU, language ar, beam 1, word_timestamps on, "
              "condition_on_previous_text off passed explicitly, vad_filter off passed explicitly, "
              "no_speech_threshold and log_prob_threshold at their defaults, unpadded, "
              "one whole-file read per source file")


def sha12(p):
    h = hashlib.sha1()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()[:12]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--surah', required=True)
    ap.add_argument('--audio', required=True)
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    from faster_whisper import WhisperModel
    m = WhisperModel('small', device='cpu', compute_type='int8')
    t0 = time.time()
    segs, info = m.transcribe(a.audio, language='ar', beam_size=1, condition_on_previous_text=False,
                              word_timestamps=True, vad_filter=False)
    words = [{'w': w.word, 's': round(w.start, 2), 'e': round(w.end, 2)}
             for s in segs for w in (s.words or [])]
    os.makedirs(os.path.dirname(a.out) or '.', exist_ok=True)
    json.dump({'file': a.surah.zfill(3) + '001', 'instrument': INSTRUMENT, 'words': words,
               'dur_s': round(info.duration, 3), 'sha1_12': sha12(a.audio),
               'source': 'local:' + a.audio,
               'read_at': time.strftime('%Y-%m-%dT%H:%M:%S')},
              open(a.out, 'w', encoding='utf-8'), ensure_ascii=False)
    print('read %d words in %.1f s -> %s' % (len(words), time.time() - t0, a.out))


if __name__ == '__main__':
    main()
