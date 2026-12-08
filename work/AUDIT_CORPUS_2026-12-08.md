# Corpus audit of the published El-Khosht murattal

Measured against origin/main of the 128k repository at `edd48e6` and of the 64k repository at
`e7ef9a2`, both fetched before listing. Every number below was read off the published tree or
measured on the published audio in this session; nothing is carried over from a record without
saying so.

**A hazard to meet before measuring anything here.** Two corpora are in play in this project: the
Khosht murattal, which is this document's subject, and the Minshawi build. They share surah numbers,
boundary numbers and a file-naming scheme, so `<surah><ayah>.mp3`, and a row that says "029062", names
a boundary without naming a tree - and the same name is two different files with two different audio.
On the night of 7-8 Dec that ambiguity cost a run: two rows from this document were sent to a lane
building the other corpus, which measured its own 029062 and reported a head silence where this tree
has speech at the head. Every row here is Khosht, from origin/main of the 128k and 64k repositories,
and every measurement in this document names its file by filename, byte size, sha1_12 and duration
for that reason.

## 1. What is published

- 94 surahs carry audio in the 128k edition: 4,125 mp3 files.
- 91 of those surahs carry a basmala file (`<surah>000.mp3`). The 64k edition matches: 91.
- The three without are الفاتحة, التوبة and المائدة. الفاتحة is the basmala itself and التوبة has
  none by the text, so **المائدة is the only surah where a basmala file is a gap rather than a rule.**
- On the previous head (`f823b6a`, 93 surahs) every published surah's ayah-file count equalled its
  canonical ayah count, 93 of 93, with no short surah. The check has not been re-run on the 94th
  surah added by `edd48e6`.
- **البقرة is not published at all** - no audio, no records, no gate log. The longest surah in the
  mushaf, 286 ayahs, is absent from both editions. This is a finding in its own right, not a gap in
  a check.
- النحل is not published either, and has no records; it is outside every sweep below.

## 2. The basmala file: where it comes from, and why المائدة passed without one

`work/backfill_000.py`, introduced in commit `7e45f96` (7 Dec 2026 09:12:56 +0200) together with
`work/gate.py` and `work/cut_package.py`. One commit carries the whole 000 concept.

Its rule: the 000 span is the head through the midpoint of the pause after the basmala (the third
silence run of the head, 0.003 RMS, 0.30 s); 001 is re-cut from that instant to its published end;
the split is proved by comparing 000 plus the new 001 against the published 001 duration to the
frame. Both editions are written, 64 transcoded from 128.

`work/gate.py` line 211 prints the count record with the basmala state in it, and it records absence
without failing:

    COUNT 005 files 128 120, 64 120, in the table 120, reference 120 ayahs, basmala 000 absent -> pass
    COUNT 019 files 128 99, 64 99, in the table 98, reference 98 ayahs, basmala 000 present -> pass

**The gate reports; it does not enforce.** That is how the one surah with a genuinely missing
basmala file passed its own gate. If the 000 is to be mandatory, that line has to fail on "absent".

## 3. Checks on the records

- **Check 5 (000 ends at the third head-silence midpoint, 001 begins at that instant).** After the
  span sweep (`b02d27e` 128k, `9b0933a` 64k) two surahs were still pre-sweep shape in both editions:
  المدثر and النبأ. Both were corrected in `8c50a3c` and now verify: المدثر 001 runs 14.059 to
  19.297 (span 5.238; 14.0590 + 5.2380 = 19.2970), النبأ 001 runs 12.588 to 19.149 (span 6.561;
  12.5880 + 6.5610 = 19.1490).
- **Durations measured on the audio, not read off a record.** الشورى 042000 is 13.3610 s and 042001
  is 4.8290 s, so its 000 took the head and 001 carries the حم letters to the first cut: the split is
  correct and there is no doubling at the seam. النبأ measures 12.5880 and 6.5610, matching its rows.
- **Record completeness.** 88 surahs complete at the earlier head; الفاتحة was missing only its gate
  log. No duplicate bounds files. (Not re-run on the 94-surah head.)

## 4. Placement: what the published record cannot tell you

Every boundary row in my six surahs (604 rows) carries `placed_by` null. Main's bounds files carry
three surah-level pairing numbers (expected, heard, paired) and no per-boundary `match_ratio`.

So the two tests that would catch a mis-placed boundary cannot be run from the published corpus:

- per-row `match_ratio` 0.0 on either side (the rule that a row with 0.0 must not ship);
- which route placed each boundary: segment_resolve, a measured silence-run midpoint, or the aligner's
  own cut on a flagged row.

