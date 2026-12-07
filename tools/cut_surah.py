"""Cut one surah per ayah from a 48 kHz master, both editions.
Pipeline: blocks at quiet runs >= 0.8 s -> serial ASR per block -> monotone DP of
blocks against the surah's ayah list -> boundaries at quiet-run midpoints -> cut ->
span table -> per-file ASR read. Refuses to cut when a segment scores weakly.
"""
import json,os,sys,argparse,subprocess,difflib,re
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import segblocks,asrblock,joincut
HERE=os.path.dirname(os.path.abspath(__file__))
TEXT=json.load(open(os.path.join(HERE,'text_tokens.json')))
BASMALA=['بسم','الله','الرحمن','الرحيم']
SKIP=0.02
MIN_SCORE=0.34
def segments_for(surah):
    ay=TEXT[str(surah)]
    if surah in (1,9): return [(f'{surah:03d}{i+1:03d}',ay[i]) for i in range(len(ay))]
    segs=[(f'{surah:03d}000',BASMALA)]
    segs+= [(f'{surah:03d}{i+1:03d}',ay[i]) for i in range(len(ay))]
    return segs
def overlap(a,b):
    from collections import Counter
    ca,cb=Counter(a),Counter(b)
    return sum(min(ca[w],cb[w]) for w in cb)
import functools
@functools.lru_cache(maxsize=None)
def _sim(x,y):
    # Memoised: the DP scores the same word pairs tens of thousands of times, and an
    # unmemoised ratio() makes a part-sized DP run for minutes.
    return difflib.SequenceMatcher(None,x,y).ratio()
MUQ_ALPHABET='المصركهيعطسحقن'
MUQ_NAMES=[('الف','ا'),('لام','ل'),('ميم','م'),('صاد','ص'),
 ('را','ر'),('كاف','ك'),('ها','ه'),('يا','ي'),('عين','ع'),
 ('طا','ط'),('سين','س'),('حا','ح'),('قاف','ق'),('نون','ن')]
MUQ_MIN_SCORE=0.5

def is_muq(seg_words):
    """A disjoint-letters ayah: one short word drawn only from the muqatta'at alphabet."""
    if len(seg_words)!=1: return False
    w=seg_words[0]
    return 1<=len(w)<=5 and all(c in MUQ_ALPHABET for c in w)

def _letters(tok):
    if not isinstance(tok,str): tok=' '.join(tok)
    """Spoken letters of a muqatta'at token: names (الف لام) or bare letters, mixed and fused."""
    seq=[];i=0
    while i<len(tok):
        for name,ch in MUQ_NAMES:
            if tok.startswith(name,i): seq.append(ch); i+=len(name); break
        else:
            ch=tok[i]
            if ch in MUQ_ALPHABET: seq.append(ch)
            i+=1
    return seq

def muq_report(acc_lists,seg_words):
    """(matched letters, expected letters, heard letters). The refusal message prints these,
    so a file that opens on the wrong letters cannot pass quietly."""
    exp=_letters(seg_words[0])
    got=[c for t in acc_lists for c in _letters(t if isinstance(t,str) else ' '.join(t))]
    prev=[0]*(len(got)+1)
    for a in exp:
        cur=[0]
        for j,b in enumerate(got):
            cur.append(prev[j]+1 if a==b else max(prev[j+1],cur[j]))
        prev=cur
    return prev[-1],exp,got

def muq_score(block_words,seg_words):
    """Letter-level score. The reciter spells the letters out and the ASR may fuse or split
    the names, so word overlap is always zero here; compare the letter sequence instead."""
    exp=_letters(seg_words[0])
    got=[]
    for t in block_words: got+=_letters(t)
    if not exp: return 0.0
    # longest common subsequence over letters
    prev=[0]*(len(got)+1)
    for a in exp:
        cur=[0]
        for j,b in enumerate(got):
            cur.append(prev[j]+1 if a==b else max(prev[j+1],cur[j]))
        prev=cur
    return prev[-1]/len(exp)

