#!/usr/bin/env python3
"""Re-derive a surah's boundary plan against the reference text, from a whole-surah read.

Why 030 needs this rather than a moved boundary: the published plan spent three heard tokens on one
reference word. Ayah 1 of 030 is الم in the text, one token; the read gives three letter names,
ألف 13.50-14.26, لا 14.26-15.34, ميم 15.34-20.18. The aligner paired الٓمٓ with ألف, then every later
reference word with the heard token one behind it, so the ayah-1/2 pause at 20.208-21.072 was handed to
boundary 2, a row was consumed, and file 030003 ended up holding ayahs 2 and 3.

THE MUQATTA'AT RULE, which is the point of this script: where the reference has the disjoint letters as
ONE word and the read has them as several letter-name tokens, the tokens are merged into one heard word
whose span is their union, BEFORE pairing. The letters are one ayah, spoken as one continuous run, and
the pause that ends that ayah is the pause after the last letter name. Nothing else in the surah is
touched. A letter-name run is only merged when the reference token it stands for is a muqatta'at token
with the same number of letters, so the rule cannot swallow ordinary words.

    python3 work/plan030.py --surah 030 --read work/mainread_src/030001.json --repo <dir of published mp3s>
"""
import argparse, difflib, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, 'tools'))
import grade_wf as G          # the tree's normaliser and edit distance
import voiced_cut_sweep as S  # the tree's run search: same frames, same merge, same minimum length

DIAC = re.compile(r'[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed\u0640]')
LETTERS = set('المصكهيعطسحقن')
NAMES = {'ألف': 'ا', 'لا': 'لا', 'ميم': 'م', 'صاد': 'ص', 'راء': 'ر', 'كاف': 'ك', 'هاء': 'ه',
         'ياء': 'ي', 'عين': 'ع', 'طا': 'ط', 'سين': 'س', 'حا': 'ح', 'قاف': 'ق', 'نون': 'ن'}


def ref_ayahs(surah, path):
    out = {}
    for line in open(path, encoding='utf-8'):
        if '|' not in line or line.startswith('#'):
            continue
        p = line.rstrip('\n').split('|')
        if len(p) < 3 or not p[0].strip().isdigit():
            continue
        if int(p[0]) == int(surah):
            out[int(p[1])] = p[2].split()
    return out


def is_muq(tok):
    t = DIAC.sub('', tok)
    return bool(t) and all(c in LETTERS for c in t)


def merge_letter_names(words, expected):
    """Merge each run of consecutive heard letter names into one token, when the text has a muqatta'at
    token with exactly that many letters. Returns the new list and the merges made."""
    out, merges, i = [], [], 0
    while i < len(words):
        if words[i]['w'].strip() in NAMES:
            j = i
            while j < len(words) and words[j]['w'].strip() in NAMES:
                j += 1
            run = words[i:j]
            want = [t for t in expected if is_muq(t) and len(DIAC.sub('', t)) == len(run)]
            if len(run) >= 2 and want:
                merged = dict(run[0])
                merged['w'] = ' '.join(w['w'].strip() for w in run)
                merged['s'], merged['e'] = run[0]['s'], run[-1]['e']
                merged['merged_from'] = [w['w'].strip() for w in run]
                out.append(merged)
                merges.append({'expected': want[0], 'heard_parts': merged['merged_from'],
                               's': merged['s'], 'e': merged['e']})
                i = j
                continue
        out.append(words[i])
        i += 1
    return out, merges