The placement routes observed in the corpus, which a `placed_by` field would name:

1. segment_resolve, where two distinct segments are separated by exactly one measured run;
2. the measured midpoint of a silence run;
3. a voiced word edge where no pause exists at any threshold (recorded as a voiced cut);
4. segment_resolve on a measured pause with both words unpaired (ص 038 boundary 1; see 10);

and one route that must never appear: the aligner's own cut on a flagged row.

عبس boundary 36 is that last case, and it is a separate failure from anything to do with tokens: the
row asserted a cut at 209.360 with **no run field at all** - status "cut", no measurement behind it -
inside speech at source rms 0.241 before and 0.251 after. The correct cut is 210.620, the midpoint of
a 0.700 s run at 210.270-210.970. An assertion computed from the plan is not a measurement, and a
`placed_by` field would have shown at a glance that nothing placed it.

That was the state at the parent commit. On main the row is already corrected, at `aa93e8d`
(8 Dec 00:35:49): boundary 36 now carries `cut_s` 210.620, `run` 210.270-210.970, an `envelope` block
and `placed_by` BUILD-THRESHOLD, and the parent commit carried 209.360 with `placed_by` rule
VOICED-CUT. So this row is fixed in the published tree; the class is what remains.

Requirement going forward: every bounds row carries `placed_by`, `match_ratio` and both matched
words.

## 5. Numeral tokens in the read and the boundary

The read drops non-Arabic tokens into a `digits_stripped` list with their spans. Test: does a digit
token lie entirely inside the silence run a boundary used?

The defect this is aimed at was found by the 033-041 lane in a local build of يس that was never published (see below): يس boundary 1, a different failure from عبس 36 and unrelated to
it. The read split يسٓ into يا and سيد with a " 10" sitting in the silence between them; the pairing
took يا as ayah 1's last word and سيد as ayah 2's first, found them adjacent across that digit, and
chose the pause before يسٓ. In that build 036001 carried the isti'adha and basmala with no ayah text,
and 036002 carried ayahs 1 and 2 together. COUNT passed throughout, because COUNT compares files to
ayahs and never looks inside them. That is the adjacency defect: a digit making two words adjacent so
the pairing crosses a pause it should not cross.

What it actually was, from the lane's own paths and commits: a local build, never published. In the
033-041 lane's clone on branch `range-033-041` the master is `src/Surah-32024520195406.mp3`, and the
local build `128/036001.mp3` spanned 0.000-14.897 carrying the isti'adha at 0.100-7.100 and the
basmala at 8.780-14.100 with no ayah text, while `036002` carried ayah 1 and ayah 2 together. It was
corrected to 18.654 at 00:50, before any 036 audio left that workspace. Checked on origin/main: no
file named 036001 in either edition, no `bounds_036.json`. The wrong row survives only in
`work/bounds_036_before_b1.json` and in `/downloads/036-yasin.zip`, whose gate line reads 14.897 and
PASS.

The distinction worth keeping: the isti'adha and basmala sitting inside the 001 file is the method,
not a fault - every surah's 001 begins after the 000 split. What was wrong at 036 is that 001 carried
no ayah text at all and 002 carried two ayahs. So a head finding of the form "the basmala is inside
ayah 1's file" describes the intended shape; the question that separates a defect is whether that
file also carries the ayah's own first words. A file count cannot see the difference.

Result over 93 surahs (every surah with both a bounds and a spans file): **24 rows in 11 surahs.**
الأنبياء 033006, 033042; سبأ 034005, 034010; فاطر 035043; غافر 040056, 040058; فصلت 041012, 041036;
الواقعة 056004, 056006, 056009; المجادلة 058001; القيامة 075002, 075035, 075036, 075037; الإنسان
076003, 076009, 076010; النبأ 078013, 078035, 078036; النازعات 079017.

None shows the reported 036 signature. The file ending at each of those boundaries and the file starting there
are ordinary ayah files - الواقعة 4.978 s and 4.809 s, القيامة 7.866 s and 9.280 s, النبأ 9.551 s and
13.686 s - with no file long enough to hold two ayahs and none too short to hold text.

Reading: a digit inside the pause is common and benign. The damage reported at 036 came from the digit making two
words adjacent so the pairing crossed the pause, not from a digit being in the pause.

Limits: يس (036) itself has no bounds file on main - it is not published - so the reported defect could not be used to validate the
test; the per-row pairing test above cannot be run at all.

