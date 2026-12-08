# COVER's head gaps, the 000 head, and two named rows (004, and corpus-wide where it says so)

## 1. COVER's head gaps are systematic false positives, on every surah

The recogniser translates the head of the source into English before it starts transcribing: on 004 it
returned "I seek refuge in Allah from the accursed... In the... of the Gracious, the Merciful, O
mankind, of Lord who created you from one..." over the isti'adha, the basmala and the first words of
the ayah. The aligner strips non-Arabic tokens, because a token that normalises to nothing is not a word
of the text, so those seconds have no heard word in Arabic and COVER reports them as a speech segment
with no heard word.

004's two lines, which are the whole of its GATE FAIL [50]:

    COVER gap 1.546-5.940 s (4.394 s) peak rms 0.5504 no heard word
    COVER gap 7.684-11.731 s (4.047 s) peak rms 0.4604 no heard word

Both are voiced and both are the recitation. They are the isti'adha and the basmala. Neither lies
inside a cut file: the 000 file carries that audio and the first cut is at 12.320.

This is not a property of 004. Every surah has an isti'adha and a basmala at the head of its master, so
COVER prints the same false positive on all 114, and any coverage number that counts them is wrong by
the width of the isti'adha and the basmala on every surah. Corpus item for the pusher; no change made
here.

## 2. The 000 head of 004 was placed from the audio, not from the read

The split sits at 12.320, inside the quiet run 11.731-12.91, which is inside the 12.167-15.971 band of
the sixteen backfilled surahs, and the isti'adha sits inside the 000 file exactly as in those sixteen.
It was placed from the audio because the read has no Arabic tokens for that region: an aligner with no
tokens cannot place a boundary, and the envelope can. Recorded here so nobody later reads the 000 of a
surah as having been aligned.

## 3. 004092: four consecutive words collapsed into one token

قتل مؤمنا خطأ فتحرير came back as the single heard token فتحري at 3298.45. The other three words are
nowhere in the read at that position. The ayah's boundary is unaffected, because a word inside an ayah
is not a locator, but that ayah is thin and this is the same shape as a numeral standing in for a word
(028), with a fused token instead. Recorded, not fixed.

## 4. 004071: the hole at 2566.83-2568.95 was WORD-ABSENT and is now recovered

فانفروا is spoken inside that hole and the whole-file read carried no token anywhere in the window. The
nearest was انفروا at 2570.63, one edit away but 3.8 s past the hole and already paired to its own place
as the ayah's later أو انفروا. So the class is WORD-ABSENT in the read, not SPAN-SHORT: the hole held a
whole word the read never heard.

A re-read of the window (2560.83-2574.95, 14.12 s, pad 6 s) heard it: فانفروا at 2566.87-2568.95, at
beam 5 and again at beam 1. The word is spliced into the read with its window, pad, beam and class, and
the hole is closed as recovered rather than left open as unknown. There is no numeral or placeholder in
this one, so that field is empty. The bounds were not re-aligned: the word is interior to its ayah and
re-aligning a surah whose files are cut risks moving cuts that are already shipped.

The two holes that remained were then closed on the text, and the record says how hard they were looked at:

    1036.942-1040.000 (3.06 s, peak rms 0.569)  3 window re-reads: pad 6 s beam 5, pad 6 s beam 1,
                                                pad 12 s beam 5. No word inside at any of them.
    3991.376-3994.830 (3.45 s, peak rms 0.517)  the same three re-reads. No word inside at any of them.

Neither is a coverage hole, and both close on the text rather than on the re-reads: at 1036.942 the words either side are consecutive in 004023
(...فَلَا جُنَاحَ عَلَيْكُمْ وَحَلَٰٓئِلُ أَبْنَٰٓئِكُمُ...), and at 3991.376 the stretch begins where the
ayah-108 pause run ends (run 3989.300-3991.376, boundary 108 at 3990.338) and ends at هأنتم, the first
word of 004109. So both are voiced audio that carries no word of the text, which is why nothing came
back. They close as not-a-hole, because the text either side is consecutive and there is nothing between
those words for the recitation to be carrying; the re-reads are the corroboration and not the reason.

Hole accounting has four routes. 004 uses three of them and the fourth never arose here:

    recovered    1   2566.830-2568.950   a pad-6 window heard فانفروا at 2566.87-2568.95, at beam 5 and beam 1
    not-a-hole   2   1036.942-1040.000   text-consecutive: words 36 and 37 of 004023
                     3991.376-3994.830   text-consecutive: last word of 004108, first word of 004109
    split        0   not met in 004
    open         0   nothing left open in 004

The four are: recovered, where a window heard a word; not-a-hole, where the text either side is
consecutive so nothing belongs in the gap; split, where the hole sits inside a single word the read wrote
as several tokens; and open, where none of those holds. Only open is a real gap.

Split closes on the record by naming the split, and never by removing or merging anything. Its example is
028: ربنا heard once across 6.9 s and written as three tokens, ربنا then رقم then ربنا, so the hole
appears to sit between two words when it actually sits inside one. A lane that meets a hole whose two
neighbouring tokens are the same word has met split, and without the route in the list it will try to
force the hole into open.

## 5. The tail sign-off is outside the files

صدق الله العظيم is heard at 5998.89-6001.41. 004176 ends at the measured pause before it, which is the
convention taken from published 008 (last cut 1899.378, audio 1909.838). The sign-off appears at the end
of every surah's master, so a file that ends before it is not short.
