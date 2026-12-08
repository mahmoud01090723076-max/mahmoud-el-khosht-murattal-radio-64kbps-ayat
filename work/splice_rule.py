"""splice_rule.py -- the one predicate a repair pass uses, for the delete and for the insert.

A word belongs to a window if its MIDPOINT falls inside it. The published repair_holes.py used the
START of a word to decide what to delete and the MIDPOINT to decide what to insert, so a word whose
start sat inside the window and whose midpoint fell outside was deleted and never put back. That is
how فأدق, أراد, وإنما, هدار, وكسته, مكفرت and محيط left their reads.
"""

PAD = 0.25


def in_window(w, a0, b0, pad=PAD):
    return a0 - pad <= (w['s'] + w['e']) / 2.0 <= b0 + pad


def splice_words(words, a0, b0, got, pad=PAD):
    """Delete what the window owns, insert what was heard. Empty pass changes nothing."""
    if not got:
        return list(words), False
    out = [w for w in words if not in_window(w, a0, b0, pad)] + list(got)
    out.sort(key=lambda w: w['s'])
    return out, True
