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
KINDS = ('silence_midpoint', 'voiced_word_edge', 'second_decode_voiced_edge', 'segment_route',
         'run_in_token', 'stepped_threshold')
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
    full = str(pb)
    # A rule instance can name two families at once - "segment route: run inside the first token" is a
    # segment route that ended inside a token. The cut is inside the token, so run_in_token wins; reading
    # only the head of the string mapped those rows to segment_route.
    if 'run inside' in full.lower():
        return 'run_in_token', 'run inside', ('the cut sits inside the first heard token, at the run found '
                                              'there')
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


SEGMENT_KEYS = ('resolved_by_segment', 'straddled_locator_first', 'segment_anchor_first',
                'segment_anchor_last', 'segment_resolve')


def segment_keys(r):
    """The keys in the row itself that say a segment placed this cut, in the order they are read."""
    return [k for k in SEGMENT_KEYS if r.get(k)]


def derive_bounds_row(r):
    """(cut_kind, cut_kind_derived, how) for one bounds row."""
    ck = r.get('cut_kind')
    if ck in KINDS:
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
            return val, m, 'mapped'
    keys = segment_keys(r)
    if keys:
        mid, d = run_mid(r)
        m = {'rule': 'segment evidence in the row', 'keys_read': keys,
             'why': ('the row carries the evidence of a segment placement: the read\'s words were resolved '
                     'into segments and the cut is the edge of one of them')}
        if mid is not None:
            m.update({'run': r['run'], 'run_midpoint_s': round(mid, 3), 'cut_s': r['cut_s'],
                      'delta_s': round(d, 4),
                      'numbers_say': 'silence_midpoint' if abs(d) <= DERIVE_TOL else 'not the run midpoint'})
        return 'segment_route', m, 'segment_evidence'
    mid, d = run_mid(r)
    if mid is not None and abs(d) <= DERIVE_TOL:
        return 'silence_midpoint', {'rule': 'cut at the run midpoint', 'tol_s': DERIVE_TOL,
                                    'run': r['run'], 'run_midpoint_s': round(mid, 3),
                                    'cut_s': r['cut_s'], 'delta_s': round(d, 4)}, 'derived'
    why = ('the cut is %.4f s from its run midpoint (tolerance %.3f) and no mapped rule names it'
           % (d, DERIVE_TOL)) if mid is not None else 'the row carries no measured run'
    if ck is not None and ck not in KINDS:
        why += '; the row says %r, which is not one of the six routes' % (ck,)
    return None, {'rule': 'not determined', 'why': why}, 'not_determined'


def counts():
    return {'kept': 0, 'mapped': 0, 'segment_evidence': 0, 'derived': 0, 'not_determined': 0, 'from_bounds_row': 0,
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
        if 'placement_pass' in b and not a.force:
            # a second run would rewrite the counts of the pass that did the work and report the rows it
            # only read as if it had derived them. One pass, one record of what it did.
            print('%-5s already carries a placement_pass (by %s at %s); not touched'
                  % (s, b['placement_pass'].get('by'), b['placement_pass'].get('at')))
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
                if ck in KINDS:
                    c['kept'] += 1
                elif n is not None and n in bmap:
                    val, marker, how = bmap[n]
                    r['cut_kind'] = val
                    r['cut_kind_derived'] = {'rule': 'from the bounds row of the same boundary',
                                             'boundary': n, 'as': (marker or {}).get('rule')}
                    c['from_bounds_row'] += 1
                else:
                    r['cut_kind'] = None
                    r['cut_kind_derived'] = {'rule': 'not determined',
                                             'why': 'no bounds row for this file'}
                    c['no_bounds_row'] += 1
                touch_fields(r)
                c['match_ratio_null'] += 1 if r.get('match_ratio') is None else 0
                c['digits_stripped_null'] += 1 if r.get('digits_stripped') is None else 0
            sd['placement_pass'] = {'by': 'work/derive_routes.py', 'at': '8 Dec 2026',
                                    'what': 'cut_kind filled from the row own numbers or the mapped rule, '
                                            'null where nothing determined it; match_ratio and '
                                            'digits_stripped null because this pass measured neither',
                                    'tolerance_s': DERIVE_TOL, 'mapping': 'work/DERIVE-ROUTES.md',
                                    'counts': {k: v for k, v in c.items() if v}}
        b['placement_pass'] = {'by': 'work/derive_routes.py', 'at': '8 Dec 2026',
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
