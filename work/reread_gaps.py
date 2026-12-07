#!/usr/bin/env python3
"""Repair a chunked read where it lost speech: find the coverage gaps, re-read a window around each
with the same instrument, splice the recovered words in, and record every spliced region.

The coverage test is the build's own: 1 ms RMS frames at 16 kHz, a speech segment is what lies
between silence runs at 0.003 RMS lasting 0.30 s or more, and a segment of 2 s or more carrying no
heard word is a gap. The cut never comes from these words - the envelope places every boundary - so
a splice can only affect the pairing, and each spliced region is written into the read with the
window it came from so the record shows exactly which words were repaired.

    python3 work/reread_gaps.py --surah 031 --audio src/031_full.mp3 --read work/mainread_src/031001.json
"""
import argparse, json, os, subprocess, sys
import numpy as np

SR, HOP, THR, MINLEN = 16000, 16, 0.003, 0.30
PAD = 3.0          # s of context on each side of a gap when re-reading it


def segments(path):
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
    runs = [(a, b) for a, b in runs if b - a >= MINLEN]
    segs, prev = [], 0.0
    for a, b in runs:
        if a > prev:
            segs.append((prev, a, float(rms[int(prev * SR / HOP):int(a * SR / HOP)].max())))
        prev = b
    if prev < n * HOP / SR:
        segs.append((prev, n * HOP / SR, float(rms[int(prev * SR / HOP):].max())))
    return segs


def gaps(segs, words, minlen=2.0):
    """A segment counts as covered only if a heard word's MIDPOINT lies inside it, with no tolerance.

    The earlier version accepted any word whose start fell within 0.25 s of the segment, and that hides
    real losses: on 002 the 6895.097-6912.705 segment carries no word at all, but the token "30." starts
    at 6912.57, inside the +0.25 s slack, so 17.6 s of loud recitation was reported as covered. Same on
    5579.070-5593.862 ("182" at 5593.73) and 4517.350-4528.270. Measured on 002, 7 December 2026.
    """
    mids = sorted((w['s'] + w['e']) / 2 for w in words)
    out = []
    for a, b, m in segs:
        if b - a < minlen:
            continue
        if not [x for x in mids if a <= x < b]:
            out.append((a, b, m))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--surah', required=True)
    ap.add_argument('--audio', required=True)
    ap.add_argument('--read', required=True)
    ap.add_argument('--pad', type=float, default=PAD)
    a = ap.parse_args()
    d = json.load(open(a.read, encoding='utf-8'))
    words = d['words']
    segs = segments(a.audio)
    g = gaps(segs, words)
    print('gaps before: %d (%.1f s)' % (len(g), sum(b - a0 for a0, b, _ in g)))
    if not g:
        print('nothing to repair')
        return 0
    from faster_whisper import WhisperModel
    m = WhisperModel('small', device='cpu', compute_type='int8')
    spliced = []
    for a0, b0, _ in g:
        w0, w1 = max(0.0, a0 - a.pad), b0 + a.pad
        tmp = '/tmp/%s_gap_%.1f.wav' % (a.surah, a0)
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', a.audio, '-ss', '%.3f' % w0,
                        '-t', '%.3f' % (w1 - w0), '-ac', '1', '-ar', '16000', '-c:a', 'pcm_s16le', tmp],
                       check=True, capture_output=True)
        segs2, info = m.transcribe(tmp, language='ar', beam_size=1, condition_on_previous_text=False,
                                   word_timestamps=True, vad_filter=False)
        got = []
        for sg in segs2:
            for w in (sg.words or []):
                st, en = w.start + w0, w.end + w0
                if (st + en) / 2 < a0 - 0.25 or (st + en) / 2 > b0 + 0.25:
                    continue
                got.append({'w': w.word, 's': round(st, 2), 'e': round(en, 2)})
        os.remove(tmp)
        if not got:
            print('  %.3f-%.3f: window %.3f-%.3f returned nothing' % (a0, b0, w0, w1))
        else:
            print('  %.3f-%.3f: %d words from window %.3f-%.3f' % (a0, b0, len(got), w0, w1))
        words = [w for w in words if not (a0 - 0.25 <= w['s'] <= b0 + 0.25)] + got
        spliced.append({'gap': [round(a0, 3), round(b0, 3)], 'window': [round(w0, 3), round(w1, 3)],
                        'words': len(got), 'audio': a.audio,
                        'instrument': 'same as the read: faster-whisper small int8, ar, beam 1, '
                                      'word_timestamps, condition_on_previous_text off, vad off'})
    words.sort(key=lambda w: w['s'])
    d['words'] = words
    d['spliced'] = spliced
    d['read_mode'] = d.get('read_mode', '') + ('; %d coverage gaps re-read as windows and spliced, '
                                              'regions in "spliced"' % len(spliced))
    json.dump(d, open(a.read, 'w', encoding='utf-8'), ensure_ascii=False)
    g2 = gaps(segs, words)
    print('gaps after: %d (%.1f s)' % (len(g2), sum(b - a0 for a0, b, _ in g2)))
    for a0, b0, mm in g2:
        print('  STILL OPEN %.3f-%.3f (%.3f s) peak rms %.4f' % (a0, b0, b0 - a0, mm))
    return 0


if __name__ == '__main__':
    sys.exit(main())
