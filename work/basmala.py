#!/usr/bin/env python3
"""Where the basmala file 000 ends.

The rule is semantic, not positional: 000 ends at the midpoint of the last silence run before the first
word of ayah 1 - the silence between the basmala and the ayah. It holds whatever the head carries before
it: isti'adha, nothing, or a pause inside the basmala itself.

The positional reading (the third silence run of the head) is kept as a cross-check and recorded. When the
two disagree the surah is flagged rather than silently resolved.

Refuse when there is no silence run between the basmala and ayah 1: a 000 that starts mid-basmala is worse
than a surah that waits for a decision.
"""
import sys
sys.path.insert(0, 'work')
from env import load, runs

SR = 16000
THR, MINLEN = 0.003, 0.20


def _norm(t):
    return ''.join(ch for ch in t if ch.isalpha() or ch in 'ءآأؤإئ')


def boundary(master, words, positional_index=2, head_s=45.0):
    x = load(master)[:int(head_s * SR)]
    R, _ = runs(x, THR, MINLEN)
    if not R:
        raise ValueError('%s: no silence run in the first %g s of the head' % (master, head_s))
    last = None
    for i, w in enumerate(words[:25]):
        if _norm(w['w']) in (_norm('الرحيم'),):
            last = (i, w)
    if last is None:
        raise ValueError('%s: the basmala last word is not among the first 25 heard words; refusing to guess' % master)
    i, w = last
    after = [r for r in R if r[0] >= w['e'] - 0.05]
    if not after:
        raise ValueError('%s: no silence run between the basmala (ends %.3f) and ayah 1; refusing' % (master, w['e']))
    a, b, _m = after[0]
    idx = R.index(after[0])
    return {'b000': round((a + b) / 2, 3), 'run': [round(a, 3), round(b, 3)],
            'method': 'midpoint of the last silence run before the first word of ayah 1 (the silence after the basmala)',
            'basmala_last_word': w['w'].strip(), 'basmala_end_s': round(w['e'], 3),
            'runs_in_head': len(R), 'picked_run_index': idx + 1,
            'positional_index': positional_index + 1, 'agree': idx == positional_index}


if __name__ == '__main__':
    import json
    s = sys.argv[1].zfill(3)
    d = json.load(open('work/mainread_src/%s.json' % s, encoding='utf-8'))
    print(json.dumps(boundary('src/%s.mp3' % s, d['words']), ensure_ascii=False))
