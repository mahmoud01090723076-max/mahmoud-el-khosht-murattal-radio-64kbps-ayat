#!/usr/bin/env python3
"""Fixture for the gate COUNT line and the basmala rule.

The new side calls the shipped predicate in work/gate.py: count_ok() and basmala_ok(). The old side is
the predicate the gate carried before 8 Dec 2026, kept here only as the contrast, because it is the case
that shows why the shipped one exists: it counted rows and never looked at the files, so a surah with a
000 and a missing ayah row passed it.

A fixture that re-states the rule it is testing keeps passing after the rule has broken. This one cannot:
break count_ok() or basmala_ok() in gate.py and the assertions below go red.
"""
import argparse
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.dirname(HERE)


def load(path, name):
    d = os.path.dirname(os.path.abspath(path))
    if d not in sys.path:
        sys.path.insert(0, d)
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


def old(rows, n_ref, has000, per_ed):
    """The pre-8-Dec predicate: rows only, files never. Kept as the contrast, never as the test."""
    return n_ref > 0 and len(rows) == n_ref


def case(gate, name, rows, n_ref, has000, files, expect_old, expect_new):
    per_ed = {'128': set(files), '64': set(files)}
    o = old(rows, n_ref, has000, per_ed)
    n, want_n = gate.count_ok(len(rows), n_ref, has000, per_ed)
    ok = (o is expect_old) and (n is expect_new)
    print('%-52s old %-5s new %-5s (want %d) %s'
          % (name, o, n, want_n, 'ok' if ok else 'FIXTURE MISMATCH'))
    assert ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--gate', default=os.path.join(WORK, 'gate.py'))
    a = ap.parse_args()
    print('gate under test: %s' % os.path.abspath(a.gate))
    gate = load(os.path.abspath(a.gate), 'gate')

    # A: a surah with 000, 3 ayahs, 4 files and 4 rows - the real case that failed on 7 Dec 2026
    case(gate, 'A with 000: 3 ayahs, 4 files, 4 rows', ['b1', 'b2', 'b3', 'b0'], 3, True,
         ['999000.mp3', '999001.mp3', '999002.mp3', '999003.mp3'], False, True)
    # B: a surah without 000, 3 ayahs, 3 files and 3 rows - must pass both, unchanged
    case(gate, 'B no 000: 3 ayahs, 3 files, 3 rows', ['b1', 'b2', 'b3'], 3, False,
         ['999001.mp3', '999002.mp3', '999003.mp3'], True, True)
    # C: no 000 but a row too many - both must fail (the change must not loosen)
    case(gate, 'C no 000: 3 ayahs, 3 files, 4 rows', ['b1', 'b2', 'b3', 'b4'], 3, False,
         ['999001.mp3', '999002.mp3', '999003.mp3'], False, False)
    # D: with 000 but an ayah row missing. The old line PASSES this: it counts rows only and never looks
    # at the files, so a 000 surah with a missing ayah row walks through the old count.
    case(gate, 'D with 000: 3 ayahs, 4 files, 3 rows', ['b1', 'b2', 'b3'], 3, True,
         ['999000.mp3', '999001.mp3', '999002.mp3', '999003.mp3'], True, False)
    # E: with 000 and a file missing in one edition - new must fail, old already fails
    case(gate, 'E with 000: 4 rows, 64 short one file', ['b1', 'b2', 'b3', 'b0'], 3, True,
         ['999000.mp3', '999001.mp3', '999002.mp3'], False, False)
    # F: no rows at all is not a pass, whatever the files say
    case(gate, 'F empty table', [], 3, False, ['999001.mp3', '999002.mp3', '999003.mp3'], False, False)

    # G to L: the basmala rule itself, المائدة's own record as the failing case
    for name, surah, has000, expect in (
            ("G 005 with no 000 (its record on main today)", '005', False, False),
            ("H 005 with its 000", '005', True, True),
            ("I 001 with no 000, exempt", '001', False, True),
            ("J 009 with no 000, exempt", '009', False, True),
            ("K 001 with a 000, not allowed", '001', True, False),
            ("L 009 with a 000, not allowed", '009', True, False)):
        got, expect000 = gate.basmala_ok(surah, has000)
        ok = got is expect
        print('%-46s basmala rule %-5s (000 expected %-5s) %s'
              % (name, got, expect000, 'ok' if ok else 'FIXTURE MISMATCH'))
        assert ok

    print('PASS: the shipped count_ok and basmala_ok reproduce every case, and the old row count still '
          'passes D where the shipped one refuses it')
    return 0


if __name__ == '__main__':
    sys.exit(main())
