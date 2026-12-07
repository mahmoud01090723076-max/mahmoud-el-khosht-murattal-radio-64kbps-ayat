#!/usr/bin/env python3
"""Read a whole source file with the tree's fixed instrument.

readfile.py reads delivered files (one ayah per file). Boundaries have to be found before anything is
delivered, so this reads the whole published surah file with the identical instrument and writes the
same JSON shape, with the source recorded so a row always names the bytes it came from.

    python3 read_source.py --surah 001 --audio src/fatiha_full.mp3 --out work/mainread_src/001001.json
"""
import argparse, hashlib, json, os, re, sys, time, unicodedata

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


def has_arabic_letter(raw):
    """A token is a candidate word only if it carries an Arabic letter.

    Letters, by unicode category, inside the Arabic blocks: digits (Arabic-Indic included), marks,
    punctuation and Latin script all fail. This is the property the alignment needs, stated once.
    """
    for c in raw or '':
        if not unicodedata.category(c).startswith('L'):
            continue
        if ('\u0600' <= c <= '\u06FF' or '\u0750' <= c <= '\u077F' or '\u08A0' <= c <= '\u08FF'
                or '\uFB50' <= c <= '\uFDFF' or '\uFE70' <= c <= '\uFEFF'):
            return True
    return False


def classify(heard):
    """Split heard tokens into kept, no-Arabic-letter, and letters-but-nothing-after-normalization.

    read_source_windows.py carries the same function, and work/test_read_filter.py asserts the two
    split the same tokens the same way, so a windows read and a chunked read cannot disagree about
    what a word is.
    """
    kept, no_letters, letters_no_norm = [], [], []
    for w in heard:
        row = {'w': (w['w'] or '').strip(), 's': w['s'], 'e': w['e']}
        if not has_arabic_letter(w['w']):
            no_letters.append(row)
        elif not G.norm(w['w']):
            letters_no_norm.append(row)
        else:
            kept.append(row)
    return kept, no_letters, letters_no_norm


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
    # The test is on LETTERS, not on emptiness. A heard token that carries no Arabic letter cannot be a
    # word of the text: the reader emits "13." and "14." at ayah starts on 114, and on other surahs it
    # emits bare "8", "185", "2.", "3." and bare marks. Left in, such a token takes a partner slot in
    # the alignment and can steal the partner of a real word (the 23.50 token stole إله on 114). The
    # emptiness test covered the dotted ones only because grade_wf.norm strips punctuation; the letter
    # test states the property that matters and covers digits, Latin script, marks and the empty case
    # in one rule, and it keeps working if the normalizer ever changes. Every dropped token is written
    # into the read with its time and its raw text, so the raw read stays auditable and nothing is
    # hidden. A token that does carry Arabic letters but leaves nothing after normalization (the Allah
    # ligature U+FDF2 is the one seen so far) is recorded separately rather than kept, because a kept
    # token with an empty normalized form is exactly the partner-stealing row this filter exists for.
    kept, dropped, dropped_nonorm = classify(words)
    # and the coverage check: every speech segment at the build threshold, >= 2 s, that carries no
    # heard word. On 059 the read lost an entire ayah's opening - 31 s of voiced recitation with no
    # words aligned to it - and no boundary check could see it, because every boundary was correct.
    sg, rn, dur, rms, rmeta = AB.segments_and_runs(a.audio, stream=True, want_rms=True)
    cov = AB.coverage(sg, rms, kept)
    os.makedirs(os.path.dirname(a.out) or '.', exist_ok=True)
    json.dump({'file': a.surah.zfill(3) + '001', 'instrument': INSTRUMENT, 'words': kept,
               'dropped_no_letters': dropped, 'dropped_letters_no_norm': dropped_nonorm,
               'coverage': cov,
               'dur_s': round(info.duration, 3), 'sha1_12': sha12(a.audio),
               'source': 'local:' + a.audio,
               'read_at': time.strftime('%Y-%m-%dT%H:%M:%S')},
              open(a.out, 'w', encoding='utf-8'), ensure_ascii=False)
    print('read %d words in %.1f s -> %s (%d tokens with no Arabic letter dropped, %d with letters but '
          'nothing after normalization)' % (len(kept), time.time() - t0, a.out, len(dropped),
                                            len(dropped_nonorm)))
    for d in dropped:
        print('DROPPED %s at %.2f-%.2f (no Arabic letter)' % (d['w'], d['s'], d['e']))
    for d in dropped_nonorm:
        print('DROPPED %s at %.2f-%.2f (Arabic letters, nothing left after normalization)'
              % (d['w'], d['s'], d['e']))
    print('COVER %d speech segments >= %.1f s at thr %.3f, %d with no heard word'
          % (cov['segments_ge_min'], AB.UNCOVERED_MIN, AB.THR, len(cov['uncovered'])))
    for u in cov['uncovered']:
        print('COVER gap %.3f-%.3f s (%.3f s) peak rms %s no heard word'
              % (u['start_s'], u['end_s'], u['dur_s'], u['peak_rms']))


if __name__ == '__main__':
    main()