### 5a. NUMERAL-SKIP: the settled result

A numeral is what the recogniser emits where it cannot resolve a word. Two populations, and only one
is a defect.

**A numeral in a boundary's word slot: 5 rows corpus-wide.** Across 94 surahs and 4,034 bounds rows,
4,014 carry at least one of `first_word_heard` and `last_word_heard` (3,895 mid-surah rows carry both;
the 94 final-boundary rows carry only the last word, by structure; 25 mid-surah rows carry one of the
two), and exactly five of those have a numeral
occupying a boundary's word slot. All five are الفرقان: boundaries 8, 38, 42, 62, 74, heard as "5.",
"7.", "8.", "5.", "182". Twenty rows in seventeen surahs carry neither field and cannot be tested:
الحج 63; ص 1, 8; غافر 15; الدخان 36; ق 19; الذاريات 12; الممتحنة 12; الملك 7; القلم 8; الجن 13;
المزمل 3; القيامة 19; النبأ 2; الطارق 5; البلد 13; العلق 1, 7, 15; الزلزلة 5. They are named so
nobody reads 4,014 out of 4,034 as "the other twenty are clean".

Each of the five was re-read at pad 11 on beams 1 and 5, and every one has a word the record says is
missing, on the far side of a measured silence run:

- boundary 38: وَكُلًّا at 731.82-733.22, both beams (reference carries the tanween alif, the audio
  does not - a feature of the recitation, not a mismatch).
- boundary 42: أَرَءَيْتَ at 807.30-808.92, both beams.
- boundary 62: وَعِبَادُ at 1164.76-1166.24, both beams.
- boundary 74: أُو۟لَٰٓئِكَ at 1369.66-1371.06, both beams.
- boundary 8: a voiced word at 193.16-194.32, present and unidentified. Both beams return the
  isti'adha there; the envelope shows speech, not a sustained tone (f0 213.3 to 254.0 Hz, flatness
  0.22-0.32, rms 0.34-0.38, against the ident template's flatness 0.017-0.030 with f0 pinned), so the
  hallucination class is excluded and the slot carries a word.

**A numeral mid-row: 1,617 in 48 surahs.** (Counted from the 94 `digits_stripped` lists; an earlier draft said 59, which I could not reproduce.) These cost no reference word. مريم has 46; its 32 with a
free gap of a second or more were all decoded at pad 11 on both beams and recovered no word. Fourteen
of those gaps returned a different numeral at the same instant - 122. as 139., 182 as 11. and 20.,
5. as 3. - which is the numeral-instability test: a value that changes with the window is not in the
audio. Twenty-one of مريم's 46 sit over quiet gaps and twenty-five over voiced audio no word token
covers (pitch moving 6.6-7.8 semitones, flatness 0.14-0.27 against controls 0.17-0.25), and in all
five measured cases the previous word ends exactly where the numeral begins, so the span is uncovered
audio of the held-madd kind, not a lost word.

**What a numeral-skip row does to the cut.** All five الفرقان rows were cut at a word edge while a
measured pause sat on the far side of the numeral. Restoring the word and cutting at the run midpoint
moves each boundary later, in one direction: +0.45 s at boundary 8, +0.76 at 38, +1.06 at 42, +0.84
at 62, +0.86 at 74. These are expectations for the builder, from the envelope and the published cut
values, not a re-align: 025's read is in neither tree.

So a numeral-skip row is not a placement technique. It is a record of a failure that was recorded as
a success, and it moves the cut to the wrong side of the pause in one direction by roughly the width
of the pause.

## 6. Wrong-language tokens (reader reliability, not a defect class)

Every published record carries the first and last token each file's read heard. Scanning all 3,852
file rows in the 93 spans files for non-Arabic script gives 462 rows - an upper bound on rows to
inspect, not a count of defects. Three kinds: bare numbers ("5", "182"), numbers with a trailing
period ("7.", "10."), and one Latin letter ("I" in المطففين 082001, 23 heard against 7 expected).

Measured on مريم, whose read I hold: 46 non-Arabic tokens in a 1,047-word read. With each token's
span cut back to the part not covered by a neighbouring heard word, 21 sit on audio below a fifth of
the speech median (0.2544) and 25 on audio from a fifth to full speech level. Narrow reads at both
beams over the two at full speech level:

- 1088.30-1089.00 ("6."): beam 5 gives اخرج / حياة / ولا / يذكر and then **اشتركوا في القناة** at
  1091.64-1092.28; beam 1 gives الان there instead. The ident phrase is a hallucination template over
  a sustained stretch, reproduced here in a second surah at a different time.
