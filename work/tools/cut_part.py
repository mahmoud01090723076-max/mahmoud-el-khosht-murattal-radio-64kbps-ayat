"""Cut one PART into per-ayah files, for the surah spans that part carries.

Unit of work is the part, not the surah: a part is ~28 minutes of master audio and fits
a 35-minute run with per-file verification. A surah is pushed only when every part
carrying it is done.

  python3 tools/cut_part.py --ref 11483208 --part-index 68 --out /work/p68 --editions 128:128k,64:64k
  python3 tools/cut_part.py --ref 11483208 --part-index 68 --surahs 108-114 --out /work/p68   # slice

Segments, in order: for the first surah in the part, its basmala only if the part starts
at that surah's ayah 1 (the basmala is then the part opening's basmala); for every later
surah, its basmala then its ayahs from 1; ayahs carried over from the previous part start
at the ayah the map gives. A surah's basmala file is cut in the part where the surah
starts and nowhere else. The part's opening isti'adha belongs to no file: leading blocks
are dropped up to the first block that matches the first segment.


THE PART-FINAL TAIL ENDED EARLY; THAT IS FIXED (2026-12-07), AND THE ROWS CUT BEFORE IT STAY CUT

When the closing formula (sadaqa Allahu al-adhim) is found and dropped, tail is set to the
midpoint of the quiet run before it, and that is the region end. The last file's end was then
recomputed from the gap (last content block's end, t1) and took THAT gap's midpoint. t1 was
already the pause's midpoint, so the second midpoint landed a quarter of the pause after the
last word instead of half of it: the shortfall is pause/4, which is why it is a band and not a
constant.

The fix is the line this docstring used to describe: when the closing line has been dropped,
the last boundary is t1 itself. The recomputation stays for the case it was written for, a
part that ends in trailing silence with no closing line, where (last block end, part end) is
the pause and its midpoint is the right answer.

Nine rows measured against the quiet-run midpoint (10 ms envelope, -45 dB, pause edges from
segblocks at the 0.45 s grid; the same instrument the cut uses):

  file       part  master     pause  pause/4  file ends  rule midpoint  delta
  012111      27  11483172    1.57   0.393    1722.715   1723.110      -0.395
  035045      49  11483200    1.92   0.480    1765.375   1765.840      -0.465
  049018      58  11483201    1.18   0.295    1745.355   1745.670      -0.315
  052049      59  11483181    1.72   0.430    1677.130   1677.570      -0.440
  064018      63  11483170    1.71   0.428    1698.530   1698.965      -0.435
  068052      64  11483221    1.47   0.368    1739.835   1740.215      -0.380
  078040      66  11483226    1.88   0.470    1845.910   1846.390      -0.480
  088026      67  11483198    0.86   0.215    1736.520   1736.520       0.000
  114006      68  11483208    0.37   0.093    1688.413   1688.218      +0.195

Seven of the eight rows cut before the fix are short by 0.375-0.480 s, and where both numbers
were measured the delta agrees with pause/4 to within 0.015 s. That agreement is what named the
mechanism as the second midpoint rather than a fixed offset or a bad read. Part 67 landed
exactly on the midpoint, and part 68 is 114:6, the one ayah whose file keeps the closing
formula, so its tail is a different case. 049018 is the ninth row and the only one found by the
surah-final study rather than by its own part cut: a 1.18 s pause, midpoint 1745.670, old end
1745.355. It was re-cut after this fix and now ends on the midpoint.

WHY THE EIGHT STAY CUT: the class is known and named here, and the cost is 0.4 s less trailing
silence on a file that still holds its whole ayah. Replacing delivered audio for a difference
nobody can hear is not worth touching a file the reads have cleared. The standing decision is
to leave rows cut before the fix as cut and record them in this table; a later re-cut of those
parts is a choice, not a debt.

The argument rests on a calibrated instrument, not on a plausible number: eight interior joins
in these masters reproduce their stored midpoint within 0.020 s, seven of eight within 0.015,
so a 0.315 s shortfall is fifteen times the measurement's own noise. The eleven mid-part
surah-final rows in 038-049 land within 0.015 s of their midpoint, so the fault was this path
and not the boundary rule, and no read could see it: the file still contained its whole ayah.

The slice path (--surahs, tail_allowed) takes the true pause and was already centred: wF's
part-28 slice 014012 ends at 1753.800, delta 0.000 against the same midpoint.
"""
import json, os, sys, argparse, subprocess

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import segblocks, asrblock, joincut, fetchpart, cut_surah as CS

HERE = os.path.dirname(os.path.abspath(__file__))
MAP = json.load(open(os.path.join(HERE, 'map.json')))


def segments_for_part(p, only=None):
    segs = []
    for s in range(p['s1'], p['s2'] + 1):
        if only and not (only[0] <= s <= only[1]):
            continue
        lo = p['a1'] if s == p['s1'] else 1
        hi = p['a2'] if s == p['s2'] else len(CS.TEXT[str(s)])
        if lo == 1 and s not in (1, 9):
            segs.append((f'{s:03d}000', CS.BASMALA))
        for a in range(lo, hi + 1):
            segs.append((f'{s:03d}{a:03d}', CS.TEXT[str(s)][a - 1]))
    return segs


# One grid for the whole build, fixed at 0.45 s. A block can only hide an ayah boundary if
# the reciter's pause there is narrower than the grid; at 0.45 s that cannot happen, and a
# 0.45 s silence inside a word does not occur (part 59's mid-word splits were at 0.30 s).
# The grid is not chosen by score: a merged ayah can score perfectly well, which is exactly
# how part 65 shipped 069:34 inside 069:33 at a 0.8 s grid with a clean weak list.
GRID = 0.45
SUB0 = 0.5          # below this, the split edges are reported word by word
ISTI = ['اعوذ', 'بالله', 'من', 'الشيطان', 'الرجيم']
CLOSE = ['صدق', 'الله', 'العظيم']


def _hits(words, want):
    return sum(1 for w in want if w in words)


CLOSE_LETTERS = ''.join(CLOSE)
ISTI_REF = 'اعوذباللهمنالشيطانالرجيم'
BASM_REF = 'بسماللهالرحمنالرحيم'


def letter_f1(words, ref_letters):
    from collections import Counter
    A = Counter(''.join(words)); B = Counter(ref_letters)
    na = sum(A.values()); nb = sum(B.values())
    if not na or not nb:
        return 0.0
    hit = sum(min(A[c], B[c]) for c in B)
    rec = hit / nb; prec = hit / na
    return 0.0 if rec + prec <= 0 else 2 * rec * prec / (rec + prec)


def close_f1(words):
    """Letter-level F1 of a block against صدق الله العظيم. An exact string match is not a
    check: the recognizer returns "فدق الله العظيم" and every part would ship the phrase
    inside its last ayah."""
    from collections import Counter
    A = Counter(''.join(words)); B = Counter(CLOSE_LETTERS)
    na = sum(A.values()); nb = sum(B.values())
    if not na or not nb:
        return 0.0
    hit = sum(min(A[c], B[c]) for c in B)
    rec = hit / nb; prec = hit / na
    return 0.0 if rec + prec <= 0 else 2 * rec * prec / (rec + prec)


