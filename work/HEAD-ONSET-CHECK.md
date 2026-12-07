# Head onset check, 001 of every surah, 8 Dec 2026

The exposure: a cut that seeks on the input side of a compressed source can bake decoder garbage into
a file's head, and the file can still carry every token, the right duration and a clean seam.
Instrument: work/head_onset_check.py. It finds the first sample above 3e-4 in the published file, the
same instant in the master at the row's start_s, and compares the two onsets.

```
checked 93; onset within 5 ms: 92
  DIFF ('081', np.float64(0.845625), np.float64(0.8515), np.float64(-0.0059))
worst 0.0059
```

So the heads are where the master says they are, to a few milliseconds, on every surah measured.
081 is 5.9 ms out, a soft onset and about a quarter of an mp3 frame, not a desync.

Scope, stated so it is not read as wider than it is: this covers the head of each surah's first ayah.
A part boundary that falls inside a surah is not covered, because the part map is not in this tree,
and the cut_part.py input-seek exception stays theoretical rather than closed until one is available.
