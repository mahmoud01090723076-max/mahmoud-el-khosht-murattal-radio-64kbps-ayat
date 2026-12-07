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
UNCOVERED_MIN = 2.0     # s: a speech segment this long with no heard word in it is a lost stretch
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


def segments_and_runs(path, stream=False, block_frames=16000, want_rms=False):
    """speech segments and the silence runs between them, same threshold as the build.

    stream=True decodes in blocks and computes the frame RMS per 16-sample frame as it goes, so a
    long source never has to sit in memory. The arithmetic per frame is the same operations on the
    same float64 values in the same order, so the frame RMS, the runs and the segments are
    bit-identical to the whole-file path; --stream on a short file is checked against it.

    want_rms also returns the per-frame RMS array, for the coverage check (a long speech segment
    with no heard word in it is reported with the peak RMS it carries).
    """
    if not stream:
        x = np.frombuffer(subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-ac', '1', '-ar', str(SR),
                                          '-f', 'f32le', '-'], capture_output=True).stdout,
                          dtype=np.float32).astype(np.float64)
        n = len(x) // HOP
        rms = np.sqrt((x[:n * HOP].reshape(n, HOP) ** 2).mean(axis=1))
        dur = len(x) / SR
        segs, runs = _runs_from_rms(rms, dur)
        return (segs, runs, dur, rms) if want_rms else (segs, runs, dur)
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
    return (segs, runs, dur, rms) if want_rms else (segs, runs, dur)


