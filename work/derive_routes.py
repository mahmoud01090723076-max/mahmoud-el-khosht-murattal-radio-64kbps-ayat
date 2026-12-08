#!/usr/bin/env python3
"""work/derive_routes.py --root DIR [--apply] [--surah NNN]

The gate requires every placement row to say which of the six routes placed its cut. This pass writes
that field only where the record already says it, and writes the third state (null: nobody determined
it) everywhere else. It never chooses a nearest match.

Order of evidence, one decision per family:
  1. a row that already carries one of the six routes keeps it;
  2. a row whose placed_by names one of the five mapped rule families takes the value the mapping gives
     (work/DERIVE-ROUTES.md holds the table, the reason for each family, and the names it covers);
  3. otherwise a row whose cut_s is the midpoint of its own measured run to within DERIVE_TOL takes
     silence_midpoint: the row's numbers state it, so this is a reading and not a judgement;
  4. otherwise cut_kind is null, and the row says in cut_kind_derived why.

match_ratio and digits_stripped are written null on every row: this pass measured neither, and null is
the state that says so. Every value written carries cut_kind_derived with the rule, the tolerance and
the numbers it compared, so a later audit can tell a derived row from a placed one.

A spans row carries no run of its own. It takes the outcome of the bounds row of the same boundary, and
its marker says so; where there is no such row it is not determined.
"""
import argparse
import json
import os
import sys

DERIVE_TOL = 0.002
import hashlib as _hl
TOOL_SHA1 = _hl.sha1(open(__file__, 'rb').read()).hexdigest()[:12]
KINDS = ('silence_midpoint', 'voiced_word_edge', 'second_decode_voiced_edge', 'segment_route',
         'run_in_token', 'stepped_threshold', 'contiguous_join')
# contiguous_join belongs here and was missing: a join with no pause is a POSITION, the seventh the
# schema names, and leaving it out made a row that legitimately says contiguous_join read as
# undetermined and be nulled - it did that to 007 boundary 159, restored by hand by the 005-009 lane.
# The mapping is five decisions, not 272 placements. The first name in each tuple is the family; the
# rest are the spellings that family was written in across the lanes. A name that is not here is not
# mapped: TRANSPARENT-SEAM, ENVELOPE-PLACEMENT, WINDOWED-RE-READ and the envelope note do not say which
# route placed the cut, and inventing one for them is the nearest-match this pass refuses to make.
MAPPING = (
    (('segment route', 'SEGMENT-RESOLVE', 'SEGMENT'), 'segment_route',
     'the cut was placed by the segment route: the read\'s words were resolved into a segment and the '
     'cut is that segment\'s edge'),
    (('run inside the first heard token', 'RUN-INSIDE-MERGED-TOKEN'), 'run_in_token',
     'the cut sits inside the first heard token, at the run found there'),
    (('main ruling 7 Dec 2026', 'run midpoint', 'hand, same rule'), 'silence_midpoint',
     'the cut is the midpoint of a measured pause (the owner\'s ruling of 7 Dec 2026, or a hand row '
     'that says it took the same rule)'),
    (('SECOND-DECODE-VOICED-EDGE', 'SECOND-DECODE'), 'second_decode_voiced_edge',
     'the cut is the word edge of the second decode, where the first decode had no edge'),
    (('stepped threshold', 'BUILD-THRESHOLD', 'LADDER-double'), 'stepped_threshold',
     'the cut came from a stepped threshold on the envelope or a ladder step, not from a measured pause'),
)


def map_rule(pb):
    head = str(pb).split(':')[0].strip()
    for names, val, why in MAPPING:
        for n in names:
            if head == n or head.startswith(n):
                return val, n, why
    return None, None, None


def run_mid(row):
    run = row.get('run')
    cut = row.get('cut_s')
    if isinstance(run, list) and len(run) == 2 and isinstance(cut, (int, float)):
        mid = (float(run[0]) + float(run[1])) / 2.0
        return mid, float(cut) - mid
    return None, None


