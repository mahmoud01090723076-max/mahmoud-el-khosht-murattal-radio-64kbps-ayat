# Cut identity, 010 and 011, 8 Dec 2026

One pusher's published files against the 010-018 lane's cut manifest, per file per edition. The
instrument is work/compare_cuts.py, and it is the check the next reciter's build should run against its
own two cuts. Command:

    python3 work/compare_cuts.py --manifest cut-manifest-010-015-ae8bfd0b.json --surahs 010,011

Output, verbatim. The manifest's numbers come first in each line, the published file's second:

```
rows 468
byte-identical 448
samples only 0
neither 20
  011 011019 128: bytes manifest 256671, published 241206 | samples 707328 vs 664704 | 16.039 s vs 15.073 s
  011 011019 64: bytes manifest 128357, published 120625 | samples 707328 vs 664704 | 16.039 s vs 15.073 s
  011 011020 128: bytes manifest 504520, published 519985 | samples 1390464 vs 1433088 | 31.530 s vs 32.496 s
  011 011020 64: bytes manifest 252282, published 260014 | samples 1390464 vs 1433088 | 31.530 s vs 32.496 s
  011 011029 128: bytes manifest 507028, published 490728 | samples 1397376 vs 1352448 | 31.687 s vs 30.668 s
  011 011029 64: bytes manifest 253536, published 245386 | samples 1397376 vs 1352448 | 31.687 s vs 30.668 s
  011 011030 128: bytes manifest 214875, published 231175 | samples 592128 vs 637056 | 13.427 s vs 14.446 s
  011 011030 64: bytes manifest 107459, published 115609 | samples 592128 vs 637056 | 13.427 s vs 14.446 s
  011 011049 128: bytes manifest 443498, published 430959 | samples 1222272 vs 1187712 | 27.716 s vs 26.932 s
  011 011049 64: bytes manifest 221771, published 215501 | samples 1222272 vs 1187712 | 27.716 s vs 26.932 s
  011 011050 128: bytes manifest 342352, published 355309 | samples 943488 vs 979200 | 21.394 s vs 22.204 s
  011 011050 64: bytes manifest 171198, published 177676 | samples 943488 vs 979200 | 21.394 s vs 22.204 s
  011 011085 128: bytes manifest 330231, published 315185 | samples 910080 vs 868608 | 20.637 s vs 19.696 s
  011 011085 64: bytes manifest 165137, published 157614 | samples 910080 vs 868608 | 20.637 s vs 19.696 s
  011 011086 128: bytes manifest 306826, published 321872 | samples 845568 vs 887040 | 19.174 s vs 20.114 s
  011 011086 64: bytes manifest 153435, published 160958 | samples 845568 vs 887040 | 19.174 s vs 20.114 s
  011 011099 128: bytes manifest 232429, published 221144 | samples 640512 vs 609408 | 14.524 s vs 13.819 s
  011 011099 64: bytes manifest 116236, published 110594 | samples 640512 vs 609408 | 14.524 s vs 13.819 s
  011 011100 128: bytes manifest 274225, published 285092 | samples 755712 vs 785664 | 17.136 s vs 17.816 s
  011 011100 64: bytes manifest 137134, published 142568 | samples 755712 vs 785664 | 17.136 s vs 17.816 s
```

## What the numbers mean

448 of 468 rows are byte-identical: same mp3 size, same decoded frame count. 010 agrees in full (220 of
220) and 011 agrees everywhere except ten files. Two independently produced cuts landing on the same
bytes is not a length agreement, it is the same audio, and it settles that this build has one method:
decode the master to 44.1 kHz stereo pcm_s16le, cut 128k with libmp3lame from that wav, then re-encode
64k from the 128k file.

The manifest's sha1_12 column agrees with none of six decode formats (44.1k stereo s16 and f32, 44.1k
mono s16, 16k mono f32 and s16, 22.05k mono s16) while the bytes agree, so that column is a
decode-format difference and not a disagreement. It becomes runnable the moment the lane publishes the
ffmpeg line behind it; then pass it with --sha-args.

## The twenty rows, and why they are not a method difference

The twenty are ten files in 011, in five adjacent pairs, off in opposite directions, at boundaries b19,
b29, b49, b85 and b99. Those are exactly the five 011 rows whose record says "voiced-cut: no pause at
any step, cut at the read word edge" and carries no facts block. The published 011 therefore carries a
different placement at those five boundaries from the one that lane's own read produces, and the
difference reaches the audio rather than staying in the record.

This is why 011 is not re-cut until that lane measures b19, b29, b49, b85 and b99 and re-issues the
record, and why 012 to 015 wait for read_repairs. A re-cut from a record that cannot say where its
boundaries came from would produce a third placement and no way to tell which one is right.
