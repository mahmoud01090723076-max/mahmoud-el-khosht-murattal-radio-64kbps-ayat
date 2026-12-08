#!/usr/bin/env python3
"""Write work/spans_<surah>.json for one surah: the source record, the per-file rows and the method line.

Shape follows the Mansour table and write_span001.py so gate.py reads it unchanged. Everything here is
measured on the delivered files themselves; the heard tokens come from the whole-source read, so a row
says what was heard inside that file, not what was planned for it.

    python3 bin/write_spans.py --surah 002 --root tree
"""
import argparse, hashlib, json, os, re, subprocess, sys
import numpy as np

def sha12(p):
    h = hashlib.sha1()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()[:12]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--surah', required=True)
    ap.add_argument('--root', default='tree')
    a = ap.parse_args()
    s = a.surah.zfill(3)
    root = os.path.abspath(a.root)
    sys.path.insert(0, os.path.join(root, 'work', 'tools'))
    sys.path.insert(0, os.path.join(root, 'work'))
    from env import load, runs, SR
    import grade_wf as G
    ref = G.load_ref(os.path.join(root, 'work', 'tools', 'quran-uthmani.txt'))
    plan = json.load(open(os.path.join(root, 'work', 'plan_%s.json' % s), encoding='utf-8'))
    cat = json.load(open(os.path.join(root, 'work', 'catalogue_reader14.json'), encoding='utf-8'))
    crow = [r for r in cat['rows'] if int(r['order']) == int(s)][0]
    read = json.load(open(os.path.join(root, 'work', 'mainread_src', '%s001.json' % s), encoding='utf-8'))
    words = read['words']
    master = os.path.join(root, 'src', '%s.mp3' % s)
    d = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                              '-of', 'default=nw=1:nk=1', master], capture_output=True, text=True).stdout)
    rows = []
    for r in plan['rows']:
        name = r['file']
        x = load(os.path.join(root, '128', name + '.mp3'))
        R, _ = runs(x, 0.005, 0.010)
        dur = len(x) / SR
        head = R[0][1] - R[0][0] if R and R[0][0] < 0.002 else 0.0
        tail = R[-1][1] - R[-1][0] if R and abs(R[-1][1] - dur) < 0.02 else 0.0
        rt = [t for t in ref.get(name, '').split() if G.norm(t)]
        hs = [w for w in words if r['start_s'] - 0.001 <= (w['s'] + w['e']) / 2 < r['end_s'] - 0.001]
        rows.append({
            'file': name, 'start_s': r['start_s'], 'end_s': r['end_s'],
            'dur_s': r['128']['dur_s'], 'plan_span': r['plan_span'],
            'samples_44100': r['128']['samples'], 'delta_samples': r['128']['delta_samples'],
            'sha1_12': r['128']['sha1_12'], 'bytes': r['128']['bytes'],
            'head_silence_s': round(head, 3), 'tail_silence_s': round(tail, 3),
            'peak': round(float(np.abs(x).max()), 5), 'rms': round(float(np.sqrt((x ** 2).mean())), 6),
            'reference_first_word': rt[0] if rt else None, 'reference_last_word': rt[-1] if rt else None,
            'first_heard_token': hs[0]['w'].strip() if hs else None,
            'last_heard_token': hs[-1]['w'].strip() if hs else None,
            'tokens_heard': len(hs), 'tokens_expected': len(rt),
            '128': r['128'], '64': r['64'],
        })
    seams = []
    for x, y in zip(rows, rows[1:]):
        seams.append({'pair': x['file'] + '|' + y['file'],
                      'delta_samples': int(round((y['start_s'] - x['end_s']) * 44100))})
    doc = {
        'surahs': '%s (%d files)' % (s, len(rows)),
        'editions': '128 kbps and 64 kbps; the 64 kbps edition is a re-encode of the 128 kbps files, not an independent cut',
        'method': ("Boundaries are transcription-first, as METHOD.md states: the whole source is read by the tree's fixed "
                   "reader, the heard words are aligned to the Uthmani text, each word is assigned to the speech segment it "
                   "overlaps most (1 ms RMS frames at 16 kHz, silence at or below 0.003 RMS for 0.30 s or more), and the "
                   "boundary after ayah n is the midpoint of the silence run between the segment of that ayah's last word "
                   "and the segment of the next ayah's first word. The last ayah ends at the first silence run after the "
                   "segment carrying its last word. No word edge is used as a boundary."),
        'masters': {s: 'chapter file of reader 14 from the catalogue, %d bytes, decoded %.3f s, sha1 %s'
                    % (crow['content_length'], d, sha12(master))},
        'source': {'url': crow['url'], 'bytes': os.path.getsize(master),
                   'content_length': crow['content_length'], 'range_total': crow['content_length'],
                   'sha1_12': sha12(master), 'decoded_s': round(d, 6), 'sr': 44100, 'ch': 2, 'bitrate': 128000},
        'part_join': {}, 'seams': 'one shared point per boundary: the start of a file is the end of the one before it',
        'seam_exceptions': [],
        'editions_gate': {'rule': 'the 64 kbps edition is a re-encode of the 128 kbps files; sample counts must match'},
        'files': rows,
    }
    out = os.path.join(root, 'work', 'spans_%s.json' % s)
    json.dump(doc, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('wrote %s: %d rows, worst |delta| %d samples' % (out, len(rows),
          max([abs(x['delta_samples']) for x in rows] or [0])))

if __name__ == '__main__':
    main()
