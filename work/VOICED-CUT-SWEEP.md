# Sweep of rows carrying a voiced-cut status, across every bounds file reachable in this tree

Six rows carry the exact status "voiced-cut: no pause at any step, cut at the read word edge". Four more carry
`voiced_cut: true` with a status of `cut` (077, 078, 079). All ten are measured below. Nothing was re-cut.

## Coverage of the sweep

Bounds files are present here for 58 surahs, so this is not the whole corpus. Missing: 005 006 007 011 012 013 014 015 016 017 018 019 020 021 022 023 024 025 026 027 028 033 034 035 036 037 038 039 040 041 042 043 045 046 047 048 049 050 051 052 053 054 055 056 057 058 059 060 061 062 065 066 067 068 069 070.

Rows found: 10. Of those, 6 carry the exact status and 4 carry `voiced_cut: true` with status `cut`.

## Method, and why the numbers are trustworthy

The run search is the published one: 16 kHz mono, 16-sample frames, thr 0.003 with the ladder at 0.006 and 0.012,
runs merged across gaps under 0.05 s, minimum run 0.30 s.

Where a master exists (003074, 003179) the numbers come from work/master_003_44100.wav, which is what gets cut.
For the other rows the master is not on this box, so the audio was rebuilt across each cut from the two published
files either side of it, which tile the master exactly. That route was validated against the master on the only two
rows where both exist: it reproduces 2034.098-2035.131 and 4956.477-4957.623 to the millisecond, in both the 128 and
the 64 edition. So the rebuilt-audio numbers below carry the same authority as the master numbers on those two rows,
and where the aligner's own mp3 decode disagrees with the master by 66-79 ms on a run head (a frame sitting on the
threshold on a decay tail), the master value is used, as ruled.

The verdict is mechanical. `cut_ok` means a run at the build threshold contains the published cut, so nothing of
either ayah is on the wrong side. `cut_truncates` means no run contains the cut: the cut is inside voiced audio and
one of the two ayahs is truncated. `correct_cut` is the midpoint of the run that belongs to the ayah boundary, and
`move` is that minus the published cut.

## The table

| surah | boundary | published cut | run at build | seconds | midpoint | move | clip | verdict |
|---|---|---|---|---|---|---|---|---|
| 003 | 74 | 2033.580 | 2034.098-2035.131 | 1.033 | 2034.615 | +1.035 | +0.518 | cut_truncates |
| 003 | 179 | 4956.250 | 4956.477-4957.623 | 1.146 | 4957.050 | +0.800 | +0.227 | cut_truncates |
| 009 | 23 | 620.080 | 620.155-622.318 | 2.163 | 621.236 | +1.156 | +0.075 | cut_truncates |
| 029 | 61 | 1430.210 | 1430.952-1431.864 | 0.912 | 1431.408 | +1.198 | +0.742 | cut_truncates |
| 030 | 1 | 14.260 | 12.906-13.829 | 0.923 | 13.367 | +6.380 | +5.948 | cut_truncates |
| 030 | 19 | 316.550 | 317.235-318.001 | 0.766 | 317.618 | +1.068 | +0.685 | cut_truncates |
| 077 | 37 | 239.529 | 239.023-239.997 | 0.974 | 239.510 | -0.019 | +0.000 | cut_ok |
| 077 | 45 | 303.595 | 303.351-303.855 | 0.504 | 303.603 | +0.008 | +0.000 | cut_ok |
| 078 | 20 | 129.221 | 128.618-129.796 | 1.178 | 129.207 | -0.014 | +0.000 | cut_ok |
| 079 | 1 | 18.545 | 18.219-18.812 | 0.593 | 18.516 | -0.029 | +0.000 | cut_ok |

Ladder detail per row is in work/voiced_cut_sweep.json, with the run at each of the three thresholds.

## What the sweep found

**030 boundary 1 is not a small clip.** The published cut at 14.260 sits inside الم: the read splits the muqatta'at
into ألف 13.50-14.26, لا 14.26-15.34 and ميم 15.34-20.18, and the cut falls between the first two letters. The
ayah-1/2 pause is 20.208-21.072 (midpoint 20.640). The published boundary 2 at 20.659 is that midpoint, so it stands
where boundary 1 belongs, and boundary 3 at 34.872 is not the غلبت الروم pause either (that is 23.956-24.960, midpoint
24.458). File 030003 therefore holds ayahs 2 and 3, and one boundary is missing from the surah. This is a content
defect that no gate in the chain catches, because every gate here measures the audio against the plan and none reads
the text.

**029061 and the two 030 rows come back cut_truncates, not cut_ok.** The lane that owns العنكبوت and الروم reported a
pause present at every step with the cut on the midpoint within 10 ms. On this measurement 029061 truncates 0.742 s of
يؤفكون, 030019 truncates 0.685 s of تخرجون, and 030001 is the case above. Two master measurements disagreeing is the
thing that comes to the owner before anything moves, so it comes.

**Four rows carry `voiced_cut: true` but are fine.** 077037, 077045, 078020 and 079001 all have the cut inside a
measured run, within 29 ms of its midpoint. Their status already says `cut`; the flag alone does not make them
defective.

**009023 is the smallest real clip at 75 ms**, and it is still a clip: 75 ms of الظالمون is at the head of 009024.

## The rule that explains the class

A false word onset from the reader puts the next word before the pause, both words then overlap one speech segment,
and stepping the threshold up only merges more segments, so a row in that shape can never resolve at any step. A
status of "no pause at any step" is therefore either a genuine contiguous join or a reader-induced segment merge, and
the two are told apart by a run search after the last word's onset, never by a segment comparison.
