# Non-recitation screen of the 87 exit-48 files

Written 8 December 2026 by the screen lane. Read-only against every row and every audio file:
no row was edited, no audio was cut, nothing was re-cut or proposed for re-cutting.

## 1. The population

The 87 files are the population exit 48 names in `tools/coverage.py`: row-editions whose verdict
is `cleared` and whose clearance note explains the discrepancy by the recogniser splitting or
fusing words (`split or fused` / `recogniser split`) while carrying no measurement of the stretch
that produced it (no `narrow read`, `windowed`, `frame by frame`, `f0`, `flatness`, `rms`,
`measured` in the note). Reproducing that criterion over `work/spans_*.json` gives exactly
**161 row-editions over 87 files**, which is the number the gate prints.

011056 is not in this population. It was asked as a separate question and is answered in section 6.

Material measured: the published blobs of all 88 files in both editions (176 mp3s, `git checkout`
of `main` in both repos), plus 033013 in both editions as the known-positive calibration.

## 2. The instrument

Per file, decoded to 16 kHz mono, 32 ms frames with a 10 ms hop. Per frame: rms, spectral
flatness, spectral centroid, autocorrelation f0 with subharmonic correction and octave folding,
13 MFCC. Every number for a stretch is compared with the **same file's own voiced speech frames**
(the control), so a level, a pitch or a timbre means something relative to that reciter in that
file.

Three measurements, kept apart on purpose:

- **frozen-level stretch (held tone)**: >= 1 s in which the short-term level sd is <= 0.5 dB and
  the audio is voiced. Its f0 is taken from the spacing of its visible partials on a long-window
  spectrum, not from a tracker, because a tracker locks to the subharmonic when the fundamental is
  weak.
- **pause distribution**: every non-active run inside the file, with p50, p95 and max, so a gap is
  judged against that file's own pauses and then against the population's.
- **island level and timbre**: every speech island against the control level and against a
  diagonal-Mahalanobis MFCC distance.

## 3. Result

**None of the 87 files measures as non-recitation audio.** That is a measured population, not an
absence of measurement:

- **51 of 87 files are clean**, with per-file numbers in `work/screen_nonrecitation.csv`: no
  frozen-level stretch of >= 1 s, no pause outside the population's range, every speech island
  inside its own timbre distribution (largest island timbre distance 1.09, p95 0.93), noise floor
  -65 to -77 dBFS against the ayah's own speech at -24 to -33 dBFS.
- **36 of 87 files carry a frozen-level stretch and are measured and consistent, not proven
  clean** (section 5). They measure as madds: same voice, same pitch family, at speech level.

Shape by shape:

- **Held tone**: 110 frozen-level stretches of >= 1 s in 72 of 176 row-editions, 36 of 87 files.
  Level sd 0.19-0.58 dB, durations 1.0-2.3 s, all at or above the file's own speech level. Every
  one is the same voice: the visible-partial spacing is 8.4 to 16.2 semitones above the file's own
  f0, median 12.05, i.e. the even-harmonic series of that voice with a weak fundamental. A long
  madd.
- **Silence**: pauses are long everywhere in this corpus. 282 pauses >= 0.35 s across the 176
  row-editions, median 1.50 s, p90 2.21 s, max 3.41 s; 46 row-editions carry a gap >= 2 s, all
  digital silence at -68 to -77 dBFS. Two files beat their own file-relative threshold (003055
  21.44-23.95 s, 2.51 s; 003079 17.61-20.58 s, 2.97 s, both at -75/-73 dBFS), but both sit inside
  the population's own range (003039 2.82 s, 003154 2.64 s, 003084 2.43 s). No file's silence
  exceeds the population's distribution.
- **Speech that is not the ayah**: 1,313 islands at speech level, timbre distance from their own
  file's speech median 0.80, p95 0.93, max 1.09, so no island is a foreign voice or source. 34
  sub-second islands sit 6 to 20 dB below speech (-28 to -47 dBFS); transcribed in isolation they
  return single fragments, and the fragments are the hallucination class of section 4 or an in-ayah
  word. On the record's own token lists, no row-edition's heard tokens contain a phrase outside its
  ayah's vocabulary; every out-of-vocabulary token is a split or spelling of an ayah word
  (يا + اهل for ياأهل, هذا/هاذا, امننا for آمنوا). One read-side loop worth naming: 003079[64]
  hears 38 tokens against 24 with a three-word phrase three times over that file's 2.97 s gap,
  while the 128k read of the same audio reads 24, so it is a read artefact, not audio.

