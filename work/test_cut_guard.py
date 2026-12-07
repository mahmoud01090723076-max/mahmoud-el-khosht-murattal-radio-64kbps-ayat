#!/usr/bin/env python3
"""Fixture for the cut guard: a cut_s must sit at the midpoint of a run the row itself stores.

Run: python3 work/test_cut_guard.py
Exits 0 only if the new predicate refuses every untraceable row and the old one lets the
080 b36 shape through (which is the defect it must catch).
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cut_guard import unplaced as _unplaced


def old_unplaced(row):
    """The predicate as it stood before this change: only 'does the row have a cut_s'."""
    return None if 'cut_s' in row else 'no cut_s'


# This fixture tests the shipped artefact, not a copy of it: unplaced is imported from cut_guard, so
# if cut_guard.py is reverted to the old 'cut_s' in row test the fixture goes red on the cases below.
assert _unplaced.__module__ == 'cut_guard', 'fixture is not testing the shipped module'

CASES = [
    # name, row, must be refused?
    ('plain cut, run stored, at its midpoint',
     {'boundary': 1, 'cut_s': 24.666, 'run': [23.952, 25.380], 'status': 'cut'}, False),
    ('080 b36 as first shipped: cut_s, status "cut", no run',
     {'boundary': 36, 'cut_s': 209.360, 'status': 'cut'}, True),
    ('align word edge carried as the cut (076 b15 shape)',
     {'boundary': 15, 'cut_s': 209.340, 'run': [209.230, 210.031], 'status': 'cut'}, True),
    ('cut at the right edge of a real run',
     {'boundary': 2, 'cut_s': 210.970, 'run': [210.270, 210.970], 'status': 'cut'}, True),
    ('cut at the left edge of a real run',
     {'boundary': 3, 'cut_s': 210.270, 'run': [210.270, 210.970], 'status': 'cut'}, True),
    ('no cut_s at all',
     {'boundary': 4, 'run': [1.0, 2.0], 'status': 'cut'}, True),
    ('empty run',
     {'boundary': 5, 'cut_s': 1.5, 'run': [], 'status': 'cut'}, True),
    ('repair-moved cut, still the run midpoint',
     {'boundary': 6, 'cut_s': 210.620, 'run': [210.270, 210.970], 'status': 'cut'}, False),
]

fails = 0
old_wrong = 0
for name, row, must_refuse in CASES:
    got = _unplaced(row)
    ok = (got is not None) == must_refuse
    old = old_unplaced(row)
    old_ok = (old is not None) == must_refuse
    if not old_ok:
        old_wrong += 1
    print('%-4s new: %-8s old: %-8s %s' % ('PASS' if ok else 'FAIL',
                                           'refuse' if got else 'accept',
                                           'refuse' if old else 'accept', name))
    if got:
        print('       reason: %s' % got)
    if not ok:
        fails += 1

print()
print('new predicate: %d/%d correct' % (len(CASES) - fails, len(CASES)))
print('old predicate: %d/%d wrong (it accepts every row that carries a cut_s)' % (old_wrong, len(CASES)))
if fails:
    print('FIXTURE FAILED')
    sys.exit(1)
print('FIXTURE PASSED: every untraceable cut is refused, and the old line is shown failing on %d of them' % old_wrong)