def coverage(segs, rms, heard):
    """every speech segment at the build threshold, >= UNCOVERED_MIN s, that carries no heard word.

    This is not a boundary check and no boundary table can see it: on 059 the read lost an entire
    ayah's opening, there were no words between 620.3 and 651.6 s while the source's RMS there was
    0.2-0.35, i.e. 31 s of voiced recitation with nothing aligned to it, and every boundary the run
    did produce was still correct. The segments are therefore checked directly against the heard
    words, and a long segment with no word in it is reported here and fails the gate.
    """
    long_segs = [(i, a, b) for i, (a, b) in enumerate(segs) if b - a >= UNCOVERED_MIN]
    out = []
    for i, a, b in long_segs:
        if any(min(w['e'], b) - max(w['s'], a) > 0 for w in heard):
            continue
        f0, f1 = int(a * SR / HOP), int(b * SR / HOP)
        pk = round(float(rms[f0:f1].max()), 4) if len(rms) and f1 > f0 else None
        out.append({'segment': i, 'start_s': round(a, 3), 'end_s': round(b, 3),
                    'dur_s': round(b - a, 3), 'peak_rms': pk})
    return {'thr_rms': THR, 'minlen_s': MINLEN, 'uncovered_min_s': UNCOVERED_MIN,
            'segments_ge_min': len(long_segs), 'uncovered': out}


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
    ap.add_argument('--drop-words', default='',
                    help='negative control: drop these heard-word indices (0-based, into the read), e.g. 12,13')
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
    drop_idx = sorted({int(x) for x in a.drop_words.split(',') if x.strip()})
    dropped_mid = [{'w': read['words'][i]['w'].strip(), 's': read['words'][i]['s'],
                    'e': read['words'][i]['e'], 'index': i} for i in drop_idx if i < len(read['words'])]
    heard = [w for i, w in enumerate(read['words']) if i not in set(drop_idx)][a.drop_first:]
    stripped = []
    empty_stripped = []
    if not a.keep_digits:
        # An empty-normalized token is not a word of the text, and the reader emits them: bare numbers
        # ("13.", "6.", "122.") at ayah starts, and bare marks. Left in, such a token takes a partner
        # slot and steals the partner of a real word. This is the highest-value fix on the board because
        # it is the same bug three boxes hit independently: 114 boundary 2 ("14." at 23.50 stole إله),
        # 032, and 019 where eight of eleven refused boundaries came from bare numbers. The test is the
        # grader's own normalizer, so what counts as a word here is exactly what counts as a word in the
        # reference. Every dropped token is written into the output with its time and raw text.
        keep = []
        for w in heard:
            if G.norm(w['w']):
                keep.append(w)
            else:
                rec = {'w': w['w'].strip(), 's': w['s'], 'e': w['e']}
                (stripped if DIGITS.match(w['w'].strip()) else empty_stripped).append(rec)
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

    segs, runs, dur, rms = segments_and_runs(a.audio, stream=a.stream, want_rms=True)
    seg_of = assign(heard, segs)
    cov = coverage(segs, rms, heard)

    def anchor(j, bi, step):
        """the immediately adjacent expected word in direction step, if it has a partner.

        The fallback anchors on the word right next to the missing one, never further, and only inside
        the relevant ayah. The narrow anchor is what keeps the fallback from hiding a lost word: with a
        wider search the two-word negative control was rescued (dropping the last word of ayah 3 and the
        first word of ayah 4, both came back resolved-by-segment at 0.0 ms, which is a green gate over
        two words the read never heard). One lost word at an ayah edge still resolves; two in a row do
        not, and the row stays flagged.
        """
        k = j + step
        if step < 0 and k < first_of[bi - 1]:
            return None
        if step > 0:
            top = first_of[bi + 1] if bi + 1 < len(first_of) else len(exp)
            if k >= top:
                return None
        return k if k in pair else None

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
        si = seg_of[hi] if hi is not None else None
        sj = seg_of[hj] if hj is not None else None
        # RESOLVED BY SEGMENT. A word the read never gave a partner, whose boundary the envelope still
        # places unambiguously: anchor on the word immediately next to the missing one (inside its own
        # ayah) and keep the rest of the method unchanged, the midpoint of the single silence run
        # between the two segments. It resolves only when exactly one run lies between them; two runs,
        # or none, leave the row flagged exactly as before. Two guards keep it from hiding a lost word:
        # the anchor must be the adjacent word (never a further one), and it stands in for ONE missing
        # word, never two - if both sides of the boundary are unpaired the row stays flagged.
        if si is None or sj is None:
            both = (si is None and sj is None)
            if si is None:
                ja = None if both else anchor(li, bi, -1)
                if ja is not None:
                    si = seg_of[pair[ja]]
                    row['segment_anchor_last'] = {'expected': exp[ja], 'heard': heard[pair[ja]]['w'].strip(),
                                                  'segment': si, 'why': 'adjacent word stands in for the unpaired last word'}
            if sj is None:
                jb = None if both else anchor(ni, bi, +1)
                if jb is not None:
                    sj = seg_of[pair[jb]]
                    row['segment_anchor_first'] = {'expected': exp[jb], 'heard': heard[pair[jb]]['w'].strip(),
                                                   'segment': sj, 'why': 'adjacent word stands in for the unpaired first word'}
            if si is not None and sj is not None:
                row['resolved_by_segment'] = True
        if si is None or sj is None:
            row['status'] = 'unpaired: no heard word for one side'
            rows.append(row); continue
        row['last_word_heard'] = heard[hi]['w'].strip() if hi is not None else None
        row['first_word_heard'] = heard[hj]['w'].strip() if hj is not None else None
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
                row['status'] = 'resolved-by-segment' if row.get('resolved_by_segment') else 'cut'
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
           'dropped_heard_mid': dropped_mid,
           'coverage': cov,
           'silence': {'thr_rms': THR, 'minlen_s': MINLEN, 'runs': len(runs), 'segments': len(segs)},
           'tokens': {'expected': len(exp), 'heard': len(heard), 'paired': len(pair)},
           'merges': [{'heard': heard[i]['w'].strip(), 'expected': [exp[j] for j in idx]}
                      for i, idx in merges],
           'digits_stripped': stripped,
           'empty_stripped': empty_stripped,
           'rows': rows}
    if known:
        got = [r.get('cut_s') for r in rows]
        out['known'] = known
        out['delta_ms'] = [None if g is None else round((g - k) * 1000, 1) for g, k in zip(got, known)]
    json.dump(out, open(a.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    for r in rows:
        print('%-3d %-8s %-10s %s' % (r['boundary'], r['after_ayah'], r.get('cut_s', 'none'), r['status']))
    print('COVER %d speech segments >= %.1f s at thr %.3f, %d with no heard word'
          % (cov['segments_ge_min'], UNCOVERED_MIN, THR, len(cov['uncovered'])))
    for u in cov['uncovered']:
        print('COVER gap %.3f-%.3f s (%.3f s) peak rms %s no heard word'
              % (u['start_s'], u['end_s'], u['dur_s'], u['peak_rms']))
    if known:
        print('deltas ms:', out['delta_ms'])
        print('pass:', all(d == 0 for d in out['delta_ms']))


if __name__ == '__main__':
    main()
