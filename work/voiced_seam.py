#!/usr/bin/env python3
"""voiced_seam.py --surah NNN -- place the boundaries the published method flags, at the read's word edge.

The published method (work/align_boundaries.py) places a boundary at the midpoint of the silence run
between the segment carrying ayah n's last word and the segment carrying ayah n+1's first word. When
both words fall in one speech segment it reports "seam inside voiced audio" and refuses to place a cut.

Owner ruling of 7 December 2026, relayed by main: where there is no silence the boundary still falls
where one word ends and the next begins, and the read is the only instrument that says where that is.
So the cut is the read's word edge, recorded as a voiced cut with its evidence beside it.

This file does not touch align_boundaries.py. It reads its output table and fills in the rows it
flagged, only where the read gives one clean word transition:

  * both words have a heard token, and they are two different tokens, adjacent in the read
  * each heard token matches its expected word (difflib ratio >= 0.60 on the normalised form)
  * the two tokens share an edge (|end of the first - start of the second| <= 0.060 s)
  * no silence run of the build threshold lies inside the first token, and the edge is not more than
    0.150 s past such a run: a token stretched over a pause means the read is not locating the
    transition, it is swallowing it

Anything else stays flagged, with the reason written into the row. Nothing is guessed.
"""
import argparse, difflib, json, os, subprocess, sys
import numpy as np
sys.path.insert(0, 'work'); sys.path.insert(0, 'work/tools')
import grade_wf as G

SR, HOP, THR, MINLEN = 16000, 16, 0.003, 0.30
ISTI = ['أعوذ', 'بالله', 'من', 'الشيطان', 'الرجيم']


def load(p):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', p, '-ac', '1', '-ar', str(SR), '-f', 'f32le', '-'],
                       capture_output=True)
    return np.frombuffer(r.stdout, dtype=np.float32).astype(np.float64)


