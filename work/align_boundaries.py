#!/usr/bin/env python3
"""Ayah boundaries from a whole-file read plus the silence structure.

This is NOT the الفاتحة method. That one counted silence runs and the count happened to equal the
ayah count; counting does not transfer, because a murattal reader stops at waqf far more often than
at ayah ends (24 runs against about 7.7 ayahs in a 250 s slice of البقرة). Here the words identify
the boundary and the silence only places it.

Three steps, in this order, and each one's output is recorded:
  1. whole-file read of the source by the tree's fixed reader (readfile.py instrument, taken with
     read_source.py, read_source_mem.py or read_source_windows.py - the read is identical in all three)
  2. align the heard words to the Uthmani text, so every expected word has a heard partner
  3. place the boundary: the source is cut into speech segments by the build silence threshold, each
     word is assigned to the speech segment it overlaps most, and the boundary after ayah n is the
     midpoint of the silence run between the segment of ayah n's last word and the segment of ayah
     n+1's first word.

Step 3 does not use whisper's word edges as the boundary, because they are not silence-aware: in
الفاتحة the pause 12.692-13.704 lies inside the span whisper gives "الحمد" (12.56-14.60). The word
edges are only used to say which speech segment a word belongs to.

MERGED TOKENS, and the guard on them. A reader sometimes runs consecutive words together, and the
read then returns one token where the text has several: on 081021 "ثم أمين" came back as one token,
so the ayah's last word أمين had no partner of its own and the boundary came back unpaired even
though the envelope resolved it perfectly.

The rule: a heard token that merges consecutive expected words may serve as the partner for each of
those words, but ONLY when every one of those expected words falls inside the same speech segment as
the token. If the merged token spans two speech segments the row stays unpaired and flagged, because
then the merge swallowed a real boundary and the boundary is inside voiced audio. That guard is the
whole reason the rule is safe: without it, a merge that covers the last word of one ayah and the
first word of the next would silently hand back a boundary that does not exist in the audio.

If both words fall in the same speech segment there is no pause between them: the seam is inside
voiced audio. That is reported, never guessed.

    python3 align_boundaries.py --surah 001 --read work/mainread_src/001001.json \
        --audio src/fatiha_full.mp3 --out work/bounds_001.json --known 13.198,19.160,...
"""
import argparse, json, re, subprocess, sys, difflib
import numpy as np
sys.path.insert(0, 'work/tools')
import grade_wf as G

SR, HOP, THR, MINLEN = 16000, 16, 0.003, 0.30
ISTI = ['أعوذ', 'بالله', 'من', 'الشيطان', 'الرجيم']

# A digit token is not a word of the text. The reader emits them at some ayah starts: on 114 it
# produced five of them ("13." at 19.54, "14." at 23.50, and so on), and the one at 23.50 stole the
# alignment partner for إله, which pushed boundary 2 to "seam inside voiced audio" while the audio has
# a 0.527 s pause at 23.473-24.000. The guard is deliberately narrow: only tokens that are nothing but
# digits, optionally followed by one separator, are stripped. A token with any letter in it is never
# touched. Every stripped token is written into the output with its time, so the raw read stays the
# raw read and the stripping is auditable.
DIGITS = re.compile(r'^[0-9\u0660-\u0669]+[.,\u060C]?$')


def _runs_from_rms(rms, dur):
    q = rms < THR
    runs, s = [], None
    for i, v in enumerate(q):
        if v and s is None:
            s = i
        if not v and s is not None:
            runs.append((s, i)); s = None
    if s is not None:
        runs.append((s, len(q)))
    runs = [(a * HOP / SR, b * HOP / SR) for a, b in runs if (b - a) * HOP / SR >= MINLEN]
    segs, prev = [], 0.0
    for a, b in runs:
        if a > prev:
            segs.append((prev, a))
        prev = b
    if prev < dur:
        segs.append((prev, dur))
    return segs, runs


