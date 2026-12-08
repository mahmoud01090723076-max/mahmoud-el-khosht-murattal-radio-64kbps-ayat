#!/usr/bin/env python3
"""Regression fixture for the splice predicate in work/repair_holes.py.

The defect: the delete test used a word's START and the insert test used its MIDPOINT, so a word
starting inside a window whose midpoint falls outside it was deleted and never put back. The fixture
takes a word that straddles the right edge of a window and asks the shipped file's own predicate about
it, then asks the old start-based predicate the same question. The shipped predicate must keep the word;
the old one must delete it, or this fixture is not proving anything.

    python3 bin/fixture_splice.py
"""
import re, sys

SRC = '/home/sandbox/work/tree/work/repair_holes.py'
a0, b0 = 205.0, 210.0
word = {'w': 'فأدق', 's': 209.90, 'e': 211.00}          # start inside the window band, midpoint outside it

src = open(SRC, encoding='utf-8').read()
m = re.search(r"d\['words'\] = \[w for w in d\['words'\] if not \((.*?)\)\] \+ got", src, re.S)
if not m:
    print('FAIL: the delete predicate was not found in %s' % SRC)
    sys.exit(1)
pred = m.group(1).strip()


def deletes(expr):
    # the delete filter keeps a word when the predicate is false, so the word is deleted when it is true
    scope = {'w': word, 'a0': a0, 'b0': b0}
    return bool(eval(expr, {}, scope))


shipped = deletes(pred)
old = deletes("a0 - 0.25 <= w['s'] <= b0 + 0.25")
print('window %.3f-%.3f, word %s %.2f-%.2f (start %.2f inside, midpoint %.2f outside)'
      % (a0, b0, word['w'], word['s'], word['e'], word['s'], (word['s'] + word['e']) / 2))
print('shipped predicate: %s' % pred)
print('shipped deletes the straddling word: %s' % shipped)
print('old start-based predicate deletes it: %s' % old)
ok = (shipped is False) and (old is True)
print('FIXTURE %s' % ('PASS' if ok else 'FAIL'))
sys.exit(0 if ok else 1)
