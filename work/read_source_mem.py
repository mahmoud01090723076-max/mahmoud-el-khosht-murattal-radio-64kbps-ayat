#!/usr/bin/env python3
"""read_source_mem.py - the same read as read_source.py, in about a third of the memory.

For a SHORT file on a small box. For a long file on a small box use read_source_windows.py: this one
still holds the whole waveform and the whole feature matrix.

Why this exists. On a box with roughly 1.85 GB for one process, WhisperModel small int8 holds about
618 MB at load, and faster-whisper's FeatureExtractor spikes to about 1406 MB on a long file because
it builds the strided frame matrix and the rfft output for the whole file at once. Together about
2.0 GB, and the kernel kills the process (exit 137) within seconds of transcribe().

The fix does not touch the read. The features are computed FIRST, with no model loaded, so the
feature spike happens while the process is otherwise small; the feature extractor is then dropped, the
model is loaded, and the model's feature_extractor is replaced by a callable returning the array
already computed. The identical array reaches the encoder, so the read is the same read, element for
element.

    python3 read_source_mem.py --surah 001 --audio src/fatiha_full.mp3 --out work/mainread_src/001001.json
    python3 read_source_mem.py ... --compare work/mainread_src/001001.json   # prove the read is identical
"""
import argparse, gc, hashlib, json, os, resource, subprocess, sys, time

import numpy as np

INSTRUMENT = ("faster-whisper 1.2.1, model small, int8, CPU, language ar, beam 1, word_timestamps on, "
              "condition_on_previous_text off passed explicitly, vad_filter off passed explicitly, "
              "no_speech_threshold and log_prob_threshold at their defaults, unpadded, "
              "one whole-file read per source file")
SR = 16000


def decode(path):
    # faster-whisper's own decoder, not ffmpeg on the command line: the two produce the same length
    # but not the same samples (checked on 001, 1,068,304 samples each, not identical), and the whole
    # point here is a read that is the same read as read_source.py's, which lets transcribe() decode.
    from faster_whisper.audio import decode_audio
    return decode_audio(path, sampling_rate=SR)


def sha12(p):
    h = hashlib.sha1()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()[:12]


class FixedFeatures:
    """stands in for FeatureExtractor: same sampling_rate attribute, returns the array it was given"""

    def __init__(self, features, sampling_rate=SR):
        self.features = features
        self.sampling_rate = sampling_rate
        self.time_per_frame = 160 / sampling_rate        # faster-whisper reads this when it emits segments
        self.nb_max_frames = int(30 / self.time_per_frame)  # and this for the segment loop

    def __call__(self, waveform, padding=160, chunk_length=None):
        return self.features


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--surah', required=True)
    ap.add_argument('--audio', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--compare', default='')
    a = ap.parse_args()
    t0 = time.time()

    audio = decode(a.audio)
    from faster_whisper.feature_extractor import FeatureExtractor
    feats = FeatureExtractor()(audio, chunk_length=None)     # the spike happens here, with no model loaded
    gc.collect()

    from faster_whisper import WhisperModel
    m = WhisperModel('small', device='cpu', compute_type='int8')
    m.feature_extractor = FixedFeatures(feats)
    segs, info = m.transcribe(audio, language='ar', beam_size=1, condition_on_previous_text=False,
                              word_timestamps=True, vad_filter=False)
    words = [{'w': w.word, 's': round(float(w.start), 2), 'e': round(float(w.end), 2)}
             for s in segs for w in (s.words or [])]
    os.makedirs(os.path.dirname(a.out) or '.', exist_ok=True)
    json.dump({'file': a.surah.zfill(3) + '001', 'instrument': INSTRUMENT, 'words': words,
               'dur_s': round(info.duration, 3), 'sha1_12': sha12(a.audio),
               'source': 'local:' + a.audio, 'reader': 'read_source_mem.py',
               'read_at': time.strftime('%Y-%m-%dT%H:%M:%S')},
              open(a.out, 'w', encoding='utf-8'), ensure_ascii=False)
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
    print('read %d words in %.1f s, peak RSS %.0f MB -> %s' % (len(words), time.time() - t0, peak, a.out))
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