def pair(heard, exp):
    h = [G.norm(w['w']) for w in heard]
    e = [G.norm(t) for t in exp]
    sm = difflib.SequenceMatcher(None, h, e, autojunk=False)
    p = {}
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            for k in range(i2 - i1):
                p[j1 + k] = i1 + k
        elif tag == 'replace' and (i2 - i1) == (j2 - j1):
            for k in range(i2 - i1):
                p[j1 + k] = i1 + k
    return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--surah', default='030')
    ap.add_argument('--read', required=True)
    ap.add_argument('--root', default='.')
    ap.add_argument('--repo', default='')
    ap.add_argument('--ref', default=os.path.join(HERE, 'tools', 'quran-uthmani.txt'))
    ap.add_argument('--published', default='', help='JSON list of published cut times, cumulative file durations')
    ap.add_argument('--basmala-file', action='store_true',
                    help="also plan a 000 basmala row: the head through the midpoint of the pause after the basmala")
    ap.add_argument('--out', default='')
    a = ap.parse_args()
    s = a.surah.zfill(3)
    ayahs = ref_ayahs(s, a.ref)
    read = json.load(open(a.read, encoding='utf-8'))
    DIGITS = re.compile(r'^[0-9\u0660-\u0669.,\u060c\u061f]+$')
    raw_words = read['words']
    words = [w for w in raw_words if not DIGITS.match(w['w'].strip())]
    digits_dropped = len(raw_words) - len(words)
    exp_all, owner = [], []
    for n in sorted(ayahs):
        for t in ayahs[n]:
            exp_all.append(t); owner.append(n)
    heard, merges = merge_letter_names(words, exp_all)
    p = pair(heard, exp_all)
    path, source = S.surah_audio(a.root, a.repo, s)
    runs = S.cluster_runs(S.frame_flags(path)) if path else []
    pub = json.load(open(a.published)) if a.published else None
    print('surah %s: %d ayahs, %d expected words, %d heard tokens (%d digit tokens dropped), %d after the letter merge, %d paired, %d merged letter runs (%s)'
          % (s, len(ayahs), len(exp_all), len(words), digits_dropped, len(heard), len(p), len(merges),
             '; '.join('%s <- %s' % (m['expected'], '+'.join(m['heard_parts'])) for m in merges) or 'none'))
    rows = []
    for k in range(1, max(ayahs)):
        last_j = max([j for j in p if owner[j] == k], default=None)
        next_j = min([j for j in p if owner[j] == k + 1], default=None)
        if last_j is None or next_j is None:
            rows.append({'boundary': k, 'after_ayah': '%s%03d' % (s, k), 'verdict': 'unpaired'})
            continue
        lw, fw = heard[p[last_j]], heard[p[next_j]]
        # The read's word edges are not silence-aware: a word's span runs on into the pause, and on a
        # reader-induced merge it runs over the pause entirely. So the run is looked for inside the two
        # words' own spans and scored by how much of the gap between their edges it covers, which is the
        # published method's segment test in a form that needs no segment assignment.
        # The pause is the longest run whose midpoint lies between the two words' midpoints. Midpoints,
        # not edges: a read's word edges run on into the pause, and on a reader-induced merge the next
        # word's onset lands before the pause so both words share one span. Between the midpoints the
        # answer is unambiguous, and where nothing lies between them the nearest run is taken and the
        # row says so.
        lo, hi = sorted(((lw['s'] + lw['e']) / 2, (fw['s'] + fw['e']) / 2))
        cand = [(x, y) for x, y in runs if lo <= (x + y) / 2 <= hi]
        if not cand:
            near = sorted(runs, key=lambda r: min(abs((r[0] + r[1]) / 2 - lo), abs((r[0] + r[1]) / 2 - hi)))[:1]
            cand = near
        if not cand:
            rows.append({'boundary': k, 'after_ayah': '%s%03d' % (s, k), 'last_word_heard': lw['w'].strip(),
                         'first_word_heard': fw['w'].strip(), 'last_word_end': lw['e'], 'first_word_start': fw['s'],
                         'verdict': 'no_run_between: the seam is inside voiced audio'})
            continue
        run = max(cand, key=lambda r: r[1] - r[0])
        mid = round((run[0] + run[1]) / 2, 3)
        rec = {'boundary': k, 'after_ayah': '%s%03d' % (s, k), 'last_word': exp_all[last_j],
               'first_word': exp_all[next_j], 'last_word_heard': lw['w'].strip(), 'first_word_heard': fw['w'].strip(),
               'last_word_end': lw['e'], 'first_word_start': fw['s'], 'run': [round(run[0], 3), round(run[1], 3)],
               'run_seconds': round(run[1] - run[0], 3), 'midpoint': mid, 'verdict': 'cut'}
        if len(cand) > 1:
            rec['runs_between'] = [[round(x, 3), round(y, 3)] for x, y in cand]
        if pub and k - 1 < len(pub):
            rec['published_cut_s'] = pub[k - 1]
            rec['move_s'] = round(mid - pub[k - 1], 3)
        rows.append(rec)
    if a.basmala_file:
        # the head: isti'adha (not in the text) then the basmala. The 000 row ends at the midpoint of the
        # pause after the basmala, and 001 starts at that same instant.
        # The reference text carries the basmala inside ayah 1, so the anchor is the basmala's own last
        # word (الرحيم), not the first paired word: the pause that ends the 000 row is the one after it.
        # Anchor on the basmala by its own first word, not on the first paired token: the read opens with
        # the isti'adha, which is not in the text and which difflib can pair against the basmala.
        bi = next((i for i, w in enumerate(heard[:20]) if G.norm(w['w']) == G.norm('بسم')), None)
        hb = heard[bi + 3] if bi is not None else None
        head_end = heard[bi + 4]['s'] if bi is not None and bi + 4 < len(heard) else None
        # the pause after the basmala is the last run whose midpoint falls before the first ayah word
        cand = ([(x, y) for x, y in runs if hb and x >= hb['e'] - 0.35 and (head_end is None or y <= head_end + 0.35)]
                if hb else [])
        if cand:
            run = max(cand, key=lambda r: r[1] - r[0])
            rows.insert(0, {'boundary': 0, 'after_ayah': '%s000' % s, 'last_word': 'البسملة',
                            'first_word': exp_all[min(p)] if p else '', 'run': [round(run[0], 3), round(run[1], 3)],
                            'run_seconds': round(run[1] - run[0], 3), 'midpoint': round((run[0] + run[1]) / 2, 3),
                            'verdict': 'cut'})
    print('%-4s %-10s %-22s %-20s %-22s %8s %10s %10s'
          % ('b', 'after', 'last heard', 'first heard', 'run at build', 'secs', 'midpoint', 'vs published'))
    for r in rows:
        if r.get('run'):
            print('%-4d %-10s %-22s %-20s %-22s %8.3f %10.3f %10s'
                  % (r['boundary'], r['after_ayah'],
                     ('%s %s' % (r['last_word_heard'], r['last_word_end'])) if 'last_word_heard' in r else r.get('last_word', '-'),
                     ('%s %s' % (r['first_word_heard'], r['first_word_start'])) if 'first_word_heard' in r else '-',
                     '%.3f-%.3f' % tuple(r['run']), r['run_seconds'], r['midpoint'],
                     ('%+.3f' % r['move_s']) if 'move_s' in r else '-'))
        else:
            print('%-4d %-10s %-22s %-20s %-22s %8s %10s %10s'
                  % (r['boundary'], r['after_ayah'], r.get('last_word_heard', '-'), r.get('first_word_heard', '-'),
                     '-', '-', '-', r['verdict']))
    print('%d rows, %d cut, %d unpaired, %d with no run between' %
          (len(rows), sum(r['verdict'] == 'cut' for r in rows), sum(r['verdict'] == 'unpaired' for r in rows),
           sum(r['verdict'].startswith('no_run') for r in rows)))
    if a.out:
        json.dump({'surah': s, 'merges': merges, 'rows': rows,
                   'tokens': {'expected': len(exp_all), 'heard': len(heard), 'paired': len(p)}},
                  open(a.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print('wrote %s' % a.out)


if __name__ == '__main__':
    main()