- 1450.86-1451.56 ("3."): the digit sits inside وكلهم, heard at both beams. No defect.

**مريم closes with 0 reference words lost to 46 non-Arabic tokens.** The defect signature that does
matter is the Arabic pairing failing to open a file on its own first word: النبأ 078001, 13 heard
against 6 expected, opens_ratio 0.0. My six open on their own first word every time - 98 مريم,
135 طه, 112 الأنبياء, 78 الحج, 118 المؤمنون, 64 النور.

Coverage of this sweep: only 18 surahs have a read on main (`work/mainread_src/`, listed in
`work/reads.sha256`): 001, 003, 005, 008, 009, 010, 011, 074, 075, 076, 077, 078, 079, 093, 101, 108,
112, 114. The other 75 published surahs went out as records-only packages with no read landed, so
they cannot be checked this way at all.

## 7. Duplicate tokens in my six reads

Adjacent duplicate pairs after diacritic normalisation: مريم 2, طه 1, الأنبياء 0, الحج 0,
المؤمنون 38, النور 149. Twelve of المؤمنون's and nineteen of النور's sit within 12 s of a multiple of
180 s, the chunk length, so those are chunk-seam duplicates. مريم's (339.04, 392.66) and طه's (31.06)
are not near a multiple and are more likely repair splices.

**Strip test, النور.** Removing all 148 duplicates and re-running the aligner on the same audio at the
same settings: 0 segment changes, 0 status changes, 0 changes to either heard word of any boundary.
The surah pairing counter moves, though - paired 1303 before, 1302 after. One reference word lost its
partner per 148 removals, which is the measured version of the rate the other lanes estimated. Cuts
alone do not show it. The read was not changed; the strip exists only in /tmp.

## 8. Still open

- Two holes reported by other lanes and not measured here: محمد 047 at 852.835-856.920 and الأحزاب
  033 at 972.883-974.620.
- The 28 stretches found at a 1.0 s floor in my six surahs (مريم 3, طه 7, الأنبياء 1, الحج 6,
  المؤمنون 2, النور 9) are **unclassified**. Each is a stretch of audio carrying no heard word that
  `find_holes` at the 2.0 s floor cannot see. What that costs: a lost word whose gap is under 2 s
  would sit in that list unremarked, so for these six surahs the corpus cannot yet say that no word
  was lost in a sub-2-second gap. One of the 28 is already known benign - مريم 880.36-881.43 is the
  boundary-49 silence run SEGMENT-RESOLVE placed at 880.734 - which leaves 27 to classify into held
  madd, stretched end, alternate spelling or real drop.
- The ten rows that carry status "voiced-cut: no pause at any step, cut at the read word edge" -
  آل عمران 74 and 179; هود 19, 29, 49, 85, 99; العنكبوت 61; الروم 1 and 19 - are now measured; see 9.
  Nine of the ten are refuted clearances, one (الروم 1) is a content question, and none of them may
  keep the sentence "no pause at any step".
- Reconstruction diff per repair window, and the three zero-word repair passes (المائدة twice on
  3471.910-3479.985, يونس once on 1421.534-1428.030) at pad 6 s beam 5.

## 9. The ten voiced-cut rows, measured on the published audio

For each row the published file that ends at the boundary and the published file that starts there
were taken from origin/main and decoded to 16 kHz mono. Silence runs searched at 0.003 RMS with a
0.30 s minimum, over the last 3.0 s of the ending file and the first 2.0 s of the starting file; rms
of the last 200 ms before the cut and the first 200 ms after it. Every number below is a measurement
on that audio, not a field read from a record.

