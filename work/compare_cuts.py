#!/usr/bin/env python3
"""compare_cuts.py --manifest PATH [--surahs 010,011] [--sha-args "-ar 44100 -ac 2 -c:a pcm_s16le"]

Diff one pusher's published cuts against another lane's cut manifest, per file per edition. Three
numbers come out, and the first one outranks the other two:

  byte-identical   same mp3 size and same decoded frame count. Two independent cuts that agree on bytes
                   are the same audio; nothing else needs saying about them.
  samples only     same length, different bytes. Length agreement is not audio agreement.
  neither          the file differs in length too.

sha1_12 is only compared when the manifest says which PCM it hashed and the same decode is passed in
with --sha-args. A sha1 taken over an unstated decode format is not a disagreement and must not be
reported as one: on 8 Dec 2026 the 010-018 lane's column matched none of six decode formats while the
mp3 bytes matched on 448 of 468 rows, so the column was a format difference and the bytes were the
evidence.

The method both sides used, and the one this build publishes: decode the master to 44.1 kHz stereo
pcm_s16le, cut 128k with libmp3lame from that wav, then re-encode 64k from the 128k file. A pusher that
decodes or encodes in another order will not match, and that is a method difference rather than a
defect; the tool reports it as such by listing every disagreeing row with both lengths.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys

W = os.path.join(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, W)
import gate

TREE = {'128': '/home/sandbox/work/push_128', '64': '/home/sandbox/work/push_64'}


def sha12(p, args):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', p] + args.split() + ['-'], capture_output=True)
    return hashlib.sha1(r.stdout).hexdigest()[:12]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--manifest', required=True)
    ap.add_argument('--surahs', default='')
    ap.add_argument('--sha-args', default='')
    a = ap.parse_args()
    man = json.load(open(a.manifest, encoding='utf-8'))
    surahs = [x.strip().zfill(3) for x in a.surahs.split(',') if x.strip()] or sorted(man['surahs'])
    tot = same = samples_only = neither = 0
    bad = []
    sha_ok = sha_bad = 0
    for s in surahs:
        for r in man['surahs'][s]['files']:
            tot += 1
            p = os.path.join(TREE[r['edition']], '%s.mp3' % r['file'])
            if not os.path.exists(p):
                neither += 1
                bad.append((s, r['file'], r['edition'], 'file missing', None, r['samples'], None))
                continue
            n, _left = gate.frames(p)
            act_samples = n * 1152
            act_bytes = os.path.getsize(p)
            if act_bytes == r['bytes'] and act_samples == r['samples']:
                same += 1
            elif act_samples == r['samples']:
                samples_only += 1
                bad.append((s, r['file'], r['edition'], 'bytes manifest %d, published %d' % (r['bytes'], act_bytes),
                            act_bytes, r['samples'], act_samples))
            else:
                neither += 1
                bad.append((s, r['file'], r['edition'],
                            'bytes manifest %d, published %d' % (r['bytes'], act_bytes),
                            act_bytes, r['samples'], act_samples))
            if a.sha_args:
                got = sha12(p, a.sha_args)
                if got == r['sha1_12']:
                    sha_ok += 1
                else:
                    sha_bad += 1
    print('rows %d' % tot)
    print('byte-identical %d' % same)
    print('samples only %d' % samples_only)
    print('neither %d' % neither)
    if a.sha_args:
        print('sha1_12 agree %d, differ %d (decode: ffmpeg %s)' % (sha_ok, sha_bad, a.sha_args))
    for s, f, ed, why, ab, ws, asamp in bad:
        print('  %s %s %s: %s | samples %s vs %s | %.3f s vs %.3f s'
              % (s, f, ed, why, ws, asamp, (ws or 0) / 44100.0, (asamp or 0) / 44100.0))
    return 0 if neither == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
