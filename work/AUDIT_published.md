**Superseded by `work/AUDIT_CORPUS_2026-12-08.md`**, which carries the later sweep of the same corpus.
Superseded in detail: the counts in 1 to 3, the placement limits in 4, and the numeral screen in 5;
where the two overlap, the later document states the method with the number. Its own counts are as of
the earlier sweep (89 surahs, 3,578 files) and are left exactly as written: the body is the record,
not a summary of it.

# Outside audit of the published corpus (8 December 2026)

Read-only. Nothing in this audit wrote to origin/main; every file was read with `git show origin/main:<path>`
from the 128k repo and decoded with ffmpeg. Corpus as measured: 87 surahs, 3393 mp3 files, 85 basmala files.

## What was checked, and the numbers

1. **File duration against the span its row claims** (tolerance one mp3 frame, 26.12 ms).
   - الفاتحة in full: 7 files, worst deviation 0.0000 s.
   - الناس in full: 6 files, 114001 decodes to 5.637 s against a row claiming 19.874 s, gap 14.237 s.
   - The 001 row of all 87 surahs: **85 do not match**, gap 11.95-13.73 s, equal to the 000 length in each
     case. The two that match are الفاتحة and التوبة, the two surahs with no 000. Confirms the stale
     001-span defect independently and gives the affected count: 85.
   - The last-ayah row of all 87 surahs: worst deviation 0.0001 s, none over one frame.

2. **First and last word by listening position.** Sampled, incomplete - see below.

3. **Every boundary in a run or recorded as a voiced cut.** All 3308 rows: 3276 run-backed, 23 recorded
   voiced cuts, 9 in neither shape. Eight of the nine carry the status "voiced-cut: no pause at any step,
   cut at the read word edge" (النحل 19/29/49/85/99, العنكبوت 61, الروم 1/19) - recorded, different wording.
   The ninth is a real defect: **عبس boundary 36**, after 080036, وَبَنِيهِ to لِكُلِّ, cut 209.360, status
   "cut" with run null. Audio checked: 080036 is 3.620 s and its last 200 ms are rms 0.324; 080037 opens at
   rms 0.337. No silence at that boundary. Record fix, not a re-cut.

4. **001 carries no basmala.** All 87 001 files open in silence: first 200 ms at rms 0.0010 or below, 86 at
   0.0000. Word level on the sample: العنكبوت 001 opens on الم, الدخان on its own opening, not on بسم.

5. **000 and 001 share one boundary.** All 85 surahs with a 000: 000 duration + 001 duration equals the old
   001 span within one mp3 frame. Zero failures.

## What was not checked

- Check 2 in full: the fixed sample (every eleventh surah) had its last words read, two matching exactly and
  two differing only in the reader's rendering of the same word; the head-word half needs the harness pointed
  at the reference's 001 row rather than its 000 row, since the reference carries a 000 row per surah.
- The 64k edition was not decoded by this audit. "Both editions" rests on the lanes' edition gates and on the
  identity checks inside the 019-024 builds.
- The nine non-canonical boundary rows were classified from the record plus the audio at the عبس one only;
  the other eight were not decoded at their cuts.

## Harness

`git show origin/main:<file> > /tmp/a.mp3` then `ffmpeg -ac 1 -ar 16000 -f f32le` and `len(bytes)/4/16000`.
Comparing that to `end_s - start_s` in `work/spans_<surah>.json` is what found the 85 stale rows and the one
duration mismatch. It is one line per file and it is the check that a rebuild would need to pass.

## 64k edition, same fixed sample (added 00:34)

The 64k repo carries 88 surahs and 3458 files. Sample: every eleventh surah - الفاتحة, الفرقان, الشورى,
المجادلة, نوح, الانفطار, الضحى, الهمزة. Decoded the 000, the 001, the middle file and the last file of
each: 24 files, all within one mp3 frame of their spans, zero over tolerance.

Check 5 on 64k is UNRESOLVED, not failing. 000 duration + 001 duration misses the 001 span by exactly the
000 length in all seven sampled surahs that have a 000 (الفرقان 12.567, الشورى 13.361, المجادلة 12.167,
نوح 14.242, الانفطار 13.417, الضحى 14.407, الهمزة 14.220). That is the signature of a 001 row that has
already been corrected - start at the 000 boundary, span no longer including the basmala - rather than of
a defect, but the harness assumes the pre-000 row and this was not verified. Resolve it before the builder
sweeps 85 rows: if the 64k rows are already correct, only the 128k repo needs the sweep.

## Next, highest value first

1. Channel-ident screen across every published file in both editions. The Egyptian Quran Radio ident
   «اشتركوا في القناة» has been found inside published Minshawi files (003026 at 64k, 003119 at 128k) and
   inside 033013's span. A file carrying it holds non-Quran audio that no duration or flatness screen can
   express. Method: template-match the ident's log-mel patch on a sliding window, confirm each hit with a
   full alignment, report file, offset, ayah from the bounds row and matched duration.