def segments_and_runs(path, stream=False, block_frames=16000):
    """speech segments and the silence runs between them, same threshold as the build.

    stream=True decodes in blocks and computes the frame RMS per 16-sample frame as it goes, so a
    long source never has to sit in memory. The arithmetic per frame is the same operations on the
    same float64 values in the same order, so the frame RMS, the runs and the segments are
    bit-identical to the whole-file path; --stream on a short file is checked against it.
    """
    if not stream:
        x = np.frombuffer(subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-ac', '1', '-ar', str(SR),
                                          '-f', 'f32le', '-'], capture_output=True).stdout,
                          dtype=np.float32).astype(np.float64)
        n = len(x) // HOP
        rms = np.sqrt((x[:n * HOP].reshape(n, HOP) ** 2).mean(axis=1))
        dur = len(x) / SR
        segs, runs = _runs_from_rms(rms, dur)
        return segs, runs, dur
    p = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', path, '-ac', '1', '-ar', str(SR), '-f', 'f32le', '-'],
                         stdout=subprocess.PIPE)
    left = b''
    parts = []
    want = block_frames * HOP * 4
    total = 0
    while True:
        chunk = p.stdout.read(want)
        if not chunk:
            break
        buf = left + chunk
        nf = len(buf) // (HOP * 4)
        left = buf[nf * HOP * 4:]
        if nf:
            f = np.frombuffer(buf[:nf * HOP * 4], dtype=np.float32).astype(np.float64).reshape(nf, HOP)
            parts.append(np.sqrt((f ** 2).mean(axis=1)))
            total += nf * HOP
    p.wait()
    rms = np.concatenate(parts) if parts else np.zeros(0)
    dur = total / SR
    segs, runs = _runs_from_rms(rms, dur)
    return segs, runs, dur


