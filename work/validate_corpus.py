#!/usr/bin/env python3
"""validate_corpus.py - four counts over a corpus, in one command.

The four, in the order the owner asked for them:

  1. surahs with no boundary-0 row in bounds_<surah>.json
  2. surahs with no file row for the head in spans_<surah>.json (a row whose file is <surah>000), with 001
     and 009 exempt by name: al-Fatiha's basmala is its ayah 1, and at-Tawba has no basmala at all
  3. surahs whose head's end disagrees with the FIRST AYAH FILE's start by more than HEAD_TOL, plus, as
     information, the same comparison against the b1 CUT - which is a different boundary and therefore
     disagrees by seconds for most surahs by construction, not by defect
  4. rows whose cut_kind is outside the enum, and rows whose cut_kind its own numbers deny
  5. rows whose placed_by is outside its enum, over bounds and spans both - because a validator that
     checks one enum has told you the other one was not checked

Count 3 is the one that finds a wrong b1: where the head's end and the b1 cut disagree, the b1 cut is the
wrong one. The 000 end is measured on its own as the midpoint of the run after the basmala and is never
derived from the b1 cut, so the measurement wins and the b1 cut moves.

Only files named exactly bounds_<3 digits>.json and spans_<3 digits>.json are read. A snapshot or a .clean
copy in the same directory is not a live row and is listed separately rather than counted.

    python3 work/validate_corpus.py --tree /tmp/rel4
    python3 work/validate_corpus.py --tree /tmp/rel4 --json /tmp/validate.json
"""
import argparse, collections, glob, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import derive_routes as D

KINDS = ('silence_midpoint', 'voiced_word_edge', 'second_decode_voiced_edge', 'segment_route',
         'run_in_token', 'stepped_threshold', 'contiguous_join')
# one mp3 frame at 44.1 kHz is 1152 samples = 26.122 ms; one PCM sample is 22.7 us. The head's end is
# stored to a millisecond, so the smallest disagreement that is not rounding is 1 ms, and that is the
# threshold used here. Raise it to 26.122 ms if the question is "disagrees by more than one mp3 frame".
# the approved vocabulary of 8 Dec 2026, ten tokens plus null-with-a-reason. measured_muqattaat and
# unmapped_family are not values: the first left the cut_kind enum by ruling, the second becomes null with
# the reason in placed_by_note.
PLACED_BY = ('measured_run_midpoint', 'envelope_run_midpoint', 'segment_route', 'run_in_token',
             'build_threshold', 'stepped_threshold', 'contiguous_join', 'voiced_word_edge',
             'second_decode_voiced_edge', 'silence_run_no_rule')
HEAD_TOL = 0.001
# the two surahs the 000 convention exempts, and why. A gap here is correct, not missing work.
HEAD_EXEMPT = {'001': "al-Fatiha: the basmala is its ayah 1, so there is no separate head",
               '009': "at-Tawba: the surah has no basmala at all"}

ap = argparse.ArgumentParser()
ap.add_argument('--tree', default='.')
ap.add_argument('--json')
ap.add_argument('--head-tol', type=float, default=HEAD_TOL)
a = ap.parse_args()

import subprocess
def _commit(tree):
    try:
        out = subprocess.run(['git', '-C', tree, 'rev-parse', '--short', 'HEAD'],
                             capture_output=True, text=True, timeout=20)
        c = out.stdout.strip()
        if not c:
            return 'no commit'
        b = subprocess.run(['git', '-C', tree, 'rev-parse', '--abbrev-ref', 'HEAD'],
                           capture_output=True, text=True, timeout=20).stdout.strip()
        return c + (' (' + b + ')' if b and b != 'HEAD' else ' (detached)')
    except Exception as e:
        return 'commit unreadable: %s' % e

TREE_ID = '%s @ %s' % (os.path.abspath(a.tree), _commit(a.tree))


def say(s):
    print('%s  [%s]' % (s, TREE_ID))

work = os.path.join(a.tree, 'work')
live_bounds = {}
other = []
for f in sorted(glob.glob(os.path.join(work, 'bounds_*.json'))):
    m = re.fullmatch(r'bounds_(\d{3})\.json', os.path.basename(f))
    if m:
        live_bounds[m.group(1)] = f
    else:
        other.append(os.path.basename(f))
live_spans = {}
for f in sorted(glob.glob(os.path.join(work, 'spans_*.json'))):
    m = re.fullmatch(r'spans_(\d{3})\.json', os.path.basename(f))
    if m:
        live_spans[m.group(1)] = f
    elif os.path.basename(f) not in other:
        other.append(os.path.basename(f))

b1_gap = []
has_b0 = []
no_b0 = []
no_head_row = []
head_disagrees = []
head_cannot_check = []
out_of_enum = collections.Counter()
pb_out = collections.Counter()
pb_out_rows = []
spans_pb_out = collections.Counter()
contradicted = collections.Counter()
contradicted_rows = []
heads = []

