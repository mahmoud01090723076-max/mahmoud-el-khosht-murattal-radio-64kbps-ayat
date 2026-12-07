#!/usr/bin/env python3
"""The read filter's test, with the test itself shown red first.

Rule: a heard token is a candidate word only if it carries an Arabic letter. The filter this replaced
kept tokens whose normalized form was non-empty, which is the same rule only while the normalizer
happens to strip every non-letter - so the test has to fail on the old rule to be worth anything.
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tools'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import grade_wf as G
import read_source as R
from read_source import has_arabic_letter

ROWS = ['13.', '14.', '8', '185', '2.', '3.', '\u0668', '\u0661\u0668\u0665', 'ABC', '-', '.',
        '\u0627\u0644\u062d\u0645\u062f', '\ufdf2', '\u0671\u0644\u0652\u062d\u064e\u0645\u0652\u062f\u064f']


def old_rule(raw):
    return bool(G.norm(raw))


def new_rule(raw):
    return has_arabic_letter(raw)


print('%-14s %-12s %-8s %-8s' % ('raw', 'norm', 'old', 'new'))
bad_old, bad_new = [], []
for r in ROWS:
    print('%-14r %-12r %-8s %-8s' % (r, G.norm(r), old_rule(r), new_rule(r)))
    if old_rule(r) and not new_rule(r):
        bad_old.append(r)
    if new_rule(r) and not old_rule(r):
        bad_new.append(r)

print('\nold rule keeps a non-word (should be empty): %r' % bad_old)
print('new rule keeps a token the old rule threw away: %r' % bad_new)

fails = []
# 1. the property the rule states: nothing without an Arabic letter may pass
for r in ['13.', '14.', '8', '185', '2.', '3.', '\u0668', '\u0661\u0668\u0665', 'ABC', '-', '.']:
    if new_rule(r):
        fails.append('non-word passed: %r' % r)
# 2. a real word must pass, in the forms the reader emits
for r in ['\u0627\u0644\u062d\u0645\u062f', '\u0671\u0644\u0652\u062d\u064e\u0645\u0652\u062f\u064f']:
    if not new_rule(r):
        fails.append('word dropped: %r' % r)
# 3. THE RED CASE: the Allah ligature carries Arabic letters, so the letter rule keeps it as a
#    candidate and the old emptiness rule silently dropped it. This assert fails on the old rule.
if not new_rule('\ufdf2'):
    fails.append('ligature has Arabic letters but the letter rule dropped it')
# 4. and the ligature must still not reach the aligner as a kept word, because norm() leaves nothing:
if G.norm('\ufdf2'):
    fails.append('ligature normalizes to something after all; the second bucket is unnecessary')

print('\n%d check(s) failed' % len(fails))
for f in fails:
    print('  FAIL', f)
if fails:
    print('\nfilter checks failed: %d' % len(fails))
    sys.exit(1)

# the two readers must split the same tokens the same way, or a windows read and a chunked read
# disagree about what a word is and nothing downstream can tell which one it is looking at
import read_source_windows as RW

CORPUS = [{'w': w, 's': 0.0, 'e': 0.0} for w in ROWS]
a = R.classify(CORPUS)
b = RW.classify(CORPUS)
print('\nread_source.classify   kept %d, no-letter %d, no-norm %d' % tuple(len(x) for x in a))
print('windows.classify       kept %d, no-letter %d, no-norm %d' % tuple(len(x) for x in b))
if a != b:
    print('READERS DISAGREE')
    sys.exit(1)
print('the two readers agree element for element')
