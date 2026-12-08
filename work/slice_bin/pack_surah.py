#!/usr/bin/env python3
"""Pack one surah's small artifacts for handoff: bounds, span table, gate output, cut plan, and the
read record behind the bounds. No audio: the box that re-cuts has the same master.

The read record is taken from the cleaned read when one exists, so the archive carries the record that
actually produced the bounds, including every artifact token that was dropped and why. The pre-clean
bounds are included too when they exist, so the effect of the cleaning is visible.

    python3 bin/pack_surah.py --surah 003 --root tree --out out/pack
"""
import argparse, json, os, zipfile

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--surah', required=True)
    ap.add_argument('--root', default='tree')
    ap.add_argument('--out', default='out/pack')
    a = ap.parse_args()
    s = a.surah.zfill(3)
    root = os.path.abspath(a.root)
    os.makedirs(a.out, exist_ok=True)
    base = os.path.join(root, 'work', 'mainread_src', '%s001' % s)
    for suf in ('.restored.json', '.clean.json', '.json'):
        if os.path.exists(base + suf):
            readp = base + suf
            break
    read = json.load(open(readp, encoding='utf-8'))
    read.pop('words', None)
    read['words_note'] = 'word list withheld from this archive; it is in the tree'
    read['record_from'] = os.path.basename(readp)
    zpath = os.path.join(a.out, '%s.zip' % s)
    with zipfile.ZipFile(zpath, 'w', zipfile.ZIP_DEFLATED) as z:
        for rel in ('work/bounds_%s.json' % s, 'work/bounds_%s.preclean.json' % s,
                    'work/spans_%s.json' % s, 'work/plan_%s.json' % s, 'work/gate_%s.txt' % s,
                    'work/notes_%s.md' % s, 'work/COVER-AND-HEAD-NOTES.md'):
            p = os.path.join(root, rel)
            if os.path.exists(p):
                z.write(p, rel)
        z.writestr('work/read_%s_window_record.json' % s, json.dumps(read, ensure_ascii=False, indent=1))
    print('%s %.1f KB' % (zpath, os.path.getsize(zpath) / 1024))

if __name__ == '__main__':
    main()
