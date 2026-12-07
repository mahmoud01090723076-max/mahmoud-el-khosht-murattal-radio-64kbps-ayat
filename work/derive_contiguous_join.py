#!/usr/bin/env python3
"""derive_contiguous_join.py [--apply] -- the seventh cut_kind, derived from the row's own numbers.

The owner's ruling of 8 Dec 2026 defines the value: a cut placed where no silence run carries the
boundary and the read's tokens are contiguous across it, so the boundary is carried by the word edges
and not by a pause. The row must name the two tokens whose edges it sits between.

This tool derives it only where the row's own facts already say all of that:

  no silence run at any ladder step   facts.silence_run_at_any_ladder_step is False
  the tokens are contiguous           facts.word_gap_s is 0.0 and facts.prev_word_end_s equals
                                      facts.next_word_start_s
  two tokens to name                  last_word_heard and first_word_heard, both non-empty

A row that states "no pause at any step" in its status but carries no facts block cannot show the
contiguity, so it stays null: a status string is a claim and the facts block is the measurement. It is
reported, never backfilled on the strength of the ruling alone.
"""
import json
import os
import sys

TREE = {'128': '/home/sandbox/work/push_128', '64': '/home/sandbox/work/push_64'}
TOL = 0.002


def derive(row):
    """(tokens, evidence) when the row's own numbers say contiguous join, else (None, why)."""
    f = row.get('facts') or {}
    last = row.get('last_word_heard')
    first = row.get('first_word_heard')
    if not (isinstance(last, str) and last.strip() and isinstance(first, str) and first.strip()):
        return None, 'no two tokens named'
    if f.get('silence_run_at_any_ladder_step') is not False:
        return None, 'the facts block does not say a silence run was absent at every ladder step'
    if f.get('word_gap_s') != 0.0:
        return None, 'word_gap_s is %r, not 0.0' % (f.get('word_gap_s'),)
    if f.get('prev_word_end_s') is None or f.get('next_word_start_s') is None \
            or abs(float(f['prev_word_end_s']) - float(f['next_word_start_s'])) > TOL:
        return None, 'the two word edges do not meet (prev %r, next %r)' % (
            f.get('prev_word_end_s'), f.get('next_word_start_s'))
    return {'last_token': last, 'first_token': first}, {'word_gap_s': f.get('word_gap_s'),
                                                         'prev_word_end_s': f.get('prev_word_end_s'),
                                                         'next_word_start_s': f.get('next_word_start_s'),
                                                         'silence_run_at_any_ladder_step': False,
                                                         'cut_s': row.get('cut_s')}


def main():
    apply_ = '--apply' in sys.argv
    derived = stayed = 0
    import re
    RX = re.compile(r'^bounds_(\d{3})\.json$')
    for s in sorted({m.group(1) for p in os.listdir(os.path.join(TREE['128'], 'work'))
                     if (m := RX.match(p))}):
        pb = os.path.join(TREE['128'], 'work', 'bounds_%s.json' % s)
        ps = os.path.join(TREE['128'], 'work', 'spans_%s.json' % s)
        b = json.load(open(pb, encoding='utf-8'))
        sp = json.load(open(ps, encoding='utf-8'))
        touched = False
        for r in b['rows']:
            if r.get('cut_kind') is not None:
                continue
            tok, ev = derive(r)
            if tok is None:
                if r.get('voiced_cut') or r.get('status'):
                    print('%s b%-4s stays null: %s' % (s, r.get('boundary'), ev))
                stayed += 1
                continue
            rule = (r.get('facts') or {}).get('rule') or r.get('status') or ''
            r['cut_kind'] = 'contiguous_join'
            r['contiguous_join'] = tok
            r['placed_by'] = rule
            r['cut_kind_derived'] = {
                'rule': ('cut placed where no silence run carries the boundary and the read tokens are '
                         'contiguous across it'),
                'tol_s': TOL, 'evidence': ev, 'tokens': tok,
                'derived_from': "the row's own facts block (word gap, word edges, ladder result)"}
            print('%s b%-4s contiguous_join  %s | %s  (gap %s, edges %s = %s)' % (
                s, r['boundary'], tok['last_token'], tok['first_token'], ev['word_gap_s'],
                ev['prev_word_end_s'], ev['next_word_start_s']))
            derived += 1
            touched = True
            # the spans row of the same boundary takes the outcome and says where it came from
            for f in sp.get('files') or []:
                if str(f.get('file', '')).endswith(str(r.get('after_ayah'))):
                    f['cut_kind'] = 'contiguous_join'
                    f['contiguous_join'] = tok
                    f['placed_by'] = rule
                    f['cut_kind_derived'] = {
                        'rule': ('cut placed where no silence run carries the boundary and the read '
                                 'tokens are contiguous across it'),
                        'tol_s': TOL, 'tokens': tok,
                        'derived_from': 'the bounds row of the same boundary (b%s)' % r['boundary']}
                    print('   spans %s takes it from the bounds row of the same boundary' % f['file'])
        if apply_ and touched:
            open(pb, 'w', encoding='utf-8').write(json.dumps(b, ensure_ascii=False, indent=1))
            open(ps, 'w', encoding='utf-8').write(json.dumps(sp, ensure_ascii=False, indent=1))
            for ed in ('128', '64'):
                for name, obj in (('bounds', b), ('spans', sp)):
                    p = os.path.join(TREE[ed], 'work', '%s_%s.json' % (name, s))
                    open(p, 'w', encoding='utf-8').write(json.dumps(obj, ensure_ascii=False, indent=1))
    print('\n%d rows derived%s, %d stayed null' % (derived, '' if apply_ else ' (dry run)', stayed))


main()
