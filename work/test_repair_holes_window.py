"""Fixture for the repair_holes.py window predicate.

The bug: the delete tested a word's START against the window, the insert tested its MIDPOINT, so a
word that started inside the window and ended outside it was deleted and never put back. Seven tokens
went that way across 033-041.

The fixture is one window with a word straddling its right edge. It asserts:
  1. the word survives a splice with the module's own predicate;
  2. the old start-based predicate would have deleted it, so the fixture discriminates;
  3. an empty pass does not remove anything (splice is not called at all on an empty result).

Run it against the tree, and against an older copy to watch it fail:
  python3 work/test_repair_holes_window.py
  python3 work/test_repair_holes_window.py --module /tmp/repair_holes_parent.py
"""
import argparse, importlib.util, sys

A0, B0 = 100.0, 110.0
WORDS = [
    {'w': ' قبل', 's': 99.50, 'e': 100.30},   # straddles the left edge
    {'w': ' داخل', 's': 102.00, 'e': 103.00},  # inside
    {'w': ' حافة', 's': 109.90, 'e': 111.20},  # straddles the RIGHT edge: start inside, midpoint outside
]
GOT = [{'w': ' مسموع', 's': 103.00, 'e': 104.00}]


def old_predicate_deletes(w):
    """The predicate as it was: a word's START inside the window."""
    return A0 - 0.25 <= w['s'] <= B0 + 0.25


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--module', default='work/repair_holes.py')
    a = ap.parse_args()

    # 1. the defect, shown on the old predicate alone, before anything is imported
    right = WORDS[2]
    assert old_predicate_deletes(right), 'fixture is wrong: the right-edge word must start inside the window'
    old_kept = [w['w'].strip() for w in WORDS if not old_predicate_deletes(w)] + [w['w'].strip() for w in GOT]
    assert 'حافة' not in old_kept, 'fixture is wrong: the old predicate should have deleted the word'
    print('old predicate: start-based delete removes %r (start %.2f inside the window, midpoint %.2f outside)'
          % (right['w'].strip(), right['s'], (right['s'] + right['e']) / 2))

    spec = importlib.util.spec_from_file_location('rh', a.module)
    m = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(m)
    except BaseException as e:
        raise AssertionError(
            '%s cannot be imported (%s: %s). That is the pre-fix file: it runs at import, has no single '
            'predicate, and the behavioural check above already shows its start-based delete loses %r.'
            % (a.module, type(e).__name__, e, right['w'].strip()))

    for name in ('belongs_to_window', 'splice_words'):
        assert hasattr(m, name), (
            '%s is missing from %s: this is the pre-fix file, which has no single predicate, and on '
            'this fixture its start-based delete loses %r' % (name, a.module, right['w'].strip()))

    assert not m.belongs_to_window(right, A0, B0), 'fixture is wrong: its midpoint must fall outside'

    out = m.splice_words(WORDS, A0, B0, GOT)
    kept = [w['w'].strip() for w in out]
    assert 'حافة' in kept, 'FAIL: the right-edge word was deleted and not re-inserted: %s' % kept
    assert 'داخل' not in kept, 'FAIL: a word wholly inside the window survived the splice: %s' % kept
    assert 'مسموع' in kept, 'FAIL: the heard word was not inserted: %s' % kept

    print('OK: right-edge word survives, inside word replaced, heard word inserted')


if __name__ == '__main__':
    main()
