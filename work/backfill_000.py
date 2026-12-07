#!/usr/bin/env python3
"""backfill_000.py --surahs 055,056,... : give published surahs their basmala file and re-cut 001.

Nothing else moves. For each surah: the master from the catalogue, the 000 span is the head through the
midpoint of the pause after the basmala (third silence run of the head, threshold 0.003, 0.30 s), 001 is
re-cut from that instant to its published end, and the split is PROVED by comparing 000 + new 001 against
the published 001's duration to the frame. Both editions are written; 64 is transcoded from 128.
"""
import json, os, subprocess, sys, hashlib
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
import align_boundaries as A

ROOT = os.path.abspath('.')
TREE = {'128': '/home/sandbox/work/push_128', '64': '/home/sandbox/work/push_64'}
TOK = open('/home/sandbox/.vault/github-token-mushaf-repos-3c3b78/password').read().strip()
SR = 44100


def hdr(p):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                        '-of', 'default=nw=1:nk=1', p], capture_output=True, text=True)
    return float(r.stdout.strip())


def sh(*a, **kw):
    r = subprocess.run(a, capture_output=True, text=True, **kw)
    if r.returncode:
        raise SystemExit('failed: %s\n%s' % (' '.join(a[:4]), r.stderr[-400:]))
    return r


def main():
    surahs = [x.strip().zfill(3) for x in sys.argv[1].split(',') if x.strip()]
    cat = {r['order']: r for r in json.load(open('work/catalogue.json', encoding='utf-8'))['surahs']}
    report = []
    for s in surahs:
        master = 'src/surah_%s.mp3' % s
        row = cat[int(s)]
        if not (os.path.exists(master) and os.path.getsize(master) == row['bytes']):
            sh('curl', '-sS', '-o', master, row['url'])
        b = json.load(open(os.path.join(TREE['128'], 'work', 'bounds_%s.json' % s), encoding='utf-8'))
        rows = sorted(b['rows'], key=lambda r: r['boundary'])
        cut1 = rows[0]['cut_s']
        wav = '/tmp/bf_%s.wav' % s
        sh('ffmpeg', '-v', 'error', '-i', master, '-ar', str(SR), '-ac', '2', '-c:a', 'pcm_s16le', wav, '-y')
        _segs, runs, _dur, _m = A.segments_and_runs(wav, stream=True)
        head = [r for r in runs if r[0] < cut1]
        if len(head) >= 3 and head[0][0] <= 0.06:
            a0, b0 = head[2][0], head[2][1]
            shape = 'third run'
        elif head:
            a0, b0 = head[-1][0], head[-1][1]
            shape = 'WARN last run of %d' % len(head)
        else:
            raise SystemExit('%s: no silence run before ayah 1' % s)
        cut000 = round((a0 + b0) / 2, 3)
        old1 = hdr(os.path.join(TREE['128'], '%s001.mp3' % s))
        made = {}
        for ed in ('128', '64'):
            o0 = '/tmp/bf_%s_%s_000.mp3' % (s, ed)
            o1 = '/tmp/bf_%s_%s_001.mp3' % (s, ed)
            br = '128k' if ed == '128' else '64k'
            sh('ffmpeg', '-v', 'error', '-i', wav, '-ss', '0.000', '-t', '%.3f' % cut000,
               '-ar', str(SR), '-ac', '2', '-c:a', 'libmp3lame', '-b:a', br, o0, '-y')
            sh('ffmpeg', '-v', 'error', '-i', wav, '-ss', '%.3f' % cut000, '-t', '%.3f' % (cut1 - cut000),
               '-ar', str(SR), '-ac', '2', '-c:a', 'libmp3lame', '-b:a', br, o1, '-y')
            made[ed] = (o0, o1)
        tot = hdr(made['128'][0]) + hdr(made['128'][1])
        frame = 1152 / 44100.0
        if abs(tot - old1) > frame:
            raise SystemExit('%s: split does not add up: %.4f + %.4f = %.4f vs published 001 %.4f'
                             % (s, hdr(made['128'][0]), hdr(made['128'][1]), tot, old1))
        msg = ('%s: ملف البسملة 000 وإعادة تقطيع 001؛ %s = %.3f ثانية، والمجموع %.4f يطابق 001 المنشور %.4f'
               % (s, shape, cut000, tot, old1))
        for ed in ('128', '64'):
            t = TREE[ed]
            url = ('https://x-access-token:%s@github.com/mahmoud01090723076-max/'
                   'mahmoud-el-khosht-murattal-radio-%skbps-ayat.git' % (TOK, ed))
            env = dict(os.environ, GIT_TERMINAL_PROMPT='0')
            sh('git', 'fetch', url, 'main', cwd=t, env=env)
            sh('git', 'reset', '--hard', 'FETCH_HEAD', cwd=t, env=env)
            for nm, src in (('%s000.mp3' % s, made[ed][0]), ('%s001.mp3' % s, made[ed][1])):
                sh('cp', src, os.path.join(t, nm))
            sh('git', 'add', '--', '%s000.mp3' % s, '%s001.mp3' % s, cwd=t, env=env)
            sh('git', '-c', 'user.name=Instinct Agent', '-c', 'user.email=agent@instinct.com',
               'commit', '-q', '-m', msg, cwd=t, env=env)
            sh('git', 'push', '-q', url, 'HEAD:main', cwd=t, env=env)
        report.append((s, cut000, tot, old1))
        print('%s 000 %.3f s | split %.4f = published %.4f | %s | pushed both' % (s, cut000, tot, old1, shape))
    print('done %d surah(s)' % len(report))


if __name__ == '__main__':
    main()
