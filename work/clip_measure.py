#!/usr/bin/env python3
"""clip_s and the tail after the cut, measured on the master at the published cut.

Definition (CLIP-01, work/METHOD-ADDITIONS.md):

    The pause is the run. The audio is above threshold until the run starts and below it until
    the run ends, so the last word of ayah n ends where the run begins. clip_s = run start minus
    published cut. Negative or zero means the cut sits inside the pause and nothing of the word is
    on the far side. Positive means the cut fell that far before the pause began, and that much of
    the last word was written into the next file.

Instrument, shared with the gate's COVER line so the numbers are comparable:

    source     : the master, decoded whole, 16 kHz mono f32le through work/env.py
    frame      : 1 ms frame RMS (env.runs)
    threshold  : 0.003 RMS
    pause      : a silence run of at least 0.30 s, with sub-threshold pieces closer than 50 ms
                 merged into one pause (work/align_boundaries.py GAP_MERGE)
    containment: the boundary's run is the pause that contains the cut, start <= cut <= end.
                 Only when no pause contains the cut is the first pause after it used. A
                 forward-only search is wrong at a pause midpoint: the pause began before the cut,
                 so it either reports 0.000 or walks into the following ayah and calls that pause
                 a truncation.

The runs are env.runs' runs. This file does not reimplement the run finder; it merges adjacent
env.runs output whose gap is under 50 ms and then applies the containment rule. --validate asserts
that every run a table uses is an env.runs run or a merge of consecutive ones, to the millisecond.

Per row, the tail after the cut is reported beside the clip, because a clip of zero says the cut
sits in silence and says nothing about how long that silence lasts:

    rms_50ms           RMS of the first 50 ms of samples after the cut
    max_frame_rms_200  the largest 1 ms frame RMS in the first 200 ms
    peak_200           the largest absolute sample in the first 200 ms
    short_gap_at_cut   the sub-threshold stretch around the cut when it is shorter than a pause

Usage:

    python3 work/clip_measure.py --master /path/surah_022.mp3 --cut 583.753
    python3 work/clip_measure.py --master /path/surah_022.mp3 --rows work/bounds_022.json --out /tmp/t.json
    python3 work/clip_measure.py --file 011030.mp3          (a file whose t=0 is the cut)
    python3 work/clip_measure.py --validate 019 022 023 030
    python3 work/clip_measure.py --selftest
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import env  # noqa: E402  the gate's own loader and run finder

THR = 0.003
MIN_PAUSE_S = 0.30
GAP_MERGE_S = 0.05
CLIP_THRESHOLD_S = 0.02
SHORT_GAP_MIN_S = 0.010
W50 = 0.050
W200 = 0.200


def pauses(rms_runs):
    """env.runs output, with sub-threshold pieces closer than GAP_MERGE_S merged into one pause."""
    merged = []
    for a, b, m in rms_runs:
        if merged and a - merged[-1][1] < GAP_MERGE_S:
            merged[-1][1] = b
            merged[-1][2] = max(merged[-1][2], m)
        else:
            merged.append([a, b, m])
    return [(a, b, m) for a, b, m in merged]


def row_measure(x, cut, runs, short_runs):
    """One row: the pause at the cut, the clip, and the tail after the cut."""
    import numpy as np

    containing = [(a, b) for a, b, _ in runs if a <= cut <= b]
    if containing:
        a, b = containing[0]
        where = "contains_cut"
    else:
        after = [(a, b) for a, b, _ in runs if a > cut]
        if not after:
            return {"where": "no_run_after_cut", "audio_run": None, "clip_s": None, "verdict": "unreached"}
        a, b = after[0]
        where = "first_run_after_cut"
    clip = a - cut
    i0 = int(round(cut * env.SR))
    # The after-cut windows are capped at the run's end: on a short pause a literal 200 ms window
    # runs into the next word and reports sound on a row that is clean (059-081: a 0.326 s pause
    # whose cut sat 0.163 s before its end read 0.094677 uncapped and 0.001309 capped).
    end50 = min(cut + W50, b)
    end200 = min(cut + W200, b)
    w50 = x[i0 : i0 + int(round((end50 - cut) * env.SR))]
    w200 = x[i0 : i0 + int(round((end200 - cut) * env.SR))]
    hop = int(0.001 * env.SR)
    n = (len(w200) // hop) * hop
    fr = np.sqrt((w200[:n].reshape(-1, hop) ** 2).mean(axis=1)) if n else np.zeros(0)
    short = [(s, e) for s, e, _ in short_runs if s <= cut <= e and (e - s) < MIN_PAUSE_S]
    return {
        "window_50ms_used_s": round(end50 - cut, 3),
        "window_200ms_used_s": round(end200 - cut, 3),
        "capped_at_run_end": bool(end200 < cut + W200),
        "where": where,
        "audio_run": [round(a, 3), round(b, 3)],
        "audio_run_len": round(b - a, 3),
        "clip_s": round(clip, 3),
        "cut_inside_pause": where == "contains_cut",
        "rms_50ms": round(float(np.sqrt((w50 ** 2).mean())), 6) if len(w50) else None,
        "rms_200ms": round(float(np.sqrt((w200 ** 2).mean())), 6) if len(w200) else None,
        "max_frame_rms_200": round(float(fr.max()), 6) if len(fr) else None,
        "peak_200": round(float(np.abs(w200).max()), 6) if len(w200) else None,
        "samples_available_200ms": int(len(w200)),
        "short_gap_at_cut": [round(short[0][0], 3), round(short[0][1], 3)] if short else None,
        "verdict": "truncates" if clip > CLIP_THRESHOLD_S else "clean",
    }


def table_for_surah(master, bounds_path):
    import gc

    x = env.load(master)
    dur = len(x) / env.SR
    runs_raw, rms = env.runs(x, THR, MIN_PAUSE_S)
    runs = pauses(runs_raw)
    short_runs, _ = env.runs(x, THR, SHORT_GAP_MIN_S)
    d = json.load(open(bounds_path, encoding="utf-8"))
    rows = d["rows"] if isinstance(d, dict) and "rows" in d else d
    out = []
    for r in rows:
        cut = float(r["cut_s"])
        m = row_measure(x, cut, runs, short_runs)
        rec = r.get("run")
        segs = r.get("segments")
        # run_in_token is the segment pair, not the token span: the run lies inside one speech
        # segment carrying both the last word's tail and the first word's head, which the row
        # shows as the same segment index on both sides. A token-span test fires on 47% of rows
        # in one range because whisper's token spans abut.
        seg_pair = (isinstance(segs, (list, tuple)) and len(segs) == 2 and segs[0] == segs[1])
        out.append({
            "surah": os.path.basename(bounds_path).replace("bounds_", "").replace(".json", ""),
            "boundary": r.get("boundary"), "after_ayah": r.get("after_ayah"), "cut_s": cut,
            "record_run": rec, "record_clip": (round(rec[0] - cut, 3) if isinstance(rec, (list, tuple)) and rec else None),
            "cut_kind": r.get("cut_kind"), "voiced_cut": bool(r.get("voiced_cut") or r.get("voiced_seam")),
            "segments": segs, "run_in_token_by_segment": bool(seg_pair),
            **m,
        })
    del x, rms
    gc.collect()
    return {"surah": out[0]["surah"] if out else None, "master": master, "duration_s": round(dur, 3),
            "threshold_rms": THR, "min_pause_s": MIN_PAUSE_S, "gap_merge_s": GAP_MERGE_S,
            "clip_threshold_s": CLIP_THRESHOLD_S, "pauses": len(runs), "rows": out}


def validate(surahs, master_fmt="/downloads/build/src/surah_%s.mp3"):
    """Every run a table uses must be an env.runs run, or a merge of consecutive ones, to 0.001 s."""
    import gc

    ok_all = True
    for s in surahs:
        x = env.load(master_fmt % s)
        raw, rms = env.runs(x, THR, MIN_PAUSE_S)
        runs = pauses(raw)
        starts = {round(a, 3) for a, _, _ in raw}
        ends = {round(b, 3) for _, b, _ in raw}
        bad = []
        for a, b, _ in runs:
            if round(a, 3) in starts and round(b, 3) in ends:
                continue
            pieces = [r for r in raw if r[0] >= a - 1e-9 and r[1] <= b + 1e-9]
            if not pieces:
                bad.append((a, b, "not in env.runs"))
                continue
            for p, q in zip(pieces, pieces[1:]):
                if q[0] - p[1] >= GAP_MERGE_S:
                    bad.append((a, b, "gap %.3f between pieces" % (q[0] - p[1])))
                    break
        ok = not bad
        ok_all = ok_all and ok
        print("%s dur %.3f env.runs pauses %d merged %d | every merged run is env.runs or a merge: %s"
              % (s, len(x) / env.SR, len(raw), len(runs), "yes" if ok else "NO %s" % bad[:3]))
        del x, rms
        gc.collect()
    return 0 if ok_all else 1


def selftest():
    """Four cases. The last three are the ones a forward-only search gets wrong."""
    import math
    import struct
    import tempfile
    import wave
    import numpy as np

    def wav(spans, name):
        path = os.path.join(tempfile.gettempdir(), name)
        with wave.open(path, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(env.SR)
            total = int(max(e for _, e, _ in spans) * env.SR)
            frames = []
            for i in range(total):
                t = i / env.SR
                v = 0.0
                for a, b, amp in spans:
                    if a <= t < b and amp:
                        v = 0.2 * math.sin(2 * math.pi * 220 * t)
                frames.append(struct.pack("<h", int(v * 32767)))
            w.writeframes(b"".join(frames))
        return path

    def at(path, cut):
        x = env.load(path)
        runs = pauses(env.runs(x, THR, MIN_PAUSE_S)[0])
        short = env.runs(x, THR, SHORT_GAP_MIN_S)[0]
        return row_measure(x, cut, runs, short)

    out, ok = [], True

    # 1. a cut inside a long pause: clean, and the pause is the one containing the cut
    p = wav([(0.0, 0.5, 1), (0.5, 1.5, 0), (1.5, 2.4, 1), (2.4, 3.2, 0), (3.2, 3.8, 1)], "clip_st_1.wav")
    g = at(p, 1.0)
    good = g["cut_inside_pause"] and abs(g["clip_s"] + 0.5) <= 0.005 and g["verdict"] == "clean" \
        and g["rms_50ms"] == 0.0
    ok = ok and good
    out.append({"case": "cut inside a pause, 0.5 s of it remaining", "pass": good, "got": g})

    # 2. the pause began before the cut with only 0.25 s remaining: a forward-only search returns
    #    nothing at all, the containment rule reports the pause
    p = wav([(0.0, 0.5, 1), (0.5, 1.3, 0), (1.3, 1.9, 1)], "clip_st_2.wav")
    g = at(p, 1.05)
    good = g["cut_inside_pause"] and abs(g["clip_s"] + 0.55) <= 0.005 and g["verdict"] == "clean"
    ok = ok and good
    out.append({"case": "pause began before the cut, 0.25 s remaining", "pass": good, "got": g})

    # 3. the cut sits in a 0.15 s tail and the next pause is 0.9 s on: a forward-only search walks
    #    to that pause and reports +1.05 s as a truncation
    p = wav([(0.0, 0.5, 1), (0.5, 1.5, 0), (1.5, 2.4, 1), (2.4, 3.2, 0), (3.2, 3.8, 1)], "clip_st_3.wav")
    g = at(p, 1.35)
    good = g["cut_inside_pause"] and abs(g["clip_s"] + 0.85) <= 0.005 and g["verdict"] == "clean"
    ok = ok and good
    out.append({"case": "cut in a 0.15 s tail, next pause 0.9 s on", "pass": good, "got": g})

    # 4. a real truncation: the cut is inside speech, voiced audio right after it well above
    #    0.003, and the pause arrives 0.8 s later. This is the case the calibration says a test must fire on.
    p = wav([(0.0, 0.5, 1), (0.5, 0.9, 0), (0.9, 2.0, 1), (2.0, 2.8, 0), (2.8, 3.4, 1)], "clip_st_4.wav")
    g = at(p, 1.2)
    good = (not g["cut_inside_pause"]) and abs(g["clip_s"] - 0.8) <= 0.005 \
        and g["verdict"] == "truncates" and g["rms_50ms"] > 0.05
    ok = ok and good
    out.append({"case": "truncation: sound immediately after the cut", "pass": good, "got": g,
                "expected": {"clip_s": 0.8, "verdict": "truncates", "rms_50ms": "> 0.05"}})

    print(json.dumps({"selftest": "pass" if ok else "fail", "cases": out}, ensure_ascii=False, indent=1))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description="clip_s and the tail after the cut, on the master at the published cut")
    ap.add_argument("--file", help="audio file whose t=0 is the published cut")
    ap.add_argument("--master", help="master audio; use with --cut or --rows")
    ap.add_argument("--cut", type=float, help="published cut time in the master, seconds")
    ap.add_argument("--rows", help="bounds JSON whose rows are measured against --master")
    ap.add_argument("--out", help="write the table here instead of stdout")
    ap.add_argument("--validate", nargs="*", help="surahs to validate against env.runs")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.validate is not None:
        return validate(a.validate or ["019", "022", "023", "030"])
    if a.rows and a.master:
        t = table_for_surah(a.master, a.rows)
        if a.out:
            json.dump(t, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            tr = [r for r in t["rows"] if r["verdict"] == "truncates"]
            un = [r for r in t["rows"] if r["verdict"] == "unreached"]
            print("%s rows %d | truncates %d | clean %d | unreached %d | wrote %s"
                  % (t["surah"], len(t["rows"]), len(tr), len(t["rows"]) - len(tr) - len(un), len(un), a.out))
        else:
            print(json.dumps(t, ensure_ascii=False, indent=1))
        return 0
    if a.file and not a.master:
        x = env.load(a.file)
        runs = pauses(env.runs(x, THR, MIN_PAUSE_S)[0])
        short = env.runs(x, THR, SHORT_GAP_MIN_S)[0]
        print(json.dumps(row_measure(x, 0.0, runs, short), ensure_ascii=False, indent=1))
        return 0
    if a.master and a.cut is not None:
        x = env.load(a.master)
        runs = pauses(env.runs(x, THR, MIN_PAUSE_S)[0])
        short = env.runs(x, THR, SHORT_GAP_MIN_S)[0]
        print(json.dumps(row_measure(x, a.cut, runs, short), ensure_ascii=False, indent=1))
        return 0
    ap.error("give --file, or --master with --cut or --rows")


if __name__ == "__main__":
    sys.exit(main())