2. Check 2 head-word half, with the harness pointed at the reference's 001 row rather than its 000 row.

## Corrections and new findings (00:35, both editions at 128k aa5e05d / 64k bb9fb53)

**Headline revised: there IS one audio defect.** عبس boundary 36 is not a record problem. The lane measured
the source: no run between the words as the read times them, but a 0.700 s run at 210.270-210.970 inside the
stretched span the read gives لكل, source rms 0.24097 over the 200 ms before the declared cut and 0.25130
after it. The published 080036 is 3.620 s, cut at 209.360, in speech. The correct cut is 210.620. My own
numbers said speech on both sides (0.324 and 0.337 on the encoded files) and I read them as a record gap on
main's earlier instruction; the discriminator is rms on both sides of the declared cut, not the row's status.

**Check 5, post-sweep shape** (001 span equals its file, 001 start equals 000 end), 86 surahs with a 000 in
each edition: 84 pass in both. المدثر and النبأ fail identically in both - 001 rows still start at 0.000 while
their 000 files end at 14.059 and 12.588, and their 001 spans claim 19.297 and 19.149 against files of 5.238
and 6.561. Those two were missed by the 86-file sweep in both repos.

## To do next, in order

1. Fill the rms-on-both-sides column for every row that is in neither a run nor a declared voiced cut, and
   report any row besides عبس b36 with speech on both sides. The bounds records for النحل, العنكبوت and الروم
   are not at work/bounds_<surah>.json in the new main head - find where they moved first.
2. Channel-ident screen across every published file in both editions (template from a known carrier, log-mel
   patch, coarse hop, confirm on the exact offset, report file, offset, ayah, matched duration).
3. المدثر and النبأ 001 rows, both editions.
4. Check 2 head-word half, harness pointed at the reference's 001 row.

## Repair losses: no finding yet (00:37)

No pre-repair read was kept for مريم through النور: the chunk reads hold only post-repair words in their
part files, and repair_holes rewrote النور's read in place. So a before/after diff cannot be run, and the
status of my six surahs on repair loss is **"no loss found by argument", not "no loss found"**. The argument
is that the inline splice deletes only inside the gap plus a 0.25 s fringe and a gap usually holds no heard
word - but 026 lost a word inside a window that a pass ran on, so the fringe argument cannot be leaned on.

Reconstruction per window is the method: re-read each recorded repair window **at the settings that produced
that pass**, diff the reconstruction against the current read inside the window, and report tokens present in
the reconstruction and absent from the read. Where a pass's original settings are not recorded, say so for
that pass rather than guessing.

Corpus population of zero-word passes on main: 86 passes across 17 read files, 3 with 0 words - المائدة
twice on window 3471.910-3479.985, يونس once on gap 1421.534-1428.030 from window 1418.534-1431.030. Those
three get re-run at pad 6 s and beam 5 with the rms reported.

## النحل has no record in main (00:37)

work/bounds_016.json, spans_016.json and gate_016.txt are all absent from origin/main, while 89 bounds files
exist for 87 surahs. العنكبوت and الروم are present at their normal paths, so this is one surah with published
audio and no boundary record behind it in the repo, not three. Either its record lives elsewhere or it was
never committed.

## Record completeness sweep (00:37) - corrects the النحل note above

النحل is not published in main at all: no mp3s, no bounds, no spans, no gate. The earlier note inferred
published audio from a surah list and was wrong about that; what was right is that no record exists.

Measured on origin/main: **89** distinct surah prefixes carry mp3s (not 87). Record completeness across
bounds, spans and gate: **88 complete, one incomplete - الفاتحة, which has bounds and spans but no
gate_001.txt**. No surah has more than one bounds file; there are 89 bounds files for 89 surahs, so the
"89 for 87" in the earlier note was a file count compared against a surah count from another source, and
no duplicate ever existed.

Open: reconcile 89 against the 87 main is counting (two surahs in the tree need naming), and الفاتحة's
missing gate log.

## Corpus numbers and two standing checks (00:38)

Read from origin/main, not remembered: **89 published surahs, 3578 files, 86 basmala files.** المائدة is
published ayah-only - 120 files for 120 ayahs, no 000 - which breaks the owner's rule that every surah
except الفاتحة and التوبة carries a 000 with the basmala. Its lane is building the 000 and re-cutting 001.
Record completeness across bounds, spans and gate: 88 complete, الفاتحة the only incomplete one (no
gate_001.txt). No surah has more than one bounds file. النحل is not published at all - leave it out of every
record sweep.

Two standing checks to run with the audit, one line each:
1. Every published surah except 001 and 009 must have a 000, and the zero count must equal the published
   surah count minus two. This is what found المائدة.
2. Every published surah must have bounds, spans and gate, and no surah may have two of any of them.

Also outstanding and not mine to fix: 059 and 070 are delivered but absent from main. The 059-081 lane is
auditing its seventeen packages against main md5 by md5; ask no other lane about them.
