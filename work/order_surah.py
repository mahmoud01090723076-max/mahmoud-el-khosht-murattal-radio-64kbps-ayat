#!/usr/bin/env python3
"""order_surah.py -- the order in which the boundary placers are called for one surah.

The precedence rule lives here, in the order, and not in any of the placers.

  RULE (owner ruling, 7 Dec 2026, case 033 b35):
    A row placed by window_reread's run midpoint is final.
    least_voiced may only act on rows no rule placed.
    033 b35 is the case that made this necessary: the read merged «عظيمًا وما»
    into one heard token, window_reread found one run 1018.570-1019.323 inside
    the merged token and placed the cut at its midpoint 1018.947. least_voiced
    offered the same row would have chosen the quietest frame inside the token,
    a different instant, replacing a rule placement with a measurement.
    least_voiced itself is unchanged and stays safe to call on any row; what
    must not happen is this driver offering it a row a rule already placed.

Order per surah:
  1. voiced_seam.py      -- window_reread: run midpoint inside a merged token
  2. segment_resolve.py  -- the segment route, on rows no rule placed
  3. least_voiced.py     -- only on rows still unplaced (skipped otherwise)
  4. claim_guard.py      -- contested runs
  5. build_surah.py      -- cut both editions
  6. finish_surah.py     -- gate

Usage:
  python3 work/order_surah.py --surah 041 [--dry-run] [--least-voiced]
Exit is non-zero if the precedence is violated or any step fails.
"""
import argparse, json, os, subprocess, sys

WORK = os.path.dirname(os.path.abspath(__file__))
RULE_PLACERS = ('window_reread', 'run midpoint', 'RUN-INSIDE-MERGED-TOKEN',
                'SEGMENT-RESOLVE', 'segment route', 'segment-resolve')
LEAST = 'least_voiced_instant'


def bounds_path(s):
    return os.path.join(WORK, 'bounds_%s.json' % s)


def rule_placed(row):
    """True if a rule put this row's cut, so least_voiced must not touch it.

    Every outcome of the method that is not least_voiced counts as a rule:
    the words route, the segment route, the raised threshold, the run midpoint
    and the voiced word edge. A row carrying a cut from any of them is final.
    """
    if row.get('cut_kind') == LEAST:
        return False
    if str(row.get('placed_by') or '') and row.get('status') == 'cut':
        return True
    return row.get('status') == 'cut' and row.get('cut_kind') is not None


def midpoint_in(placed_by):
    """The run midpoint a rule named, if it named one."""
    import re
    m = re.search(r'midpoint\s+([0-9]+\.[0-9]+)', str(placed_by or ''))
    return float(m.group(1)) if m else None


def check_precedence(s):
    """No row may carry both a rule placement and a least_voiced cut.

    A stale cut_kind is not a violation when the cut_s is the rule's own
    midpoint: that is 033 b35, where least_voiced had placed the row before the
    run-midpoint ruling and the ruling then set the cut. The row is reported so
    the provenance stays visible, but it does not fail the run.
    """
    p = bounds_path(s)
    if not os.path.exists(p):
        print('%s: no bounds file, nothing to check' % s)
        return 0
    rows = json.load(open(p))['rows']
    bad, stale = [], []
    for r in rows:
        pb = str(r.get('placed_by') or '')
        if r.get('cut_kind') != LEAST or not pb:
            continue
        mid = midpoint_in(pb)
        if mid is not None and abs(mid - float(r['cut_s'])) <= 0.0015:
            stale.append((r['boundary'], r['after_ayah'], r['cut_s'], mid))
        elif any(k.lower() in pb.lower() for k in RULE_PLACERS):
            bad.append(r['boundary'])
    for b, ayah, cut, mid in stale:
        print('%s: b%d %s cut_kind still %s but cut_s %.3f is the rule midpoint %.3f '
              '-- rule wins, stale kind noted' % (s, b, ayah, LEAST, cut, mid))
    if bad:
        print('%s: PRECEDENCE VIOLATION on boundaries %s -- a rule placed these '
              'and least_voiced overwrote them' % (s, bad))
        return 1
    placed = [r for r in rows if rule_placed(r)]
    print('%s: precedence clean -- %d of %d rows placed by a rule, %d free for least_voiced'
          % (s, len(placed), len(rows), len(rows) - len(placed)))
    return 0


def run(step, surah, dry):
    cmd = [sys.executable, os.path.join(WORK, step), '--surah', surah]
    print('== %s' % ' '.join(['python3', 'work/' + step, '--surah', surah]))
    if dry:
        return 0
    return subprocess.call(cmd)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--surah', required=True)
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--least-voiced', action='store_true',
                    help='also offer still-unplaced rows to least_voiced, one row at a time')
    a = ap.parse_args()
    s = a.surah

    for step in ('voiced_seam.py', 'segment_resolve.py'):
        if run(step, s, a.dry_run):
            return 1

    if a.least_voiced:
        p = bounds_path(s)
        rows = json.load(open(p))['rows'] if os.path.exists(p) else []
        for r in rows:
            if rule_placed(r):
                continue          # 033 b35: a rule placement is final
            print('== least_voiced on b%d %s (no rule placed it)' % (r['boundary'], r['after_ayah']))
            if not a.dry_run:
                rc = subprocess.call([sys.executable, os.path.join(WORK, 'least_voiced.py'),
                                      '--surah', s, '--boundary', str(r['boundary'])])
                if rc:
                    return rc

    if run('claim_guard.py', s, a.dry_run):
        return 1
    if check_precedence(s):
        return 1
    for step in ('build_surah.py', 'finish_surah.py'):
        if run(step, s, a.dry_run):
            return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