| surah | b | cut_s | ending file s | starting file s | run in last 3 s | run in first 2 s | sound after cut before the pause | rms before / after |
|---|---|---|---|---|---|---|---|---|
| آل عمران | 74 | 2033.58 | 11.80 | 51.31 | none | 0.60-1.55 (0.95 s) | 0.60 s | 0.10864 / 0.11326 |
| آل عمران | 179 | 4956.25 | 44.33 | 38.55 | none | 0.29-1.37 (1.08 s) | 0.29 s | 0.21499 / 0.16416 |
| هود | 19 | 538.58 | 15.01 | 32.43 | none | 0.10-1.81 (1.71 s) | 0.10 s | 0.16803 / 0.02994 |
| هود | 29 | 777.63 | 30.60 | 14.38 | none | 0.64-1.33 (0.69 s) | 0.64 s | 0.23015 / 0.22215 |
| هود | 49 | 1274.47 | 26.86 | 22.13 | none | 0.09-1.49 (1.40 s) | 0.09 s | 0.17558 / 0.01573 |
| هود | 85 | 2162.71 | 19.64 | 20.05 | none | 0.06-1.81 (1.75 s) | 0.06 s | 0.17172 / 0.01032 |
| هود | 99 | 2515.13 | 13.76 | 17.75 | none | 0.16-1.17 (1.01 s) | 0.16 s | 0.27316 / 0.09145 |
| العنكبوت | 61 | 1430.21 | 19.60 | 19.24 | none | 0.77-1.65 (0.88 s) | 0.77 s | 0.17624 / 0.18354 |
| الروم | 1 | 14.26 | 0.88 | 6.40 | 0.00-0.44 | none | - | 0.21006 / 0.11635 |
| الروم | 19 | 316.55 | 16.36 | 19.35 | none | 0.70-1.45 (0.75 s) | 0.70 s | 0.28003 / 0.24578 |

**Nine of ten.** The file that ends at the cut has no silence run anywhere in its last 3 s. The file
that starts there has a run of 0.69 to 1.75 s beginning 0.06 to 0.77 s after the cut. So the pause
exists, and it is on the far side of the cut, in nine rows out of ten: the status "no pause at any
step" is false in nine rows by direct measurement, and the clearance is the الفرقان failure again,
a word-edge cut placed before a pause the method would have used.

Limit, in these words: from published audio I can prove a run exists just after the cut; I cannot
prove from it that the run is the one between the two boundary words. So what is established is nine
refuted clearances, not nine confirmed placements.

**The nine are not one class.** The sound between the cut and the pause splits them:

- under 0.30 s - هود 19 (0.10), هود 49 (0.09), هود 85 (0.06), هود 99 (0.16), آل عمران 179 (0.29).
  Short enough to be the release of the last word: the cut sits at the word edge, every word is in
  its right file, and what is wrong is the record's sentence and the seam shape.
- 0.60 to 0.77 s - آل عمران 74 (0.60), هود 29 (0.64), العنكبوت 61 (0.77), الروم 19 (0.70). Long
  enough to hold a short word. For these four the published cut may sit inside the next ayah's first
  word, which would make it content and not shape. Published audio cannot separate a held final madd
  from a word onset here; the master or the read can, and I have neither for these four surahs.

**الروم 1 is its own question.** 030001 measures 0.876 s against a row whose `cut_s` is 14.26 s, and
the spans record agrees with the file (13.384-14.260, 0.876 s): the record and the audio are
consistent with each other and both say ayah 1 of الروم is under a second long. The file that starts
at the cut carries 0.70 s of sound before its pause, so if that sound is the end of الم the published
001 is short by 0.70 s of its own last letter. That is a content question about whether the 000 split
at commit `838dfaa` took too much, and it needs the master, not the seam.

Five of the nine rows in section 11 have since been fixed on main; the note at the end of section 11
names the commit and the four that still stand. This section's table is what the published files
measured when it was taken and is not rewritten.

## 10. Attribution audit of this report

Every surah named above was re-checked against the table path it came from: the 94 bounds files and
93 spans files fetched from origin/main, with the surah number resolved through
`work/catalogue_reader14.json` (`order` is the canonical number). A name is right only if the file
the claim came from carries that surah's number.

Confirmed, and where it came from:

- The ten voiced-cut rows: 003074, 003179 (آل عمران), 011019, 011029, 011049, 011085, 011099 (هود),
  029061 (العنكبوت), 030001, 030019 (الروم). Read from the `status` field of each bounds file, not
  from a list.
- The five numeral-in-slot rows: all in 025 (الفرقان), boundaries 8, 38, 42, 62, 74, heard "5.",
  "7.", "8.", "5.", "182".
- The twenty rows carrying neither heard field: the list in 5a is exactly the twenty mid-surah rows
  with both fields absent. The other rows that lack a field are the 94 final boundaries (last word
  only, by structure) and 25 mid-surah rows that carry one of the two.
- The published counts in 1: 94 surahs, 4,125 files, 91 with a 000, and the three without being 001
  الفاتحة, 005 المائدة, 009 التوبة; 002 and 016 absent from both editions.

Moved, and fixed in place above:

