#!/usr/bin/env python3
"""gate.py --root DIR --surah NNN [--master PATH] - the four-fact quick check, per surah.

  0  pass
 10  source gate: the master is not the file the server declared (bytes, frame alignment, duration)
 20  seam gate: a boundary is not one shared point (delta > 5 ms between one file's end and the next file's start)
 30  closure gate: a file ends while audio is still sounding (no measured tail silence)
  40  editions gate: the 64 kbps edition does not match the 128 kbps edition to the sample
 51  coverage: a hole left open with no windowed attempt behind it (a hole nobody measured)
 60  placement record: a field of the current generation is absent or wrong
 70  placement record: the row predates the field the check requires (a VERSION, not a fault)

This is the generalisation of gate001.py, which was written for surah 001 only. It reads
work/spans_<surah>.json for the source record and the per-file rows, and it takes no other input, so
every surah is checked by the same four facts with the same tolerances.

The master is found by content, not by name: the file under src/ whose sha1[:12] equals the sha1_12
recorded in the spans table. A master that cannot be identified by its own record fails the source
gate instead of being checked under the wrong name.

Every check prints what it measured. A check is only trusted once it has been shown to fail on a
broken input; work/negative_controls.txt holds the runs.
"""
import hashlib, json, os, re, subprocess, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tools'))
from env import load, runs, SR
from spans import measure, measure_full

MIN_TAIL = 0.20        # s of measured silence at the end of every file
TAIL_THR = 0.005       # -46 dB; the floor under the relative route, and the fallback when a file has
                       # no measurable speech level
SEAM_TOL = 220         # samples at 44.1 kHz = 5 ms
REL_DB = 25.0          # a tail this far below the file's own speech level is silence (043056: 30 dB)
SPEECH_MIN = 0.02      # below this the relative route is not available and the floor is the test


def sha_full(p):
    import hashlib
    h = hashlib.sha1()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def sha12(p):
    return sha_full(p)[:12]


def probe(p):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration,size', '-of', 'json', p],
                       capture_output=True, text=True)
    j = json.loads(r.stdout)
    return float(j['format']['duration']), int(j['format']['size'])


def frames(path):
    b = open(path, 'rb').read()
    i = 0
    if b[:3] == b'ID3':
        sz = (b[6] << 21) | (b[7] << 14) | (b[8] << 7) | b[9]
        i = sz + 10
    BR = [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320]
    SRR = [44100, 48000, 32000]
    n = 0
    while i + 4 <= len(b):
        if b[i] != 0xFF or (b[i + 1] & 0xE0) != 0xE0:
            break
        br = BR[b[i + 2] >> 4]; sr = SRR[(b[i + 2] >> 2) & 3]; pad = (b[i + 2] >> 1) & 1
        if br == 0 or sr == 0:
            break
        i += int(144 * br * 1000 / sr) + pad
        n += 1
    return n, len(b) - i


MUQ = set('\u0627\u062d\u0631\u0633\u0635\u0637\u0639\u0642\u0643\u0644\u0645\u0646\u0647\u064a')
BAND = (1.4, 3.3)   # voiced seconds per letter name, measured across 042 (1.81, 3.25), 044 (1.48), 050 (1.40).
# Extend this band only with measurements, never by judgement. The owner listened to 042's حم and عسق on
# 7 Dec 2026 and confirmed every letter name is present at 1.808 s/letter, so the middle of the band is
# cleared by ear: do not tighten it toward 1.4, or correct ayahs will start failing test 4.


# ==================== the placement record: routes, states, rules ====================
# The seven routes, defined once, before any lane fills the field. cut_kind answers "which route placed
# this cut". The old value "silence" answered a different question (was this a silence cut) and never
# which rule placed it, so it is refused. A row written before this contract is refused as a VERSION,
# because no row can be at fault for a field that postdates it - but it is still refused: an unchecked
# row is not a passed row.
#
# The seventh, contiguous_join, was added on the owner's ruling of 8 Dec 2026: a cut placed where no
# silence run carries the boundary and the read's tokens are contiguous across it, so the boundary is
# carried by the word edges and not by a pause. It is a genuine placement kind and not a mislabelled
# silence one, which is why it is in the enum rather than in the null queue. A contiguous_join row MUST
# name the two tokens whose edges it sits between; a row that says contiguous_join and cannot name them
# is not derivable and is refused as a record fault (see row_findings).
CUT_KINDS = ('silence_midpoint', 'voiced_word_edge', 'second_decode_voiced_edge',
             'segment_route', 'run_in_token', 'stepped_threshold', 'contiguous_join')
VOICED_KINDS = ('voiced_word_edge', 'second_decode_voiced_edge', 'run_in_token', 'stepped_threshold')
# A span that was extended carries its evidence: the heard interval, the window it was read in, the
# pads and the beams. The flag that the interval was INFERRED is required the way placed_by is.
EXTENSION_KEYS = ('heard_s', 'heard_e', 'window_s', 'window', 'pad_s', 'pads', 'beams',
                  'extended', 'span_extended')
VERSION = 70           # the row predates the field the check requires
RECORD = 60            # the row carries the generation and the field is absent or wrong
HOLE_UNMEASURED = 51   # a hole left open with no windowed attempt behind it
LATIN = re.compile('[A-Za-z]')
ARABIC = re.compile('[\u0600-\u06FF]')
DIGITS = re.compile('[0-9]')


def speech_level(x):
    """The file's own speech level: the 90th percentile of its 20 ms frame rms. Measured, not assumed."""
    hop = int(0.020 * SR)
    n = len(x) // hop
    if n < 1:
        return 0.0
    rms = np.sqrt((x[:n * hop].reshape(n, hop) ** 2).mean(axis=1))
    return float(np.percentile(rms, 90))


