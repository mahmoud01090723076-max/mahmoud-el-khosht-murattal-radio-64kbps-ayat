"""Containment verdict for every row: what the master holds in the 50 ms after each cut, and the
worst 10 ms inside the first 200 ms. A cut at a pause midpoint must open in silence; a cut at a word
edge opens on the word's release. Clip is restated beside it, and cannot fail on a midpoint cut."""
import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tools'))
import numpy as np, subprocess
SR = 16000

def load(p):
    r = subprocess.run(['ffmpeg','-v','error','-i',p,'-ac','1','-ar',str(SR),'-f','f32le','-'],capture_output=True)
    return np.frombuffer(r.stdout, dtype=np.float32).astype(np.float64)

def rms(x):
    return float(np.sqrt((x**2).mean())) if len(x) else 0.0

def main(surahs):
    res = {'rows': [], 'per_surah': {}}
    for s in surahs:
        y = load('src/%s.mp3' % s)
        b = json.load(open('work/bounds_%s.json' % s, encoding='utf-8'))
        rp = b.get('read')
        read = json.load(open(rp, encoding='utf-8')) if rp and os.path.exists(rp) else None
        words = (read or {}).get('words') or []
        worst = 0.0; n_open = 0; n_quiet = 0
        for r in b['rows']:
            cut = float(r['cut_s'])
            i = int(round(cut * SR))
            seg50 = y[i:i + int(0.05 * SR)]
            seg200 = y[i:i + int(0.2 * SR)]
            a50 = rms(seg50)
            hop = int(0.01 * SR)
            m = len(seg200) // hop
            wins = [rms(seg200[k*hop:(k+1)*hop]) for k in range(m)] if m else [0.0]
            mx = max(wins) if wins else 0.0
            # speech level just before the cut, for a relative test
            pre = y[max(0, i - int(0.2*SR)):i]
            lvl = rms(pre)
            rel = (a50 / lvl) if lvl > 0 else None
            quiet = (rel is not None and rel < 0.10) or a50 < 0.005
            n_quiet += 1 if quiet else 0
            n_open += 0 if quiet else 1
            worst = max(worst, a50)
            w = None
            for ww in words:
                if float(ww.get('e', 0)) <= cut + 0.05 and float(ww.get('s', 0)) < cut:
                    if w is None or float(ww['e']) > float(w['e']):
                        w = ww
            res['rows'].append({'surah': s, 'boundary': r.get('boundary'), 'file': r.get('after_ayah'),
                                'cut': round(cut, 3), 'rms50': round(a50, 5), 'max10ms_200': round(mx, 5),
                                'pre_level': round(lvl, 5), 'rel50': None if rel is None else round(rel, 3),
                                'quiet': quiet, 'word_end_minus_cut': None if not w else round(float(w['e']) - cut, 3),
                                'record_clip': None if not isinstance(r.get('run'), list) else round(float(r['run'][0]) - cut, 3)})
        res['per_surah'][s] = {'rows': len(b['rows']), 'opening_quiet': n_quiet, 'opening_loud': n_open,
                               'worst_rms50': round(worst, 5)}
        print(s, 'rows', len(b['rows']), 'quiet', n_quiet, 'loud', n_open, 'worst rms50 %.5f' % worst)
    json.dump(res, open('work/cut_containment_010_015.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    loud = [r for r in res['rows'] if not r['quiet']]
    loud.sort(key=lambda r: -r['rms50'])
    print('TOTAL rows', len(res['rows']), 'loud', len(loud))
    for r in loud[:8]:
        print('  LOUD %s b%s cut %.3f rms50 %.5f max200 %.5f word_end-cut %s' % (r['surah'], r['boundary'], r['cut'], r['rms50'], r['max10ms_200'], r['word_end_minus_cut']))

if __name__ == '__main__':
    main(sys.argv[1:] or ['010','011','012','013','014','015'])