def seg_score(acc_lists,seg_words):
    """One place where a segment is scored, so the DP and the refusal check cannot disagree.

    F1 over the two directions, not recall alone. Recall alone could only rise as a group
    grew, because a bigger group offers more candidate words, so the DP was rewarded for
    swallowing the next ayah: on part 11 it gave 5:1 five blocks instead of three and
    scored 0.519 while the file contained two ayat. Precision is what prices the extra
    blocks: their words are not in this ayah, so they cost."""
    flat=[w for t in acc_lists for w in t]
    if is_muq(seg_words): return muq_score(flat,seg_words)
    if not seg_words or not flat: return 0.0
    # Letters, not tokens. A merged or split word is the same letters ("بلهم" for بل هم,
    # "بيرق" for في رق), and a token-overlap score cannot see that: it read a correct two-block
    # ayah as 0.333 and a correct one-word ayah as 0.0. Letter F1 keeps the precision side
    # that stops the DP swallowing the next ayah, because the extra letters are not this
    # ayah's letters.
    from collections import Counter
    A=Counter(''.join(flat)); B=Counter(''.join(seg_words))
    na=sum(A.values()); nb=sum(B.values())
    if not na or not nb: return 0.0
    hit=sum(min(A[c],B[c]) for c in B)
    rec=hit/nb; prec=hit/na
    if rec+prec<=0: return 0.0
    return 2*rec*prec/(rec+prec)

def overlap_fuzzy(block_words,seg_words,thr=0.75):
    from collections import Counter
    c=Counter(block_words); used=Counter(); hit=0
    cand=list(c)
    for w in seg_words:
        if c[w]-used[w]>0: used[w]+=1; hit+=1; continue
        best=0.0; bw=None
        for v in cand:
            if c[v]-used[v]<=0: continue
            r=_sim(w,v)
            if r>best: best=r; bw=v
        if bw is not None and best>=thr: used[bw]+=1; hit+=1
    return hit
def _sim(x,y):
    if x==y: return 1.0
    return difflib.SequenceMatcher(None,x,y).ratio()

def letter_recall(heard_words, ref_words):
    """Fraction of the ayah's own letters that appear in order in the heard letters (LCS).
    A word-recall floor refuses good parts (تلك heard الك, نفسك heard النفسك); letters survive."""
    h=_letters(heard_words); r=_letters([w for w in ref_words if w])
    if not r: return 1.0
    n,m=len(h),len(r)
    if n*m>4_000_000:
        return 1.0
    prev=[0]*(m+1)
    for i in range(n):
        cur=[0]*(m+1)
        hi=h[i]
        for j in range(m):
            cur[j+1]=prev[j]+1 if hi==r[j] else max(prev[j+1],cur[j])
        prev=cur
    return prev[m]/m

def is_muq(ref):
    """Muqatta'at: the disjoint letters that open a surah. Whisper hears them as noise
    (طسم came back "واسيم ميم"), so they cannot be judged by coverage or by word matching."""
    refs=[w for w in ref if w]
    if not refs or len(refs)>5: return False
    joined=''.join(refs)
    if len(joined)>8: return False
    return all(ch in MUQ_ALPHABET for ch in joined)

_NORM=re.compile(r'[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]')
def _letters(words):
    t=''.join(words)
    # the dagger alif is a long alif, not a mark: resolve it before _NORM strips the marks, or the
    # comparison loses a letter the recogniser writes (فاصحاب heard, فاصحب in the reference)
    t=t.replace('\u0670','\u0627')
    t=_NORM.sub('',t).replace('\u0621','').replace('\u0649','\u064A')
    return t


