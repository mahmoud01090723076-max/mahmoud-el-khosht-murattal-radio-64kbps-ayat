# Ledger, one place, as of 8 Dec 2026 01:50 — pushing box

Reconstructed from messages in one file so the next lane does not have to rebuild it. Counts are
measured on origin/main after a fetch (128 tree 1fac2e6, 64 tree f0fe3c9), never quoted from a message.

## Re-issues owed

| surah | why | state |
| --- | --- | --- |
| 011 | the lane's re-issue (records) | held by the lane |
| 012 | first issue; will be re-issued once more for a zero-form hole_routes | **held: the package does not cut** |
| 013 | re-issued for the hole-count wording | **held: the package does not cut** |
| 014 | re-issued for the hole-count wording (distinct-2-routes-3 with one recovered stretch is the correct form) | **held: the package does not cut** |
| 015 | re-issued for the hole-count wording | **held: the package does not cut** |
| 003, 005, 025, 037, 038, 080 | the 001 row still claimed start_s 0.0 and the whole head inside 001; the audio was already re-cut. Repaired in the record, span_correction on each row, landed 1fac2e6 / f0fe3c9 | done |

025 is on both lists: its 001 row was stale and it is also one of the owner's four re-issues.

The four packages 012-015 are held for one reason, the same on each: the read inside the package
carries repairs that the shipped spans and bounds records do not carry. work/cut_package.py refuses to
cut a package whose record cannot show what the read repaired, because a repair in the audio and not in
the record makes a later audit impossible. Nothing has been cut and nothing pushed.

## Open work, in order

1. The 32 rows that name no rule (17 bounds decisions, 15 spans rows that mirror them, plus 019097
   which has no bounds counterpart). The eight nulls in 011, 029 and 030 are ruled: measure the ladder
   and the far-side run search, put the facts block on the row, and let the measurement name the rule.
   The nine classed rows need a person to name the rule instance.
2. match_ratio and digits_stripped are null on all 94 records, 8,082 rows each. The not-measured line
   carries it; measuring them is a re-read.
3. 043 and the nine 033-041 packages.
4. METHOD additions, and the six corrections plus the 72 generated rows are done (78 landed, see
   work/QUEUE.md item 5).

## What is landed and green

- work/gate.py: seven cut_kind values including contiguous_join, which must name its two tokens; the
  three-state fields; the count predicate as a function; the English branch labelled in the record as a
  guard that has never fired on real audio.
- Fixtures: 10 of 10 here, 0 of 10 on 457b63f, 8 of 10 on d7a930a (the two new checks fail there).
- 78 basmala rows derived (every split inside its run, equal to the run midpoint to 0.0008 s, 000 + 001
  equal to the published first cut to 0.0008 s). COUNT passes for all 92 surahs that have a 000.