for s in sorted(live_bounds):
    B = json.load(open(live_bounds[s], encoding='utf-8'))
    rows = B.get('rows', [])
    by_b = {r.get('boundary'): r for r in rows}
    if 0 not in by_b:
        no_b0.append(s)
    else:
        r0 = by_b[0]
        run0 = r0.get('run') or []
        has_b0.append((s, r0.get('cut_s'), run0,
                       round((run0[0] + run0[1]) / 2.0, 3) if len(run0) == 2 else None,
                       r0.get('cut_kind'), r0.get('placed_by')))
    for r in rows:
        v = r.get('cut_kind')
        if v is not None and v not in KINDS:
            out_of_enum[str(v)] += 1
        pv = r.get('placed_by')
        if pv is not None and pv not in PLACED_BY:
            pb_out[str(pv)] += 1
            pb_out_rows.append((s, r.get('boundary'), pv))
        bad = D.contradictions(v, r) if v in KINDS else []
        if bad:
            contradicted[v] += 1
            contradicted_rows.append((s, r.get('boundary'), v, bad[0]))
    head = None
    if s in live_spans:
        S = json.load(open(live_spans[s], encoding='utf-8'))
        for row in S.get('files', []):
            pv = row.get('placed_by')
            if pv is not None and pv not in PLACED_BY:
                spans_pb_out[str(pv)] += 1
        head = [r for r in S.get('files', []) if str(r.get('file')) == '%s000' % s]
        head = head[0] if head else None
    if head is None:
        no_head_row.append(s)
        continue
    b1 = by_b.get(1)
    first = None
    if s in live_spans:
        first = [r for r in json.load(open(live_spans[s], encoding='utf-8')).get('files', [])
                 if str(r.get('file')) == '%s001' % s]
        first = first[0] if first else None
    if b1 is not None and b1.get('cut_s') is not None and head.get('end_s') is not None:
        b1_gap.append((s, round(float(head['end_s']), 3), b1.get('cut_s'),
                       round(float(b1['cut_s']) - float(head['end_s']), 4)))
    if first is None or head.get('end_s') is None or first.get('start_s') is None:
        head_cannot_check.append(s)
        continue
    d = float(first['start_s']) - float(head['end_s'])
    heads.append((s, round(float(head['end_s']), 3), first.get('start_s'), round(d, 4)))
    if abs(d) > a.head_tol:
        head_disagrees.append((s, round(float(head['end_s']), 3), first.get('start_s'), round(d, 4)))

say('corpus: %d live bounds files, %d live spans files; %d non-live files in work/ (%s)'
      % (len(live_bounds), len(live_spans), len(other), ', '.join(sorted(other)[:6]) or 'none'))
say('1. surahs with no boundary-0 row: %d of %d %s' % (len(no_b0), len(live_bounds), no_b0))
gaps = [x for x in no_head_row if x not in HEAD_EXEMPT]
exempt = [x for x in no_head_row if x in HEAD_EXEMPT]
for x in has_b0:
    print('   the one that does: %s boundary 0 cut %s run %s midpoint %s cut_kind %s placed_by %s'
          % x)
say('2. surahs with no file row for the head: %d %s' % (len(gaps), gaps))
print('   exempt by name and not counted: %d %s' % (len(exempt), {x: HEAD_EXEMPT[x] for x in exempt}))
say('3. surahs whose head end disagrees with the FIRST AYAH FILE start by more than %.4f s: %d'
      % (a.head_tol, len(head_disagrees)))
for x in head_disagrees:
    print('     %s  head end %s  b1 cut %s  delta %s' % x)
print('   (information) head end against the b1 CUT, a different boundary: %d surahs, median gap %.3f s'
      % (len(b1_gap), sorted(x[3] for x in b1_gap)[len(b1_gap) // 2] if b1_gap else 0.0))
for x in sorted(b1_gap, key=lambda r: abs(r[3]))[:3]:
    print('     smallest gap %s  head end %s  b1 cut %s  delta %s' % x)
if head_cannot_check:
    print('     could not check (no b1 row or no end): %s' % head_cannot_check)
say('4. rows whose cut_kind is outside the enum: %d %s' % (sum(out_of_enum.values()), dict(out_of_enum)))
print('   rows whose cut_kind its own numbers deny: %d %s' % (sum(contradicted.values()), dict(contradicted)))
for x in contradicted_rows[:10]:
    print('     %s b%s %s - %s' % x)
say('5. rows whose placed_by is outside its enum: bounds %d %s, spans %d %s'
      % (sum(pb_out.values()), dict(pb_out), sum(spans_pb_out.values()), dict(spans_pb_out)))
for x in pb_out_rows[:10]:
    print('     %s b%s placed_by %r' % x)

if a.json:
    json.dump({'no_boundary_0': no_b0, 'no_head_row': no_head_row,
               'head_disagrees': head_disagrees, 'out_of_enum': dict(out_of_enum),
               'contradicted': dict(contradicted), 'heads': heads,
               'placed_by_out_bounds': dict(pb_out), 'placed_by_out_spans': dict(spans_pb_out),
               'placed_by_out_rows': pb_out_rows,
               'non_live_files': other}, open(a.json, 'w', encoding='utf-8'), indent=1)
    print('written %s' % a.json)
