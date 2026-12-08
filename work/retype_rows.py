#!/usr/bin/env python3
"""retype_rows.py - apply a declared list of cut_kind re-typings to a tree, and nothing else.

Input is a JSON list of rows, each {"surah": "072", "boundary": 13, "to": "silence_midpoint",
"why": "..."} . For each row it writes the bounds row's cut_kind, moves the old value into
cut_kind_derived.re_derived with the reason, and writes the same cut_kind onto the paired spans row (the
file whose name is <surah><boundary zero-padded>) because a spans row carries the boundary row's field and
must move with it. Every other field, and every file's formatting, is left exactly as it was.

    python3 work/retype_rows.py --tree /tmp/rel3 --rows /tmp/retype.json            # dry run
    python3 work/retype_rows.py --tree /tmp/rel3 --rows /tmp/retype.json --apply
"""
import argparse, json, os


def rewrite(path, data, original):
    for kw in ({'ensure_ascii': False, 'indent': 1}, {'ensure_ascii': False, 'indent': 2},
               {'ensure_ascii': False}, {'ensure_ascii': True, 'indent': 1},
               {'ensure_ascii': True, 'indent': 2}):
        if json.dumps(json.loads(original), **kw) == original:
            open(path, 'w', encoding='utf-8').write(json.dumps(data, **kw))
            return kw
    raise SystemExit('%s is in a format this tool cannot rewrite without reformatting it; refusing' % path)


ap = argparse.ArgumentParser()
ap.add_argument('--tree', default='.')
ap.add_argument('--rows', required=True)
ap.add_argument('--apply', action='store_true')
a = ap.parse_args()

spec = json.load(open(a.rows, encoding='utf-8'))
by_surah = {}
for r in spec:
    by_surah.setdefault(str(r['surah']).zfill(3), []).append(r)

done = []
for s, rows in sorted(by_surah.items()):
    bp = os.path.join(a.tree, 'work', 'bounds_%s.json' % s)
    braw = open(bp, encoding='utf-8').read()
    B = json.loads(braw)
    sp = os.path.join(a.tree, 'work', 'spans_%s.json' % s)
    sraw = open(sp, encoding='utf-8').read() if os.path.exists(sp) else None
    S = json.loads(sraw) if sraw else None
    srows = {r.get('file'): r for r in (S or {}).get('files', [])}
    touched = False
    for want in rows:
        b = want['boundary']
        row = [r for r in B['rows'] if r.get('boundary') == b]
        if not row:
            print('  %s b%s: no such bounds row - refused' % (s, b))
            continue
        row = row[0]
        old = row.get('cut_kind')
        if old == want['to']:
            print('  %s b%s: already %s' % (s, b, old))
            continue
        row['cut_kind'] = want['to']
        cd = row.get('cut_kind_derived') if isinstance(row.get('cut_kind_derived'), dict) else {}
        cd = dict(cd)
        cd['re_derived'] = 'was %r; %s' % (old, want['why'])
        row['cut_kind_derived'] = cd
        if want.get('note'):
            row['placed_by_note'] = want['note']
        srow = srows.get('%s%03d' % (s, b))
        if srow is not None:
            srow['cut_kind'] = want['to']
            scd = srow.get('cut_kind_derived')
            if isinstance(scd, dict):
                scd = dict(scd)
                scd['re_derived'] = 'was %r; %s' % (old, want['why'])
                srow['cut_kind_derived'] = scd
        touched = True
        done.append((s, b, old, want['to']))
        print('  %s b%-4s %-24s -> %-18s spans row %s' % (s, b, old, want['to'],
                                                         'moved' if srow is not None else 'absent'))
    if touched and a.apply:
        rewrite(bp, B, braw)
        if S is not None:
            rewrite(sp, S, sraw)
print('%s: %d rows' % ('APPLIED' if a.apply else 'DRY RUN', len(done)))