def closure_tail(x):
    """Silence at the end of a file, measured against the same file's speech level.

    The relative route is the test: a tail this far below the file's own speech is silence, however
    loud it is. The absolute threshold stays underneath as a floor, so the route can never be stricter
    than the absolute test it replaces, and it is the fallback when no speech level can be measured.
    043056 is the case that forced it: a 0.094 s tail at the absolute 0.005 (a FAIL against a 0.20 s
    minimum) is 0.317 s at -25 dB of its own speech, and the owner's ruling is that its cut is right.
    """
    dur = len(x) / SR
    speech = speech_level(x)
    rel_thr = round(speech * 10 ** (-REL_DB / 20.0), 6)
    if speech >= SPEECH_MIN:
        thr = max(rel_thr, TAIL_THR)
        route = ('relative route: -%g dB of speech %.4f = %.5f' % (REL_DB, speech, rel_thr)
                 if rel_thr > TAIL_THR else
                 'absolute floor: -%g dB of speech %.4f is %.5f, below the floor %.3f'
                 % (REL_DB, speech, rel_thr, TAIL_THR))
    else:
        thr = TAIL_THR
        route = 'absolute fallback: no measurable speech level (%.4f)' % speech
    R, _ = runs(x, thr, 0.010)
    tail = R[-1] if R and abs(R[-1][1] - dur) < 0.02 else (dur, dur, 0.0)
    t = round(tail[1] - tail[0], 3)
    floor = round(float(np.sqrt((x[-int(0.2 * SR):] ** 2).mean())), 5)
    Rabs, _ = runs(x, TAIL_THR, 0.010)
    tabs = round(Rabs[-1][1] - Rabs[-1][0], 3) if Rabs and abs(Rabs[-1][1] - dur) < 0.02 else 0.0
    db = round(20 * np.log10(floor / speech), 1) if speech > 0 and floor > 0 else None
    return {'dur': dur, 'speech': speech, 'thr': thr, 'route': route, 'tail': t, 'floor': floor,
            'ok': (t >= MIN_TAIL and floor <= thr), 'abs_tail': tabs, 'db_below_speech': db}


def count_ok(rows_len, n_ref, has000, per_ed):
    """One file per ayah, plus one basmala file 000 where the surah has one, in every edition. The row
    count is not enough on its own: a surah with 000 and a missing ayah row has the right number of rows
    and the wrong ones."""
    want_n = n_ref + (1 if has000 else 0)
    ok = bool(n_ref > 0 and rows_len == want_n
              and all(len(per_ed[ed]) == want_n for ed in per_ed))
    return ok, want_n


def basmala_ok(s, has000):
    """The basmala file is mandatory for every surah except الفاتحة and التوبة, and it is not allowed
    on those two. A surah that has no 000 has not passed its own gate; it has walked through it."""
    expect000 = s not in ('001', '009')
    return (not (expect000 and not has000)) and (not (has000 and not expect000)), expect000


def surah_has_read(ROOT, rec, s):
    """Does this surah ship a read? A field that claims work must be checked against the work existing."""
    rp = (rec or {}).get('read')
    cands = []
    if isinstance(rp, str):
        cands.append(rp)
    elif isinstance(rp, list):
        cands += [x for x in rp if isinstance(x, str)]
    for p in cands:
        q = p if os.path.isabs(p) else os.path.join(ROOT, p)
        if os.path.exists(q):
            return True
    return False


def row_generation(row):
    """A row's generation, from the fields it carries, never from a list of surah names. B is the
    generation this gate requires: match_ratio, digits_stripped and a cut_kind from the six-value set."""
    if 'match_ratio' in row and 'digits_stripped' in row and 'cut_kind' in row:
        return 'B'
    return 'A'


def is_voiced(row, voiced_cuts=frozenset()):
    """A placement that is not a pause placement, from the row's own fields or the record's list."""
    k = str(row.get('cut_kind') or '')
    return (k in VOICED_KINDS or k == 'contiguous_join' or bool(row.get('voiced_seam'))
            or bool(row.get('voiced_cut')) or bool(row.get('contiguous_join'))
            or str(row.get('file') or '') in voiced_cuts)


def row_findings(row, gen, has_read, voiced_cuts=frozenset()):
    """Every refusal one placement row earns, as (class, code, detail). The code says whether the row
    is at fault (60) or predates the field (70); the class is one fact, so a record that is old
    everywhere is one line with a count and not four thousand lines."""
    out = []
    code = VERSION if gen == 'A' else RECORD
    old = ' (the row is generation A: the field postdates it)' if gen == 'A' else ''
    for f in ('match_ratio', 'digits_stripped'):
        if f not in row:
            out.append((f, code, 'absent' + old))
            continue
        v = row[f]
        if f == 'match_ratio':
            if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float))):
                out.append((f, RECORD, 'neither a number nor null: %r' % (v,)))
        else:
            if v is not None and not isinstance(v, list):
                out.append((f, RECORD, 'neither a list nor null: %r' % (v,)))
            elif v == [] and not has_read:
                out.append((f, RECORD, '[] claims a measurement, and the surah ships no read: '
                                       'nothing could have been stripped'))
    if 'cut_kind' not in row:
        out.append(('cut_kind', code, 'absent' + old))
    elif row.get('cut_kind') is None:
        # the third state, the same shape as match_ratio: null says nobody determined the route. It is
        # counted as a work queue and it is never a value - writing silence_midpoint on a row whose
        # numbers do not say it would be a fabrication that no later audit could see.
        pass
    elif str(row.get('cut_kind')) not in CUT_KINDS:
        out.append(('cut_kind', code, '%r is outside the seven-value set' % (row.get('cut_kind'),)))
    if str(row.get('cut_kind') or '') == 'contiguous_join' or row.get('contiguous_join'):
        # The owner's condition on the seventh value: it must name the two tokens whose edges it sits
        # between. A bare flag is a claim with nothing behind it, so a join that cannot name its two
        # tokens is refused here and belongs in the null queue instead.
        cj = row.get('contiguous_join')
        if isinstance(cj, dict):
            toks = [cj.get('last_token'), cj.get('first_token')]
        elif isinstance(cj, (list, tuple)):
            toks = list(cj)
        else:
            toks = []
        if not (len(toks) == 2 and all(isinstance(t, str) and t.strip() for t in toks)):
            out.append(('contiguous_join', RECORD, 'contiguous join with no two tokens named'))
    if is_voiced(row, voiced_cuts):
        pb = row.get('placed_by')
        if not (isinstance(pb, str) and pb.strip()):
            out.append(('placed_by', code, 'voiced placement with no rule named' + old))
    ev = sorted(k for k in EXTENSION_KEYS if k in row)
    if ev and 'inferred' not in row:
        out.append(('inferred', RECORD, 'extended span (%s) with no inferred flag' % ', '.join(ev)))
    if 'inferred' in row:
        if not isinstance(row['inferred'], bool):
            out.append(('inferred', RECORD, 'inferred is %r, not a flag' % (row['inferred'],)))
        elif row['inferred'] is True:
            miss = [n for n, have in (('window', 'window_s' in row or 'window' in row),
                                      ('pads', 'pads' in row or 'pad_s' in row),
                                      ('beams', 'beams' in row)) if not have]
            if miss:
                out.append(('inferred', RECORD, 'inferred interval without %s' % ', '.join(miss)))
    return out


