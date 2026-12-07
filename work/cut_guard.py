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


def unplaced(row, tol=TOL_S):
    """Why this row's cut cannot be traced to a silence run it stores, or None if it can."""
    cs = row.get('cut_s')
    if cs is None:
        return 'no cut_s'
    run = row.get('run')
    if not run or len(run) != 2 or not (run[1] > run[0]):
        return 'cut_s %.3f with no stored silence run' % cs
    mid = (run[0] + run[1]) / 2.0
    if abs(cs - mid) > tol:
        return ('cut_s %.3f is not the midpoint of its run [%.3f, %.3f] (midpoint %.3f, off by %.3f s)'
                % (cs, run[0], run[1], mid, cs - mid))
    return None


def refused(rows, tol=TOL_S):
    """[(row, reason)] for every row that fails, empty when the whole set is usable."""
    return [(r, w) for r, w in ((r, unplaced(r, tol)) for r in rows) if w]
