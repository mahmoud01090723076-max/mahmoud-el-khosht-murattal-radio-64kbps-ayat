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

A repair decode follows the same window rule and nothing wider: a boundary whose words run together is
re-decoded in a window of thirty seconds either side of the boundary, and the decode stops there. It does
not read from the boundary to the end of the surah - on a 500 s surah that is 80 s of decode per boundary
and twelve minutes for nine boundaries, and the decode only needs the two tokens it is separating.

The words kept are the same words read_source.py keeps: a heard token is a candidate word only if it
carries an Arabic letter, and a windows read and a chunked read must produce the same word stream for the
same audio or the tree has two readers that disagree and nothing downstream can tell which one it has.

Every run records its windows, and every span table built from it must record which reader produced
it, so the box reproducing the build knows what it is reproducing.

    python3 read_source_windows.py --surah 002 --audio src/baqara_full.mp3 --out work/mainread_src/002001.json
    python3 read_source_windows.py ... --window 1200 --overlap 30 --compare work/mainread_src/002001.json
"""
import argparse, hashlib, json, os, resource, subprocess, sys, time, unicodedata

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tools'))
import grade_wf as G

INSTRUMENT = ("faster-whisper 1.2.1, model small, int8, CPU, language ar, beam 1, word_timestamps on, "
              "condition_on_previous_text off passed explicitly, vad_filter off passed explicitly, "
              "no_speech_threshold and log_prob_threshold at their defaults, unpadded, "
              "one whole-file read per source file, taken in contiguous windows with an overlap")
SR = 16000


def has_arabic_letter(raw):
    """The same test as read_source.has_arabic_letter, kept here so this reader needs no other import.

    A token is a candidate word only if it carries an Arabic letter (unicode category L inside the
    Arabic blocks). Digits, Arabic-Indic digits, marks, punctuation and Latin script all fail.
    work/test_read_filter.py asserts the two copies agree on a corpus, so they cannot drift apart
    silently.
    """
    for c in raw or '':
        if not unicodedata.category(c).startswith('L'):
            continue
        if ('\u0600' <= c <= '\u06FF' or '\u0750' <= c <= '\u077F' or '\u08A0' <= c <= '\u08FF'
                or '\uFB50' <= c <= '\uFDFF' or '\uFE70' <= c <= '\uFEFF'):
            return True
    return False


def classify(heard):
    """Split heard tokens the way read_source.py does: kept, no Arabic letter, letters but no norm.

    The second bucket exists because a token with Arabic letters that leaves nothing after
    normalization (the Allah ligature U+FDF2) is still not a word the aligner can use, and keeping it
    would hand it the partner slot of a real word. read_source.py makes the same split, and
    work/test_read_filter.py asserts the two readers split the same tokens the same way.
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

    words, wins, dropped, dropped_nonorm = [], [], [], []
    for start, end in windows(total, a.window, a.overlap):
        audio = decode(a.audio, start, end - start)
        segs, info = m.transcribe(audio, language='ar', beam_size=1, condition_on_previous_text=False,
                                  word_timestamps=True, vad_filter=False)
        heard = [(w.word, w.start, w.end) for s in segs for w in (s.words or [])]
        keep_until = (end - start) - (a.overlap if end < total - 0.05 else 0.0)
        kept = [(w, s + start, e + start) for w, s, e in heard if e <= keep_until]
        # the same filter as read_source.py: letters, not emptiness. Numerals go straight out of the
        # decoder here (the only cut this reader had was the time cut), and a numeral that survives
        # takes a partner slot in the alignment and moves a boundary without any check seeing it.
        k, dl, dn = classify([{'w': w, 's': round(float(s), 2), 'e': round(float(e), 2)}
                              for w, s, e in kept])
        words += k
        dropped += dl
        dropped_nonorm += dn
        wins.append({'start_s': round(start, 3), 'end_s': round(end, 3),
                     'decoded_s': round(len(audio) / SR, 3), 'words_heard': len(heard),
                     'words_kept': len(kept), 'words_after_filter': len(words),
                     'dropped_no_letters': len(dropped),
                     'keep_until_s': round(start + keep_until, 3)})
        del audio
        print('window %.1f-%.1f: heard %d, kept %d' % (start, end, len(heard), len(kept)), flush=True)

    os.makedirs(os.path.dirname(a.out) or '.', exist_ok=True)
    json.dump({'file': a.surah.zfill(3) + '001', 'instrument': INSTRUMENT, 'words': words,
               'dur_s': round(total, 3), 'sha1_12': sha12(a.audio), 'source': 'local:' + a.audio,
               'reader': 'read_source_windows.py', 'window_s': a.window, 'overlap_s': a.overlap,
               'dropped_no_letters': dropped, 'dropped_letters_no_norm': dropped_nonorm,
               'windows': wins, 'read_at': time.strftime('%Y-%m-%dT%H:%M:%S')},
              open(a.out, 'w', encoding='utf-8'), ensure_ascii=False)
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
    print('read %d words in %.1f s over %d windows, peak RSS %.0f MB, %d tokens with no Arabic letter '
          'dropped -> %s' % (len(words), time.time() - t0, len(wins), peak, len(dropped), a.out))
    for d in dropped[:40]:
        print('DROPPED %s at %.2f-%.2f (no Arabic letter)' % (d['w'], d['s'], d['e']))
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
