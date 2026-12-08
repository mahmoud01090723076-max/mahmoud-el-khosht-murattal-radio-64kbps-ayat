
## The branch has no history in common with origin/main

`git merge-base origin/main slice-010-018` returns nothing. My clone's tip when the slice branch was
created was 675fca5 (7 Dec), and no ref on origin contains that commit: origin/main's own history is
a different line. Both trees carry the same paths with the same content (work/gate.py,
work/bounds_011.json), so the content is related and the history is not - the repository was
re-rooted on the host at some point, and every clone taken before that is a separate history.

What that looks like from inside the clone, so the next lane does not think it broke git:
`git diff --stat origin/main..HEAD` reports 4424 files and 505,868 deletions that are not deletions
of anyone's work, and `git format-patch origin/main..HEAD` comes to 2.3 GB. Reads are stored as
single-line JSON, so every change to a read is a whole-file diff: one commit of mine
(d5e57f4, 013's read) came to 234 MB on its own.

The route that works is a fresh branch off the current origin/main tip with the files copied in,
committed as one commit, and sent as `git format-patch -1`. That is what landed 012-015's records.

## The gate's memory peak is the correlation, not the master

env.load() used to hold the whole master as float64 (1336 MB on 007's 5342.9 s master), and a
memmap version cut that to 28 MB - and the run got slower and no smaller:
- gate on 012: 20 s with the whole-master load, over 115 s with the memmap (page faults per row);
- peak RSS on my surahs: 672/605/562 MB with the memmap against 638 MB before;
- on the real 007 master the placement peak was 904 MB either way.

The peak lives in spans.measure/measure_full: about 440 to 900 MB depending on the search window,
and it does not scale with file count or with master length. The memmap branch was dropped rather
than landed. A real fix changes the correlation's arithmetic, which breaks output identity.

## Containment verdict for 010-015 (all 537 rows)

Measured on the master, every row, not sampled: RMS of the 50 ms after each cut, and the worst 10 ms
inside the first 200 ms. All 537 rows open at rms50 0.00000; worst in the range 0.00000.
Negative control: moving three cuts 1.0 s earlier into the word gives rms50 0.128, 0.125, 0.201, so
the test fires when the cut is not in the pause.
Clip restated beside it: 0 rows above a fiftieth of a second, 0 rows with no run recorded, 537 at or
below. On a cut at a pause midpoint the clip cannot be positive, so that line restates containment
and cannot fail on its own.
