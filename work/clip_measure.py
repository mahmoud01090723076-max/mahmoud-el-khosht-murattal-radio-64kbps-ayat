#!/usr/bin/env python3
"""clip_s: how much of ayah n's last word was written into ayah n+1's file.

Definition (CLIP-01, work/METHOD-ADDITIONS.md):

    The run's edges are the word edges. The audio is above threshold until the run
    starts and below it until the run ends, so the last word of ayah n ends where the
    run begins. The published cut sits before the run starts; the distance from the
    cut to the run's start is audio of ayah n's last word written into the next file.
    That distance is clip_s, and the re-cut is the run's midpoint.

The instrument is part of the definition, because clip_s is a per-row quantity and two
windows would give two numbers for one fact:

    window searched : first 2.0 s of the file that starts at the cut
    frame           : 10 ms RMS, stepped at 1 ms
    threshold       : 0.003 RMS
    run             : at least 0.30 s below the threshold
    crossing        : refined on 1 ms windows and reported to the millisecond, because a
                      10 ms frame straddling the edge is neither inside nor outside the run

Usage, from a file that starts at the cut:

    python3 work/clip_measure.py --file 011030.mp3

Usage, from a master and the published cut (the re-cut case):

    python3 work/clip_measure.py --master src/011.mp3 --cut 777.63

Self-test:

    python3 work/clip_measure.py --selftest
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import wave

SR = 16000
FRAME_MS = 10
STEP_MS = 1
THRESH_RMS = 0.003
MIN_RUN_MS = 300
SEARCH_S = 2.0


def decode(path, start_s=None, dur_s=None):
    import numpy as np

    cmd = ["ffmpeg", "-v", "error"]
    if start_s is not None:
        cmd += ["-ss", "%.6f" % start_s]
    if dur_s is not None:
        cmd += ["-t", "%.6f" % dur_s]
    cmd += ["-i", path, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
    out = subprocess.run(cmd, capture_output=True)
    if out.returncode != 0:
        raise SystemExit("ffmpeg failed on %s: %s" % (path, out.stderr.decode()[:400]))
    return np.frombuffer(out.stdout, dtype=np.float32).astype(np.float64)


def measure(x):
    """Return the first sustained silence run in the first 2.0 s, in milliseconds."""
    import numpy as np

    x = x[: int(SEARCH_S * SR)]
    win = int(FRAME_MS * SR / 1000)
    step = int(STEP_MS * SR / 1000)
    if len(x) < win + MIN_RUN_MS * step:
        return {"run": None, "reason": "segment shorter than 0.30 s plus one frame"}
    n = (len(x) - win) // step
    frames = np.array([np.sqrt((x[i * step : i * step + win] ** 2).mean()) for i in range(n)])
    below = frames < THRESH_RMS
    need = MIN_RUN_MS // STEP_MS
    start = None
    for i in range(n - need):
        if below[i] and below[i : i + need].all():
            start = i
            break
    if start is None:
        return {"run": None, "reason": "no run of %.2f s below %.3f RMS in the first %.1f s" % (MIN_RUN_MS / 1000, THRESH_RMS, SEARCH_S)}
    j = start
    while j > 0 and below[j - 1]:
        j -= 1
    k = start
    while k < n and below[k]:
        k += 1
    # Refine both edges with a 1 ms window so the crossing is reported to the
    # millisecond: a 10 ms frame that straddles the edge is neither inside nor
    # outside the run, and reporting it as either shifts the edge by up to 10 ms.
    j = refine_edge(x, j * step, lo_ms=0, want_below=True)
    k = refine_edge(x, k * step, lo_ms=j * STEP_MS, want_below=False)
    return {
        "run": {"start_ms": j, "end_ms": k},
        "clip_ms": j,
        "midpoint_ms": (j + k) // 2,
        "run_len_ms": k - j,
    }


def refine_edge(x, at_sample, lo_ms, want_below):
    """Walk to the exact 1 ms boundary where the signal crosses the threshold."""
    import numpy as np

    ms = int(SR / 1000)
    n = len(x) // ms
    one_ms = np.array([np.sqrt((x[i * ms : (i + 1) * ms] ** 2).mean()) for i in range(n)])
    below = one_ms < THRESH_RMS
    i = at_sample // ms
    if want_below:  # first ms that is below, scanning back from the coarse edge
        while i > lo_ms // STEP_MS and below[i - 1]:
            i -= 1
    else:  # first ms that is above, scanning forward
        while i < n and below[i]:
            i += 1
    return i


def selftest():
    """A 0.5 s tone, a 0.8 s silence, a 0.5 s tone: clip 500 ms, run 500-1300, midpoint 900."""
    import math
    import struct

    path = os.path.join(tempfile.gettempdir(), "clip_selftest.wav")
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        frames = []
        for i in range(int(1.8 * SR)):
            t = i / SR
            on = t < 0.5 or t >= 1.3
            v = 0.2 * math.sin(2 * math.pi * 220 * t) if on else 0.0
            frames.append(struct.pack("<h", int(v * 32767)))
        w.writeframes(b"".join(frames))
    got = measure(decode(path))
    ok = (
        got.get("clip_ms") == 500
        and got.get("run") == {"start_ms": 500, "end_ms": 1300}
        and got.get("midpoint_ms") == 900
    )
    print(json.dumps({"selftest": "pass" if ok else "fail", "expected": {"clip_ms": 500, "run": {"start_ms": 500, "end_ms": 1300}, "midpoint_ms": 900}, "got": got}, ensure_ascii=False))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description="clip_s: the slice of ayah n's last word written into ayah n+1's file")
    ap.add_argument("--file", help="audio file whose t=0 is the published cut")
    ap.add_argument("--master", help="master audio; use with --cut")
    ap.add_argument("--cut", type=float, help="published cut time in the master, seconds")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.file and not a.master:
        x = decode(a.file, 0.0, SEARCH_S)
        cut = 0.0
    elif a.master and a.cut is not None:
        x = decode(a.master, a.cut, SEARCH_S)
        cut = a.cut
    else:
        ap.error("give --file, or --master with --cut")
    got = measure(x)
    res = {
        "source": a.file or a.master,
        "cut_s": cut,
        "window": {"search_s": SEARCH_S, "frame_ms": FRAME_MS, "step_ms": STEP_MS, "threshold_rms": THRESH_RMS, "min_run_ms": MIN_RUN_MS},
    }
    if got.get("run") is None:
        res["clip_s"] = None
        res["note"] = got.get("reason")
    else:
        res["run_start_s"] = cut + got["run"]["start_ms"] / 1000.0
        res["run_end_s"] = cut + got["run"]["end_ms"] / 1000.0
        res["clip_s"] = got["clip_ms"] / 1000.0
        res["midpoint_s"] = cut + got["midpoint_ms"] / 1000.0
        res["move_s"] = got["midpoint_ms"] / 1000.0
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