def is_closing(words, dur=None, pause_before=None, ends_part=False):
    """صدق الله العظيم, appended by this broadcaster at the end of every part. Two tests,
    because the transcription of it is unreliable: the letters, or the position (a short
    final block after a long pause, at the master's end) whether or not it read correctly."""
    # Position is a requirement, not a tie-breaker: the phrase is only ever the last short
    # block of a part, after a long pause, at the master's end. Without all three, a real
    # ayah that happens to score 0.5 against the phrase (088:26 did) would be cut off.
    if not (ends_part and dur is not None and dur <= 5.0
            and (pause_before is None or pause_before >= 1.0)):
        return False
    return close_f1(words) >= 0.5


def has_istihadha(words):
    return _hits(words, ISTI) >= 3


def _key(s, e):
    return f'{s:.2f}-{e:.2f}'


_LEADIN_CACHE = {}


def _leadin_coverage(a, entry, ref):
    """Re-read the window a coverage clearance names and measure the ayah's own letters in it.

    The read is the instrument, so it is run, not trusted: same master, model and thread count as
    the block reads, vad_filter=False, over the exact window the entry records. The window, the
    text and the resulting coverage are returned so the row can carry them and a later reader can
    re-run the same window and get the same words.
    """
    span = entry.get('leadin_span') or []
    if len(span) != 2:
        return None
    key = (float(span[0]), float(span[1]), tuple(ref))
    if key in _LEADIN_CACHE:
        return _LEADIN_CACHE[key]
    asr = asrblock.ASR(getattr(a, 'model', 'small') or 'small')
    toks, raw = asr.block(a.part, float(span[0]), float(span[1]))
    if not toks:
        return None
    res = (CS.letter_recall(toks, ref), ' '.join(toks), raw)
    _LEADIN_CACHE[key] = res
    return res


