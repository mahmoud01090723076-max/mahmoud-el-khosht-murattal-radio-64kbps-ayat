#!/usr/bin/env python3
"""Cut one surah's source into per-ayah files at the boundaries in work/bounds_<surah>.json.

Same ffmpeg line as build001.py for the 128 kbps edition (master PCM 44100 stereo, libmp3lame 128k),
and the 64 kbps edition is a re-encode of the 128 files, as the README states. No fade, no trim.

    python3 bin/cut_surah.py --surah 002 --root tree
"""
import argparse, hashlib, json, os, subprocess

def run(a):
    r = subprocess.run(a, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(' '.join(a) + '\n' + r.stderr[-600:])

def probe(p):
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'a:0', '-show_entries',
                        'stream=sample_rate,channels,bit_rate', '-show_entries', 'format=duration,size',
                        '-of', 'json', p], capture_output=True, text=True)
    j = json.loads(r.stdout)
    st = j['streams'][0]
    return {'sr': int(st['sample_rate']), 'ch': int(st['channels']), 'br': int(st['bit_rate']),
            'dur_s': round(float(j['format']['duration']), 6), 'bytes': int(j['format']['size'])}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--surah', required=True)
    ap.add_argument('--root', default='tree')
    a = ap.parse_args()
    s = a.surah.zfill(3)
    root = os.path.abspath(a.root)
    b = json.load(open(os.path.join(root, 'work', 'bounds_%s.json' % s), encoding='utf-8'))
    rows = b['rows']
    cuts = []
    for r in rows:
        if 'cut_s' not in r:
            raise SystemExit('boundary %s carries no cut position: %s' % (r['boundary'], r.get('status')))
        cuts.append(r['cut_s'])
    n = len(cuts)
    if n != b['ayahs']:
        raise SystemExit('boundaries %d != ayahs %d' % (n, b['ayahs']))
    src = os.path.join(root, 'src', '%s.mp3' % s)
    wav = os.path.join(root, 'work', 'master_%s_44100.wav' % s)
    if not os.path.exists(wav):
        run(['ffmpeg', '-v', 'error', '-i', src, '-ar', '44100', '-ac', '2', '-c:a', 'pcm_s16le', wav, '-y'])
    os.makedirs(os.path.join(root, '128'), exist_ok=True)
    os.makedirs(os.path.join(root, '64'), exist_ok=True)
    plan = []
    for i in range(n):
        name = '%s%03d' % (s, i + 1)
        st = 0.0 if i == 0 else cuts[i - 1]
        en = cuts[i]
        p128 = os.path.join(root, '128', name + '.mp3')
        p64 = os.path.join(root, '64', name + '.mp3')
        if not os.path.exists(p128):
            run(['ffmpeg', '-v', 'error', '-ss', '%.3f' % st, '-i', wav, '-t', '%.3f' % (en - st),
                 '-ar', '44100', '-ac', '2', '-c:a', 'libmp3lame', '-b:a', '128k', p128, '-y'])
        if not os.path.exists(p64):
            run(['ffmpeg', '-v', 'error', '-i', p128, '-ar', '44100', '-ac', '2', '-c:a', 'libmp3lame',
                 '-b:a', '64k', p64, '-y'])
        row = {'file': name, 'start_s': round(st, 3), 'end_s': round(en, 3),
               'boundary_status': rows[i].get('status'), 'boundary_rule': rows[i].get('rule'),
               'boundary_thr_used': rows[i].get('thr_used'),
               'plan_span': int(round(en * 44100)) - int(round(st * 44100))}
        for ed, p in (('128', p128), ('64', p64)):
            m = probe(p)
            row[ed] = dict(m, samples=int(round(m['dur_s'] * 44100)),
                           delta_samples=int(round(m['dur_s'] * 44100)) - row['plan_span'],
                           sha1_12=hashlib.sha1(open(p, 'rb').read()).hexdigest()[:12])
        plan.append(row)
        if (i + 1) % 25 == 0:
            print('%d/%d cut' % (i + 1, n), flush=True)
    json.dump({'surah': s, 'source': b.get('audio'), 'rows': plan},
              open(os.path.join(root, 'work', 'plan_%s.json' % s), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print('cut %d files for surah %s' % (n, s))

if __name__ == '__main__':
    main()