def _same_word(a, b):
    """True when two reference words are the same word, allowing a leading conjunction و.

    056:010 is والسبقون السبقون: the same word twice, the first carrying the و. A string
    comparison finds nothing, and the joined pair can never appear in a transcript because
    the recogniser emits the repeated word once.
    """
    x=_letters(a); y=_letters(b)
    if x==y: return True
    if len(x)==len(y)+1 and x[0]=='و' and x[1:]==y: return True
    if len(y)==len(x)+1 and y[0]=='و' and y[1:]==x: return True
    return False

def _tail_match(heard_words, ref_words, window=4):
    """Letter-level, not word-level. Whisper mangles the boundary between two words: شيا امرا
    comes back as يجي اتشعي ان امرا, الكبر عتيا as الكبرعتي. Word matching calls those illegal and
    refuses a good part (5 of 108 boundaries on part 34); letters see the same phrase."""
    h=_letters(heard_words[-window:])
    r=_letters(ref_words)
    if not h or not r: return True
    n=len(r)
    seg=h[-max(n+4,6):]
    if r in seg: return True
    # The tail failure was NOT the head's length ceiling. r here is the letters of the last
    # TWO reference words joined, so the 2r/(w+r) cap only bit when that joined string was
    # three letters or fewer - 19 of 6,236 ayat - and a spill is still refused at that length.
    # The real defect was the word boundary: the recogniser splits one word across two tokens
    # (شيا امرا as يجي اتشعي ان امرا), so a fixed offset window missed it. Comparing the
    # reference against the best len(r)-letter window of the heard letters handles the split.
    if len(h)<=n:
        return difflib.SequenceMatcher(None,h,r).ratio()>=0.7
    return max(difflib.SequenceMatcher(None,h[i:i+n],r).ratio()
               for i in range(len(h)-n+1))>=0.7

_EDGE_MEMO={}
def edge_sim(heard_words, ref_words, which):
    """Memoized: the DP asks the same (words, reference, side) question many times over."""
    key=(tuple(heard_words or ()), tuple(ref_words or ()), which)
    v=_EDGE_MEMO.get(key)
    if v is None:
        v=_edge_sim_raw(heard_words, ref_words, which)
        _EDGE_MEMO[key]=v
    return v

def _edge_sim_raw(heard_words, ref_words, which):
    """Letter similarity between what was heard at a boundary and the words it should carry:
    the ayah's last two words for a tail, the next ayah's first word for a head."""
    refs=[w for w in ref_words if w]
    if not refs or not heard_words: return 1.0
    r=_letters(refs[-2:] if which=='tail' else refs[:1])
    h=_letters(heard_words)
    if not r or not h: return 1.0
    seg=h[-max(len(r)+4,6):] if which=='tail' else h[:max(len(r)+6,8)]
    if r in seg: return 1.0
    return difflib.SequenceMatcher(None,seg,r).ratio()

def legal_head(tokblock,ref):
    """A segment may begin only at a block whose ASR head carries the ayah's first word.
    wB's 003075 ended on بلى, which is 003076's first word."""
    refs=[w for w in ref if w]
    if not refs or is_muq(refs): return True
    if not tokblock: return False
    h=_letters(list(tokblock)[:4])
    r=_letters(refs[:1])
    if not h or not r: return True
    if r in h[:len(r)+6]: return True
    # Compare against a window of the reference's OWN length. The old window was
    # max(len(r)+6,8) letters, which caps the achievable ratio at 2r/(w+r): 0.50 for a
    # three-letter first word, 0.571 for four, 0.625 for five, 0.667 for six. Only a first
    # word of seven letters or more could reach 0.7 by ratio at all, so the other 5,872 of
    # the mushaf's 6,236 ayat depended entirely on the exact-substring test above, and a
    # one-letter spelling difference in the first word made the ayah illegal for the DP.
    # Part 61 refused with no legal assignment for exactly this: 056:005 وبست heard وبسه.
    # A window of exactly len(r) letters rejects a recogniser INSERTION inside the word: a
    # three-letter word heard with one extra letter scores 0.667 in a three-letter window and
    # 0.75 in a five-letter one, so removing the length ceiling introduced an insertion ceiling.
    # The defect is the window length, not the threshold: score the best window of n, n+1 and
    # n+2 letters. Bounded on purpose - a spill has to align a whole word the ayah does not
    # contain, and the score still has to clear 0.7.
    n=len(r)
    best=0.0
    for w in (n, n+1, n+2):
        if len(h)<=w:
            best=max(best,difflib.SequenceMatcher(None,h,r).ratio())
            break
        for i in range(len(h)-w+1):
            best=max(best,difflib.SequenceMatcher(None,h[i:i+w],r).ratio())
    return best>=0.7

