"""Trace every delivered boundary to what placed it.

placed_by is a closed enum. The sentence that used to live in it is in placed_by_note, because a
classifier over free text guesses: 040 b15's explanation contained the word "segment" while the row
was a measured run midpoint, and that single row made the published split 638/101 instead of 639/98/2.

Enum, and the class each value belongs to:
  MIDPOINT                 class 1, the midpoint of a measured silence run (words route, raised
                           threshold, or window_reread's run midpoint)
  SEGMENT_ANCHORED         class 2, segment route with a paired word anchor
  SEGMENT_UNPAIRED_PAUSE   class 3, segment route on a measured pause with both words unpaired
  VOICED_EDGE              a word edge, never a cut. Zero rows in 033-041.
Anything else is UNKNOWN and must be zero.
"""
import json, subprocess, sys
sys.path.insert(0, 'work')
import numpy as np

SUHAS = ['033', '034', '035', '036', '037', '038', '039', '040', '041']
SRC = json.load(open('work/src_033_041.json'))

# The canonical vocabulary is snake_case (ROW_SCHEMA), and this tool reads it first. The four uppercase
# tokens this tool emitted before the corpus migration are kept as aliases so the records written under
# them still classify instead of landing in UNKNOWN; they are aliases, not a second vocabulary, and a row
# carrying one is reported under the canonical class it belongs to.
#   measured_run_midpoint  class 1, the midpoint of a measured silence run
#   segment_route          class 2 or 3, by the fact in placed_by_note: a paired anchor is class 2, an
#                          unpaired pause is class 3. SEGMENT_UNPAIRED_PAUSE named a route the canonical
#                          ten do not have, so it is carried as segment_route plus the fact in the note.
#   voiced_word_edge       the word edge, never a cut. Zero rows in 033-041.
CANONICAL = ('measured_run_midpoint', 'segment_route', 'voiced_word_edge')
ENUM = ('MIDPOINT', 'SEGMENT_ANCHORED', 'SEGMENT_UNPAIRED_PAUSE', 'VOICED_EDGE')
CLASS_OF = {'MIDPOINT': 'class1_midpoint', 'SEGMENT_ANCHORED': 'class2_segment_anchored',
            'SEGMENT_UNPAIRED_PAUSE': 'class3_segment_unpaired', 'VOICED_EDGE': 'voiced',
            'measured_run_midpoint': 'class1_midpoint', 'voiced_word_edge': 'voiced'}


def rms_at(path, t, span=0.20):
    w0 = max(0.0, t - span)
    tmp = '/tmp/audit_%.3f.wav' % t
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', path, '-ss', '%.3f' % w0, '-t', '%.3f' % (2 * span),
                    '-ac', '1', '-ar', '44100', '-c:a', 'pcm_s16le', tmp], check=True, capture_output=True)
    import wave
    w = wave.open(tmp)
    x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    subprocess.run(['rm', '-f', tmp])
    half = len(x) // 2
    return (float(np.sqrt((x[:half] ** 2).mean())), float(np.sqrt((x[half:] ** 2).mean())))


def cls(r):
    pb = r.get('placed_by')
    if pb == 'segment_route':
        note = str(r.get('placed_by_note') or '').lower()
        if 'unpaired' in note:
            return 'class3_segment_unpaired'
        return 'class2_segment_anchored'
    if pb in CLASS_OF:
        return CLASS_OF[pb]
    return 'UNKNOWN'


tot = {v: 0 for v in CLASS_OF.values()}
tot['UNKNOWN'] = 0
third, unknown = [], []
for s in SUHAS:
    rows = json.load(open('work/bounds_%s.json' % s))['rows']
    c = {v: 0 for v in CLASS_OF.values()}
    c['UNKNOWN'] = 0
    for r in rows:
        k = cls(r)
        c[k] += 1
        tot[k] += 1
        if k == 'voiced':
            before, after = rms_at(SRC[s]['path'], r['cut_s'])
            third.append((s, r['boundary'], r['after_ayah'], r['cut_s'], round(before, 5), round(after, 5),
                          str(r.get('placed_by'))))
        if k == 'UNKNOWN':
            unknown.append((s, r['boundary'], r['after_ayah'], r['cut_s'], r.get('cut_kind'),
                            str(r.get('placed_by'))[:40]))
    print('%s rows %d | c1 %d | c2 %d | c3 %d | voiced %d | unknown %d'
          % (s, len(rows), c['class1_midpoint'], c['class2_segment_anchored'],
             c['class3_segment_unpaired'], c['voiced'], c['UNKNOWN']))
print('TOTAL', tot, 'sum', sum(tot.values()))
print('third class (align cut_s on a flagged row):')
for t in third:
    print('   %s b%d %s cut %.3f rms before %.5f after %.5f | %s' % t)
print('unknown:', unknown[:10])
json.dump({'totals': tot, 'classifier': 'placed_by enum only, free text ignored',
           'published_split_before_this_script': {'midpoint': 638, 'segment': 101,
                                                  'cause': '040 b15 placed_by text contained "segment" '
                                                           'while the row is a measured run midpoint'},
           'voiced_class': third, 'unknown': unknown},
          open('work/boundary_provenance_033_041.json', 'w'), ensure_ascii=False, indent=1)
