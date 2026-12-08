"""Diff the current delivered read against its pre-repair chunks.

Pre-repair state = the per-chunk parts in work/mainread_src/<surah>_parts/c*.json,
which repair_holes.py never touched (it rewrote only the merged read). Reconstruct
the pre-repair read by concatenating the part words in time order, then report:

  loss  - a token present before with no same-text token anywhere near its interval
  shift - a same-text token exists but its start moved more than TOL seconds
  same  - matched

and mark every loss whose interval falls inside a spliced gap of the current read.
"""
import json, glob, os, re, sys

TOL = 0.30
SUHAS = ['033', '034', '035', '036', '037', '038', '039', '040', '041']


def norm(w):
    return re.sub(r'[^\u0621-\u064A]', '', w or '')


def pre_words(s):
    ws = []
    for p in sorted(glob.glob('work/mainread_src/%s_parts/c*.json' % s)):
        d = json.load(open(p))
        ws.extend(d.get('words') or [])
    ws.sort(key=lambda w: w['s'])
    return ws


def main():
    total_loss = total_shift = 0
    out = {}
    for s in SUHAS:
        pre = pre_words(s)
        cur = json.load(open('work/mainread_src/%s001.json' % s))['words']
        gaps = [tuple(x['gap']) for x in json.load(open('work/mainread_src/%s001.json' % s)).get('spliced', [])]
        cur_n = [(norm(w['w']), w['s'], w['e'], w['w']) for w in cur]
        loss, shift = [], []
        for w in pre:
            n = norm(w['w'])
            if not n:
                continue
            near = [c for c in cur_n if c[0] == n and abs(c[1] - w['s']) <= TOL]
            if near:
                continue
            far = [c for c in cur_n if c[0] == n]
            if far:
                best = min(far, key=lambda c: abs(c[1] - w['s']))
                shift.append({'word': w['w'], 'pre': [w['s'], w['e']],
                              'now': [best[1], best[2]], 'moved_s': round(best[1] - w['s'], 2)})
            else:
                in_gap = [g for g in gaps if g[0] - 0.25 <= w['s'] <= g[1] + 0.25]
                loss.append({'word': w['w'], 'pre': [w['s'], w['e']],
                             'in_spliced_gap': in_gap[0] if in_gap else None})
        out[s] = {'pre_words': len(pre), 'now_words': len(cur),
                  'lost': loss, 'shifted': shift}
        total_loss += len(loss)
        total_shift += len(shift)
        print('%s pre %d now %d | lost %d %s | shifted %d %s'
              % (s, len(pre), len(cur), len(loss),
                 [(x['word'], x['pre'], x['in_spliced_gap']) for x in loss[:6]],
                 len(shift), [(x['word'], x['pre'][0], x['now'][0]) for x in shift[:6]]))
    print('TOTAL lost %d shifted %d' % (total_loss, total_shift))
    json.dump({'rule': 'pre-repair read reconstructed from the per-chunk parts; loss = no same-text token within %.2f s; shift = same text, start moved' % TOL,
               'tolerance_s': TOL, 'per_surah': out}, open('work/read_diff_033_041.json', 'w'),
              ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
