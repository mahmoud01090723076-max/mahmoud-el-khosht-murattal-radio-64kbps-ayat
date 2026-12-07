# Row schema, generation B (bounds_<surah>.json rows, spans_<surah>.json files)

Generation B is the current row generation. A row is generation B when it carries the four fields
below with these semantics. Field names alone are not enough: a row with the right names and the
wrong semantics passes the gate and lies about the cut.

## bounds_<surah>.json -> rows[]  (one row per ayah boundary, n+1 rows for a surah with a 000)

Carried from generation A:
- boundary (int), after_ayah, before_ayah (str, zero-padded "011019")
- last_word, first_word (str): the two words either side of the boundary, as text
- last_word_heard, first_word_heard (str): what the read heard for each of those two words
- status (str): cut | resolved-by-segment | voiced-cut... | contiguous... | unpaired...
- run (list): the silence run(s) the cut was placed on, [start_s, end_s, rms]
- cut_s (float): the cut instant, seconds from the master's start
- segments, straddled_locator_first, segment_anchor_first, resolved_by_segment: the segment route's evidence

Generation B fields, all four required:
- match_ratio (float|null): mean of difflib.SequenceMatcher ratios for (last_word vs last_word_heard)
  and (first_word vs first_word_heard), letters only after stripping harakat and tatweel.
  null means not measured, and null is the honest value; it is a work-queue line, not a pass.
- digits_stripped (list of str, or null): the digit strings removed from the heard text before
  comparing. A boolean here is wrong; the gate rejects it. [] means nothing was stripped.
- cut_kind (str): one of exactly seven - silence_midpoint, voiced_word_edge, second_decode_voiced_edge,
  segment_route, run_in_token, stepped_threshold, contiguous_join. "silence", "segment", "voiced"
  and "word-edge" are not values; the gate refuses them.
  silence_midpoint names the route, not the choice among runs: where more than one silence run lay
  between the two speech segments, the aligner takes one by the read's word edge and records which in
  run_choice with runs_between (007 boundary 170 is the worked example). The cut is still that run's
  midpoint; which pause it was is a separate fact and it lives on the row.
- placed_by (str): the instrument that placed the cut, e.g. measured-run-midpoint,
  segment_resolve, word-edge-flagged, basmala-rule.

Voiced-cut rows additionally carry a facts block with the ladder: the threshold rungs measured
(0.02 down to 0.0004), the run found at each rung, the published cut, the chosen midpoint, and the
word-edge reading (ayah n's last word ends at the run's start, ayah n+1's first word starts at its
end) with clip_s = run_start - published_cut.

## spans_<surah>.json -> files[]  (one row per output file)

- file (str, "011019"), master (str), start_s, end_s (float): the span on the master
- plan_span, boundary_rule, cut_s, last_word, first_word, last_word_heard, first_word_heard, run
- 128, 64 (str): the two edition paths; dur_s, samples_44100, delta_samples
- sha1_12 (str), bytes (int): the 128k file's own digest and size
- head_silence_s, tail_silence_s (float): measured, not trimmed; the cut keeps all silence
- editions_identical (bool), first_heard_token, last_heard_token, tokens_heard
- match_ratio, digits_stripped, cut_kind, placed_by: same four fields, copied from the boundary row
  that closes the file (the basmala file takes placed_by "basmala-rule" and match_ratio null)
- hole routes: holes_1s / count_distinct / the 2 s subset / route (recovered | not-a-hole | split | open),
  so that counts and routes always sum

## Generation rule

Every row in both families must carry generation B and current values. VERSION 70 means the record
predates generation B: it is a work queue, and the fix is to measure and write the four fields,
never to fill them with a plausible value to clear the code.