def legal_end(tokblock,ref):
    """A segment may end only at a block whose ASR tail carries the ayah's own last words.
    wC's part 12 and wA's 002062 both let a join fall before a short tail phrase, which then
    landed in the next file."""
    refs=[w for w in ref if w]
    if not refs or is_muq(refs): return True
    if not tokblock: return False
    n=1 if len(refs)==1 else 2
    if n==2 and _same_word(refs[-1], refs[-2]):
        # The reference repeats its own last word, so the joined pair can never appear in a
        # transcript: the recogniser emits the repeated word once (056:010 والسبقون السبقون,
        # heard والسابقون). Compare against ONE occurrence. This fires only where the
        # reference repeats itself, so it cannot admit a spill - a spill's tail is a
        # different word, and the single-occurrence comparison still has to clear 0.7.
        n=1
    return _tail_match(list(tokblock)[-4:], refs[-n:])


def head_waiver(tokblock, ref):
    """A named exception for a head no window can confirm, and the conditions it may fire on.

    056:013 and 056:039 open on ثله, three letters. The recogniser writes تلت and نلت - the
    ث as ت, the ة as ت - and it does the same with two seconds of lead-in, so the reader
    cannot confirm those heads at any window. The waiver may fire only when all three hold:
      (a) the reference's first word is three letters or fewer, so the ratio ceiling at that
          length is 0.50 and no spelling difference can pass it;
      (b) every token after the first matches the ayah's tokens after the first, in order
          and completely (letter ratio >= 0.9) - the block is this ayah, not a fragment;
      (c) the block's own tail ends on the ayah's last words, i.e. legal_end passes.
    Returns None or a dict the row records verbatim. It is a waiver, not a clearance.
    """
    refs=[w for w in ref if w]
    if not refs or is_muq(refs): return None
    if not tokblock: return None
    r=_letters(refs[:1]); n=len(r)
    if n==0 or n>3: return None
    hw=list(tokblock)
    hb=_letters(hw[1:]); rb=_letters(refs[1:])
    if not rb: return None
    b=difflib.SequenceMatcher(None,hb,rb).ratio()
    if b<0.9: return None
    if not legal_end(tokblock, ref): return None
    return {'heard': hw[0], 'reference': refs[0], 'reference_letters': n,
            'ratio_ceiling': round(2.0*n/(max(n+6,8)+n),3), 'rest_ratio': round(b,3),
            'conditions': ('a: the opening word is three letters or fewer; b: every token '
                           'after the first matches the ayah in order and completely; '
                           'c: the block ends on the ayah own last words'),
            'does_not_require': ('the opening word to match: at three letters the ratio '
                                 'ceiling is 0.50, so a one-letter spelling difference can '
                                 'never pass and no window size fixes it'),
            'note': ('head waived: the opening word is three letters or fewer and the rest of '
                     'the ayah matches in order and completely')}

def unmatched_edges(tokens,segs):
    """Segments that have no block anywhere in the part that could legally begin or end them."""
    out=[]
    for i,seg in enumerate(segs):
        ref=seg[1]
        if not any(legal_head(t,ref) for t in tokens): out.append({'ayah':seg[0],'missing':'head'})
        elif not any(legal_end(t,ref) for t in tokens): out.append({'ayah':seg[0],'missing':'tail'})
    return out