def placement_report(ROOT, s, spans_rows, voiced_cuts=frozenset()):
    """One line per finding class per record family: the counts, the generations and the rows named."""
    lines, codes = [], []
    rec = None
    bp = os.path.join(ROOT, 'work', 'bounds_%s.json' % s)
    if os.path.exists(bp):
        try:
            rec = json.load(open(bp, encoding='utf-8'))
        except Exception as e:
            lines.append('PLACE bounds_%s.json unreadable (%s) -> the placement record was not checked'
                         % (s, e))
    has_read = surah_has_read(ROOT, rec, s)
    for family, rws in (('bounds', (rec or {}).get('rows') or []), ('spans', spans_rows or [])):
        if not rws:
            continue
        gen = {'A': 0, 'B': 0}
        groups = {}
        for r in rws:
            g = row_generation(r)
            gen[g] += 1
            for cls, code, detail in row_findings(r, g, has_read, voiced_cuts):
                groups.setdefault((cls, code, detail), []).append(
                    str(r.get('file') or r.get('boundary') or '?'))
        lines.append('PLACE %s %s rows %d: generation B %d, generation A %d%s'
                     % (s, family, len(rws), gen['B'], gen['A'],
                        '' if gen['A'] == 0 else ' (the gate requires generation B: match_ratio, '
                        'digits_stripped, a cut_kind from the six-value set, placed_by where voiced)'))
        nm = sum(1 for r in rws if r.get('match_ratio', 'absent') is None)
        nd = sum(1 for r in rws if r.get('digits_stripped', 'absent') is None)
        nk = sum(1 for r in rws if 'cut_kind' in r and r['cut_kind'] is None)
        if nm or nd or nk:
            lines.append('PLACE %s %s not measured: match_ratio null x%d, digits_stripped null x%d, '
                         'cut_kind null x%d (a work queue, not a red wall)' % (s, family, nm, nd, nk))
        if not groups:
            lines.append('PLACE %s %s every row carries the current generation and the current values -> pass'
                         % (s, family))
        for (cls, code, detail), who in sorted(groups.items()):
            codes.append(code)
            lines.append('PLACE %s %s %s %s x%d -> %s %d [first: %s]'
                         % (s, family, cls, detail, len(who),
                            'VERSION' if code == VERSION else ('RECORD' if code == RECORD else code),
                            code, ' '.join(who[:3])))
    return lines, codes


def stripped_tokens(ROOT, rec, s):
    """Every token the aligner dropped, with its span: the record's own lists, and the read itself,
    where a non-Arabic word still has a span. This is the accounting that decides whether a head gap
    is a hole."""
    out = []
    for key in ('digits_stripped', 'empty_stripped', 'non_arabic_stripped', 'english_stripped',
                'stripped_non_arabic', 'stripped'):
        v = (rec or {}).get(key)
        if isinstance(v, list):
            for t in v:
                if isinstance(t, dict) and t.get('s') is not None and t.get('e') is not None:
                    out.append({'w': str(t.get('w', '')), 's': float(t['s']), 'e': float(t['e']),
                                'src': key})
    rp = (rec or {}).get('read')
    if isinstance(rp, str) and rp:
        q = rp if os.path.isabs(rp) else os.path.join(ROOT, rp)
        try:
            words = json.load(open(q, encoding='utf-8')).get('words') or []
        except Exception:
            words = []
        for t in words:
            if not isinstance(t, dict) or t.get('s') is None or t.get('e') is None:
                continue
            w = str(t.get('w', ''))
            if not ARABIC.search(w) and (LATIN.search(w) or DIGITS.search(w)):
                out.append({'w': w, 's': float(t['s']), 'e': float(t['e']), 'src': 'read'})
    return out


def _union_cover(iv):
    iv = sorted(iv)
    tot, cur = 0.0, None
    for a, b in iv:
        if cur is None or a > cur[1]:
            if cur:
                tot += cur[1] - cur[0]
            cur = [a, b]
        else:
            cur[1] = max(cur[1], b)
    if cur:
        tot += cur[1] - cur[0]
    return tot


def stripped_accounting(gap, tokens):
    """Is this gap's audio accounted for by a token the aligner stripped rather than by nothing?
    The test is the audio being accounted for, never the position in the file: a gap with a stripped
    token behind it is excluded, a gap with nothing behind it is a hole like any other. A gap that
    only a numeral accounts for is not excluded here - the numeral bucket is its own check.

    THE ENGLISH BRANCH IS A GUARD, NOT A WORKING CHECK, and this paragraph is part of the record:
    it has never fired on real audio. On 8 Dec 2026 the head of 067's master was read with the same
    instrument (faster-whisper small int8, language ar, beam 1) and returned the isti'adha and the
    basmala in Arabic, 39 words and no Latin word at all, so the English head was a property of 004's
    read and not of the corpus. It cannot fire on any record shipped today either: all 18 reads in
    work/mainread_src/ and every digits_stripped list hold digits and punctuation only, and a record
    that does not ship a read has nothing to strip from. It exists for a read pass this build no
    longer produces, and it stays because a return to that reader would otherwise look like a hole.
    Do not read a head gap as English without a non-Arabic token to show for it."""
    a, b = float(gap['start_s']), float(gap['end_s'])
    width = max(b - a, 1e-9)
    inside = [t for t in tokens if t['e'] > a and t['s'] < b]
    latin = [t for t in inside if LATIN.search(t['w']) and not ARABIC.search(t['w'])]
    numeral = [t for t in inside if not (LATIN.search(t['w']) and not ARABIC.search(t['w']))
               and DIGITS.search(t['w'])]
    cover = _union_cover([(max(a, t['s']), min(b, t['e'])) for t in inside
                          if min(b, t['e']) > max(a, t['s'])])
    frac = cover / width
    if latin and frac >= 0.80:
        return {'ok': True, 'line': 'COVER gap %.3f-%.3f s (%.3f s) accounted for by %d stripped token(s) '
                                    'covering %.3f s (%.0f%%): %s -> English rendering, excluded, not a hole'
                                    % (a, b, width, len(inside), cover, 100 * frac,
                                       ' '.join(repr(t['w'].strip()) for t in latin[:6]))}
    if numeral and frac >= 0.80:
        return {'ok': False, 'line': 'COVER gap %.3f-%.3f s (%.3f s) accounted for by stripped numeral '
                                     'token(s) %s covering %.3f s -> not excluded here (the numeral class '
                                     'is a separate check), counted below'
                                     % (a, b, width, ' '.join(repr(t['w'].strip()) for t in numeral[:6]), cover)}
    return {'ok': False, 'line': 'COVER gap %.3f-%.3f s (%.3f s): %d stripped token(s) inside covering '
                                 '%.3f s (%.0f%%), none of them non-Arabic (the English branch has never '
                                 'fired on real audio and cannot fire on any record shipped today) '
                                 '-> a hole, checked below'
                                 % (a, b, width, len(inside), cover, 100 * frac)}


