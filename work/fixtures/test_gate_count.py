#!/usr/bin/env python3
"""Fixture for the gate COUNT line: a surah with a 000 basmala file.

Old line: len(rows) == n_ref            (never passes when a 000 exists)
New line: len(rows) == n_ref + (1 if has000 else 0) and every edition has want_n files
"""
def old(rows, n_ref, has000, per_ed):
    return n_ref > 0 and len(rows) == n_ref

def new(rows, n_ref, has000, per_ed):
    want_n = n_ref + (1 if has000 else 0)
    return n_ref > 0 and len(rows) == want_n and all(len(per_ed[ed]) == want_n for ed in per_ed)

def case(name, rows, n_ref, has000, files, expect_old, expect_new):
    per_ed = {'128': set(files), '64': set(files)}
    o, n = old(rows, n_ref, has000, per_ed), new(rows, n_ref, has000, per_ed)
    ok = (o is expect_old) and (n is expect_new)
    print('%-52s old %-5s new %-5s %s' % (name, o, n, 'ok' if ok else 'FIXTURE MISMATCH'))
    assert ok

# A: a surah with 000, 3 ayahs, 4 files and 4 rows - the real case that failed tonight
case('A with 000: 3 ayahs, 4 files, 4 rows', ['b1','b2','b3','b0'], 3, True,
     ['999000.mp3','999001.mp3','999002.mp3','999003.mp3'], False, True)
# B: a surah without 000, 3 ayahs, 3 files and 3 rows - must pass both, unchanged
case('B no 000: 3 ayahs, 3 files, 3 rows', ['b1','b2','b3'], 3, False,
     ['999001.mp3','999002.mp3','999003.mp3'], True, True)
# C: no 000 but a row too many - both must fail (the change must not loosen)
case('C no 000: 3 ayahs, 3 files, 4 rows', ['b1','b2','b3','b4'], 3, False,
     ['999001.mp3','999002.mp3','999003.mp3'], False, False)
# D: with 000 but an ayah row missing. The old line PASSES this, because it counts rows only and
# never looks at the files: a 000 surah with a missing ayah row gets through the old count.
case('D with 000: 3 ayahs, 4 files, 3 rows', ['b1','b2','b3'], 3, True,
     ['999000.mp3','999001.mp3','999002.mp3','999003.mp3'], True, False)
# E: with 000 and a file missing in one edition - new must fail, old already fails
case('E with 000: 4 rows, 64 short one file', ['b1','b2','b3','b0'], 3, True,
     ['999000.mp3','999001.mp3','999002.mp3'], False, False)
# F and G: the basmala rule itself, المائدة's own record as the failing case
def basmala(surah, has000):
    expect000 = surah not in ('001', '009')
    return not (expect000 and not has000) and not (has000 and not expect000)

for name, surah, has000, expect in (
        ("F 005 with no 000 (its record on main today)", '005', False, False),
        ("G 005 with its 000", '005', True, True),
        ("H 001 with no 000, exempt", '001', False, True),
        ("I 009 with no 000, exempt", '009', False, True)):
    got = basmala(surah, has000)
    print('%-46s basmala rule %-5s %s' % (name, got, 'ok' if got is expect else 'FIXTURE MISMATCH'))
    assert got is expect

print('PASS: old fails A and passes D, new passes A and fails D, B passes both, C fails both')
