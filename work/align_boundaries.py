#!/usr/bin/env python3
"""Ayah boundaries from a whole-file read plus the silence structure.

This is NOT the الفاتحة method. That one counted silence runs and the count happened to equal the
ayah count; counting does not transfer, because a murattal reader stops at waqf far more often than
at ayah ends (24 runs against about 7.7 ayahs in a 250 s slice of البقرة). Here the words identify
the boundary and the silence only places it.

Three steps, in this order, and each one's output is recorded:
  1. whole-file read of the source by the tree's fixed reader (readfile.py instrument)
  2. align the heard words to the Uthmani text, so every expected word has a heard partner
  3. place the boundary: the source is cut into speech segments by the build silence threshold, each
     word is assigned to the speech segment it overlaps most, and the boundary after ayah n is the
     midpoint of the silence run between the segment of ayah n's last word and the segment of ayah
     n+1's first word.

Step 3 does not use whisper's word edges as the boundary, because they are not silence-aware: in
الفاتحة the pause 12.692-13.704 lies inside the span whisper gives "الحمد" (12.56-14.60). The word
edges are only used to say which speech segment a word belongs to.

If both words fall in the same speech segment there is no pause between them: the seam is inside
voiced audio. That is reported, never guessed.

    python3 align_boundaries.py --surah 001 --read work/mainread_src/001001.json \
        --audio src/fatiha_full.mp3 --out work/bounds_001.json --known 13.198,19.160,...
"""
import argparse, json, subprocess, sys, difflib
import numpy as np
sys.path.insert(0, 'work/tools')
import grade_wf as G

SR, HOP, THR, MINLEN = 16000, 16, 0.003, 0.30
ISTI = ['أعوذ', 'بالله', 'من', 'الشيطان', 'الرجيم']


def segments_and_runs(path):
    """speech segments and the silence runs between them, same threshold as the build"""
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
            runs.append((s, i)); s = None
    if s is not None:
        runs.append((s, n))
    runs = [(a * HOP / SR, b * HOP / SR) for a, b in runs if (b - a) * HOP / SR >= MINLEN]
    dur = len(x) / SR
    segs, prev = [], 0.0
    for a, b in runs:
        if a > prev:
            segs.append((prev, a))
        prev = b
    if prev < dur:
        segs.append((prev, dur))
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
    h = [G.norm(w['w']) for w in heard]
    e = [G.norm(t) for t in exp]
    sm = difflib.SequenceMatcher(None, h, e, autojunk=False)
    pair = {}
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag in ('equal', 'replace'):
            for k in range(min(i2 - i1, j2 - j1)):
                pair[j1 + k] = i1 + k

    segs, runs, dur = segments_and_runs(a.audio)
    seg_of = assign(heard, segs)
    known = [float(x) for x in a.known.split(',') if x]

    rows = []
    for bi in range(1, len(first_of)):
        li, ni = first_of[bi] - 1, first_of[bi]
        hi, hj = pair.get(li), pair.get(ni)
        row = {'boundary': bi, 'after_ayah': ayahs[bi - 1], 'before_ayah': ayahs[bi],
               'last_word': exp[li], 'first_word': exp[ni]}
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
        row['status'] = 'unpaired: no heard word for the last ayah\'s last word'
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

    out = {'surah': s, 'ayahs': len(ayahs), 'audio_s': round(dur, 3),
           'instrument': read.get('instrument'), 'read': a.read, 'audio': a.audio,
           'dropped_heard_words': a.drop_first,
           'silence': {'thr_rms': THR, 'minlen_s': MINLEN, 'runs': len(runs), 'segments': len(segs)},
           'tokens': {'expected': len(exp), 'heard': len(heard), 'paired': len(pair)},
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
