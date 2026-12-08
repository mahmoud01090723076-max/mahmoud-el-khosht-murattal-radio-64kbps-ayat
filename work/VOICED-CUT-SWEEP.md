# Rows carrying a voiced-cut mark: corpus sweep

One measurement pass over every bounds file in the tree, 10 rows carrying the mark. Nothing re-cut.

## Coverage

58 surahs have bounds on this box: 002 003 004 from this lane, and 001 008-010 029-032 044 063 064 071-114 from the
published repo. Correction to an earlier wording of this paragraph, which said 063-114: the reachable set is 063, 064
and 071-114. bounds_065.json through bounds_070.json are absent from both trees, checked by filename, so 065-070 are
part of the 56 and not the gap I had implied. The other 56 - 005 006 007 011-028 033-043 045-062 065-070 - have no bounds in the published repo
either: the local clone is at 8f32eef (094 published) and a fetch from origin fails, so those lanes have not pushed
them yet. The count below is exact for the 58 and unknown for the 56; those need the lanes that hold them, running
work/voiced_cut_sweep.py on their own ranges.

## The method, which is now the corpus method

The run search is the published one: 16 kHz mono, 16-sample frames, thr 0.003 with the ladder at 0.006 and 0.012,
sub-threshold pieces closer than 0.05 s merged, runs under 0.30 s ignored.

The audio comes from the master where the lane has one, and otherwise from the two published files either side of the
cut, which tile the master exactly: file N runs to the cut and file N+1 starts at it, so decoding one file's tail and
the next file's head and joining them at the cut reproduces the master across that boundary sample for sample.

Rebuilding is not a workaround, it is the better input for a pause that straddles a cut. A pause inside one file is
broken by the encoder at the file edge, which leaves a few milliseconds of ringing either side of it. A pause rebuilt
across the cut is continuous, because each file is decoded on its own and the two decoded halves are joined with
nothing between them.

The route was validated on the only two rows where both exist, 003074 and 003179, by reproducing the master's runs to
the millisecond - 2034.098-2035.131 and 4956.477-4957.623 - in both the 128 and the 64 edition. Where the aligner's
own mp3 decode disagreed with the master by 66-79 ms on a run head (a frame sitting on the threshold on a decay tail),
the master value is used.

## Verdicts

`cut_ok`: a run at the build threshold contains the published cut, so nothing is truncated.
`cut_truncates`: the cut is inside voiced audio and the audio on the wrong side is one word's worth.
`plan_defect`: the audio on the wrong side holds two or more heard tokens, so the cut is not at a word edge at all
and the fix is a re-derived plan, not a moved boundary.
`unmeasurable`: no run in the window, or no audio to measure.

The clip is also given as a fraction of the word it truncates, because 0.075 s off a 2.2 s word and 0.518 s off a
1.5 s held madd are different amounts of loss and the batch order should follow the loss, not the row count.

## The table

| surah | boundary | published cut | run at build | secs | midpoint | move | clip | verdict | loss |
|---|---|---|---|---|---|---|---|---|---|
| 003 | 74 | 2033.580 | 2034.098-2035.131 | 1.033 | 2034.615 | +1.035 | +0.518 | cut_truncates | العظيم, 34% of a 1.50 s word |
| 003 | 179 | 4956.250 | 4956.477-4957.623 | 1.146 | 4957.050 | +0.800 | +0.227 | cut_truncates | عظيم, 14% of a 1.62 s word |
| 009 | 23 | 620.080 | 620.155-622.318 | 2.163 | 621.236 | +1.156 | +0.075 | cut_truncates | الظالمون, 3% of a 2.22 s word |
| 029 | 61 | 1430.210 | 1430.952-1431.864 | 0.912 | 1431.408 | +1.198 | +0.742 | cut_truncates |  |
| 030 | 1 | 14.260 | 12.906-13.829 | 0.923 | 13.367 | -0.893 | -0.431 | plan_defect |  |
| 030 | 19 | 316.550 | 317.235-318.001 | 0.766 | 317.618 | +1.068 | +0.685 | cut_truncates |  |
| 077 | 37 | 239.529 | 239.023-239.997 | 0.974 | 239.510 | -0.019 | +0.000 | cut_ok |  |
| 077 | 45 | 303.595 | 303.351-303.855 | 0.504 | 303.603 | +0.008 | +0.000 | cut_ok |  |
| 078 | 20 | 129.221 | 128.618-129.796 | 1.178 | 129.207 | -0.014 | +0.000 | cut_ok |  |
| 079 | 1 | 18.545 | 18.219-18.812 | 0.593 | 18.516 | -0.029 | +0.000 | cut_ok |  |

## The count

    rows carrying the mark        10   (in the 58 reachable surahs)
    cut_ok                        4
    cut_truncates                 5
    plan_defect                   1
    unmeasurable                  0

## The batch, in order of how much is lost

| surah | boundary | clip | of the word | move |
|---|---|---|---|---|
| 003 | 74 | +0.518 s | العظيم, 34% | +1.035 s |
| 003 | 179 | +0.227 s | عظيم, 14% | +0.800 s |
| 009 | 23 | +0.075 s | الظالمون, 3% | +1.156 s |
| 029 | 61 | +0.742 s | read not in this tree | +1.198 s |
| 030 | 19 | +0.685 s | read not in this tree | +1.068 s |

## The surah that needs a re-derived plan

**030 الروم, boundary 1.** The published cut at 14.260 sits inside الم: the read splits the muqatta'at into
ألف 13.50-14.26, لا 14.26-15.34, ميم 15.34-20.18, and the cut falls between the first two letters. The ayah-1/2 pause
is 20.208-21.072, midpoint 20.640, and the published boundary 2 at 20.659 is that midpoint, so boundary 2 stands where
boundary 1 belongs; boundary 3 at 34.872 is not the غلبت الروم pause either (that is 23.956-24.960, midpoint 24.458).
A row is missing from the plan and everything after it is shifted, so file 030003 holds ayahs 2 and 3. Patching the
clip would cement the error: the surah needs its boundary plan re-derived against the reference text before anything
is cut.

No gate in the chain catches this, because every gate measures audio against the plan and none reads the text, so a
plan with the right number of boundaries in the wrong places passes everything.

## The rule that explains the class

A false word onset from the reader puts the next word before the pause, both words then overlap one speech segment,
and stepping the threshold up only merges more segments, so a row in that shape can never resolve at any step. A
status of "no pause at any step" is therefore either a genuine contiguous join or a reader-induced segment merge, and
the two are told apart by a run search after the last word's onset, never by a segment comparison.