- **يس/036.** The claim appeared in 4 as "يس 038", where 038 is ص, and in 5 as "يس 036". It is the
  033-041 lane's finding on a local build that was never published, corrected there at 00:50, and
  "shipped" was wrong in both places; 4 now carries the build's own numbers and the intended-shape
  distinction. ص 038 boundary 1 remains what the table says: one of the twenty untestable rows.
- **عبس 36** is already corrected on main at `aa93e8d`; the report now says so instead of describing
  it as current.
- **The mid-row numeral count** is 1,617 in 48 surahs, not 59.
- **The 4,014 sentence** now says what was counted.

Nothing else moved. No other surah number in this report disagreed with the table path it came from.

## 11. The nine: the clip amount and the re-cut each needs

The run's own edges are the word edges. The audio is above threshold until the run starts and below it
until the run ends, so the last word of ayah n ends where the run begins and the first word of ayah
n+1 begins where it ends. The published cut sits before the run starts, so the distance from the cut
to the run's start is audio of ayah n's last word written into the next ayah's file. Measured on the **master**, in `clip_measure.py --master --cut` mode, on the first 2.0 s after the
published cut: 10 ms frames stepped at 1 ms, threshold 0.003 RMS, a run being at least 0.30 s below
it, the two edges then refined on 1 ms windows so the crossing is reported to the millisecond. The
master is the authority for whether a pause exists; a run seen in the published file implies one in
the master but not the reverse, so a file-level measurement is a cross-check that can only
over-report, and the file cross-check column keeps that comparison visible.

The masters used, downloaded from the catalogue the build itself used
(`api.masrquraan.com/Chapters/Surah-<id>.mp3`, reader 14, محمود الخشت): 003 `Surah-320245204533185`,
89,437,413 bytes, sha1_12 `70ae7403d784`, 5589.838 s; 011 `Surah-32024520192066`, 47,898,122 bytes, sha1_12
`0d798fd04b07`, 2993.633 s; 029 `Surah-320245203217905`, 25,736,298 bytes, sha1_12 `0baf73942d93`, 1608.439 s; 030
`Surah-320245203636875`, 20,488,403 bytes, sha1_12 `46b3b759cc04`, 1280.457 s.

Those four masters are on disk at `/downloads/masters/` as `m003.mp3`, `m011.mp3`, `m029.mp3` and
`m030.mp3`, with the byte sizes and sha1_12 above. A lane that has to re-fetch 89 MB to check one row
will not check it, so any sweep over these surahs should read them from there and verify the sha
first.

The master reproduces the file-level clip within 0.008 s on all nine, so the run starts are not
artefacts of the published encode. The frames before each run decay monotonically - هود 85 reads
0.0288, 0.0236, 0.0202, 0.0117, 0.0125, 0.0056, 0.0027 - with no isolated above-threshold frame that
could break a 0.30 s run, and a transient-tolerant rule (95 percent of a 0.30 s window below
threshold) moves each run start by 0.01 to 0.02 s and no more.

| surah | b | cut_s | run starts (master) | run ends (master) | clip_s (master) | file cross-check | move to midpoint | verdict |
|---|---|---|---|---|---|---|---|---|
| آل عمران | 74 | 2033.58 | 2034.172 | 2035.131 | 0.592 | 0.590 | 1.071 | cut_truncates |
| آل عمران | 179 | 4956.25 | 4956.541 | 4957.617 | 0.291 | 0.290 | 0.829 | cut_truncates |
| هود | 19 | 538.58 | 538.672 | 540.394 | 0.092 | 0.092 | 0.953 | cut_truncates |
| هود | 29 | 777.63 | 778.267 | 778.965 | 0.637 | 0.637 | 0.986 | cut_truncates |
| هود | 49 | 1274.47 | 1274.555 | 1275.961 | 0.085 | 0.085 | 0.788 | cut_truncates |
| هود | 85 | 2162.71 | 2162.770 | 2164.521 | 0.060 | 0.060 | 0.935 | cut_truncates |
| هود | 99 | 2515.13 | 2515.291 | 2516.301 | 0.161 | 0.160 | 0.666 | cut_truncates |
| العنكبوت | 61 | 1430.21 | 1430.986 | 1431.865 | 0.776 | 0.768 | 1.215 | cut_truncates |
| الروم | 19 | 316.55 | 317.253 | 318.001 | 0.703 | 0.703 | 1.077 | cut_truncates |

