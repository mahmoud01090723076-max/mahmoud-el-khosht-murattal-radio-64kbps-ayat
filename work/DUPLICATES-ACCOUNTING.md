# Duplicate accounting, 002 and 003 (8 December 2026)

Two different sets of duplicated tokens were found and both were removed. Neither surah's shipped read
carries an adjacent same-word pair with overlapping intervals: 0 in 002, 0 in 003.

## 002 البقرة
- 125 adjacent duplicate pairs at the chunk seams, removed by the clean pass. Every one is recorded in
  the read's `dropped_tokens` with reason "duplicate: same word heard again at the same instant".
- 15 further copies at splice windows, inserted beside a surviving original by the splice asymmetry,
  removed after the predicate fix and recorded in `duplicates_removed`.
- 0 kept. The clean rule admits a pair only when the two copies start within 0.15 s of each other, and a
  genuine repetition of a word cannot start before the first one ends, so a real repeat was never
  eligible. Sample shape: 474.15-475.63 against 474.26-475.60; 1912.20-1913.74 against 1912.22-1913.72.

## 003 آل عمران
- 66 seam duplicates removed by the clean pass, 11 splice copies removed after the fix, 0 kept.

## The chain the boundary audit was measured on
Clean pass, then restore and splice-copy removal, then the alignment that produced the 270 rows, then the
package. The 270-of-286 run-midpoint figure was measured on the post-dedupe read, which is the read that
ships, so there is no earlier dedupe state behind it.

## Why this is not record-only, and why it is here
Stripping seam duplicates moved no cuts in either surah: 003 0 of 200, 002 0 of 286 real (the single
difference being the muqatta'at row where the aligner proposes 13.36 and the record keeps the measured
20.020). The boundary audit in bounds_002.json (270 run midpoints, 15 segment_resolve, 1 measured
override) was measured on the post-dedupe read, which is the read that ships, so there is no earlier
dedupe state behind it.

## The property that makes the clean rule safe (002, 003, 004 and every lane using it)

A pair is admitted only when the two copies start within 0.15 s of each other, and a genuine repetition
cannot start before the first copy ends, so a word the reciter actually says twice is never eligible.
That is not a sampled reassurance, it is a property of the rule, and it is the difference between "we
checked and it was fine" and "this class of error cannot happen here". The three words lost tonight
elsewhere - سلاما at 56:25-26, صال in 055, من at 0.56 s in 007 - were all taken by a rule that did not
have that property.

## Caution: two duplicate rules, and they must not be merged

The corpus carries two: the 0.15 s start-proximity rule here, and the half-overlap-of-shorter-span rule
in the seam strip. Chunk-seam doublings are created by the stitching, so their two copies start together
by construction and 0.15 s is the right test. Source seam duplicates are not created that way, and
half-overlap is the only thing that separates a copy from a word there. Replacing one rule with the other
will either leave seam duplicates in place or start deleting words again.
