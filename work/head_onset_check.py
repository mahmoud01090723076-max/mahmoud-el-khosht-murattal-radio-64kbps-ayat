#!/usr/bin/env python3
"""head_onset_check.py 001,002,... -- where does a published file actually start sounding?

The exposure this checks: a cut made by seeking on the input side of a compressed source can bake a
short stretch of decoder garbage into the head of a file, and such a file can still have every token,
the right duration and a clean seam. The test does not need the part map: find the first sample above a
small threshold in the published file, find the same instant in the master at the row's start_s, and
compare the two onsets. A garbage head puts the published onset at 0 s or at an unrelated place.

Run 8 Dec 2026 over 001 of every surah with a record: 93 checked, 92 within 5 ms, worst 5.9 ms (081,
a soft onset and about a quarter of an mp3 frame). Covers surah-level heads; a part boundary that falls
inside a surah is not covered here because the part map is not in this tree.
"""
import json,os,subprocess,sys
import numpy as np
SR=16000; THR=3e-4
def dec(p,ss,t=1.50):
    a=['ffmpeg','-v','error','-i',p]+(['-ss','%.3f'%ss] if ss is not None else [])+['-t','%.3f'%t,'-ac','1','-ar',str(SR),'-f','f32le','-']
    return np.frombuffer(subprocess.run(a,capture_output=True).stdout,dtype=np.float32).astype(np.float64)
def onset(x):
    i=np.argmax(np.abs(x)>THR) if (np.abs(x)>THR).any() else -1
    return None if i<0 else i/SR
res=[]
for s in [x.strip().zfill(3) for x in sys.argv[1].split(',')]:
    f='work/spans_%s.json'%s
    if not os.path.exists(f): continue
    sp=json.load(open(f,encoding='utf-8'))
    row=[r for r in sp['files'] if str(r['file']).endswith('001')][0]
    st=row.get('start_s'); m='/home/sandbox/work/khosht/src/surah_%s.mp3'%s
    if st is None or not os.path.exists(m) or not os.path.exists('%s001.mp3'%s): continue
    x=dec('%s001.mp3'%s,None); y=dec(m,st)
    ox,oy=onset(x),onset(y)
    res.append((s,ox,oy,None if (ox is None or oy is None) else round(ox-oy,4)))
ok=[r for r in res if r[3] is not None and abs(r[3])<=0.005]
print('checked %d; onset within 5 ms: %d'%(len(res),len(ok)))
for r in res:
    if r[3] is None or abs(r[3])>0.005: print('  DIFF',r)
print('worst',max((abs(r[3]) for r in res if r[3] is not None),default=None))