## 4. Why the acoustic route stops here: the negative

033013 is the one published-file defect on the record. Its tone measures: 32.83-33.93 s at
-31.8 dBFS with level sd 0.44 dB, voiced fraction 1.00, partial spacing **154.3 Hz**, which is
**9.4 semitones** above that file's own speech f0 of **89.6 Hz**, following 1.56 s of digital
silence.

That 9.4 semitones sits **inside** the population's own range of 8.4 to 16.2. The shape that
describes 033013's defect does not identify it: on this corpus, level stationarity, pitch
stationarity, flatness and partial spacing cannot separate that tone from ordinary recitation.
What singles 033013 out is content, the word absent where the tone sits, not acoustics.

Two lines to keep, because both will be asked again:

1. **Stationarity is not a detector on this corpus.** A frozen-level test flags 36 of 87 published
   files. A flag from it is ordinary recitation until a content test says otherwise.
2. **A read of digital silence returns a phrase more than half the time.** Calibration below.

Calibration: 30 windows taken from measured digital-silence spans in these files, all between
-68.1 and -76.9 dBFS, median -73.7.

| measure | value |
| --- | --- |
| windows returning any phrase | 17 of 30 (57 per cent) |
| distinct file-and-span | 16, of which 9 returned a phrase (56 per cent) |
| greeting | 8 windows |
| thanks / thanks-to-you | 4 windows |
| the station subscribe line | 3 windows (10 per cent) |

So a phrase read from silence or from near a boundary is worth nothing as evidence about audio, and
the surplus tokens in this population have a mechanism rather than a mystery.

## 5. The 36 files that are measured and consistent, not proven clean

003004, 003007, 003014, 003015, 003019, 003021, 003026, 003037, 003038, 003039, 003040, 003042,
003045, 003064, 003065, 003091, 003099, 003118, 003119, 003122, 003154, 003159, 003165, 003181,
003187, 003188, 003195, 007027, 007063, 008065, 011056, 017102, 017107, 057027, 059003, 059018.

Each carries at least one frozen-level stretch of >= 1 s whose numbers are in the CSV. Each
measures as the file's own voice holding a vowel at 1.6 to 2.6 times its base pitch, at speech
level, with no timbre break at its edges. None of them can be moved from "consistent" to "clean" by
any acoustic measurement taken here.

**What would settle them**: an alignment that takes the read's heard token sequence and requires it
to sit at consecutive reference indices, so that it can say whether the ayah's word is present at
the stretch that carries the frozen tone. That alignment is being built in the merge-gate lane
against the same reference text (`tools/text_tokens.json`), and it is the instrument to point at
these 36 when it exists. It has not been started here.

## 6. 011056, the separate pair

Both editions, 29.740 s. Last speech island 27.65-28.73 s at -33.1 dBFS (rms 0.0221), f0 86.9 Hz,
voiced fraction 0.94, against a whole-file speech control of -28.5 dBFS and 98.6 Hz. After it,
28.73-29.74 s, median -65.7 dBFS with no frame above -55, no pitch periodicity at speech pitch,
centroid 70-320 Hz: one second of room tone. There is no voiced speech after the ayah's last word at
speech level in either edition, the two editions carry the same islands and the same levels, and a
silent window taken from that tail transcribes empty. The 64k stored read's template phrase has no
audio behind it; those tokens carry tail_gap -18.37, timestamps past the end of the file, and the
128k whole-file read is 18/18.

## 7. Caveats for whoever uses this

- The reference comparison is set-based per ayah, so a single fused or split spelling cannot be told
  from a foreign word for one token.
- A tone's f0 here is a partial-spacing measure. A voice with missing odd harmonics reports twice
  its true f0, which is why section 3 gives spacing ratios and not pitch intervals.
- `work/screen_nonrecitation.json`, the file the gate's exit-48 could-not-check line reads, was
  **not** written by this lane: it has a schema this screen does not produce. Mapping this CSV into
  it is a deliberate step for whoever owns the gate, not a copy.
- Working state that did not land: the per-frame jsonl for all 176 row-editions and the 66 ASR
  probes (30 calibration windows, 26 islands, 10 speech controls).
