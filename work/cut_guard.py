#!/usr/bin/env python3
"""cut_guard.py - the one predicate that a cut must pass before any file is written.

A boundary row is usable only if it stores the silence run it was cut in and its cut_s is that run's
midpoint. Two defects this catches, both seen in the corpus:

  1. a row with a cut_s and no run at all - a cut asserted with no measurement (080 b36 as first
     shipped: cut_s 209.360, status "cut", no run field, 0.241 rms on one side and 0.251 on the other);
  2. a row whose cut_s is an align word edge rather than the run midpoint (076 b15: 209.340 against a
     run [209.230, 210.031] whose midpoint is 209.630).

The old test was `'cut_s' in row`, which defect 1 passes silently.

Use it in any builder, before cutting:

    from cut_guard import unplaced
    bad = [(r, w) for r, w in ((r, unplaced(r)) for r in rows) if w]
    if bad:
        for r, w in bad:
            print('REFUSING boundary %s after %s: %s' % (r.get('boundary'), r.get('after_ayah'), w))
        raise SystemExit(2)

Refuse the whole surah, not the row: a surah with one unplaced boundary is not a surah you can ship.
"""

TOL_S = 0.0015   # a cut may sit up to 1.5 ms off the midpoint (cut_s is rounded to 3 decimals)


# The seven cut_kind values, and what each one says about the cut. A refusal names the
# values that would explain the row, so the answer is a route the row can state and be
# checked against, not a shrug. A row that names a cut_kind from this list is held to it;
# a row that names none is refused.
ROUTES = {
    'silence_midpoint': 'the cut is the midpoint of a stored silence run',
    'voiced_word_edge': 'the cut sits at a word edge that the read voiced, no silence to sit in',
    'second_decode_voiced_edge': 'the same word edge, taken from a second decode',
    'segment_route': 'the cut follows a segment the read placed, not a silence midpoint',
    'run_in_token': 'the silence run lies inside a token, so the cut is a run midpoint that is not a token edge',
    'stepped_threshold': 'the run was found at a stepped threshold rather than the base one',
    'contiguous_join': 'two tokens meet with no silence between them, so the cut is the join',
}
NO_RUN_ROUTES = ('contiguous_join', 'run_in_token', 'segment_route', 'stepped_threshold')
OFF_MIDPOINT_ROUTES = ('voiced_word_edge', 'second_decode_voiced_edge', 'contiguous_join')


def _names(keys):
    return ', '.join('%s (%s)' % (k, ROUTES[k]) for k in keys)


def explain(row, defect):
    """The sentence a refusal carries: which cut_kind would explain this row, and whether the row says it."""
    named = row.get('cut_kind')
    if defect == 'no_run':
        allowed = NO_RUN_ROUTES
        look = 'a cut with no silence run stored for it'
    elif defect == 'off_midpoint':
        allowed = OFF_MIDPOINT_ROUTES
        look = 'a cut that is not the midpoint of the run it stores'
    else:
        return ''
    if named and named in allowed:
        return ('this row looks like %s, which is what its cut_kind says; the defect is that the '
                'measurement behind that route is not stored, not that the route is wrong' % named)
    if named and named not in ROUTES:
        return ('this row names cut_kind %r, which is not one of the seven; it cannot explain %s' % (named, look))
    if named:
        return ('this row names cut_kind %s (%s), which cannot explain %s; the routes that can are: %s'
                % (named, ROUTES[named], look, _names(allowed)))
    return ('this row names no cut_kind. %s is explained only by one of: %s. Name the one that is true, '
            'or store the run the cut was taken in' % (look[0].upper() + look[1:], _names(allowed)))


def unplaced(row, tol=TOL_S):
    """Why this row's cut cannot be traced to a silence run it stores, or None if it can."""
    cs = row.get('cut_s')
    if cs is None:
        return 'no cut_s'
    run = row.get('run')
    if not run or len(run) != 2 or not (run[1] > run[0]):
        return ('cut_s %.3f with no stored silence run. %s'
                % (cs, explain(row, 'no_run')))
    mid = (run[0] + run[1]) / 2.0
    if abs(cs - mid) > tol:
        return ('cut_s %.3f is not the midpoint of its run [%.3f, %.3f] (midpoint %.3f, off by %.3f s). %s'
                % (cs, run[0], run[1], mid, cs - mid, explain(row, 'off_midpoint')))
    return None


def refused(rows, tol=TOL_S):
    """[(row, reason)] for every row that fails, empty when the whole set is usable."""
    return [(r, w) for r, w in ((r, unplaced(r, tol)) for r in rows) if w]