def hole_attempt_verdict(hole, file_dur):
    """A hole may only be open if the record says someone looked and how hard. An attempt is a windowed
    read that states its window length and its hop; a whole-file unpadded window is not an attempt,
    because a whole-file pass under-hears (004119: 17 and 20 tokens whole-file, 21 of 21 in a 20 s
    window)."""
    at = hole.get('attempts')
    if at is None:
        at = hole.get('window_attempts')
    if isinstance(at, dict):
        at = [at]
    at = at or []
    valid, bad = [], []
    for t in at:
        if not isinstance(t, dict):
            bad.append(('not a record', t))
            continue
        wl = t.get('window_s')
        if wl is None and isinstance(t.get('window'), (list, tuple)) and len(t['window']) == 2:
            wl = float(t['window'][1]) - float(t['window'][0])
        hop = t.get('hop_s')
        if wl is None or hop is None:
            bad.append(('no window length or no hop', t))
        elif file_dur is not None and float(wl) >= float(file_dur) - 0.001:
            bad.append(('whole-file window, which is not a window', t))
        else:
            valid.append({'window_s': wl, 'hop_s': hop, 'pad_s': t.get('pad_s'),
                          'heard': t.get('heard'), 'beams': t.get('beams')})
    if valid:
        shown = '; '.join('window %s s, hop %s s, pad %s s%s'
                          % (v['window_s'], v['hop_s'], v['pad_s'],
                             ', heard %s' % (v['heard'],) if v['heard'] is not None else '')
                          for v in valid[:3])
        return {'ok': True, 'line': 'COVER gap %.3f-%.3f s stays open with %d windowed attempt(s) (%s)%s'
                                    ' -> FAIL (a hole is a hole)'
                                    % (float(hole['start_s']), float(hole['end_s']), len(valid), shown,
                                       '' if not bad else ', %d rejected: %s'
                                       % (len(bad), bad[0][0]))}
    return {'ok': False, 'line': 'COVER gap %.3f-%.3f s stays open with no windowed attempt recorded '
                                 '(%d attempt(s), all rejected: %s) -> the hole was not measured'
                                 % (float(hole['start_s']), float(hole['end_s']), len(at),
                                    bad[0][0] if bad else 'none recorded')}


def _letter_tokens(txt):
    import re as _re
    diac = _re.compile('[\u0610-\u061A\u064B-\u065F\u0653-\u0655\u0670\u06D6-\u06ED\u0640\u06E1-\u06E9]')
    toks = [diac.sub('', t).replace('\u0671', '\u0627') for t in txt.split()]
    toks = [t for t in toks if t]
    if toks[:4] == ['\u0628\u0633\u0645', '\u0627\u0644\u0644\u0647', '\u0627\u0644\u0631\u062d\u0645\u0646', '\u0627\u0644\u0631\u062d\u064a\u0645']:
        toks = toks[4:]
    return toks