def assign(words, segs):
    """each word -> the speech segment it overlaps most, kept monotone"""
    out, cur = [], 0
    for w in words:
        s, e = w['s'], w['e']
        best, bi = -1.0, cur
        for i in range(cur, len(segs)):
            a, b = segs[i]
            ov = max(0.0, min(e, b) - max(s, a))
            if ov > best:
                best, bi = ov, i
            if a > e:
                break
        cur = bi
        out.append(bi)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--surah', required=True)
    ap.add_argument('--read', required=True)
    ap.add_argument('--audio', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--known', default='')
    ap.add_argument('--drop-first', type=int, default=0, help='negative control: drop N heard words')
    ap.add_argument('--keep-digits', action='store_true',
                    help='do not strip digit tokens; for reproducing the raw read behaviour')
    ap.add_argument('--stream', action='store_true',
                    help='decode the source in blocks; bit-identical frame RMS, bounded memory')
    a = ap.parse_args()

    ref = G.load_ref('work/tools/quran-uthmani.txt')
    s = a.surah.zfill(3)
    ayahs = sorted(k for k in ref if k.startswith(s))
    if not ayahs:
        raise SystemExit('no reference rows for surah ' + s)
    exp, first_of = [], []
    for nm in ayahs:
        toks = [t for t in ref[nm].split() if G.norm(t)]
        if nm == s + '001':
            toks = ISTI + toks
        first_of.append(len(exp))
        exp += toks
    read = json.load(open(a.read, encoding='utf-8'))
    heard = read['words'][a.drop_first:]
    stripped = []
    if not a.keep_digits:
        keep = []
        for w in heard:
            if DIGITS.match(w['w'].strip()):
                stripped.append({'w': w['w'].strip(), 's': w['s'], 'e': w['e']})
            else:
                keep.append(w)
        heard = keep
    h = [G.norm(w['w']) for w in heard]
    e = [G.norm(t) for t in exp]
    sm = difflib.SequenceMatcher(None, h, e, autojunk=False)
    pair, merges = {}, []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            for k in range(min(i2 - i1, j2 - j1)):
                pair[j1 + k] = i1 + k
        elif tag == 'replace':
            nh, ne = i2 - i1, j2 - j1
            if nh == 1 and ne > 1:
                merges.append((i1, list(range(j1, j2))))     # one heard token, several expected words
            else:
                for k in range(min(nh, ne)):
                    pair[j1 + k] = i1 + k

    segs, runs, dur = segments_and_runs(a.audio, stream=a.stream)
    seg_of = assign(heard, segs)

    def merged_for(j):
        """the merged heard token that may stand as the partner of expected word j, with the guard"""
        for i, idx in merges:
            if j in idx:
                s0, e0 = heard[i]['s'], heard[i]['e']
                hit = [k for k, (x, y) in enumerate(segs) if min(e0, y) - max(s0, x) > 0]
                if len(hit) == 1:
                    return i, idx, None
                return None, idx, ('merged token crosses a speech segment boundary: '
                                   'the merge swallowed a real boundary')
        return None, None, None

    known = [float(x) for x in a.known.split(',') if x]
    rows = []
    for bi in range(1, len(first_of)):
        li, ni = first_of[bi] - 1, first_of[bi]
        row = {'boundary': bi, 'after_ayah': ayahs[bi - 1], 'before_ayah': ayahs[bi],
               'last_word': exp[li], 'first_word': exp[ni]}
        hi, hj = pair.get(li), pair.get(ni)
        note = None
        if hi is None:
            hi, idx, note = merged_for(li)
            if hi is not None:
                row['merged_token'] = heard[hi]['w'].strip()
                row['merged_expected'] = [exp[j] for j in idx]
        if hj is None:
            hj, idx2, note2 = merged_for(ni)
            if hj is not None:
                row['merged_token_next'] = heard[hj]['w'].strip()
                row['merged_expected_next'] = [exp[j] for j in idx2]
                note = note or note2
        # a single merge covering words from both ayahs means the boundary is inside that token
        for i, idx in merges:
            if li in idx and ni in idx:
                note = 'merged token covers the last word of this ayah and the first of the next: seam inside voiced audio'
                hi = hj = i
        if note:
            row['status'] = note
            row['segments'] = [seg_of[hi] if hi is not None else None, seg_of[hj] if hj is not None else None]
            rows.append(row); continue
        if hi is None or hj is None:
            row['status'] = 'unpaired: no heard word for one side'
            rows.append(row); continue
        si, sj = seg_of[hi], seg_of[hj]
        row['last_word_heard'] = heard[hi]['w'].strip()
        row['first_word_heard'] = heard[hj]['w'].strip()
        row['segments'] = [si, sj]
        if si == sj:
            row['status'] = 'no silence run between the two words: seam inside voiced audio'
            row['segment'] = [round(segs[si][0], 3), round(segs[si][1], 3)]
        elif sj < si:
            row['status'] = 'word order contradicts the segments'
        else:
            between = [r for r in runs if r[0] >= segs[si][1] - 1e-6 and r[1] <= segs[sj][0] + 1e-6]
            if len(between) != 1:
                row['status'] = 'expected exactly one silence run between the segments, found %d' % len(between)
            else:
                r = between[0]
                row['status'] = 'cut'
                row['run'] = [round(r[0], 3), round(r[1], 3)]
                row['cut_s'] = round((r[0] + r[1]) / 2, 3)
        rows.append(row)

    # the end of the last ayah is not a word-anchored boundary: the closing formula is not in the
    # Uthmani text, so there is no next word to anchor on. It is the first silence run after the
    # speech segment that carries the last word of the last ayah.
    hi = pair.get(len(exp) - 1)
    row = {'boundary': len(first_of), 'after_ayah': ayahs[-1], 'before_ayah': None,
           'last_word': exp[-1], 'closing': True}
    if hi is None:
        hi, idx, note = merged_for(len(exp) - 1)
        if hi is not None:
            row['merged_token'] = heard[hi]['w'].strip()
    if hi is None:
        row['status'] = "unpaired: no heard word for the last ayah's last word"
    else:
        si = seg_of[hi]
        after = [r for r in runs if r[0] >= segs[si][1] - 1e-6]
        row['last_word_heard'] = heard[hi]['w'].strip()
        row['segment'] = [round(segs[si][0], 3), round(segs[si][1], 3)]
        if not after:
            row['status'] = 'no silence run after the last word'
        else:
            r = after[0]
            row['status'] = 'cut'
            row['run'] = [round(r[0], 3), round(r[1], 3)]
            row['cut_s'] = round((r[0] + r[1]) / 2, 3)
    rows.append(row)

    out = {'surah': s, 'ayahs': len(ayahs), 'audio_s': round(dur, 3), 'stream': bool(a.stream),
           'instrument': read.get('instrument'), 'reader': read.get('reader', 'read_source.py'),
           'read': a.read, 'audio': a.audio, 'dropped_heard_words': a.drop_first,
           'silence': {'thr_rms': THR, 'minlen_s': MINLEN, 'runs': len(runs), 'segments': len(segs)},
           'tokens': {'expected': len(exp), 'heard': len(heard), 'paired': len(pair)},
           'merges': [{'heard': heard[i]['w'].strip(), 'expected': [exp[j] for j in idx]}
                      for i, idx in merges],
           'digits_stripped': stripped,
           'rows': rows}
    if known:
        got = [r.get('cut_s') for r in rows]
        out['known'] = known
        out['delta_ms'] = [None if g is None else round((g - k) * 1000, 1) for g, k in zip(got, known)]
    json.dump(out, open(a.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    for r in rows:
        print('%-3d %-8s %-10s %s' % (r['boundary'], r['after_ayah'], r.get('cut_s', 'none'), r['status']))
    if known:
        print('deltas ms:', out['delta_ms'])
        print('pass:', all(d == 0 for d in out['delta_ms']))


if __name__ == '__main__':
    main()