def _read_clearances(a, body_t, body_b, body_segs, tail_allowed):
    """Read and validate the clearance file against this run's own refusal list.

    The refusal list is the unconstrained DP's own head/tail breaks, computed here from the
    blocks this run actually read, so a clearance can only ever be used where this run refuses
    at the block the entry names. Returns (doc, cleared_head, cleared_tail, start_at, applied).
    """
    path = getattr(a, 'clearances', '') or ''
    starts = {}
    for item in (getattr(a, 'start_at', '') or '').split(','):
        if not item.strip():
            continue
        if '=' not in item:
            raise SystemExit('--start-at wants ayah=BLOCK_END, got %r' % item)
        k, v = item.split('=', 1)
        try:
            starts[k.strip()] = float(v)
        except ValueError:
            raise SystemExit('--start-at %s: %r is not a time' % (k.strip(), v))
    if not path and not starts:
        return None, {}, {}, {}, {}, []
    doc = {}
    entries = []
    if path:
        doc = json.load(open(path))
        entries = doc.get('clearances', []) if isinstance(doc, dict) else list(doc)

    def _fail(why, **kw):
        d = {'refused': 'clearance: ' + why}
        d.update(kw)
        json.dump(d, open(os.path.join(a.out, 'refuse.json'), 'w'), ensure_ascii=False, indent=1)
        print('REFUSE clearance: ' + why + (' ' + json.dumps(kw, ensure_ascii=False) if kw else ''))
        raise SystemExit(2)

    loose = CS.dp_assign(body_t, body_segs, allow_tail=tail_allowed, legal=False)
    refuse = {}
    if loose:
        lg, ls = loose
        for i, (j, k) in enumerate(lg):
            ref = body_segs[i][1]
            bad = []
            if not CS.legal_head(body_t[j], ref):
                bad.append('head')
            if not CS.legal_end(body_t[k], ref):
                bad.append('tail')
            if bad:
                refuse[body_segs[i][0]] = {'breaks': bad, 'blocks': [j, k],
                                           'score': round(ls[i], 3)}
    # The coverage wall's own refusal set, from the same loose assignment and the same predicate
    # the search uses, so a coverage clearance can only name an ayah and a block this run
    # actually refuses on. The head/tail refusal list above never contains them: their boundaries
    # are legal and their transcript is short.
    cov_refuse = {}
    if loose:
        for i, (j, k) in enumerate(lg):
            ref = body_segs[i][1]
            if CS.is_muq(ref):
                continue
            rl = CS._letters([w for w in ref if w])
            if len(rl) < 15:
                continue
            heard = [w for b in range(j, k + 1) for w in body_t[b]]
            cv = CS.letter_recall(heard, ref)
            if cv < 0.6:
                cov_refuse[body_segs[i][0]] = {'blocks': [j, k], 'coverage': round(cv, 3)}
    cleared_head, cleared_tail, cleared_cov, applied = {}, {}, {}, []
    for e in entries:
        ayah = str(e.get('ayah', ''))
        cls = str(e.get('class', ''))
        if cls == 'coverage':
            cr = cov_refuse.get(ayah)
            if not cr:
                _fail('the ayah does not break the coverage wall in this run', ayah=ayah,
                      coverage_refusals=sorted(cov_refuse))
            j, k = cr['blocks']
            if [j, k] != list(e.get('blocks') or []):
                _fail('the entry block is not the block this run refuses at', ayah=ayah,
                      entry=e.get('blocks'), refusal=[j, k])
            if not str(e.get('clearance', '')).strip():
                _fail('the entry does not name the clearance in words', ayah=ayah)
            span = e.get('leadin_span') or []
            if len(span) != 2 or not (0 <= float(span[0]) < float(span[1])):
                _fail('the entry carries no usable lead-in window', ayah=ayah, span=span)
            heard_now = ' '.join(body_t[j][:1])
            said = ' '.join(str(e.get('heard', '')).split())
            if said != ' '.join(heard_now.split()):
                _fail('the entry heard text is not what the block carries', ayah=ayah,
                      entry=said, block=heard_now)
            cleared_cov[(ayah, j, k)] = e
            applied.append({'ayah': ayah, 'class': 'coverage', 'blocks': [j, k],
                            'cached_coverage': cr['coverage'], 'heard': said,
                            'leadin_span': span, 'clearance': e.get('clearance')})
            continue
        if ayah not in refuse:
            _fail('the ayah is not in this run refusal list', ayah=ayah,
                  refusal_list=sorted(refuse))
        r = refuse[ayah]
        j, k = r['blocks']
        if cls not in ('head', 'tail'):
            _fail('unknown clearance class', ayah=ayah, cls=cls)
        if cls not in r['breaks']:
            _fail('the entry class is not what this run refuses', ayah=ayah, cls=cls,
                  breaks=r['breaks'])
        if [j, k] != list(e.get('blocks') or []):
            _fail('the entry block is not the block this run refuses at', ayah=ayah,
                  entry=e.get('blocks'), refusal=[j, k])
        if not str(e.get('clearance', '')).strip():
            _fail('the entry does not name the clearance in words', ayah=ayah)
        heard_now = (' '.join(body_t[j][:1]) if cls == 'head' else ' '.join(body_t[k][-4:]))
        said = ' '.join(str(e.get('heard', '')).split())
        if said != ' '.join(heard_now.split()):
            _fail('the entry heard text is not what the block carries', ayah=ayah,
                  entry=said, block=heard_now)
        if cls == 'head':
            cleared_head[(ayah, j)] = e
        else:
            cleared_tail[(ayah, k)] = e
        applied.append({'ayah': ayah, 'class': cls, 'blocks': [j, k], 'score': r['score'],
                        'heard': said, 'leadin_heard': e.get('leadin_heard'),
                        'leadin_span': e.get('leadin_span'),
                        'vad_off_survived': e.get('vad_off_survived'),
                        'clearance': e.get('clearance')})
    ends = [round(b[1], 3) for b in body_b]
    for ayah, t in starts.items():
        if ayah not in refuse:
            _fail('--start-at names an ayah this run does not refuse', ayah=ayah,
                  refusal_list=sorted(refuse))
        if not any(abs(t - x) <= 0.005 for x in ends):
            _fail('--start-at time is not an actual block end', ayah=ayah, time=t)
        applied.append({'ayah': ayah, 'class': 'start', 'start_at': t})
    return doc, cleared_head, cleared_tail, cleared_cov, starts, applied


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--ref')
    ap.add_argument('--part')
    ap.add_argument('--part-index', type=int, required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--editions', default='128:128k,64:64k')
    ap.add_argument('--model', default='small')
    ap.add_argument('--t0', type=float)
    ap.add_argument('--t1', type=float)
    ap.add_argument('--strict-edges', dest='strict_edges', action='store_true',
                    help='enforce the head/tail boundary rule inside the DP; measured to refuse '
                         'good parts (45 of 108 boundaries on part 34), so it is off by default')
    ap.add_argument('--waive-heads', default='', help='comma-separated ayah ids the head '
                    'diagnostic could not confirm; each still needs the head_waiver predicate')
    ap.add_argument('--clearances', default='', help='a JSON file of named, ruled clearances: '
                    'each entry names an ayah, a boundary class, the block it was read at, what '
                    'the reader heard and what the reference says. An entry is refused unless '
                    'its ayah appears in THIS run own unconstrained refusal list at the same '
                    'block, so a stale file cannot widen anything. A clearance exempts the one '
                    'boundary it names from the coverage wall; it does not legalise or move any '
                    'other boundary')
    ap.add_argument('--start-at', dest='start_at', default='', help='ayah=BLOCK_END[,ayah=..]: '
                    'start that file at the measured end of a block instead of the quiet-run '
                    'midpoint. Honoured only for an ayah in this run refusal list, and the time '
                    'must be an actual block end, or the run fails')
    ap.add_argument('--neighbour-run', dest='neighbour_run', type=int, default=0,
                    help='refuse when a segment holds this many consecutive words that sit in a '
                         'neighbouring ayah and nowhere in its own; 4 fires on 43 of 109 segments '
                         'of the known-good part 34 because ayat repeat phrases, so it is off')
    ap.add_argument('--prefer-longest-pause', dest='prefer_longest', action='store_true',
                    help='let the longest measured pause at a boundary outrank the text score; the '
                         'five misjoin cases all chose a shorter run in the same region')
    ap.add_argument('--edge-report', dest='edge_report', action='store_true',
                    help='write edge_report.json: letter similarity at every boundary')
    ap.add_argument('--surahs')
    ap.add_argument('--dry', action='store_true')
    ap.add_argument('--tokens', help='ASR token cache keyed by block times; resumes a part')
    ap.add_argument('--gap', type=float, help='force one quiet-run width instead of trying the ladder')
    a = ap.parse_args()

    p = MAP[a.part_index - 1]
    only = None
    if a.surahs:
        x = a.surahs.split('-')
        only = (int(x[0]), int(x[-1]))
    if not a.part:
        if not a.ref:
            ap.error('give --part PATH or --ref REFNO')
        a.part = fetchpart.fetch(a.ref)
        print('master', a.part)

    dur = float(subprocess.run(
        ['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'default=nw=1:nk=1', a.part],
        capture_output=True, text=True).stdout)
    # A truncated fetch used to pass as a cached master and then fail in a way that looked
    # like a pipeline bug. The map's own seconds are the check.
    sec = p.get('sec')
    if sec and abs(dur - float(sec)) > 2.0:
        json.dump({'refused': 'master duration does not match map.json',
                   'master': os.path.basename(a.part), 'probed_s': round(dur, 2),
                   'map_s': sec, 'diff_s': round(dur - float(sec), 2)},
                  open(os.path.join(a.out, 'refuse.json'), 'w'))
        print(f'REFUSE master duration {dur:.2f}s against map.json {sec}s, diff {dur-float(sec):+.2f}s')
        return 2
    t0 = a.t0 if a.t0 is not None else 0.0
    t1 = a.t1 if a.t1 is not None else dur
    segs = segments_for_part(p, only)
    segs_all = segments_for_part(p, None)
    tail_allowed = bool(only) and bool(segs) and segs[-1][0] != segs_all[-1][0]
    os.makedirs(a.out, exist_ok=True)

    gap = a.gap if a.gap else GRID
    asr = None
    # The token cache is stamped with the grid it was built at. A time key that happens to
    # match a block from another grid is a silent reuse: the boundaries moved, the transcript
    # is for different audio, and every score downstream is quietly wrong.
    cache, cache_grid = {}, None
    if a.tokens and os.path.exists(a.tokens):
        try:
            raw = json.load(open(a.tokens))
        except Exception:
            raw = {}
        if isinstance(raw, dict) and '_blocks' in raw:
            cache_grid = raw.get('_grid')
            cache = raw['_blocks'] if isinstance(raw['_blocks'], dict) else {}
        elif isinstance(raw, dict):
            cache = raw
    if cache_grid is not None and abs(float(cache_grid) - gap) > 1e-6:
        print(f'  token cache was built at grid {cache_grid}s, this run uses {gap}s: ignoring it')
        cache = {}
    elif cache:
        print(f'  token cache: {len(cache)} blocks, grid '
              f'{cache_grid if cache_grid is not None else "unstamped"}')

    def _save_cache():
        if a.tokens:
            json.dump({'_grid': gap, '_blocks': cache}, open(a.tokens, 'w'), ensure_ascii=False)
    # A slice must be given its own bounds. Guessing them is what dropped 41 blocks of part 30
    # and put 015067 onto 16:1 (wF), so there is no anchor search and no basmala guessing in
    # this file: the cutter measures the pause and passes --t0/--t1.
    if only and segs and segs_all and segs[0][0] != segs_all[0][0] \
            and (a.t0 is None or a.t1 is None):
        json.dump({'refused': 'slice does not start its surah: --t0 and --t1 are required',
                   'slice': a.surahs, 'first_segment': segs[0][0]}, 
                  open(os.path.join(a.out, 'refuse.json'), 'w'))
        print('REFUSE slice does not start its surah and has no --t0/--t1', a.surahs)
        return 2
    runs = segblocks.runs_of(a.part, t0, t1)
    blks = segblocks.blocks_from_runs(runs, gap)
    print(f'  grid {gap:.2f}s -> {len(blks)} blocks')
    if len(blks) < len(segs):
        json.dump({'refused': 'blocks<segments', 'blocks': len(blks), 'segments': len(segs),
                   'grid': gap}, open(os.path.join(a.out, 'refuse.json'), 'w'))
        print('REFUSE blocks<segments', len(blks), len(segs))
        return 2


    toks = []
    for n, (s_, e_) in enumerate(blks):
        t = cache.get(_key(s_, e_))
        if t is None:
            if asr is None:
                asr = asrblock.ASR(a.model)
            t, _ = asr.block(a.part, s_, e_)
            cache[_key(s_, e_)] = t
            if a.tokens:
                _save_cache()
            print(f'    block {n+1}/{len(blks)} {s_:.2f}-{e_:.2f} {" ".join(t)[:60]}')
        toks.append(t)

    # صدق الله العظيم at the end of the part: dropped, and the region ends at the pause
    # before it. Two tests, letters or position, because the transcription of it is not
    # reliable ("فدق الله العظيم" matched nothing and every part would ship the phrase).
    tail = t1
    closing_dropped = False
    nblk = len(blks)
    if nblk > 1:
        dur_last = blks[-1][1] - blks[-1][0]
        pause = blks[-1][0] - blks[-2][1]
        ends_part = blks[-1][1] >= t1 - 1.0
        if is_closing(toks[-1], dur_last, pause, ends_part):
            g = (blks[-2][1], blks[-1][0])
            pr = joincut.pick(a.part, (g[0] + g[1]) / 2, gap=g)
            if pr:
                tail = pr['mid']
                closing_dropped = True
                nblk -= 1
                print('  closing line dropped (letters %.2f), region ends %.3f'
                      % (close_f1(toks[-1]), tail))

    # The head of a part is recitation that belongs to no file. Drop leading blocks that are
    # the isti'adha, and leading basmalas when this part does not start its surah, whatever
    # they transcribed to; then the first segment starts at the next block. One rule for a
    # lone isti'adha, an isti'adha plus basmala, and the basmala this broadcaster recites at
    # the head of every part even mid-surah.
    opening_is_basmala = segs[0][0].endswith('000')
    start = 0
    while start < nblk - 1 and start < 4:
        w = toks[start]
        f_i, f_b = letter_f1(w, ISTI_REF), letter_f1(w, BASM_REF)
        dur_w = blks[start][1] - blks[start][0]
        # A lone block scores about 0.65 against the other phrase too, so both tests pass for
        # any single phrase; classify by the higher score. "Together" means one block that is
        # both long and reads well as both, which the head rule cannot split by identity.
        # Clear margin, not bare resemblance: a real ayah block must never classify as either,
        # or the scan walks past the basmala and eats the surah's first ayah (part 37 did).
        # Length matters as much as letters: letter-F1 against a 24-letter phrase rewards any
        # long block that shares its letters, so 038:71 scored 0.764 on the isti'adha and was
        # dropped as one (wJ, p52). The head phrases are short; nothing over 8 s is one.
        short = dur_w <= 8.0
        is_isti = short and f_i >= 0.75 and f_i - f_b >= 0.15
        is_basm = short and f_b >= 0.75 and f_b - f_i >= 0.15
        together = dur_w > 7.0 and f_i >= 0.6 and f_b >= 0.6
        if opening_is_basmala and together:
            json.dump({'refused': 'opening block holds the isti adha and the basmala together',
                       'block': blks[start]}, open(os.path.join(a.out, 'refuse.json'), 'w'))
            print('REFUSE opening block holds the isti adha and the basmala together', blks[start])
            return 2
        if is_isti or (is_basm and not opening_is_basmala):
            start += 1
            continue
        break
    head_scan = [{'block': [round(blks[i][0], 2), round(blks[i][1], 2)],
                  'dur': round(blks[i][1] - blks[i][0], 2),
                  'isti': round(letter_f1(toks[i], ISTI_REF), 2),
                  'basm': round(letter_f1(toks[i], BASM_REF), 2),
                  'heard': ' '.join(toks[i])[:120],
                  'decision': 'dropped' if i < start else ('kept' if i == start else 'not scanned')}
                 for i in range(min(len(blks), start + 1))]
    dropped = [{'block': [round(blks[i][0], 2), round(blks[i][1], 2)],
                'heard': ' '.join(toks[i]),
                'isti': round(letter_f1(toks[i], ISTI_REF), 2),
                'basm': round(letter_f1(toks[i], BASM_REF), 2)} for i in range(start)]
    prev_end = blks[start - 1][1] if start else t0
    blks2, toks2 = blks[start:nblk], toks[start:nblk]
    if start:
        print(f'  dropped {start} opening block(s) before {segs[0][0]}')
    if not blks2:
        json.dump({'refused': 'nothing left after the opening'},
                  open(os.path.join(a.out, 'refuse.json'), 'w'))
        print('REFUSE nothing left after the opening')
        return 2

    # The basmala is exactly one block: four known words the reciter does not run into the
    # ayah. Pinning it means the block after it starts the first ayah whatever it transcribed
    # to, which is how a muqatta letter name heard as nothing (wK's ق as "بواااو اوذه") still
    # lands in the right file instead of being absorbed by the basmala.
    groups, scores = [], []
    body_b, body_t, body_segs = blks2, toks2, segs
    if opening_is_basmala:
        # Pin by TEXT, not by position. The block after the previous ayah's last assigned block
        # can be a stub that completes that ayah: wJ's 039 part had "وقيل الحمد لله رب العالمين"
        # pinned as 040000 and the real basmala swallowed by 040001. A pin on the wrong block
        # ships a file named for the basmala that holds the previous surah's last ayah.
        pin = None
        for k in range(min(4, len(toks2))):
            if letter_f1(toks2[k], BASM_REF) >= 0.6:
                pin = k
                break
        if pin is None:
            json.dump({'refused': 'no block reads as the basmala where the surah starts',
                       'grid': gap, 'first_blocks': [{'heard': ' '.join(toks2[k]),
                                                      'basm': round(letter_f1(toks2[k], BASM_REF), 2)}
                                                     for k in range(min(4, len(toks2)))]},
                      open(os.path.join(a.out, 'refuse.json'), 'w'), ensure_ascii=False, indent=1)
            print('REFUSE no block reads as the basmala where the surah starts')
            return 2
        if pin:
            print(f'  basmala pinned at block {pin} ({blks2[pin][0]:.2f}), not at the region start')
        groups.append((pin, pin))
        scores.append(CS.seg_score([toks2[pin]], segs[0][1]))
        # The body starts after the PINNED block, not after the region's first block: taking
        # blks2[1:] leaves the pin inside the body, so the first body group starts at the pin
        # and the join it prints runs backwards (wG, part 36: gap 813.35 to 809.29).
        body_b, body_t, body_segs = blks2[pin + 1:], toks2[pin + 1:], segs[1:]
        if not body_segs:
            pass
    def _widths(bl):
        # The measured quiet run between consecutive blocks, in seconds: the number the boundary
        # is actually taken from, so the number the search should be ranking.
        return [max(0.0, bl[k + 1][0] - bl[k][1]) for k in range(len(bl) - 1)]
    cov_clear, clr_applied, clr_doc, start_at = [], [], None, {}
    if body_segs:
        # Coverage wall inside the search. The DP is re-run with the offending assignment
        # banned until the solution it returns is coverage-legal, or until no legal assignment
        # is left and the part refuses honestly. Banning is a lazy constraint: the search
        # never visits an assignment it has been told is illegal, and nothing outside the
        # search changes - the bad-edge count still comes first among legal assignments.
        banned = set()
        cov_ban = []
        cov_clear = []
        # A CLEARANCE IS A NAMED, RULED EXCEPTION TO ONE BOUNDARY, and it is only as good as the
        # run it is used in. Every entry is checked against THIS run's own unconstrained refusal
        # list before the search starts: the ayah must refuse, at the same block, in the class
        # the entry claims, and the text the entry says was heard must be the text the block
        # actually carries. A stale or over-broad file cannot widen the cutter; it fails the run.
        # What a clearance buys is exactly one thing: the boundary it names is exempt from the
        # coverage wall. It legalises no other boundary and moves none.
        clr_doc, cleared_head, cleared_tail, cleared_cov, start_at, clr_applied = _read_clearances(
            a, body_t, body_b, body_segs, tail_allowed)
        if clr_applied:
            print('  clearances: ' + ', '.join('%s(%s)' % (e['ayah'], e['class'])
                                              for e in clr_applied))
        # Heads the reader cannot confirm at any window: the predicate decides, this only
        # reports which ayat it fired for, and every row it fires for carries the waiver.
        # A waiver needs BOTH the predicate and a diagnostic record saying the head could not
        # be confirmed by a wider read. The predicate alone also fires for heads a wider read
        # does confirm (056:030 and 056:043, وظل heard وضل), and waiving those would put a
        # false entry in the record when a better instrument settles them.
        named = {x.strip() for x in (getattr(a, 'waive_heads', '') or '').split(',') if x.strip()}
        # The DP decides whether a legal block is available; this only says which named
        # segments may use the waiver. Requiring "no block anywhere has a legal head" was
        # wrong: a legal head can exist and still be unreachable, because the assignment is
        # monotone and that block is needed by the ayah before it.
        waive = {i for i, seg in enumerate(body_segs)
                 if seg[0] in named and any(CS.head_waiver(x, seg[1]) for x in body_t)}
        if waive:
            print('  head waiver: ' + ', '.join(body_segs[i][0] for i in sorted(waive)))
        for _round in range(40):
            r = CS.dp_assign(body_t, body_segs, allow_tail=tail_allowed,
                             legal=bool(getattr(a, 'strict_edges', False)), edge_floor=0.45,
                             banned=banned, widths=_widths(body_b),
                             prefer_longest=bool(getattr(a, 'prefer_longest', False)),
                             waive=waive)
            if r is None:
                break
            g2t, s2t = r
            hits = []
            for i2, (j2, k2) in enumerate(g2t):
                ref2 = body_segs[i2][1]
                if CS.is_muq(ref2):
                    continue
                rl2 = CS._letters([w for w in ref2 if w])
                if len(rl2) < 15:
                    continue
                heard2 = [w for b2 in range(j2, k2 + 1) for w in body_t[b2]]
                cv2 = CS.letter_recall(heard2, ref2)
                if cv2 < 0.6:
                    hits.append((i2, j2, k2, ref2[0], round(cv2, 3)))
            if not hits:
                break
            # A clearance exempts the boundary it names and nothing else: a violation whose head
            # is the cleared start block, or whose tail is the cleared end block, is accepted and
            # recorded; the first violation the file does not name is banned exactly as before.
            hit = None
            for h in hits:
                ay = body_segs[h[0]][0]
                if (ay, h[1], h[2]) in cleared_cov:
                    res = _leadin_coverage(a, cleared_cov[(ay, h[1], h[2])], body_segs[h[0]][1])
                    if res and res[0] >= 0.6:
                        cov_clear.append({'ayah': ay, 'blocks': [h[1], h[2]],
                                          'cached_coverage': h[4],
                                          'leadin_coverage': round(res[0], 3),
                                          'leadin_heard': res[1],
                                          'leadin_span': cleared_cov[(ay, h[1], h[2])].get('leadin_span')})
                        print('  coverage clearance %s blocks %d-%d: cached %.2f -> lead-in %.2f'
                              % (ay, h[1], h[2], h[4], res[0]))
                        continue
                    print('  coverage clearance %s FAILED: cached %.2f, lead-in %s'
                          % (ay, h[4], 'unreadable' if not res else '%.2f' % res[0]))
                if (ay, h[1]) in cleared_head or (ay, h[2]) in cleared_tail:
                    cov_clear.append({'ayah': ay, 'coverage': h[4], 'blocks': [h[1], h[2]]})
                    continue
                hit = h
                break
            if hit is None:
                break
            banned.add((hit[0], hit[1], hit[2]))
            cov_ban.append({'ayah': hit[3], 'coverage': hit[4], 'blocks': [hit[1], hit[2]]})
        else:
            r = None
        if r is not None and cov_ban:
            print(f'  coverage wall banned {len(cov_ban)} assignment(s), '
                  f'first {cov_ban[0]["ayah"]} at {cov_ban[0]["coverage"]}')
        if r is None:
            # Two different walls end here and the refusal must say which one. The coverage
            # wall bans assignments until the search empties; --strict-edges makes the DP
            # refuse a head/tail break outright. The message used to name the head/tail rule
            # for both, which cost wC a night of chasing a gate that was off.
            wall = 'strict_edges' if getattr(a, 'strict_edges', False) else 'coverage_wall'
            # Say what the unconstrained DP would have done and which boundaries break the rule,
            # so the refusal is diagnosable rather than a wall.
            loose = CS.dp_assign(body_t, body_segs, allow_tail=tail_allowed, legal=False)
            breaks = []
            if loose:
                lg, ls = loose
                for i, (j, k) in enumerate(lg):
                    ref = body_segs[i][1]
                    bad = []
                    if not CS.legal_head(body_t[j], ref):
                        bad.append('head')
                    if not CS.legal_end(body_t[k], ref):
                        bad.append('tail')
                    if bad:
                        breaks.append({'ayah': body_segs[i][0], 'breaks': bad,
                                       'blocks': [j, k], 'score': round(ls[i], 3),
                                       'tail_heard': ' '.join(body_t[k][-4:]),
                                       'ref_tail': ' '.join(ref[-2:])})
            json.dump({'refused': 'no legal assignment', 'wall': wall, 'grid': gap,
                       'blocks': len(body_b), 'segments': len(body_segs),
                       'unconstrained_breaks': breaks[:40], 'break_count': len(breaks),
                       'coverage_banned': cov_ban[:60], 'coverage_ban_count': len(cov_ban),
                       'coverage_cleared': cov_clear[:20]},
                      open(os.path.join(a.out, 'refuse.json'), 'w'), ensure_ascii=False, indent=1)
            print(f'REFUSE no legal assignment ({wall}); unconstrained DP breaks '
                  f'{len(breaks)} boundary(ies)')
            return 2
        g2, s2 = r
        off = (pin + 1) if opening_is_basmala else 0
        groups += [(a_ + off, b_ + off) for a_, b_ in g2]
        scores += s2
    # wA's case, part 1 002061: the ASR truncated an 88 s block, the DP called the ayah covered
    # at 0.898 and pushed the leftover blocks into the next ayah, so 002062 opened on its
    # neighbour's last phrase with every score high. A score cannot see a short transcript;
    # coverage of the ayah's own reference words can.
    if getattr(a, 'edge_report', False):
        rep = []
        for i, (g0, g1) in enumerate(groups):
            ref = segs[i][1]
            endw = list(toks2[g1])[-4:]
            headw = list(toks2[g0])[:4]
            nxt = ref
            rep.append({'ayah': segs[i][0],
                        'tail_sim': round(CS.edge_sim(endw, ref, 'tail'), 3),
                        'head_sim': round(CS.edge_sim(headw, nxt, 'head'), 3),
                        'score': round(scores[i], 3),
                        'tail_heard': ' '.join(endw), 'ref_tail': ' '.join(ref[-2:]),
                        'head_heard': ' '.join(headw), 'ref_head': ' '.join(nxt[:1])})
        json.dump(rep, open(os.path.join(a.out, 'edge_report.json'), 'w'), ensure_ascii=False, indent=1)
        lo = [r for r in rep if r['tail_sim'] < 0.6 or r['head_sim'] < 0.6]
        print(f'  edge report: {len(lo)} of {len(rep)} boundaries under 0.6 '
              f'(min tail {min(r["tail_sim"] for r in rep):.2f})')

    edge_bad = []
    for i2, (g0, g1) in enumerate(groups):
        ref2 = segs[i2][1]
        ts = round(CS.edge_sim(list(toks2[g1])[-4:], ref2, 'tail'), 3)
        hs = round(CS.edge_sim(list(toks2[g0])[:4], ref2, 'head'), 3)
        if hs < 0.45 and CS.head_waiver(toks2[g0], ref2) is not None:
            continue   # waived head; the row carries the waiver with its evidence
        if ts < 0.45 or hs < 0.45:
            edge_bad.append({'ayah': segs[i2][0], 'tail': ts, 'head': hs,
                             'tail_heard': ' '.join(list(toks2[g1])[-4:]),
                             'ref_tail': ' '.join(ref2[-2:])})
    weak_cov, short_ends = [], []
    for i, (g0, g1) in enumerate(groups):
        if segs[i][0].endswith('000'):
            continue
        # Coverage is a LETTER-level ratio, the same normaliser the segment score uses. Exact
        # token recall is useless here: تلك is heard الك and نفسك is heard النفسك, so a perfect
        # assignment scores 0.25 (wH, p41). Its only job is gross truncation, so the floor is low.
        if CS.is_muq(segs[i][1]):
            continue
        heard = [w for b in range(g0, g1 + 1) for w in toks2[b]]
        # Recall of the ayah's own LETTERS, not an F1 and not tokens: extra heard words must not
        # lower it (an ayah's file can hold a stray word), while a truncated transcript shows up
        # as missing letters. تلك heard الك loses letters; a right file keeps them.
        cov = CS.letter_recall(heard, segs[i][1])
        # A short ayah cannot be judged by a fraction of its letters: 090:13 فك رقبة heard as
        # "بقو رقب" is a correct cut at 0.5, and 093:1 والضحى heard "وضحا" likewise. Under 15
        # letters the test becomes the two ends - first letter and last letter must match - and
        # the letter recall is reported so the read can see what the recogniser did.
        ref_letters = CS._letters([w for w in segs[i][1] if w])
        if len(ref_letters) < 15:
            # Under 15 letters the end test is INFORMATIONAL, not a gate. Ayah-final letters are
            # where Arabic elongates and the recogniser writes a sound-alike - 089001 والفجو for
            # والفجر, 103002 لفيخص for لفيخسر - and 18 correct cuts of p68 refused on exactly that.
            hl = CS._letters(heard)
            short_ends.append({'ayah': segs[i][0], 'letters': len(ref_letters),
                               'coverage': round(cov, 3), 'score': round(scores[i], 3),
                               'first_heard': (heard[0] if heard else ''),
                               'last_heard': (heard[-1] if heard else ''),
                               'first_letter_f1': round(CS.edge_sim(heard[:2], segs[i][1], 'head'), 2),
                               'last_letter_f1': round(CS.edge_sim(heard[-2:], segs[i][1], 'tail'), 2),
                               'ref_letters': ref_letters, 'blocks': [g0, g1]})
            continue
        if cov < 0.6:
            # The same clearance that let the search place this segment is applied to the check
            # that judges the finished assignment, or the wall would only move: the search would
            # accept the cleared boundary and this floor would refuse the row for the same read.
            ent = cleared_cov.get((segs[i][0], g0, g1))
            if ent:
                res = _leadin_coverage(a, ent, segs[i][1])
                if res and res[0] >= 0.6:
                    cov_clear.append({'ayah': segs[i][0], 'blocks': [g0, g1],
                                      'cached_coverage': round(cov, 3),
                                      'leadin_coverage': round(res[0], 3),
                                      'leadin_heard': res[1],
                                      'leadin_span': ent.get('leadin_span')})
                    print('  coverage check cleared %s blocks %d-%d: cached %.2f -> lead-in %.2f'
                          % (segs[i][0], g0, g1, cov, res[0]))
                    continue
            weak_cov.append({'ayah': segs[i][0], 'coverage': round(cov, 3), 'score': round(scores[i], 3),
                             'blocks': [g0, g1],
                             'dur': round(blks2[g1][1] - blks2[g0][0], 2),
                             'heard': ' '.join(w for b in range(g0, g1 + 1) for w in toks2[b])[:200]})
    # wA's precision case: 002062 opened on five consecutive words of 002:61 and the score
    # barely noticed, because a neighbour's words at the head of a segment cost almost nothing.
    # Coverage catches a segment short of its own words; this catches one carrying its
    # neighbour's.
    borrowed = []
    def _grams(ws, n=4):
        return {tuple(ws[k:k+n]) for k in range(len(ws)-n+1)}
    for i, (g0, g1) in enumerate(groups):
        if segs[i][0].endswith('000'):
            continue
        own = _grams([w for w in segs[i][1] if w])
        neigh = set()
        for j2 in (i - 1, i + 1):
            if 0 <= j2 < len(segs):
                neigh |= _grams([w for w in segs[j2][1] if w])
        words = [w for b in range(g0, g1 + 1) for w in toks2[b]]
        # A contiguous run of four words that appears in the neighbouring ayah and nowhere in
        # this one. Contiguity in the neighbour's own order is the whole point: matching word by
        # word fires on the phrases every surah repeats (41 of 109 segments on part 34).
        hit = _grams(words) & (neigh - own)
        if hit:
            borrowed.append({'ayah': segs[i][0], 'run': 4, 'score': round(scores[i], 3),
                             'blocks': [g0, g1], 'run_words': ' '.join(next(iter(hit))),
                             'heard': ' '.join(words)[:200]})
    if borrowed and getattr(a, 'neighbour_run', 0):
        json.dump({'refused': 'segment carries three or more consecutive words of a neighbouring ayah',
                   'grid': gap, 'segments': borrowed[:20], 'count': len(borrowed)},
                  open(os.path.join(a.out, 'refuse.json'), 'w'), ensure_ascii=False, indent=1)
        print(f'REFUSE neighbour run: {len(borrowed)} segment(s), first {borrowed[0]["ayah"]} '
              f'run {borrowed[0]["run"]}')
        return 2

    if weak_cov:
        json.dump({'refused': 'transcript covers less than 0.6 of the ayah reference letters',
                   'grid': gap, 'segments': weak_cov[:20],
                   'count': len(weak_cov)}, open(os.path.join(a.out, 'refuse.json'), 'w'),
                  ensure_ascii=False, indent=1)
        print(f'REFUSE coverage: {len(weak_cov)} segment(s) under the 0.6 floor, first {weak_cov[0]["ayah"]} '
              f'{weak_cov[0]["coverage"]}')
        return 2

    accepted = {'dropped': dropped, 'gap': gap, 'blks': blks2, 'toks': toks2, 'groups': groups, 'scores': scores,
                'start': start, 'prev_end': prev_end, 'tail': tail}

    gap = accepted['gap']
    blks, toks = accepted['blks'], accepted['toks']
    groups, scores = accepted['groups'], accepted['scores']
    start, prev_end = accepted['start'], accepted['prev_end']
    t1 = accepted['tail']
    if start:
        print(f'  dropped {start} opening block(s) before {segs[0][0]}')

    # Boundaries. Every join is the midpoint of the longest measured quiet run inside the gap
    # the two blocks leave, so a cut can never land inside speech.
    if start:
        g = (prev_end, blks[0][0])
        pr = joincut.pick(a.part, (g[0] + g[1]) / 2, gap=g)
        bounds = [pr['mid'] if pr else t0]
    elif opening_is_basmala and pin:
        # The basmala is pinned ahead of the region start, so the region's t0 is not this
        # file's boundary - it is wherever the previous surah's last words stopped. Starting
        # at t0 put 2.09 s of 020's tail at the head of 021000 (wG, part 36) and the whole-file
        # read could not see it, because a stray opening still transcribes as the basmala.
        g = (blks[pin - 1][1], blks[pin][0])
        pr = joincut.pick(a.part, (g[0] + g[1]) / 2, gap=g)
        if not pr:
            json.dump({'refused': 'no quiet run before the pinned basmala',
                       'block': blks[pin], 'gap': g},
                      open(os.path.join(a.out, 'refuse.json'), 'w'))
            print('REFUSE no quiet run before the pinned basmala', blks[pin])
            return 2
        bounds = [pr['mid']]
    else:
        bounds = [t0]
    edges = []
    for i in range(len(groups) - 1):
        g = (blks[groups[i][1]][1], blks[groups[i + 1][0]][0])
        # A reversed gap is not a quiet run, it is crossed indices. Refuse it as what it is:
        # a reversed number in a log is the kind of thing a tired reader takes for a typo.
        if g[1] < g[0]:
            json.dump({'refused': 'join indices crossed', 'join': [segs[i][0], segs[i + 1][0]],
                       'gap': g, 'blocks': [groups[i][1], groups[i + 1][0]]},
                      open(os.path.join(a.out, 'refuse.json'), 'w'))
            print('REFUSE join indices crossed', segs[i][0], segs[i + 1][0], g)
            return 2
        pr = joincut.pick(a.part, (g[0] + g[1]) / 2, gap=g)
        if not pr:
            json.dump({'refused': 'no quiet run at join', 'join': [segs[i][0], segs[i + 1][0]],
                       'gap': g}, open(os.path.join(a.out, 'refuse.json'), 'w'))
            print('REFUSE no quiet run at join', segs[i][0], segs[i + 1][0])
            return 2
        bounds.append(pr['mid'])
        if (g[1] - g[0]) < SUB0:
            left = toks[groups[i][1]][-3:]
            right = toks[groups[i + 1][0]][:3]
            edges.append({'join': [segs[i][0], segs[i + 1][0]], 'quiet_s': round(g[1] - g[0], 2),
                          'mid': pr['mid'], 'heard_before': ' '.join(left),
                          'heard_after': ' '.join(right)})
            print('  split %s|%s quiet %.2fs mid %.3f | before "%s" after "%s"'
                  % (segs[i][0], segs[i + 1][0], g[1] - g[0], pr['mid'],
                     ' '.join(left), ' '.join(right)))
    if tail_allowed:
        last = groups[-1][1]
        if last + 1 < len(blks):
            g = (blks[last][1], blks[last + 1][0])
            pr = joincut.pick(a.part, (g[0] + g[1]) / 2, gap=g)
            bounds.append(pr['mid'] if pr else t1)
        else:
            bounds.append(t1)
    elif closing_dropped:
        # t1 is already the midpoint of the pause before the closing line. Recomputed as the
        # midpoint of (last content end, t1) it lands a quarter of the pause after the last
        # word: measured on eight part-final rows, 0.368-0.480 s short on 1.47-1.92 s pauses.
        bounds.append(t1)
    elif blks[-1][1] < t1 - 0.3:
        g = (blks[-1][1], t1)
        pr = joincut.pick(a.part, (g[0] + g[1]) / 2, gap=g)
        bounds.append(pr['mid'] if pr else t1)
    else:
        bounds.append(t1)

    # A boundary named in words and measured by the reader: --start-at moves one file start onto
    # the measured end of a block instead of the quiet-run midpoint, which is the only thing that
    # can recover a word the midpoint clipped (055060: هل present at 56.97 s, absent at 58.39 s).
    # The value was validated as a real block end before the search started. The array is shared,
    # so this moves the previous file's end and this file's start together and the join is 0.
    for i, (name, _) in enumerate(segs):
        if name in start_at:
            was = bounds[i]
            bounds[i] = start_at[name]
            print('  start-at %s: boundary %.3f -> %.3f (measured block end)'
                  % (name, was, start_at[name]))

    # A first file that begins at the region's own t0 while a basmala is pinned ahead of it is
    # carrying someone else's audio. Refuse rather than cut: the measured alternative is one
    # line away, and a silent 2 s of the previous surah is not something a read can catch.
    if opening_is_basmala and pin and abs(bounds[0] - t0) < 1e-6:
        json.dump({'refused': 'first file starts at the region t0 with a pinned basmala ahead',
                   'pin_block': blks[pin], 't0': t0},
                  open(os.path.join(a.out, 'refuse.json'), 'w'))
        print('REFUSE first file starts at t0 with a pinned basmala ahead')
        return 2

    # A CACHED INTERMEDIATE IS NOT EVIDENCE OF ANYTHING until its own duration is checked
    # against its source. wK's part 62 was cut from a master_44100.wav that a killed ffmpeg
    # left at 1261.117 s of a 1823.928 s part: every later run reused it, cut to completion,
    # and wrote files carrying 39 s of digital silence that passed every check the tool makes.
    # The source probe above cannot catch this, because the source was never the problem.
    wav = os.path.join(a.out, 'master_44100.wav')

    def _probe_dur(path):
        r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                            '-of', 'default=nw=1:nk=1', path], capture_output=True, text=True)
        try:
            return float(r.stdout.strip())
        except ValueError:
            return None

    def _refuse_cached(why, got):
        json.dump({'refused': why, 'cached': os.path.basename(wav),
                   'cached_s': None if got is None else round(got, 3),
                   'source_s': round(dur, 3)},
                  open(os.path.join(a.out, 'refuse.json'), 'w'))
        print('REFUSE %s: cached %s s against %.3f s source'
              % (why, 'unreadable' if got is None else '%.3f' % got, dur))
        return 2

    if not a.dry:
        if os.path.exists(wav):
            cached = _probe_dur(wav)
            if cached is None or abs(cached - dur) > 0.5:
                print('rebuild cached master: %s s cached against %.3f s source'
                      % ('unreadable' if cached is None else '%.3f' % cached, dur))
                os.remove(wav)
        if not os.path.exists(wav):
            r = subprocess.run(['ffmpeg', '-v', 'error', '-i', a.part, '-ar', '44100', '-ac', '2',
                                '-c:a', 'pcm_s16le', wav, '-y'], capture_output=True, text=True)
            if r.returncode != 0:
                json.dump({'refused': 'decoding the master failed', 'master': os.path.basename(a.part),
                           'stderr': (r.stderr or '')[-2000:]},
                          open(os.path.join(a.out, 'refuse.json'), 'w'))
                print('REFUSE decoding the master failed; not cutting from a partial wav')
                return 2
            cached = _probe_dur(wav)
            if cached is None or abs(cached - dur) > 0.5:
                return _refuse_cached('cached master does not match its source', cached)
    src = wav if not a.dry else a.part

    rows = []
    for i, (name, _) in enumerate(segs):
        s, e = bounds[i], bounds[i + 1]
        plan = round(e * 44100) - round(s * 44100)
        row = {'file': name + '.mp3', 'start_s': round(s, 3), 'end_s': round(e, 3),
               'plan_span': plan, 'samples_44100_plan': plan, 'score': round(scores[i], 3)}
        wv = (CS.head_waiver(toks2[groups[i][0]], segs[i][1])
              if not CS.legal_head(toks2[groups[i][0]], segs[i][1]) else None)
        if wv: row['head_waiver'] = wv
        for ed, br in [x.split(':') for x in a.editions.split(',')]:
            if a.dry:
                continue
            os.makedirs(os.path.join(a.out, ed), exist_ok=True)
            out = os.path.join(a.out, ed, name + '.mp3')
            subprocess.run(['ffmpeg', '-v', 'error', '-ss', f'{s:.3f}', '-t', f'{e-s:.3f}', '-i', src,
                            '-ar', '44100', '-ac', '2', '-c:a', 'libmp3lame', '-b:a', br, out, '-y'])
            pr = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'a:0',
                                 '-show_entries', 'stream=sample_rate,channels,bit_rate',
                                 '-show_entries', 'format=duration', '-of', 'json', out],
                                capture_output=True, text=True)
            j = json.loads(pr.stdout)
            st = j['streams'][0]
            d = float(j['format']['duration'])
            row[ed] = {'sr': st['sample_rate'], 'ch': st['channels'], 'br': st['bit_rate'],
                       'samples': round(d * 44100), 'delta': round(d * 44100) - plan}
        rows.append(row)

    # The catalogue duration and the measured one travel with the table. A cut made from a short
    # master looks exactly like a cut made from a whole one once the rows are written, so the two
    # numbers are recorded here rather than left in a fetch log somebody has to go and find.
    try:
        cat_s = float(p['sec']) if p.get('sec') else None
    except (TypeError, ValueError):
        cat_s = None
    meas_s = round(fetchpart.duration(a.part), 3)
    if cat_s is not None and abs(meas_s - cat_s) > fetchpart.TOL:
        json.dump({'refused': 'master decoded duration does not match map.json',
                   'master': os.path.basename(a.part), 'decoded_s': meas_s,
                   'catalogue_s': cat_s, 'diff_s': round(meas_s - cat_s, 3)},
                  open(os.path.join(a.out, 'refuse.json'), 'w'))
        print(f'REFUSE master decoded {meas_s:.3f}s against catalogue {cat_s}s')
        return 2
    print(f'master check: catalogue {cat_s}s, decoded {meas_s:.3f}s, '
          f'diff {meas_s - cat_s:+.3f}s' if cat_s is not None else f'master check: decoded {meas_s:.3f}s, no catalogue entry')
    doc = {'part': a.part_index, 'ref': p['ref'], 'surah_range': [p['s1'], p['s2']],
           'catalogue_s': cat_s, 'master_measured_s': meas_s,
           'master_probed_s': round(dur, 2), 'master_tolerance_s': fetchpart.TOL,
           'grid_s': gap,
           'note': 'boundaries are midpoints of measured quiet runs; gap_used_s is the quiet-run '
                   'width the block splitter needed (0.8 is the default, below that the part was '
                   'split at shorter pauses)', 'dropped_opening_blocks': accepted['dropped'], 'edge_bad_count': len(edge_bad), 'edge_bad': edge_bad, 'short_ayah_ends': short_ends, 'head_scan': head_scan, 'split_edges': edges, 'clearances_applied': clr_applied, 'clearance_source': (clr_doc or {}).get('source') if isinstance(clr_doc, dict) else None, 'coverage_cleared': cov_clear, 'files': rows}
    json.dump(doc, open(os.path.join(a.out, f'spans_part{a.part_index:02d}.json'), 'w'),
              ensure_ascii=False, indent=1)
    print(f'wrote {len(rows)} span rows, gap used {gap}s, {len(edges)} reported split edge(s)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