**Verdict.** `clip_s` positive means the file that starts at the boundary is already in speech, so the
cut is inside the previous word and the row's status is false in the way that matters: the row is
`cut_truncates`. That verdict is reachable without any master - it follows from the seam alone - and
it is what the column above records for all nine. الروم 1 is not in that column: the file that starts
at its cut has no run anywhere in its first 2 s, so the test does not apply and the row stays the
separate content question below.

**It is content, not shape, and the voicing says so.** The audio between the published cut and the run
start is voiced speech, not a breath: harmonicity (peak normalised autocorrelation over 60-400 Hz)
0.881 to 0.966 with rms 0.10 to 0.21 on the four longest clips, against 0.866 to 0.976 and rms 0.11
to 0.28 in the last 200 ms of the file that ends at the cut - the same voice at the same level. The
three shortest clips read 0.592 to 0.604 at rms 0.02 to 0.10, a decaying release, still voiced. هود
85's 0.060 s is shorter than the window I measured over, so its harmonicity is not measured; at that
length it changes nothing.

So in all nine the published cut is early by 0.060 to 0.768 s, and a slice of ayah n's last word sits
at the head of ayah n+1's file. The fix is the run's midpoint, which moves each cut later by 0.665 to
1.211 s. Severity is the clip amount and belongs in the record per row rather than in an argument.

Limit: the runs and edges above are measured on the master at the published cut time. The re-cut
still has to be applied by the lane that owns the master, and the file cross-check is only a
cross-check.

