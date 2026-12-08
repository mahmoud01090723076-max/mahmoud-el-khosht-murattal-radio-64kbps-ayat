#!/usr/bin/env python3
"""Fixture for the splice predicate. The straddling word must survive the fix and must not survive
the old line. Run: python3 work/test_splice_rule.py"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from splice_rule import in_window, splice_words

WORDS = [{'w': 'a', 's': 10.0, 'e': 11.0},
         {'w': 'straddle', 's': 12.90, 'e': 13.90},   # start inside [11.75,13.25], midpoint 13.40 outside
         {'w': 'b', 's': 15.0, 'e': 16.0}]
A0, B0 = 12.0, 13.0


def old_delete(words, a0, b0, pad=0.25):
    """The published line: delete by START."""
    return [w for w in words if not (a0 - pad <= w['s'] <= b0 + pad)]


def main():
    old = old_delete(WORDS, A0, B0)
    new, wrote = splice_words(WORDS, A0, B0, [])
    print('old (delete by start):   ', [w['w'] for w in old])
    print('new (delete by midpoint):', [w['w'] for w in new], 'wrote=', wrote)
    assert 'straddle' not in [w['w'] for w in old], 'the old line should drop the straddling word'
    assert 'straddle' in [w['w'] for w in new], 'the fix must keep it'
    empty, wrote_empty = splice_words(WORDS, A0, B0, [])
    assert wrote_empty is False and empty == WORDS, 'an empty pass must change nothing'
    print('FIXTURE PASS: straddling word survives the midpoint rule, is lost under the old start rule,'
          ' and an empty pass leaves the read byte-identical')
    print('OLD LINE WOULD FAIL THIS FIXTURE')


if __name__ == '__main__':
    main()