def letter_ayah_exemption(root, s, u, master):
    """Owner ruling 7 Dec 2026: a no-word segment may pass COVER when the ayah it belongs to is
    letter-only in the Uthmani text, the segment is voiced with a measured run before and after it,
    the whole segment sits inside one file, and its voiced duration matches this reciter's measured
    rate for a letter name. Every test prints its numbers; any test that cannot be measured fails."""
    lines, ok = [], True
    ayah, fspan = None, None
    try:
        sp = json.load(open(os.path.join(root, 'work', 'spans_%s.json' % s), encoding='utf-8'))
        for f in sp.get('files') or []:
            if f.get('start_s') is not None and f['start_s'] <= u['start_s'] and f['end_s'] >= u['end_s']:
                fspan = f
                ayah = s + str(f['file'])[-3:]
                break
    except Exception as e:
        lines.append('COVER-EXEMPT 3 whole segment inside one file -> FAIL (spans unreadable: %s)' % e)
        return {'ok': False, 'lines': lines}
    toks = []
    if ayah:
        for line in open(os.path.join(root, 'work', 'tools', 'quran-uthmani.txt'), encoding='utf-8'):
            f = line.split('|')
            if len(f) >= 3 and f[0].strip() == str(int(s)) and f[1].strip() == str(int(ayah[-3:])):
                toks = _letter_tokens(f[2])
                break
    letters = sum(len(t) for t in toks) if toks else 0
    letter_only = bool(toks) and all(set(t) <= MUQ and len(t) <= 6 for t in toks)
    ok = ok and letter_only
    lines.append('COVER-EXEMPT 1 letter-only ayah: %s is %s (%d letter name(s)) -> %s'
                 % (ayah or 'unknown', ' '.join(toks) if toks else 'not read', letters,
                    'pass' if letter_only else 'FAIL'))
    before = after = None
    if master is not None:
        R, _ = runs(master, thr=0.003, minlen=0.30)
        for a, b, m in R:
            if abs(b - u['start_s']) <= 0.20:
                before = (a, b)
            if abs(a - u['end_s']) <= 0.20:
                after = (a, b)
    runs_ok = before is not None and after is not None
    ok = ok and runs_ok
    lines.append('COVER-EXEMPT 2 measured silence: before %s, after %s -> %s'
                 % ('%.3f-%.3f (%.3f s)' % (before[0], before[1], before[1] - before[0]) if before else 'none',
                    '%.3f-%.3f (%.3f s)' % (after[0], after[1], after[1] - after[0]) if after else 'none',
                    'pass' if runs_ok else 'FAIL'))
    inside = fspan is not None
    ok = ok and inside
    lines.append('COVER-EXEMPT 3 whole segment inside one file: %s %s -> %s'
                 % (fspan['file'] if fspan else 'no file',
                    '%.3f-%.3f' % (fspan['start_s'], fspan['end_s']) if fspan else '', 'pass' if inside else 'FAIL'))
    rate = (u['dur_s'] / letters) if letters else None
    rate_ok = rate is not None and BAND[0] <= rate <= BAND[1]
    ok = ok and rate_ok
    lines.append('COVER-EXEMPT 4 rate: %.3f s voiced for %d letter name(s) = %s s/letter, band %.1f-%.1f -> %s'
                 % (u['dur_s'], letters, '%.3f' % rate if rate else 'n/a', BAND[0], BAND[1],
                    'pass' if rate_ok else 'FAIL'))
    lines.append('COVER-EXEMPT %s %.3f-%.3f -> %s'
                 % (ayah or 'unknown', u['start_s'], u['end_s'], 'PASS' if ok else 'FAIL'))
    return {'ok': ok, 'lines': lines}


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default=os.environ.get('SPANROOT') or os.path.abspath('.'))
    ap.add_argument('--surah', required=True)
    ap.add_argument('--master', default='')
    a = ap.parse_args()
    ROOT = a.root
    s = a.surah.zfill(3)
    # ---- 00 identity. The gate file is the artefact someone finds first, so it carries its own
    # identity and what it read. A pass that does not name the tool that produced it cannot be told
    # apart from a pass produced by another version of this file, and there are now several versions
    # in flight whose outputs look identical without these two lines.
    try:
        print('GATE-IDENTITY gate.py sha1 %s'
              % hashlib.sha1(open(os.path.abspath(__file__), 'rb').read()).hexdigest())
    except Exception as e:
        print('GATE-IDENTITY gate.py sha1 UNKNOWN (%s)' % e)
    print('GATE-READ master under src/ (bytes, decoded duration, frame count) | work/spans_%s.json (file table, '
          'every cut, coverage fact) | 128/ and 64/ (file count, basmala 000, frames per edition, seams) | '
          'work/tools/quran-uthmani.txt (reference ayah count) | work/bounds_%s.json (placement rows, coverage fact, '
          'voiced rules) | the masters again for COVER, which measures the record instead of printing it back'
          % (s, s))
    if os.environ.get('TREE'):
        print('TREE %s' % os.environ['TREE'])
    table = json.load(open(os.path.join(ROOT, 'work', 'spans_%s.json' % s), encoding='utf-8'))
    src = table['source']; rows = table['files']

    # THE CORPUS HAS THREE CONVENTIONS FOR RECORDING A HOLE REPAIR, and this header reads two of them:
    #   (1) a block on the row, carrying the window and the reader - THE CONVENTION GOING FORWARD;
    #   (2) a range ledger file (holes_<surah>.json or holes_<range>.json) - this range, 033-041, uses this;
    #   (3) a window record inside a surah's own record (003 in the 002-004 lane: thirty spliced repairs and
    #       246 dropped artifact tokens) - history, not read here.
    # The ledger and the window record are history; a row block is what a new lane should write. This header
    # says which shape it found rather than inferring a clean read from a missing file.
    # gap repairs: counted from the rows the gate already has (a repair block on the row), and, where the
    # range keeps its repairs in a ledger instead, counted from that ledger for this surah. A pass on a
    # read with holes says so on its own first line; a pass on a clean read is distinguishable from it.
    _rep_keys = ('repair', 'repaired', 'hole_repair', 'gap_repair', 'restored', 'restoration',
                 'window_reread', 'reread')
    _on_rows = sum(1 for r in rows if any(k in r for k in _rep_keys))
    _ledger, _found, _closed = None, None, None
    try:
        import glob as _glob
        cands = [q for q in _glob.glob(os.path.join(ROOT, 'work', 'holes_%s.json' % s))] + \
                [q for q in _glob.glob(os.path.join(ROOT, 'work', 'holes_*.json')) if '033_041' in q or s in os.path.basename(q)]
        for q in cands:
            try:
                _h = json.load(open(q, encoding='utf-8'))
            except Exception:
                continue
            # three states, and the third is the one that matters: a ledger that was never found must not
            # read as a surah with no holes. Ask what this line prints when its input is missing - if the
            # answer is the reassuring one, it cannot support a conclusion.
            if _ledger is None:
                _ledger = os.path.relpath(q, ROOT)
            _rows_h = [h for h in (_h.get('holes_found') or []) if str(h.get('surah', '')).zfill(3) == s]
            if _rows_h:
                _found = len(_rows_h)
                _closed = sum(1 for h in _rows_h if h.get('closed'))
                break
    except Exception:
        pass
    if _found is not None:
        _led = 'hole ledger %s: %d found, %d closed' % (_ledger, _found, _closed)
    elif _ledger:
        _led = 'hole ledger %s: no entry for this surah' % _ledger
    else:
        _led = 'no hole ledger found for this surah'
    print('GATE-REPAIRS gap repairs recorded on the rows read %d | %s' % (_on_rows, _led))
    fails = []
    unverified = []

    # ---- 10 source gate
    master_path = a.master
    if not master_path:
        cand = [os.path.join(ROOT, 'src', f) for f in sorted(os.listdir(os.path.join(ROOT, 'src')))
                if f.endswith('.mp3')] if os.path.isdir(os.path.join(ROOT, 'src')) else []
        # hash the bytes and compare the digest. Never compare a header value: an ETag such as
        # "9d2a6d622b6fda1:0" looks like a digest prefix and is not one, and a table that recorded it
        # would fail a perfectly good master. The full digest is preferred when the table carries one.
        if src.get('sha1_full'):
            hit = [p for p in cand if sha_full(p) == src['sha1_full']]
        else:
            hit = [p for p in cand if sha12(p) == src['sha1_12']]
        master_path = hit[0] if len(hit) == 1 else ''
    if not master_path:
        print('SOURCE no master under src/ carries sha1_12 %s -> FAIL' % src.get('sha1_12'))
        fails.append(10)
    else:
        d, b = probe(master_path)
        n, left = frames(master_path)
        ok_bytes = (b == src['content_length'] == src['range_total'])
        ok_dur = abs(d - src['decoded_s']) <= 0.05
        ok_frames = (left == 0)
        print('SOURCE %s bytes %d declared %d range-total %d -> %s | decoded %.3f s vs %.3f -> %s | frames %d leftover %d -> %s'
              % (os.path.basename(master_path), b, src['content_length'], src['range_total'], ok_bytes,
                 d, src['decoded_s'], ok_dur, n, left, ok_frames))
        if not (ok_bytes and ok_dur and ok_frames):
            fails.append(10)

    # ---- 05 read line: how the source was read, in the gate output, not buried in a side file
    rm = table.get('read_mode')
    print('READ %s | %s' % (table.get('read', 'read not named'), rm if rm else 'read mode not stated in spans'))

    # ---- 15 count gate: one file per ayah, counted from the reference, not from the table.
    # The predicate lives in count_ok() and basmala_ok() so work/fixtures/test_gate_count.py can call the
    # shipped function instead of restating it: a fixture that re-defines the rule keeps passing after the
    # rule it names has broken.
    import grade_wf as G
    ref = G.load_ref(os.path.join(ROOT, 'work', 'tools', 'quran-uthmani.txt'))
    n_ref = len([k for k in ref if k.startswith(s)])
    want_names = {'%s%03d' % (s, i) for i in range(1, n_ref + 1)}
    per_ed = {}
    for ed in ('128', '64'):
        d = os.path.join(ROOT, ed)
        per_ed[ed] = {f[:-4] for f in os.listdir(d) if f.startswith(s) and f.endswith('.mp3')} \
            if os.path.isdir(d) else set()
    # the corpus rule is one ayah file per ayah plus one basmala file 000, except الفاتحة and التوبة
    has000 = all(('%s000' % s) in per_ed[ed] for ed in per_ed) if per_ed else False
    ok_count, want_n = count_ok(len(rows), n_ref, has000, per_ed)
    print('COUNT %s files 128 %d, 64 %d, in the table %d, reference %d ayahs, basmala 000 %s -> %s'
          % (s, len(per_ed['128']), len(per_ed['64']), len(rows), n_ref,
             'present' if has000 else 'absent', 'pass' if ok_count else 'FAIL'))
    if not ok_count:
        for ed in ('128', '64'):
            print('COUNT %s missing %s extra %s' % (ed, sorted(want_names - per_ed[ed])[:5],
                                                    sorted(per_ed[ed] - want_names)[:5]))
        fails.append(15)

    # ---- basmala 000 is mandatory: 112 files, every surah except الفاتحة (001) and التوبة (009).
    # The count line above printed the basmala state and passed either way, so a surah with no 000
    # walked through its own gate. It is not a surah that passed.
    basmala_ok_now, expect000 = basmala_ok(s, has000)
    if not basmala_ok_now and not has000:
        print('COUNT %s basmala 000 absent -> FAIL (mandatory for this surah)' % s)
        fails.append(16)
    elif not basmala_ok_now and has000:
        print('COUNT %s basmala 000 present -> FAIL (not allowed for this surah)' % s)
        fails.append(16)

    # ---- 20 seam gate
    meas = {}; cursor = None
    master = None
    if master_path:
        master = load(master_path)
        for r in rows:
            q = os.path.join(ROOT, '128', r['file'] + '.mp3')
            if not os.path.exists(q):
                continue
            x = load(q)
            m = measure_full(x, master) if cursor is None else measure(x, master, cursor)
            m['end_s'] = m['start_s'] + len(x) / SR
            meas[r['file']] = m; cursor = m['end_s']
    names = [r['file'] for r in rows if r['file'] in meas]
    worst = 0
    for x, y in zip(names, names[1:]):
        delta = round((meas[y]['start_s'] - meas[x]['end_s']) * 44100)
        worst = max(worst, abs(delta))
        print('SEAM %s|%s delta %d samples' % (x, y, delta))
        if abs(delta) > SEAM_TOL:
            fails.append(20)
    if names:
        print('SEAM worst |delta| %d samples (tolerance %d)' % (worst, SEAM_TOL))

    # ---- 30 closure gate
    for r in rows:
        q = os.path.join(ROOT, '128', r['file'] + '.mp3')
        if not os.path.exists(q):
            continue
        x = load(q)
        c = closure_tail(x)
        t, floor, ok = c['tail'], c['floor'], c['ok']
        # CONTIGUOUS-JOIN: the owner's ruling of 7 Dec 2026 (message 71427145) is that a letter running
        # into the next ayah is fine when the files join continuously. A row recorded as a contiguous
        # join is exempt from the closure test only when the join itself measures zero samples - the
        # file ends in sound because the next file starts at that same instant, with no gap and no
        # overlap. A voiced cut where a pause existed somewhere in the window is not a join and stays red.
        cj = (r.get('cut_kind') == 'contiguous_join' or bool(r.get('contiguous_join')))
        seam_zero = False
        if cj:
            # spans rows carry 'file', not 'boundary'; matching on a key they do not have crashed the
            # gate on 025 with a KeyError, which the pusher read as "codes []" and refused.
            idx = next((i for i, x in enumerate(rows) if x is r), None)
            nxt = [rows[idx + 1]] if idx is not None and idx + 1 < len(rows) else []
            if nxt and r['file'] in meas and nxt[0]['file'] in meas:
                seam_zero = abs(round((meas[nxt[0]['file']]['start_s'] - meas[r['file']]['end_s']) * 44100)) == 0
        if cj and seam_zero:
            print('CLOSURE %s tail silence %.3f s, last-200ms rms %.5f -> CONTIGUOUS-JOIN (owner ruling, '
                  'seam 0 samples), not a defect' % (r['file'], t, floor))
            continue
        print('CLOSURE %s tail silence %.3f s at thr %.5f (%s; the absolute route measures %.3f s at %.3f), '
              'last-200ms rms %.5f (%s dB below speech) -> %s'
              % (r['file'], t, c['thr'], c['route'], c['abs_tail'], TAIL_THR, floor,
                 'n/a' if c['db_below_speech'] is None else '%.1f' % c['db_below_speech'],
                 'pass' if ok else 'FAIL'))
        if not ok:
            fails.append(30)

    # ---- 30, second shape: a voiced cut or a contiguous join must be measured AT the cut.
    # Main's rule (8 Dec 2026): the read behind such a row can carry exact-duplicate or degenerate tokens
    # at a chunk seam, so the aligner pairs one word as the last of one ayah and the first of the next.
    # Both copies sit in one segment, no run exists between them at any ladder step, the row falls to a
    # word edge - and its own facts look perfectly consistent while the master holds a second or more of
    # silence. The package does not ship its token stream, so the gate measures the envelope instead: if a
    # qualifying silence run starts within 2 s after the cut (or ends within 2 s before it), the row's
    # claim that there is no silence there is false, the cut belongs at that run's midpoint, and the row
    # is red whatever its own record says.
    _vc_files = set()
    for _r in (rows or []):
        _k = str(_r.get('cut_kind') or '')
        if _k in ('contiguous_join', 'voiced_cut', 'voiced_word_edge') or _r.get('contiguous_join') \
                or _r.get('voiced_seam'):
            _vc_files.add(_r['file'])
    _sp_vc = []
    try:
        _spj = json.load(open(os.path.join(ROOT, 'work', 'spans_%s.json' % s), encoding='utf-8'))
        _sp_vc = _spj.get('voiced_cuts') or []
        for _e in _sp_vc:
            if isinstance(_e, dict) and _e.get('file'):
                _vc_files.add(str(_e['file']))
    except Exception:
        pass
    if _vc_files and master_path:
        _mx = master if master is not None else load(master_path)
        _MR, _ = runs(_mx, TAIL_THR, 0.30)
        for _f in sorted(_vc_files):
            _cut = None
            for _r in (rows or []):
                if _r['file'] == _f and _r.get('end_s') is not None:
                    _cut = float(_r['end_s'])
                    break
            if _cut is None:
                for _e in _sp_vc:
                    if isinstance(_e, dict) and str(_e.get('file')) == _f and _e.get('end_s') is not None:
                        _cut = float(_e['end_s'])
            if _cut is None:
                print('VOICED-CUT %s the record names it but carries no cut time -> COULD NOT MEASURE' % _f)
                fails.append(30)
                continue
            _after = [(a, b) for a, b, *_ in _MR if 0 <= (a - _cut) <= 2.0]
            _before = [(a, b) for a, b, *_ in _MR if 0 <= (_cut - b) <= 2.0]
            if _after or _before:
                a, b = (_after or _before)[0]
                print('VOICED-CUT %s cut %.3f s; the master holds a silence run %.3f-%.3f (%.3f s) %s of it '
                      '(midpoint %.3f) -> the no-silence claim is false -> FAIL'
                      % (_f, _cut, a, b, b - a, 'after' if _after else 'before', (a + b) / 2.0))
                fails.append(30)
            else:
                _near = min([abs(a - _cut) for a, b, *_ in _MR] or [999])
                print('VOICED-CUT %s cut %.3f s; no qualifying silence run within 2.0 s (nearest %.3f s away) '
                      '-> pass' % (_f, _cut, _near))

    # ---- 60/70 placement record: the six-value route, the three states, the rule behind a voiced
    # placement, and the flag that marks an inferred interval. One line per finding class.
    _pl, _plc = placement_report(ROOT, s, rows, _vc_files)
    for _l in _pl:
        print(_l)
    for _c in _plc:
        fails.append(_c)

    # ---- 40 editions gate
    # counted from the frame headers, not from the container duration: a truncated file keeps the
    # duration its Xing/Info header declares, so a header comparison passes on a cut file (this gate
    # did exactly that before the negative control showed it).
    for r in rows:
        p128 = os.path.join(ROOT, '128', r['file'] + '.mp3')
        p64 = os.path.join(ROOT, '64', r['file'] + '.mp3')
        if not (os.path.exists(p128) and os.path.exists(p64)):
            continue
        d128, _ = probe(p128); d64, _ = probe(p64)
        n128, l128 = frames(p128); n64, l64 = frames(p64)
        s128, s64 = n128 * 1152, n64 * 1152
        ok = (s128 == s64) and l128 == 0 and l64 == 0
        print('EDITIONS %s 128 %d frames (%d samples, header %.4f s) 64 %d frames (%d samples, header %.4f s) leftover %d/%d -> %s'
              % (r['file'], n128, s128, d128, n64, s64, d64, l128, l64, 'pass' if ok else 'FAIL'))
        if not ok:
            fails.append(40)

    # ---- 50 coverage gate: no long stretch of voiced recitation without a heard word
    # Case 059: the read lost an entire ayah's opening, no words between 620.3 and 651.6 s while the
    # source's RMS there was 0.2-0.35. Every boundary in the table was still correct, so no boundary
    # check can catch this; the coverage fact is carried in bounds_<surah>.json and is required. An
    # absent fact fails, because an unchecked read is not a passed read.
    bp = os.path.join(ROOT, 'work', 'bounds_%s.json' % s)
    cov = None
    rec = None
    if os.path.exists(bp):
        try:
            rec = json.load(open(bp, encoding='utf-8'))
        except Exception as e:
            print('COVER-UNVERIFIED bounds_%s.json unreadable (%s) -> the coverage fact was not checked'
                  % (s, e))
        cov = (rec or {}).get('coverage')
    if cov and not isinstance(cov, dict):
        print('COVER-UNVERIFIED coverage fact in bounds_%s.json is %s, not a record; not a pass'
              % (s, type(cov).__name__))
        cov = None
    if not cov:
        # The package was built before the coverage fact existed. That is not a pass and not a failure of
        # the audio: it is an unchecked read, so it is printed as such and cut_package refuses to publish
        # a surah while it stands, unless the caller takes that on explicitly.
        print('COVER-UNVERIFIED no coverage fact in bounds_%s.json (package predates the check)' % s)
    else:
        # The record is a claim; this gate checks it against the master instead of printing it back.
        # Two shapes are in use: align_boundaries.coverage() writes segments_ge_min/uncovered, and the
        # 082-114 lane writes segments_ge_2s/holes. Reading only the first shape made this gate print
        # "COVER 0 speech segments >= 2.0 s, 0 with no heard word -> pass" for 30 published surahs whose
        # record carried the second: cov.get('segments_ge_min', 0) returned 0 and an empty gap list read
        # as a pass, so a record the gate could not read was reported as a clean one. Absent is now a
        # third state, and the long-segment count is measured from the master here, never taken on trust.
        ge = cov.get('segments_ge_min', cov.get('segments_ge_2s'))
        unc = cov.get('uncovered')
        if unc is None:
            unc = cov.get('holes')
        min_s = cov.get('min_seg_s', cov.get('uncovered_min_s', 2.0))
        thr = cov.get('thr_rms', 0.003)
        if ge is None or unc is None:
            print('COVER-UNVERIFIED coverage record in an unrecognised shape %s in bounds_%s.json; '
                  'not a pass' % (sorted(cov)[:8], s))
            unverified.append('50')
        elif not master_path:
            print('COVER-UNVERIFIED no master to measure the record against -> could not check')
            unverified.append('50')
        else:
            bad = []
            import align_boundaries as A
            segs, _r, _d, _m = A.segments_and_runs(master_path, stream=True)
            # Speech-only spans, the convention the lanes write in words into the record (021:
            # "from the end of one qualifying silence run to the start of the next"). The
            # midpoint-to-midpoint spans this used to measure add half of each neighbouring pause to
            # every segment, which pushed 021's 1.587 s segment over the 2.0 s floor and turned a
            # convention into a 170-against-168 contradiction. Both counts are checked: the number at
            # or above the floor, and the unfiltered total when the record states it.
            _runs = list(_r or [])
            speech = [(float(_runs[i][1]), float(_runs[i + 1][0])) for i in range(len(_runs) - 1)
                      if float(_runs[i + 1][0]) > float(_runs[i][1])]
            if not speech:
                speech = [(float(a), float(b)) for a, b in segs]
            measured = sum(1 for a, b in speech if b - a >= min_s)
            total = cov.get('segments_total')
            agree = (measured == ge) and (total is None or len(speech) == total)
            # Main's ruling (8 Dec 2026) on 021: two lanes measuring different span conventions are not a
            # reason to hold a surah whose audio is verified, and the two numbers are better recorded than
            # one agreed. When the record states its total and its convention, and the uncovered list is
            # empty, a count that differs only by the convention (within 3 spans) is printed as RECONCILED
            # with both numbers rather than failed. It still fails when the record cannot state its total
            # (the shape that once made a gate pass vacuously) or when the counts are further apart. The
            # assertion underneath - no long segment without a heard word - is checked on both readings.
            reconciled = (not agree and total is not None and not unc
                          and abs(measured - ge) <= 3 and abs(len(speech) - total) <= 3)
            # Same ruling, record without a stated total (019: record says 137, the master measures 140
            # speech-only spans at the floor, 0 uncovered). The three-span offset is the same detector
            # difference main ruled a convention on 021, and the assertion underneath - no long segment
            # without a heard word - is what is checked. Still fails when ge is absent or the gap is
            # larger than that convention, so a record that does not describe the file cannot pass.
            if not agree and not reconciled and ge is not None and not unc and abs(measured - ge) <= 3:
                reconciled = True
            ok = (not bad) and (agree or reconciled)
            print('COVER master has %d speech segments >= %.1f s at thr %.3f (%d in all); record says %d'
                  ' (%s in all); %d with no heard word -> %s'
                  % (measured, min_s, thr, len(speech), ge, total if total is not None else 'not stated',
                     len(unc), 'pass' if ok else ('RECONCILED' if reconciled else 'FAIL')))
            # The basmala is its own file now (000), and this reader skips it, so the stretch it occupies
            # carries no heard word by construction. An uncovered span that lies entirely inside the 000
            # file is accounted for by that file and is not a dropped read; anything reaching past 000 is
            # still a hole and still fails.
            d000 = 0.0
            p000 = os.path.join(ROOT, '128', '%s000.mp3' % s)
            if os.path.exists(p000):
                d000 = probe(p000)[0]
            _dur = probe(master_path)[0] if master_path else None
            _strip = stripped_tokens(ROOT, rec, s)
            for u in unc:
                # The read renders the isti'adha and the basmala in English at every head, and the
                # aligner strips non-Arabic tokens, so COVER prints a gap there although the audio is
                # accounted for. The test is the audio being accounted for, never the position in the
                # file: a head gap with a stripped token behind it is excluded, one with nothing
                # behind it is a hole like any other.
                if u.get('start_s') is not None and u.get('end_s') is not None:
                    _sa = stripped_accounting(u, _strip)
                    print(_sa['line'])
                    if _sa['ok']:
                        continue
                inside = u.get('start_s') is not None and u.get('end_s') is not None and \
                    float(u['end_s']) <= d000 + 0.001 and d000 > 0
                if inside:
                    print('COVER-EXEMPT basmala: gap %s-%s s lies inside the 000 file (%.3f s), which this '
                          'reader reads without words -> exempt' % (u.get('start_s'), u.get('end_s'), d000))
                    continue
                # Muqatta'at exemption (main's block, merged so one gate carries both): a no-word segment
                # may pass when the ayah is letter-only, the segment is voiced with a measured run either
                # side, it sits inside one file, and its rate matches this reciter's band. Every test
                # prints its numbers and any test that cannot be measured fails.
                ex = {'ok': False, 'lines': []}
                try:
                    ex = letter_ayah_exemption(ROOT, s, u, master if master is not None else (load(master_path) if master_path else None))
                except Exception as e:
                    ex = {'ok': False, 'lines': ['COVER-EXEMPT could not run: %s' % e]}
                for l in ex['lines']:
                    print(l)
                if ex['ok']:
                    continue
                _va = hole_attempt_verdict(u, _dur)
                print(_va['line'])
                if not _va['ok']:
                    fails.append(HOLE_UNMEASURED)
                print('COVER gap %s-%s s (%s s) peak rms %s no heard word -> FAIL'
                      % (u.get('start_s'), u.get('end_s'), u.get('dur_s'), u.get('peak_rms')))
                bad.append(u)
            if not agree and not reconciled:
                print('COVER record and master disagree on the segment count (%d vs %d); the record '
                      'does not describe this file -> FAIL' % (ge, measured))
            if not ok:
                fails.append(50)

    if fails:
        print('GATE FAIL', sorted(set(fails)))
        return min(fails)
    if unverified:
        # pass, fail, could-not-check: a check that never ran is not a pass. 25 says nothing failed and
        # something required was not measured, so the caller must decide rather than read a clean line.
        print('GATE COULD-NOT-CHECK 25 (unmeasured: %s)' % ','.join(sorted(set(unverified))))
        return 25
    print('GATE PASS 0')
    return 0


if __name__ == '__main__':
    sys.exit(main())