def runs_of(x):
    n = len(x) // HOP
    rms = np.sqrt((x[:n * HOP].reshape(n, HOP) ** 2).mean(axis=1))
    q = rms < THR
    out, s = [], None
    for i, v in enumerate(q):
        if v and s is None:
            s = i
        if not v and s is not None:
            out.append((s, i)); s = None
    if s is not None:
        out.append((s, n))
    return [(a * HOP / SR, b * HOP / SR, float(rms[a:b].max())) for a, b in out if (b - a) * HOP / SR >= MINLEN], rms


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--surah', required=True)
    a = ap.parse_args()
    s = a.surah.zfill(3)
    bpath = 'work/bounds_%s.json' % s
    b = json.load(open(bpath, encoding='utf-8'))
    if all(r.get('status') == 'cut' for r in b['rows']):
        print('%s: nothing flagged, nothing to place' % s)
        return 0
    read = json.load(open(b['read'], encoding='utf-8'))
    heard = read['words']
    ref = G.load_ref('work/tools/quran-uthmani.txt')
    ayahs = sorted(k for k in ref if k.startswith(s))
    exp, first_of = [], []
    for nm in ayahs:
        toks = [t for t in ref[nm].split() if G.norm(t)]
        if nm == s + '001':
            toks = ISTI + toks
        first_of.append(len(exp))
        exp += toks
    h = [G.norm(w['w']) for w in heard]
    e = [G.norm(t) for t in exp]
    sm = difflib.SequenceMatcher(None, h, e, autojunk=False)
    pair = {}
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag in ('equal', 'replace'):
            for k in range(min(i2 - i1, j2 - j1)):
                pair[j1 + k] = i1 + k

    x = load(b['audio'])
    R, rms = runs_of(x)
    dur = len(x) / SR
    changed = 0
    for r in b['rows']:
        st = str(r.get('status', ''))
        # FIX 7 Dec 2026: a row align_boundaries already placed - by words, by segments or by the
        # stepped threshold - is placed. Only an unplaced row is this file's business; before this,
        # 044 b10 was placed at 118.283 by the stepped threshold and then overwritten with the word
        # edge at 116.9, so the pause was found and then thrown away.
        if st == 'cut' or st.startswith('placed-at'):
            r.setdefault('cut_kind', 'silence')
            continue
        bi = r['boundary']
        li = first_of[bi] - 1 if bi < len(first_of) else len(exp) - 1
        ni = first_of[bi] if bi < len(first_of) else None
        ev = {'rule': "owner ruling 7 Dec 2026: no silence between the words, cut at the read's word edge"}
        if ni is None:
            r['status'] = 'flagged: last boundary has no next word'
            r['voiced_seam'] = ev
            continue
        hi, hj = pair.get(li), pair.get(ni)
        ev['expected'] = {'last': exp[li], 'first': exp[ni]}
        if hi is None or hj is None:
            r['status'] = 'flagged: unpaired, no heard word for %s' % ('the last word' if hi is None else 'the first word')
            ev['unpaired'] = {'last_expected': exp[li], 'first_expected': exp[ni]}
            r['voiced_seam'] = ev
            continue
        wl, wf = heard[hi], heard[hj]
        ev['heard'] = {'last': [wl['w'].strip(), wl['s'], wl['e']], 'first': [wf['w'].strip(), wf['s'], wf['e']]}
        ratio_l = difflib.SequenceMatcher(None, G.norm(wl['w']), G.norm(exp[li])).ratio()
        ratio_f = difflib.SequenceMatcher(None, G.norm(wf['w']), G.norm(exp[ni])).ratio()
        ev['match_ratio'] = {'last': round(ratio_l, 3), 'first': round(ratio_f, 3)}
        edge = round((wl['e'] + wf['s']) / 2, 3)
        ev['word_edge_s'] = edge
        seg = [round(wl['s'], 3), round(wf['e'], 3)]
        ev['segment_covered'] = seg
        # quietest 1 ms frame in the stretch the two words cover
        i0, i1 = int(wl['s'] * SR), int(wf['e'] * SR)
        if i1 > i0:
            k = int(np.argmin(rms[i0 // HOP:i1 // HOP]))
            q_s = (i0 // HOP + k) * HOP / SR
            ev['quietest_frame'] = {'at_s': round(q_s, 3), 'rms': round(float(rms[i0 // HOP + k]), 6),
                                    'from_edge_ms': round(abs(q_s - edge) * 1000, 1)}
        # FIX 7 Dec 2026. The run midpoint wins whenever the two words sit in two DIFFERENT speech
        # segments with exactly one build-threshold run between them; the word edge is only for the
        # case where no such run exists. Before this, 18 rows across 049-052 were cut at the edge
        # while a measured pause lay between two distinct segments, so the file ended in sound and
        # the boundary sat up to 0.74 s early. Evidence: work/voiced_seam_050_rows.json.
        segs_rec = r.get('segments') or [None, None]
        run_rec = r.get('run')
        if segs_rec[0] is not None and segs_rec[1] is not None and segs_rec[0] != segs_rec[1] and run_rec:
            r['status'] = 'cut'
            r['cut_kind'] = 'silence'
            r['cut_s'] = round((run_rec[0] + run_rec[1]) / 2, 3)
            r['placed_by'] = 'segment route: two distinct segments, exactly one run between them'
            ev['run_midpoint_s'] = r['cut_s']
            ev['run'] = run_rec
            ev['word_edge_s'] = edge
            r['voiced_seam'] = ev
            changed += 1
            print('%s boundary %d: run midpoint %.3f (segments %s, run %s, word edge %.3f)'
                  % (s, bi, r['cut_s'], segs_rec, run_rec, edge))
            continue
        # FIX 7 Dec 2026, second case. The read sometimes stretches the NEXT word back over the
        # inter-ayah pause, so both heard tokens share one edge inside a merged segment and the pause
        # sits inside the FIRST token's span. Then the boundary is that run's midpoint, not the edge:
        # 055 b69 was cut at the edge 618.640, inside sound (gate 30, last-200ms rms 0.308), while a
        # 0.92 s run 619.647-620.569 lay between the two words.
        segs_rec = r.get('segments') or [None, None]
        inner_first = [rr for rr in R if rr[0] > wl['e'] + 0.02 and rr[1] < wf['e'] - 0.02]
        if len(inner_first) == 1 and segs_rec[0] is not None and segs_rec[0] == segs_rec[1]:
            m = inner_first[0]
            r['status'] = 'cut'
            r['cut_kind'] = 'silence'
            r['cut_s'] = round((m[0] + m[1]) / 2, 3)
            r['placed_by'] = 'run inside the first heard token: the read stretched the next word back over the pause'
            ev['run'] = [round(m[0], 3), round(m[1], 3)]
            ev['run_midpoint_s'] = r['cut_s']
            r['voiced_seam'] = ev
            changed += 1
            print('%s boundary %d: run midpoint %.3f inside the first heard token (run %s, word edge %.3f)'
                  % (s, bi, r['cut_s'], ev['run'], edge))
            continue
        reason = None
        if hi == hj:
            reason = 'merged token: one heard token carries both words'
        elif hj != hi + 1:
            reason = 'heard tokens are not adjacent in the read'
        elif abs(wl['e'] - wf['s']) > 0.060:
            reason = 'the two tokens do not share an edge (%.3f s apart)' % abs(wl['e'] - wf['s'])
        elif ratio_l < 0.60 or ratio_f < 0.60:
            reason = 'a heard token does not match its expected word (ratio %.2f / %.2f)' % (ratio_l, ratio_f)
        else:
            inside = [rr for rr in R if rr[0] < wl['e'] - 0.02 and rr[1] > wl['s'] + 0.02]
            if inside:
                m = max(inside, key=lambda rr: rr[1] - rr[0])
                mid = (m[0] + m[1]) / 2
                ev['silence_run_inside_last_token'] = [round(m[0], 3), round(m[1], 3), round(m[1] - m[0], 3)]
                if abs(edge - mid) > 0.150:
                    reason = ('a silence run of %.3f s lies inside the last heard token and the edge is %.0f ms '
                              'past its midpoint: the token is stretched over the pause' % (m[1] - m[0], abs(edge - mid) * 1000))
        if reason:
            r['status'] = 'flagged: ' + reason
            r['voiced_seam'] = ev
            continue
        r['status'] = 'cut'
        r['cut_kind'] = 'voiced_word_edge'
        r['cut_s'] = edge
        r['voiced_seam'] = ev
        changed += 1
        print('%s boundary %d: voiced cut at %.3f (segment %s, quietest frame %s)' %
              (s, bi, edge, ev.get('segment_covered'), ev.get('quietest_frame')))
    json.dump(b, open(bpath, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    left = [r for r in b['rows'] if r.get('status') != 'cut']
    print('%s: placed %d voiced boundary(ies); %d still flagged' % (s, changed, len(left)))
    for r in left:
        print('  boundary %s: %s' % (r['boundary'], r['status']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