PAUSE_FLOOR = 0.1   # seconds. A segment pair [n, n] is not evidence of one segment when a measured run
# longer than this lies between the two words: a real pause that long means the words are in different
# segments, and the [n, n] is the segmenter having swallowed the pause it was looking for - the documented
# GAP_MERGE failure, and the reason a merged run and a contiguous run differ by 15 ms at the head.
# Owner's ruling, 8 Dec 2026, on 080 boundary 36: a merged segment pair across a measured pause is not a
# segment pair. The rule is narrowed, not reversed.


def run_inside_token(r):
    """does the row's own evidence put the run INSIDE a single speech segment carrying both words?

    The position question cut_kind answers has two midpoint shapes, not one: a run in the gap between
    the two words (silence_midpoint) and a run inside one speech segment that carries both the last
    word's tail and the first word's head - the case where the read stretched one word back over the
    pause (run_in_token). The test is the SEGMENT PAIR recorded on the row.

    It is deliberately NOT "does the run fall inside a reported token span": whisper's token spans abut,
    so a pause usually lands inside the next token's reported span, and that test fires on about half a
    range (47 per cent in the range where the owner measured it) - a test that describes half a range
    describes nothing. On the segment pair the population is 18 of the 854 rows in 042-058, 2.1 per cent.
    """
    run = r.get('run')
    pause = (run[1] - run[0]) if isinstance(run, list) and len(run) == 2 else None
    if pause is not None and pause > PAUSE_FLOOR:
        # a measured pause this long cannot lie inside one speech segment: the pair is refused as evidence
        # and the row is read by its position alone.
        return False
    sg = r.get('segments')
    if isinstance(sg, list) and len(sg) == 2 and sg[0] is not None and sg[0] == sg[1]:
        return True
    # The merged-token FAMILY NAME is no longer accepted as evidence. It used to keep 044 boundary 36 as
    # run_in_token with no segment pair recorded, and that row turned out to rest on a segment pair spanning
    # a 1.100 s measured pause: the exception was written for a case that does not exist. Owner's ruling,
    # 8 Dec 2026 - an exception written for a case that turns out not to exist is worse than no exception,
    # because it teaches the next reader that the case is real.
    return False


def contradictions(val, r, meta=None):
    """The reasons a value's own numbers deny.

    A label that asserts something the measurement refutes is not a wrong value, it is a value whose
    stated justification its own row contradicts, and a reader trusts it because of the reason printed
    beside it. 080 boundary 36 was the case that produced this check: placed_by said BUILD-THRESHOLD, so
    the mapping wrote stepped_threshold with the reason "not from a measured pause", while the same row
    carried a 0.700 s measured pause with the cut at its midpoint to 0.0000 s.
    """
    mid, d = run_mid(r)
    at_mid = mid is not None and abs(d) <= DERIVE_TOL
    seg = r.get('segments')
    same_seg = isinstance(seg, list) and len(seg) == 2 and seg[0] is not None and seg[0] == seg[1]
    out = []
    if val == 'stepped_threshold' and at_mid:
        out.append('stepped_threshold on a row whose cut is the midpoint of a measured pause (%r, '
                   'delta %.4f s)' % (r.get('run'), abs(d)))
    if val == 'segment_route' and at_mid:
        out.append('segment_route on a row whose cut is a run midpoint (delta %.4f s)' % abs(d))
    if val == 'silence_midpoint' and mid is None:
        out.append('silence_midpoint on a row with no measured run')
    pb = str(r.get('placed_by') or '')
    note = str(r.get('placed_by_note') or '')
    named_merged = (pb.startswith('run inside the first heard token') or pb.startswith('RUN-INSIDE-MERGED-TOKEN')
                    or note.startswith('run inside the first heard token') or note.startswith('RUN-INSIDE-MERGED-TOKEN'))
    run = r.get('run')
    pause = (run[1] - run[0]) if isinstance(run, list) and len(run) == 2 else None
    if val == 'run_in_token' and pause is not None and pause > PAUSE_FLOOR:
        out.append('run_in_token resting on a segment pair across a measured pause of %.3f s' % pause)
    if val == 'run_in_token' and mid is not None and not same_seg and not named_merged:
        # 044 boundary 36 is the documented exception: the row names the merged-token family in placed_by
        # and has no segment pair recorded, and ROW_SCHEMA keeps run_in_token there on the family name.
        # A check that fires on a documented exception is a check a reader learns to ignore.
        out.append('run_in_token with no segment pair showing one segment carrying both words (%r)' % (seg,))
    if meta:
        why = str(meta.get('why', ''))
        if 'not from a measured pause' in why and at_mid:
            out.append('the reason says the cut is not from a measured pause while the row carries one')
    return out