def dp_assign(tokens,segs,maxgroup=6,allow_tail=False,legal=True,edge_floor=None,banned=None,
              widths=None,prefer_longest=False,waive=None):
    """Monotone DP: consecutive blocks -> consecutive segments, every segment non-empty.
    cost(segment i, blocks j..k) = 1 - overlap_ratio + SKIP*(k-j).
    Groups are capped at maxgroup blocks so a long ayah cannot swallow a whole surah."""
    B=len(tokens); M=len(segs)
    if B<M: return None
    # The cap on how many blocks one ayah may take is a function of the ayah's own length, not
    # a flat number. A flat 6 could not represent the 78-word opening of Al-Muzzammil at any
    # grid: 073020 needs 12 blocks at 0.45 s and the search was forbidden to reach them, so
    # coverage refused a cut that was right. ceil(words/8)+2 is tight where the ayah is short
    # (3 words -> 3 blocks) and loose where it is long (78 words -> 12).
    _mg=[max(2, -(-len([w for w in seg[1] if w])//8)+2) for seg in segs]
    INF=1e9
    best=[[INF]*B for _ in range(M)]; back=[[-1]*B for _ in range(M)]
    if legal:
        begl=[[legal_head(tokens[k],segs[i][1]) or
               (bool(waive) and i in waive and head_waiver(tokens[k],segs[i][1]) is not None)
               for k in range(B)] for i in range(M)]
        endl=[[legal_end(tokens[k],segs[i][1]) for k in range(B)] for i in range(M)]
    # Prefer the longest measured pause at a boundary, structurally. The text score ranks
    # segments; it does not choose the point between them. Five cases show what happens when it
    # does: 022004|005 placed a boundary 47.565 s from the ayah end on scores 0.436/0.863,
    # 022077|078 9.185 s late on 0.832/0.933, wA's cascades 16.70, 18.00, 16.23 and 10.31 s out,
    # and 6:73|74 chose 1.41 s of silence while 2.32 s sat 9.5 s away. In every one a longer
    # measured run sat in the same inter-ayah region. PAUSE_REF is the width at which a pause
    # stops being penalised; PAUSE_W prices each missing second against the score.
    PAUSE_REF=1.20
    PAUSE_W=1.0
    EDGE_COST=0.15
    # A bad edge must be worth moving a seam for, and must not be worth an ayah. At 1000 the
    # DP bought four-word edge windows with 48 s of the next ayah (wG part 37: ayah 4 took the
    # first three blocks of ayah 5 to make its tail window match). At maxgroup*SKIP*2 = 0.24 it
    # prefers a seam one or two blocks away and cannot justify swallowing a whole neighbour,
    # because that costs a segment score the 0.24 cannot cover. Coverage, not this number, is
    # what makes a misjoin impossible.
    EDGE_BIG=float(maxgroup)*SKIP*2
    def edge_pen(i,j,k):
        """A boundary that does not carry the ayah's own tail, or whose segment does not start on
        its first word, is discouraged rather than forbidden: a hard rule refused good parts, a
        penalty lets the DP prefer a boundary it can see is bad while still cutting when no better
        one exists (wC part 12: 8 of 9 misjoins under 0.45, the ninth reuses a tail word)."""
        pen=0.0
        if edge_sim(tokens[k][-4:],segs[i][1],'tail')<0.45: pen+=EDGE_COST
        if edge_sim(tokens[j][:4],segs[i][1],'head')<0.45: pen+=EDGE_COST
        return pen
    def cost(i,j,k):
        # Coverage is a wall, not a weight: an assignment whose transcript covers less than
        # the floor of the ayah's own letters is not a candidate at all. wJ's p52 traded three
        # blocks across 5|6 to buy one better seam at 6|7; every one of those assignments was
        # coverage-illegal, and coverage only caught it after the search had committed.
        if banned and (i,j,k) in banned: return INF
        pause_pen=0.0
        if prefer_longest and widths is not None and k < len(widths):
            pause_pen=PAUSE_W*max(0.0, PAUSE_REF-widths[k])
        # A boundary at a block that does not end the ayah is illegal, not merely expensive:
        # every one of wA's, wB's and wC's misjoins scored well and would have been chosen again.
        if legal and (not begl[i][j] or not endl[i][k]): return INF
        if edge_floor:
            # Lexicographic, not a constraint: each boundary under the floor costs more than any
            # score the DP could gain, so the count of bad edges is minimised first and the score
            # is optimised only among assignments that achieve that minimum. A part with three
            # unavoidable spelling artifacts keeps them and says 3; a part with eight real
            # misjoins moves them because alternatives exist. No part is ever refused.
            bad=0
            if edge_sim(tokens[k][-4:],segs[i][1],'tail')<edge_floor: bad+=1
            if edge_sim(tokens[j][:4],segs[i][1],'head')<edge_floor: bad+=1
            if bad: return (1.0-seg_score(tokens[j:k+1],segs[i][1])) + SKIP*(k-j) + EDGE_BIG*bad
        return (1.0-seg_score(tokens[j:k+1],segs[i][1])) + SKIP*(k-j) + edge_pen(i,j,k) + pause_pen
    for k in range(min(B,_mg[0])):
        best[0][k]=cost(0,0,k)
    for i in range(1,M):
        for j in range(B):
            if best[i-1][j]>=INF: continue
            for k in range(j+1,min(B,j+1+_mg[i])):
                c=best[i-1][j]+cost(i,j+1,k)
                if c<best[i][k]: best[i][k]=c; back[i][k]=j
    # With a slice, the part usually continues past the last ayah the slice owns, so the
    # DP must be allowed to leave the trailing blocks unassigned. Forced to consume them,
    # the last ayah swallowed the whole next surah (part 51: 037182 took 038:1-70).
    if allow_tail:
        k=min(range(B),key=lambda x:best[M-1][x])
    else:
        k=B-1
    if best[M-1][k]>=INF: return None
    groups=[]
    for i in range(M-1,0,-1):
        j=back[i][k]
        if j<0: return None
        groups.append((j+1,k)); k=j
    groups.append((0,k))
    groups.reverse()
    scores=[]
    for i,(j,k) in enumerate(groups):
        scores.append(seg_score(tokens[j:k+1],segs[i][1]))
    return groups,scores
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--part'); ap.add_argument('--ref')
    ap.add_argument('--surah',type=int,required=True)
    ap.add_argument('--t0',type=float,required=True); ap.add_argument('--t1',type=float,required=True)
    ap.add_argument('--out',required=True); ap.add_argument('--editions',default='128,64')
    ap.add_argument('--model',default='small'); ap.add_argument('--dry',action='store_true')
    a=ap.parse_args()
    if not a.part:
        if not a.ref: ap.error('give --part PATH or --ref REFNO')
        import fetchpart; a.part=fetchpart.fetch(a.ref); print('master',a.part)
    segs=segments_for(a.surah)
    blks,qr=segblocks.blocks(a.part,a.t0,a.t1)
    print(f'{len(segs)} segments, {len(blks)} blocks, {len(qr)} quiet runs >= 0.8 s')
    if len(blks)<len(segs):
        print('REFUSE: fewer blocks than ayahs'); json.dump({'refused':'blocks<ayahs','blocks':len(blks),'ayahs':len(segs)},open(os.path.join(a.out,'refuse.json'),'w')); return 2
    asr=asrblock.ASR(a.model)
    toks=[]
    for n,(s,e) in enumerate(blks):
        t,raw=asr.block(a.part,s,e)
        toks.append(t)
        print(f'  block {n+1}/{len(blks)} {s:.2f}-{e:.2f} ({e-s:.2f}s) {len(t)} words: {" ".join(t)[:70]}')
    r=dp_assign(toks,segs)
    if r is None:
        print('REFUSE: no monotone assignment'); json.dump({'refused':'no assignment'},open(os.path.join(a.out,'refuse.json'),'w')); return 2
    groups,scores=r
    def is_basmala(i):
        return a.surah not in (1,9) and i==0
    weak=[]
    for i in range(len(segs)):
        thr=0.5 if is_basmala(i) else MIN_SCORE
        nb=groups[i][1]-groups[i][0]+1
        if is_basmala(i):
            print(f'  basmala segment {segs[i][0]}: score {scores[i]:.3f}, {nb} block(s), threshold 0.5')
            if nb>2: weak.append((segs[i][0],'basmala spread over %d blocks'%nb))
        if is_muq(segs[i][1]):
            m,exp,got=muq_report(toks[groups[i][0]:groups[i][1]+1],segs[i][1])
            print("  muqatta'at %s: %d/%d letters matched, expected %s, heard %s over %d block(s)"%(
                segs[i][0],m,len(exp),' '.join(exp),' '.join(got),nb))
            if m<len(exp): weak.append((segs[i][0],'muq letters %d/%d'%(m,len(exp))))
            continue
        if scores[i]<thr: weak.append((segs[i][0],round(scores[i],3)))
    print('scores min',round(min(scores),3),'weak',weak)
    if weak:
        print('REFUSE: weak segment scores',weak)
        json.dump({'refused':'weak scores','weak':weak},open(os.path.join(a.out,'refuse.json'),'w'),ensure_ascii=False); return 2
    bounds=[a.t0]
    for i in range(len(groups)-1):
        last_end=blks[groups[i][1]][1]; next_start=blks[groups[i+1][0]][0]
        p=joincut.pick(a.part,(last_end+next_start)/2,gap=(last_end,next_start))
        print(f'  join {segs[i][0]}|{segs[i+1][0]} hint {hint:.2f} -> {"mid %.3f run %.2f-%.2f %.2fs"%(p["mid"],p["start"],p["end"],p["dur"]) if p else "NO RUN"}')
        if not p:
            print('REFUSE: no measured quiet run at a join'); return 2
        bounds.append(p['mid'])
    bounds.append(a.t1)
    rows=[]
    for i,(name,_) in enumerate(segs):
        s,e=bounds[i],bounds[i+1]
        row={'file':name+'.mp3','start_s':round(s,3),'end_s':round(e,3),'plan_span':round(e*44100)-round(s*44100),'score':round(scores[i],3),'blocks':list(groups[i])}
        for ed,br in [x.split(':') for x in a.editions.split(',')]:
            if a.dry: continue
            os.makedirs(os.path.join(a.out,ed),exist_ok=True)
            out=os.path.join(a.out,ed,name+'.mp3')
            subprocess.run(['ffmpeg','-v','error','-i',a.part,'-ss',f'{s:.3f}','-t',f'{e-s:.3f}','-ar','44100','-ac','2','-c:a','libmp3lame','-b:a',br,out,'-y'],check=False)
            p=subprocess.run(['ffprobe','-v','error','-select_streams','a:0','-show_entries','stream=sample_rate,channels,bit_rate','-show_entries','format=duration','-of','json',out],capture_output=True,text=True)
            j=json.loads(p.stdout); st=j['streams'][0]; dur=float(j['format']['duration'])
            row[ed]={'sr':st['sample_rate'],'ch':st['channels'],'br':st['bit_rate'],'samples':round(dur*44100),'delta':round(dur*44100)-row['plan_span'],'bytes':os.path.getsize(out)}
        rows.append(row)
    json.dump(rows,open(os.path.join(a.out,f'spans_{a.surah:03d}.json'),'w'),ensure_ascii=False,indent=1)
    for r_ in rows: print(r_['file'],r_['start_s'],r_['end_s'],r_['plan_span'],r_.get('128',{}).get('delta'),r_.get('64',{}).get('delta'))
    return 0
if __name__=='__main__': sys.exit(main())
