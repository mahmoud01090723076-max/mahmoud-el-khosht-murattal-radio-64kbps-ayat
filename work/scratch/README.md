# work/scratch/

Six files that are not live rows. None of them is in a package, and none is read by the gate or by
any record. They are here because they were drafts in `work/` under names that a glob counts as
records: `work/bounds_*.json` matched 112 files while the corpus has 106 surahs with a bounds record.

Move, do not delete: each one is the only copy of a state that a count or a claim was once made
against, and a reader who wants to know what "the 83 bare silence rows" were can open one.

## 002, five drafts of the same record

All five hold 286 rows for surah 002 and differ in what the pass that wrote them had done so far.

| file | rows | what it holds |
| --- | --- | --- |
| `bounds_002.preclean.json` | 286 | before the 000 split was applied. Rows carry `correction` and `run`; three rows are typed `contiguous_join`, the other 283 have no `cut_kind`. |
| `bounds_002.clean.json` | 286 | the same rows after the first cleaning pass. Carries a `facts` key per row and a `cut_kind` on one row only, `measured_muqattaat`; the other 285 are null. |
| `bounds_002.clean2.json` | 286 | all 286 rows null on `cut_kind`; rows carry `status` and `voiced_cut`. |
| `bounds_002.clean3.json` | 286 | same shape as clean2, written by the next attempt. |
| `bounds_002.restored.json` | 286 | same shape, written after the restore step. |

The live record is `work/bounds_002.json` and is not one of these.

## 036, one snapshot

`bounds_036_before_b1.json` holds 83 rows, every one of them typed `silence`. It is the state of the
036 record before b1 was corrected, and it is the file a corpus-wide count was reading when it
reported 83 bare "silence" rows: those rows were this snapshot, not the corpus. The live record is
`work/bounds_036.json`, which carries the corrected b1 and no bare `silence` values.

## The rule this is an instance of

A name that matches more than it should is the same failure as a package opened by a glob rather than
by its exact name. Drafts get a directory, not a suffix that looks like a surah number.