**Five of these nine were fixed on main after this measurement, and the table above is the record of
what was published then.** Commit `a64d10a` ("011: إعادة إصدار - خمسة حدود صارت في منتصف مجراها،
وعشرة ملفات تحركت في كل نسخة") reissued هود and replaced `011019`, `011029`, `011049`, `011085` and
`011099`; their durations moved from 15.01, 30.60, 26.86, 19.64 and 13.76 s to 15.974, 31.618, 27.656,
20.578 and 14.447 s. Measured on the current tree, all five end in silence - last 50 ms and last 200 ms
both 0.000000 - and their cuts sit inside their recorded runs, so those five rows no longer truncate.

Four of the nine still stand on the current tree, measured at the published file's own end: آل عمران 74
(last 50 ms 0.108), آل عمران 179 (0.232), العنكبوت 61 (0.178), الروم 19 (0.276). الروم 1 is unaffected
either way and remains the separate content question below.

### 11a. How each file was selected, and that it is the record's file

Every figure in 11 is measured on the published file that starts at the boundary, selected by row
identity: the name is `<surah><boundary+1>.mp3`, derived from the surah and boundary numbers in the
row. No part of the measurement reads `start_s`. Each file was then checked against its own spans row
by `sha1_12` and duration, and all ten match:

| surah | boundary | file opened | bytes | sha1_12 | dur_s |
|---|---|---|---|---|---|
| آل عمران | 74 | 003075 | 822169 | 09178a9bbbe3 | 51.315 |
| آل عمران | 179 | 003180 | 617787 | 4c0cf3632b86 | 38.546 |
| هود | 19 | 011020 | 519985 | 1c26ebc7d714 | 32.426 |
| هود | 29 | 011030 | 231175 | a6dcb2b61135 | 14.381 |
| هود | 49 | 011050 | 355309 | b8d3e9366af0 | 22.133 |
| هود | 85 | 011086 | 321872 | 2229fabb4c46 | 20.052 |
| هود | 99 | 011100 | 285092 | 0536391e36dc | 17.745 |
| العنكبوت | 61 | 029062 | 308915 | f4495e6ce7ff | 19.240 |
| الروم | 1 | 030002 | 103279 | 764799f2cdfb | 6.399 |
| الروم | 19 | 030020 | 310587 | d27de52a4c39 | 19.351 |

So `clip_s` does not depend on any stamped time: it is a property of the seam between two published
files, and both are the files their records name. A mis-stamped master field cannot move it. What a
wrong timebase would move is `move_s`, because the re-cut has to be taken from the master the row
actually lives in.

Both spans files are contiguous: in `spans_029.json` and `spans_030.json` every row's `end_s` equals
the next row's `start_s`, with one 1 ms rounding artifact at 029044/029045. The published files are
therefore a chain of adjacent audio, and a clip measured at a seam is a clip measured on real
adjacent audio rather than on a join of unrelated slices. That is what makes the number mean
anything.

One question was raised here and closed somewhere else, and the record should say which. If the
published 029062 were voiced for its first 0.66 s while the row's own times place a run at
61.64-63.22, the audio would not sit where the row says, which would be a wrong `start_s` in the rows
themselves and not only a wrong master field, and every boundary in 029058 to 029068 would need its
times re-derived rather than its master ref corrected. That question was put to a lane building the
Minshawi corpus, not this one; its PCM cross-correlation proves its own tree at zero to one sample of
lag, which says nothing about the Khosht rows. So: the question is not open here because no evidence
raises it in this tree, and it is not closed either - for these rows the timebase is untested. Nothing
in this section's numbers depends on it: `clip_s` is measured on the seam between two published files
whose hashes match their rows, so it holds whether or not the absolute times are right.

## 12. Every boundary in 019-024 measured for clip, and the closure gate beside it

Two passes over the same 605 boundary rows. The record pass is cheap and is a screen: clip from the
run the row records, wherever it records one. The audio pass is the measure: for every row, the first
sustained silence run on the far side of the published cut, measured on the master with
`work/clip_measure.py`, so a row with no recorded run is measured like any other.

| | record pass | audio pass |
|---|---|---|
| clip above 0.02 s | 3 | 4 |
| clip at or below 0.02 s | 601 | 592 |
| no run to measure | 1 | 9 |
| total | 605 | 605 |

Counts over the 605 boundary rows of the six surahs (98 + 135 + 112 + 78 + 118 + 64; a count of 604
earlier in this session was one short and is corrected here).

**The divergence is the finding.** The record pass's one row with no run recorded anywhere is 019020, and
it is a truncation at 0.395 s. A lane that cut at a word edge had no run to write down, so its row carries
no run, lands in the clean bucket by default and reads clean. A row with no run is the most likely row in
a range to be broken, and a range whose record pass reports that bucket at zero has either measured
everything or never cut at a word edge - two different claims.

**The nine the audio pass could not answer** are all `silence_midpoint` rows whose published cut sits 0.22
to 0.31 s into its recorded run, so less than the instrument's 0.30 s minimum run remains ahead of the cut
and the forward window cannot see one. Measured backward from the cut instead, each has 0.22 to 0.31 s of
trailing silence and 0.00000 to 0.00002 RMS in its last 100 ms. All nine end in silence. The audio pass
therefore answered 596 of 605 rows, four of them truncating, and the nine it could not answer are clean on
a backward measure and clean on the closure gate below.

Ordered by clip, measured on the master:

| surah | boundary | published cut | run start | midpoint | clip_s | last word | word duration | fraction lost |
|---|---|---|---|---|---|---|---|---|
| 023 | 6 | 54.700 | 55.478 | 55.958 | 0.778 | مَلُومِينَ | 1.538 | 0.51 |
| 024 | 23 | 573.140 | 573.701 | 574.373 | 0.561 | عَظِيمٌ | 1.442 | 0.39 |
| 023 | 82 | 1212.630 | 1213.132 | 1213.676 | 0.502 | لَمَبْعُوثُونَ | 2.663 | 0.19 |
| 019 | 20 | 298.120 | 298.515 | 299.138 | 0.395 | بَغِيًّا | 1.835 | 0.22 |

**The closure gate names the same four files.** The gate reads no clip and no run: it asks whether a file
ends while audio is still sounding. Over the 611 published file ends of the six surahs (99 + 136 + 113 +
79 + 119 + 65) it fails exactly 019020, 023006, 023082 and 024023, and nothing else. Each measures zero
tail silence, 0.18 to 0.34 RMS in its last 200 ms against a relative threshold of 0.011 to 0.017, and the
next file's first 100 ms carries 0.16 to 0.31 RMS - the same sound continuing across the cut. Two
instruments with no shared input agree on four rows out of 605, and the row with no recorded run is
among them.

**019's failure is 019020, not the last file.** The gate census reports 019 failing; the last file of the
surah is not the cause. It ends in 5.17 s of silence, its last 100 ms measures 0.000012 RMS, and its
closure passes on both the absolute and the relative route. Exit 30 is right about this surah.

**Limits.** The clip taken from a row's own recorded run and the clip measured on the master differ by up
to 0.05 s - 023006 records 0.820 and measures 0.778 - and the master number is the one quoted here. The
fractions are from a fresh read of each published file with the same instrument, in which the read's last
word ends 0.16 to 0.40 s before the file ends; that unattributed tail plus the heard word is the word's
full length, so the fraction divides the clip by it and is an order of magnitude rather than a
measurement. The masters are the build sources at `/downloads/build/src/surah_019.mp3` through
`surah_024.mp3`, not the catalogue copies used for 003, 011, 029 and 030 in section 11.
