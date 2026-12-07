#!/usr/bin/env python3
"""Read a whole source file with the tree's fixed instrument.

readfile.py reads delivered files (one ayah per file). Boundaries have to be found before anything is
delivered, so this reads the whole published surah file with the identical instrument and writes the
same JSON shape, with the source recorded so a row always names the bytes it came from.

    python3 read_source.py --surah 001 --audio src/fatiha_full.mp3 --out work/mainread_src/001001.json
"""
import argparse, hashlib, json, os, sys, time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tools'))
import grade_wf as G
import align_boundaries as AB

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
    # A heard token whose normalized form is empty is not a word of the text. The reader emits them:
    # on 114 it produced "13." and "14." at ayah starts, and on others it emits bare marks. Left in,
    # such a token takes a partner slot in the alignment and can steal the partner of a real word (the
    # 23.50 token stole إله on 114). The filter uses the grader's own normalizer, so what counts as a
    # word here is exactly what counts as a word in the reference. Every dropped token is written into
    # the read with its time and its raw text, so the raw read stays auditable and nothing is hidden.
    kept, dropped = [], []
    for w in words:
        if G.norm(w['w']):
            kept.append(w)
        else:
            dropped.append({'w': w['w'].strip(), 's': w['s'], 'e': w['e']})
    # and the coverage check: every speech segment at the build threshold, >= 2 s, that carries no
    # heard word. On 059 the read lost an entire ayah's opening - 31 s of voiced recitation with no
    # words aligned to it - and no boundary check could see it, because every boundary was correct.
    sg, rn, dur, rms, rmeta = AB.segments_and_runs(a.audio, stream=True, want_rms=True)
    cov = AB.coverage(sg, rms, kept)
    os.makedirs(os.path.dirname(a.out) or '.', exist_ok=True)
    json.dump({'file': a.surah.zfill(3) + '001', 'instrument': INSTRUMENT, 'words': kept,
               'dropped_empty': dropped, 'coverage': cov,
               'dur_s': round(info.duration, 3), 'sha1_12': sha12(a.audio),
               'source': 'local:' + a.audio,
               'read_at': time.strftime('%Y-%m-%dT%H:%M:%S')},
              open(a.out, 'w', encoding='utf-8'), ensure_ascii=False)
    print('read %d words in %.1f s -> %s (%d empty-normalized tokens dropped)'
          % (len(kept), time.time() - t0, a.out, len(dropped)))
    for d in dropped:
        print('DROPPED %s at %.2f-%.2f' % (d['w'], d['s'], d['e']))
    print('COVER %d speech segments >= %.1f s at thr %.3f, %d with no heard word'
          % (cov['segments_ge_min'], AB.UNCOVERED_MIN, AB.THR, len(cov['uncovered'])))
    for u in cov['uncovered']:
        print('COVER gap %.3f-%.3f s (%.3f s) peak rms %s no heard word'
              % (u['start_s'], u['end_s'], u['dur_s'], u['peak_rms']))


if __name__ == '__main__':
    main()
