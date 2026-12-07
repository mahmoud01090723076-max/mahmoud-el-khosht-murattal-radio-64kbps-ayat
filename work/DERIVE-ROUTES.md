# DERIVE-ROUTES: the mapping behind work/derive_routes.py

The gate requires every placement row to name which of the six routes placed its cut:
`silence_midpoint`, `voiced_word_edge`, `second_decode_voiced_edge`, `segment_route`, `run_in_token`,
`stepped_threshold`. No published row carried one, so the gate refused the whole corpus with VERSION 70.
This pass fills the field where the record already states it and writes the third state (`null`: nobody
determined it) everywhere else. It was run once, on 8 Dec 2026, over 94 records and both families
(`bounds_<surah>.json` and `spans_<surah>.json`).

## The order of evidence

1. A row that already carries one of the six routes keeps it. 28 rows.
2. A row whose `placed_by` names one of the five mapped families takes that family's value. 257 rows.
3. Otherwise, a row whose `cut_s` is the midpoint of its own measured run to within 0.002 s takes
   `silence_midpoint`: the row's numbers state it. 3,751 rows.
4. Otherwise `cut_kind` is `null`, and `cut_kind_derived.why` says what was missing. 10 rows.

A `spans` row carries no run of its own, so it takes the outcome of the `bounds` row of the same
boundary and its marker says so (`from the bounds row of the same boundary`). 4,022 spans rows. The 14
spans rows with no bounds row are the `000` basmala files, whose cut is placed at the head's silence run
and is not described by a bounds row; they are `null`.

The tolerance is 0.002 s. One mp3 frame at 44.1 kHz is 26.1 ms, so 2 ms is a thirteenth of a frame: a
midpoint match inside 2 ms is not a frame artefact and cannot be produced by rounding.

## The five mapped families

| names found in `placed_by` | route | why |
| --- | --- | --- |
| `segment route`, `SEGMENT-RESOLVE`, `SEGMENT`, `SEGMENT (by hand, my_place.py)` | `segment_route` | the read's words were resolved into a segment and the cut is that segment's edge |
| `run inside the first heard token`, `RUN-INSIDE-MERGED-TOKEN`, `RUN-INSIDE-MERGED-TOKEN (window_reread)` | `run_in_token` | the cut sits inside the first heard token, at the run found there |
| `main ruling 7 Dec 2026`, `run midpoint`, `hand, same rule` | `silence_midpoint` | the cut is the midpoint of a measured pause |
| `SECOND-DECODE-VOICED-EDGE`, `SECOND-DECODE` | `second_decode_voiced_edge` | the cut is the second decode's word edge, where the first had none |
| `stepped threshold`, `stepped threshold (align_boundaries)`, `BUILD-THRESHOLD`, `LADDER-double` | `stepped_threshold` | the cut came from a stepped threshold on the envelope or a ladder step, not a measured pause |

Five decisions, 272 rows. The remaining names found in `placed_by` were **not** mapped, because they say
how a row was read or what the seam looked like, not which route placed it: `TRANSPARENT-SEAM` (4),
`ENVELOPE-PLACEMENT` (2), `envelope run midpoint after the word edge missed it by 81 ms` (1),
`WINDOWED-RE-READ` (1). Each of those eight rows had its cut exactly at its own run midpoint, so step 3
decided it as `silence_midpoint` and the marker records both the numbers and the fact that its
`placed_by` names something the mapping does not cover. Mapping them by name would have been the
nearest-match this pass refuses to make.

One row is worth naming because the class and the rule instance point different ways: 033 b35
(`least_voiced_instant`, `placed_by` `RUN-INSIDE-MERGED-TOKEN`) is `run_in_token` by the mapping, and its
`cut_kind_derived` records that its cut is also its run midpoint to 0.0005 s. The class follows the rule
that placed it; the numbers are kept beside it for the next audit.

## What is left in the queue

* 10 bounds rows are `cut_kind: null`. Two are 003 b74 and b179, which record a `contiguous_join`, and
  the six-value set has no value for a join: the row says something the enum cannot say, so it says
  nothing rather than the wrong thing. The other eight carry no measured run at all: 011 b19, b29, b49,
  b85, b99; 029 b61; 030 b1, b19.
* 14 spans rows are `null` with `no bounds row for this file`: they are the `000` basmala files, whose cut
  is placed at the head's silence run and is not described by a bounds row.
* 24 voiced rows in 14 surahs carry no `placed_by`, so the gate refuses them (RECORD 60) and those surahs
  stay red. In the bounds family, 19 rows in 11 surahs: 003 b74 b179, 011 b19 b29 b49 b85 b99, 019 b20,
  029 b61, 030 b1 b19, 083 b5 b23, 087 b13, 091 b9 b11, 095 b3, 104 b8, 109 b3. In the spans family, 5
  more in 022, 023 and 024 (022 b20 b32, 023 b6 b82, 024 b23). Eight of the 24 are rows the thirteen-row
  repair list already names (083 b5 b23, 087 b13, 091 b9 b11, 095 b3, 104 b8, 109 b3), so that repair
  closes them. The rest need a person to name the rule.

## What this pass did not do

It invented no `placed_by`: a row that was not placed by a named rule still has none. It measured
nothing: `match_ratio` and `digits_stripped` are `null` on all 8,082 rows, and null is the state that
says nobody measured them. It did not touch `cut_s`, `run`, `status` or any audio fact.

Counts from the run: kept 28, mapped 257, derived 3,751, not determined 10, spans from the bounds row
4,022, spans with no bounds row 14, `match_ratio` null 8,082, `digits_stripped` null 8,082. After the
pass, 80 of 94 records carry no placement refusal; the 14 that do are listed above.
