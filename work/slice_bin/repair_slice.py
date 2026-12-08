#!/usr/bin/env python3
"""repair_holes.py, sliced to fit a per-command time ceiling.

Same instrument, same padding, same splice record as the published repair_holes.py; the only change is
that the hole list is cached on disk and each call repairs as many holes as fit in a time budget, then
saves and exits. Re-run the same command until it reports 0 remaining.

  --recompute   throw the cached list away and recompute holes from the current read
"""
import argparse, json, os, subprocess, sys, time
import numpy as np

TREE = '/home/sandbox/work/tree'
sys.path.insert(0, os.path.join(TREE, 'work'))
import reread_gaps as RG

PAD = 3.0


def segments(path):
    SR, HOP, THR, MINLEN = RG.SR, RG.HOP, RG.THR, RG.MINLEN
    p = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', path, '-ac', '1', '-ar', str(SR),
                          '-f', 'f32le', '-'], stdout=subprocess.PIPE)
    fs, carry, acc = HOP * 4, b'', []
    while True:
        b = p.stdout.read(1 << 22)
        if not b:
            break
        carry += b
        n = len(carry) // fs
        if n:
            a = np.frombuffer(carry[:n * fs], dtype=np.float32).astype(np.float64).reshape(n, HOP)
            acc.append(np.sqrt((a * a).mean(axis=1)))
            carry = carry[n * fs:]
    p.wait()
    rms = np.concatenate(acc)
    n = len(rms)
    q = rms < THR
    runs, s = [], None
    for i, v in enumerate(q):
        if v and s is None:
            s = i
        if not v and s is not None:
            runs.append((s * HOP / SR, i * HOP / SR)); s = None
    if s is not None:
        runs.append((s * HOP / SR, n * HOP / SR))
    runs = [(a, b) for a, b in runs if b - a >= MINLEN]
    segs, prev = [], 0.0
    for a, b in runs:
        if a > prev:
            segs.append((prev, a, float(rms[int(prev * SR / HOP):int(a * SR / HOP)].max())))
        prev = b
    if prev < n * HOP / SR:
        segs.append((prev, n * HOP / SR, float(rms[int(prev * SR / HOP):].max())))
    return segs


RG.segments = segments
import find_holes as FH


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--surah', required=True)
    ap.add_argument('--audio', required=True)
    ap.add_argument('--read', required=True)
    ap.add_argument('--cache', required=True)
    ap.add_argument('--budget', type=float, default=95.0)
    ap.add_argument('--recompute', action='store_true')
    ap.add_argument('--pad', type=float, default=PAD)
    ap.add_argument('--beam', type=int, default=1)
    ap.add_argument('--minlen', type=float, default=2.0)
    a = ap.parse_args()
    t0 = time.time()

    d = json.load(open(a.read, encoding='utf-8'))
    todo = None
    if os.path.exists(a.cache) and not a.recompute:
        todo = json.load(open(a.cache, encoding='utf-8'))
    if todo is None:
        h = FH.holes(a.audio, d['words'], minlen=a.minlen)
        todo = [[x[0], x[1], x[2]] for x in h]
        print('recomputed %d holes, %.1f s total (%.1f s)' % (len(todo), sum(b - s for s, b, _ in todo), time.time() - t0))
        json.dump(todo, open(a.cache, 'w', encoding='utf-8'))

    if not todo:
        print('remaining 0 holes; nothing to repair')
        return
    if a.budget <= 0:
        return

    from faster_whisper import WhisperModel
    m = WhisperModel('small', device='cpu', compute_type='int8')
    print('model loaded %.1f s' % (time.time() - t0))
    spliced = d.get('spliced', [])
    done = 0
    while todo:
        if time.time() - t0 > a.budget:
            print('budget reached with %d holes left' % len(todo))
            break
        a0, b0, _mm = todo[0]
        w0, w1 = max(0.0, a0 - a.pad), b0 + a.pad
        tmp = '/tmp/%s_slice_%.1f.wav' % (a.surah, a0)
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', a.audio, '-ss', '%.3f' % w0,
                        '-t', '%.3f' % (w1 - w0), '-ac', '1', '-ar', '16000', '-c:a', 'pcm_s16le', tmp],
                       check=True, capture_output=True)
        segs, _i = m.transcribe(tmp, language='ar', beam_size=a.beam, condition_on_previous_text=False,
                                word_timestamps=True, vad_filter=False)
        got = []
        for sg in segs:
            for w in (sg.words or []):
                st, en = w.start + w0, w.end + w0
                if (st + en) / 2 < a0 - 0.25 or (st + en) / 2 > b0 + 0.25:
                    continue
                got.append({'w': w.word, 's': round(st, 2), 'e': round(en, 2)})
        os.remove(tmp)
        if not got:
            # a window that hears nothing must not take words away: the splice below removes every word
            # inside the hole and would leave the read worse than it found it, which is how a second
            # pass at a wider window can grow a hole it was sent to close
            print('  %.3f-%.3f (%.2f s): 0 words from window %.3f-%.3f, read left untouched  [%.1f s]'
                  % (a0, b0, b0 - a0, w0, w1, time.time() - t0))
            todo = todo[1:]
            json.dump(todo, open(a.cache, 'w', encoding='utf-8'))
            done += 1
            continue
        print('  %.3f-%.3f (%.2f s): %d words from window %.3f-%.3f  [%.1f s]'
              % (a0, b0, b0 - a0, len(got), w0, w1, time.time() - t0))
        d['words'] = [w for w in d['words'] if not (a0 - 0.25 <= w['s'] <= b0 + 0.25)] + got
        spliced.append({'gap': [round(a0, 3), round(b0, 3)], 'window': [round(w0, 3), round(w1, 3)],
                        'words': len(got), 'audio': a.audio, 'rule': 'hole inside a segment (find_holes.py)',
                        'instrument': 'same as the read: faster-whisper small int8, ar, beam 1, word_timestamps, '
                                      'condition_on_previous_text off, vad off'})
        d['words'].sort(key=lambda w: w['s'])
        d['spliced'] = spliced
        d['read_mode'] = d.get('read_mode', '') + '; interior hole %.3f-%.3f re-read as a window and spliced' % (a0, b0)
        json.dump(d, open(a.read, 'w', encoding='utf-8'), ensure_ascii=False)
        todo = todo[1:]
        json.dump(todo, open(a.cache, 'w', encoding='utf-8'))
        done += 1
    print('repaired %d this call, %d remaining' % (done, len(todo)))


main()
