#!/usr/bin/env python3
"""Word by word, all seven files of surah 001, against the Uthmani text.

Reuses the tree's class set (grade_wf.norm / norm_nodag / cls_edge / imlai / lev) rather than
writing a second one. Alignment: difflib on the normalised token lists; equal runs are exact,
replacements are paired in order and classified with cls_edge, expected tokens with no heard
partner are 'missing word', heard tokens with no expected partner are 'extra token'.

Instrument: faster-whisper 1.2.1, model small, int8, CPU, ar, beam 1, word_timestamps on,
condition_on_previous_text off, vad_filter off, one whole-file read per delivered file, written by
the tree's readfile.py into work/mainread/128/. The transcript is the reader's, not the reference's.
"""
import difflib, json, os, sys
sys.path.insert(0, 'work/tools')
import grade_wf as G

ROOT = os.path.abspath('.')
ISTI = ['أعوذ', 'بالله', 'من', 'الشيطان', 'الرجيم']

def expected(name, ref):
    t = ref.get(name, '')
    if not t:
        return None
    toks = [x for x in t.split() if G.norm(x)]
    if name == '001001':
        return ISTI + toks
    return toks

def grade(heard, exp):
    h = [G.norm(x) for x in heard]; e = [G.norm(x) for x in exp]
    sm = difflib.SequenceMatcher(None, h, e, autojunk=False)
    out = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            for k in range(i2 - i1):
                out.append({'heard': heard[i1 + k], 'expected': exp[j1 + k], 'cls': 'exact'})
        elif tag == 'replace':
            nh, ne = i2 - i1, j2 - j1
            for k in range(max(nh, ne)):
                hw = heard[i1 + k] if k < nh else None
                ew = exp[j1 + k] if k < ne else None
                if hw and ew:
                    out.append({'heard': hw, 'expected': ew, 'cls': G.cls_edge(hw, ew)})
                elif hw:
                    out.append({'heard': hw, 'expected': None, 'cls': 'extra token'})
                else:
                    out.append({'heard': None, 'expected': ew, 'cls': 'missing word'})
        elif tag == 'delete':
            for k in range(j1, j2):
                out.append({'heard': None, 'expected': exp[k], 'cls': 'missing word'})
        else:
            for k in range(i1, i2):
                out.append({'heard': heard[k], 'expected': None, 'cls': 'extra token'})
    return out

def main():
    ref = G.load_ref(os.path.join(ROOT, 'work/tools/quran-uthmani.txt'))
    table = json.load(open('work/spans_001.json', encoding='utf-8'))
    res = {}
    for r in table['files']:
        n = r['file']
        d = json.load(open('work/mainread/128/%s.json' % n, encoding='utf-8'))
        heard = [w['w'].strip() for w in d['words']]
        exp = expected(n, ref)
        g = grade(heard, exp)
        bad = [x for x in g if x['cls'] in ('UNEXPLAINED', 'missing word', 'extra token')]
        res[n] = {'heard': heard, 'expected': exp, 'grade': g,
                  'n_heard': len(heard), 'n_expected': len(exp),
                  'exact': sum(1 for x in g if x['cls'] == 'exact'),
                  'open': bad, 'instrument': d['instrument'], 'sha1_12': d['sha1_12'],
                  'read_at': d.get('read_at'), 'transcript': ' '.join(heard)}
        print('%s heard %d expected %d exact %d | open %d' % (n, len(heard), len(exp), res[n]['exact'], len(bad)))
        for x in g:
            if x['cls'] != 'exact':
                print('    %-28s heard %-12s expected %-12s' % (x['cls'], x['heard'], x['expected']))
        r['transcript'] = res[n]['transcript']
        r['transcript_instrument'] = d['instrument']
        r['transcript_sha1_12'] = d['sha1_12']
        r['word_grade'] = {'n_heard': len(heard), 'n_expected': len(exp), 'exact': res[n]['exact'],
                           'open': len(bad), 'classes': sorted({x['cls'] for x in g if x['cls'] != 'exact'})}
    json.dump(res, open('work/words_001.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    json.dump(table, open('work/spans_001.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    tot = sum(v['n_expected'] for v in res.values()); ex = sum(v['exact'] for v in res.values())
    op = sum(len(v['open']) for v in res.values())
    print('TOTAL expected %d exact %d open %d' % (tot, ex, op))

if __name__ == '__main__':
    main()