def derive_bounds_row(r):
    """(cut_kind, cut_kind_derived, how) for one bounds row.

    THE ORDER OF EVIDENCE, amended 8 Dec 2026 by the owner: cut_kind answers one question - where does
    the cut sit relative to the audio - so the cut's own position is read FIRST, and placed_by is
    consulted only where the position does not settle it. The earlier order mapped placed_by by name
    before looking at the numbers, which typed seven rows whose cuts sit at their run midpoints to the
    thousandth of a second as segment_route: the mechanism that located the words is not the position of
    the cut, and it lives in placed_by and in the row's own segment evidence.
    """
    mid, d = run_mid(r)
    at_mid = mid is not None and abs(d) <= DERIVE_TOL
    if at_mid and run_inside_token(r):
        sg = r.get('segments')
        same = isinstance(sg, list) and len(sg) == 2 and sg[0] is not None and sg[0] == sg[1]
        return 'run_in_token', {'rule': ('cut at the run midpoint, and one speech segment carries both '
                                        'words' if same else
                                        'cut at the run midpoint, and the row names the merged-token '
                                        'family in placed_by with no segment pair recorded'),
                                'segments': sg, 'run': r['run'], 'run_midpoint_s': round(mid, 3),
                                'cut_s': r['cut_s'], 'delta_s': round(d, 4)}, 'derived'
    if at_mid:
        ck = r.get('cut_kind')
        why = {'rule': 'cut at the run midpoint (position first)', 'run': r['run'],
               'run_midpoint_s': round(mid, 3), 'cut_s': r['cut_s'], 'delta_s': round(d, 4),
               'tol_s': DERIVE_TOL}
        if ck in KINDS and ck != 'silence_midpoint':
            why['re_derived'] = 'the row said %r; the cut is at its run midpoint to %.4f s' % (ck, abs(d))
        return 'silence_midpoint', why, 'derived'
    ck = r.get('cut_kind')
    kept_contra = contradictions(ck, r) if ck in KINDS else []
    if ck in KINDS and not kept_contra:
        return ck, r.get('cut_kind_derived'), 'kept'
    pb = r.get('placed_by')
    if isinstance(pb, str) and pb.strip():
        val, name, why = map_rule(pb)
        if val:
            m = {'rule': 'placed_by mapping', 'from': pb.split(':')[0].strip(), 'family': name,
                 'to': val, 'why': why, 'mapping': 'work/DERIVE-ROUTES.md'}
            mid, d = run_mid(r)
            if mid is not None:
                m.update({'run': r['run'], 'run_midpoint_s': round(mid, 3), 'cut_s': r['cut_s'],
                          'delta_s': round(d, 4),
                          'numbers_say': 'silence_midpoint' if abs(d) <= DERIVE_TOL else 'not the run midpoint'})
            bad = contradictions(val, r, m)
            if bad:
                # the provenance string does not get to overrule the row's own numbers: the mapping is
                # skipped and the position decides below, with placed_by kept on the row where it belongs.
                m['refused'] = bad
                kept_contra = kept_contra + bad
            else:
                return val, m, 'mapped'
    mid, d = run_mid(r)
    if mid is not None and abs(d) <= DERIVE_TOL:
        return 'silence_midpoint', {'rule': 'cut at the run midpoint', 'tol_s': DERIVE_TOL,
                                    'run': r['run'], 'run_midpoint_s': round(mid, 3),
                                    'cut_s': r['cut_s'], 'delta_s': round(d, 4)}, 'derived'
    why = ('the cut is %.4f s from its run midpoint (tolerance %.3f) and no mapped rule names it'
           % (d, DERIVE_TOL)) if mid is not None else 'the row carries no measured run'
    if kept_contra:
        why += '; the value the row carried was refused: %s' % '; '.join(kept_contra)
    if ck is not None and ck not in KINDS:
        why += '; the row says %r, which is not one of the six routes' % (ck,)
    return None, {'rule': 'not determined', 'why': why}, 'not_determined'


