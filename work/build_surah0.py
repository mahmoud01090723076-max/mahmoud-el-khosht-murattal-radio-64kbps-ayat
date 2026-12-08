#!/usr/bin/env python3
"""Cut one surah from its bounds file into per-ayah files, both editions, with a 000 row as the
first edge rather than a special case.

build_surah.py names files from 001 and asserts len(cuts) == ayahs, so a surah whose 000 was split
out of the head cannot be built by it. Here the file names come from the rows themselves: the first
row names the first file (016000 when a 000 row exists, 016001 otherwise) and every row closes one
file. The ffmpeg line is build001.py's, unchanged. Resumable: an existing file is not cut again.
"""
import json, os, subprocess, sys
ROOT = os.path.abspath('.')
s = sys.argv[1].zfill(3)
b = json.load(open(os.path.join(ROOT, 'work', 'bounds_%s.json' % s), encoding='utf-8'))
rows = b['rows']
cuts = [float(r['cut_s']) for r in rows]
names = [str(r['after_ayah']) for r in rows]
assert all(n.startswith(s) for n in names), names[:3]
assert all(cuts[i] < cuts[i + 1] for i in range(len(cuts) - 1)), 'cuts not monotonic'
master = os.path.join(ROOT, 'src', s + '.mp3')
wav = os.path.join(ROOT, 'work', 'master_%s_44100.wav' % s)
if not os.path.exists(wav):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', master, '-ar', '44100', '-ac', '2', '-c:a', 'pcm_s16le', wav, '-y'],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-500:]
dur = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'default=nw=1:nk=1', wav],
                           capture_output=True, text=True).stdout.strip())
edges = [0.0] + cuts + [dur]
os.makedirs(os.path.join(ROOT, '128'), exist_ok=True)
os.makedirs(os.path.join(ROOT, '64'), exist_ok=True)
made = skipped = 0
for i, n in enumerate(names):
    a, z = edges[i], edges[i + 1]
    o128 = os.path.join(ROOT, '128', n + '.mp3')
    o64 = os.path.join(ROOT, '64', n + '.mp3')
    if os.path.exists(o128) and os.path.exists(o64):
        skipped += 1
        continue
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', wav, '-ss', '%.3f' % a, '-t', '%.3f' % (z - a),
                        '-ar', '44100', '-ac', '2', '-c:a', 'libmp3lame', '-b:a', '128k', o128, '-y'],
                       capture_output=True, text=True)
    assert r.returncode == 0, (n, r.stderr[-300:])
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', o128, '-ar', '44100', '-ac', '2', '-c:a', 'libmp3lame',
                        '-b:a', '64k', o64, '-y'], capture_output=True, text=True)
    assert r.returncode == 0, (n, r.stderr[-300:])
    made += 1
print('%s: %d files named %s..%s, %d cut now, %d already present, master %.3f s'
      % (s, len(names), names[0], names[-1], made, skipped, dur))