def counts():
    return {'kept': 0, 'mapped': 0, 'derived': 0, 'not_determined': 0, 'from_bounds_row': 0,
            'no_bounds_row': 0, 'match_ratio_null': 0, 'digits_stripped_null': 0}


def touch_fields(r):
    """The three-state fields: this pass measured neither, so both say null."""
    wrote = []
    if 'match_ratio' not in r or r.get('match_ratio') is not None:
        if 'match_ratio' not in r:
            r['match_ratio'] = None
            wrote.append('match_ratio')
    if 'digits_stripped' not in r:
        r['digits_stripped'] = None
        wrote.append('digits_stripped')
    return wrote


def write_json(path, data, original):
    for kw in ({'ensure_ascii': False, 'indent': 1}, {'ensure_ascii': False, 'indent': 2},
               {'ensure_ascii': False}):
        text = json.dumps(data, **kw)
        if json.dumps(json.loads(original), **kw) == original:
            open(path, 'w', encoding='utf-8').write(text)
            return kw
    raise SystemExit('%s is in a format this pass cannot rewrite without reformatting the whole file; '
                     'refusing' % path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default=os.path.abspath('.'))
    ap.add_argument('--surah', default='')
    ap.add_argument('--apply', action='store_true')
    ap.add_argument('--force', action='store_true')
    a = ap.parse_args()
    root = os.path.abspath(a.root)
    work = os.path.join(root, 'work')
    surahs = [a.surah.zfill(3)] if a.surah else sorted(
        f[7:10] for f in os.listdir(work) if f.startswith('bounds_') and f.endswith('.json'))
    total = counts()
    print('%-5s %6s %6s %6s %6s %6s  %s' % ('surah', 'rows', 'derived', 'mapped', 'null', 'spans', 'not determined'))
    for s in surahs:
        bp = os.path.join(work, 'bounds_%s.json' % s)
        sp = os.path.join(work, 'spans_%s.json' % s)
        if not os.path.exists(bp):
            continue
        braw = open(bp, encoding='utf-8').read()
        b = json.loads(braw)
        pp = b.get('placement_pass') or {}
        # a placement_pass is a TOOL-VERSION claim, not a permanent property of the surah: skip only when
        # the marker was written by this exact tool, otherwise re-derive and rewrite it. Before 8 Dec 2026
        # the marker carried a name and a date only, so a surah that had been through the pass was skipped
        # for the life of the marker and a tool fix (contiguous_join joining KINDS) could not reach it.
        if pp and pp.get('tool_sha1') == TOOL_SHA1 and not a.force:
            # a second run would rewrite the counts of the pass that did the work and report the rows it
            # only read as if it had derived them. One pass, one record of what it did.
            print('%-5s already carries a placement_pass from this exact tool (by %s at %s, tool_sha1 %s); '
                  'not touched' % (s, pp.get('by'), pp.get('at'), pp.get('tool_sha1')))
            continue
        rows = b.get('rows') or []
        c = counts()
        bmap = {}
        for r in rows:
            val, marker, how = derive_bounds_row(r)
            r['cut_kind'] = val
            if marker is not None:
                r['cut_kind_derived'] = marker
            elif 'cut_kind_derived' in r and how == 'kept':
                pass
            touch_fields(r)
            c[how] += 1
            c['match_ratio_null'] += 1 if r.get('match_ratio') is None else 0
            c['digits_stripped_null'] += 1 if r.get('digits_stripped') is None else 0
            if isinstance(r.get('boundary'), int):
                bmap[r['boundary']] = (val, marker, how)
        # spans rows: the same boundary, and the marker says where the value came from
        srows = []
        if os.path.exists(sp):
            sraw = open(sp, encoding='utf-8').read()
            sd = json.loads(sraw)
            srows = sd.get('files') or []
            for r in srows:
                ck = r.get('cut_kind')
                n = None
                try:
                    n = int(str(r.get('file'))[-3:])
                except Exception:
                    n = None
                # a spans row is a copy: where the bounds row of the same boundary exists, its value wins,
                # because the boundary row is the one that placed the cut (ROW_SCHEMA). Keeping a spans
                # row's own older value is how six spans entries stayed segment_route after their bounds
                # rows had been re-derived to silence_midpoint.
                if n is not None and n in bmap:
                    val, marker, how = bmap[n]
                    r['cut_kind'] = val
                    r['cut_kind_derived'] = {'rule': 'from the bounds row of the same boundary',
                                             'boundary': n, 'as': (marker or {}).get('rule')}
                    c['from_bounds_row'] += 1
                elif ck in KINDS:
                    c['kept'] += 1
                else:
                    r['cut_kind'] = None
                    r['cut_kind_derived'] = {'rule': 'not determined',
                                             'why': 'no bounds row for this file'}
                    c['no_bounds_row'] += 1
                touch_fields(r)
                c['match_ratio_null'] += 1 if r.get('match_ratio') is None else 0
                c['digits_stripped_null'] += 1 if r.get('digits_stripped') is None else 0
            sd['placement_pass'] = {'by': 'work/derive_routes.py', 'at': '8 Dec 2026',
                                    'tool_sha1': TOOL_SHA1, 'kinds': list(KINDS),
                                    'what': 'cut_kind filled from the row own numbers or the mapped rule, '
                                            'null where nothing determined it; match_ratio and '
                                            'digits_stripped null because this pass measured neither',
                                    'tolerance_s': DERIVE_TOL, 'mapping': 'work/DERIVE-ROUTES.md',
                                    'counts': {k: v for k, v in c.items() if v}}
        b['placement_pass'] = {'by': 'work/derive_routes.py', 'at': '8 Dec 2026',
                               'tool_sha1': TOOL_SHA1, 'kinds': list(KINDS),
                               'what': 'cut_kind filled from the row own numbers or the mapped rule, null '
                                       'where nothing determined it; match_ratio and digits_stripped null '
                                       'because this pass measured neither',
                               'tolerance_s': DERIVE_TOL, 'mapping': 'work/DERIVE-ROUTES.md',
                               'counts': {k: v for k, v in c.items() if v}}
        print('%-5s %6d %6d %6d %6d %6d  %s'
              % (s, len(rows), c['derived'], c['mapped'], c['not_determined'], len(srows),
                 ', '.join('%s %s' % (r.get('boundary'), (r.get('cut_kind_derived') or {}).get('why', '')[:70])
                           for r in rows if r.get('cut_kind') is None)[:200]))
        for k in total:
            total[k] += c[k]
        if a.apply:
            write_json(bp, b, braw)
            if srows:
                write_json(sp, sd, sraw)
    print('total: %s' % total)
    return 0


if __name__ == '__main__':
    sys.exit(main())
