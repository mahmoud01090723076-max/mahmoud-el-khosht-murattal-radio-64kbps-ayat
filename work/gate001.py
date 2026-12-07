#!/usr/bin/env python3
"""gate001.py [--root DIR] - the الفاتحة gate, with exit codes.

  0  pass
 10  source gate: the master is not the file the server declared (bytes, Content-Length, frame alignment, duration)
 20  seam gate: a boundary is not one shared point (delta > 5 ms between one file's end and the next file's start)
 30  closure gate: a file ends while audio is still sounding (no measured tail silence)
 40  editions gate: the 64 kbps edition does not match the 128 kbps edition to the sample

Every check prints what it measured. Each is demonstrated to fail on a broken input before it is
trusted on a good one; see work/negative_controls.txt.
"""
import json, os, subprocess, sys
import numpy as np
sys.path.insert(0,'work'); sys.path.insert(0,'work/tools')
from env import load, runs, SR
from spans import measure, measure_full

ROOT=os.environ.get('SPANROOT') or os.path.abspath('.')
MIN_TAIL=0.20          # s of measured silence at the end of every file
TAIL_THR=0.005         # -46 dB
SEAM_TOL=220           # samples at 44.1 kHz = 5 ms

def probe(p):
    r=subprocess.run(['ffprobe','-v','error','-show_entries','format=duration,size','-of','json',p],capture_output=True,text=True)
    j=json.loads(r.stdout); return float(j['format']['duration']), int(j['format']['size'])

def frames(path):
    b=open(path,'rb').read(); i=0
    if b[:3]==b'ID3':
        sz=(b[6]<<21)|(b[7]<<14)|(b[8]<<7)|b[9]; i=sz+10
    BR=[0,32,40,48,56,64,80,96,112,128,160,192,224,256,320]; SRR=[44100,48000,32000]
    n=0
    while i+4<=len(b):
        if b[i]!=0xFF or (b[i+1]&0xE0)!=0xE0: break
        br=BR[b[i+2]>>4]; sr=SRR[(b[i+2]>>2)&3]; pad=(b[i+2]>>1)&1
        if br==0 or sr==0: break
        i+=int(144*br*1000/sr)+pad; n+=1
    return n, len(b)-i

def main():
    table=json.load(open(os.path.join(ROOT,'work','spans_001.json')))
    src=table['source']; rows=table['files']
    fails=[]
    # ---- 10 source gate
    p=os.path.join(ROOT,'src','fatiha_full.mp3')
    d,b=probe(p); n,left=frames(p)
    ok_bytes = (b==src['content_length']==src['range_total'])
    ok_dur = abs(d-src['decoded_s'])<=0.05
    ok_frames = (left==0)
    print('SOURCE bytes %d declared %d range-total %d -> %s | decoded %.3f s vs %.3f -> %s | frames %d leftover %d -> %s'
          %(b,src['content_length'],src['range_total'],ok_bytes,d,src['decoded_s'],ok_dur,n,left,ok_frames))
    if not (ok_bytes and ok_dur and ok_frames): fails.append(10)
    # ---- 20 seam gate
    master=load(p); cursor=None; meas={}
    for r in rows:
        q=os.path.join(ROOT,'128',r['file']+'.mp3')
        if not os.path.exists(q): continue
        x=load(q)
        m=measure_full(x,master) if cursor is None else measure(x,master,cursor)
        m['end_s']=m['start_s']+len(x)/SR; meas[r['file']]=m; cursor=m['end_s']
    names=[r['file'] for r in rows if r['file'] in meas]
    worst=0
    for a,b_ in zip(names,names[1:]):
        delta=round((meas[b_]['start_s']-meas[a]['end_s'])*44100)
        worst=max(worst,abs(delta))
        print('SEAM %s|%s delta %d samples'%(a,b_,delta))
        if abs(delta)>SEAM_TOL: fails.append(20)
    print('SEAM worst |delta| %d samples (tolerance %d)'%(worst,SEAM_TOL))
    # ---- 30 closure gate
    for r in rows:
        q=os.path.join(ROOT,'128',r['file']+'.mp3')
        if not os.path.exists(q): continue
        x=load(q); R,_=runs(x,TAIL_THR,0.010)
        tail=R[-1] if R and abs(R[-1][1]-len(x)/SR)<0.02 else (len(x)/SR,len(x)/SR,0.0)
        t=round(tail[1]-tail[0],3)
        floor=round(float(np.sqrt((x[-int(0.2*SR):]**2).mean())),5)
        ok = t>=MIN_TAIL and floor<=TAIL_THR
        print('CLOSURE %s tail silence %.3f s, last-200ms rms %.5f -> %s'%(r['file'],t,floor,'pass' if ok else 'FAIL'))
        if not ok: fails.append(30)
    # ---- 40 editions gate
    for r in rows:
        a=os.path.join(ROOT,'128',r['file']+'.mp3'); c=os.path.join(ROOT,'64',r['file']+'.mp3')
        if not (os.path.exists(a) and os.path.exists(c)): continue
        da,_=probe(a); dc,_=probe(c)
        ok = round(da*44100)==round(dc*44100)
        print('EDITIONS %s 128 %.4f s (%d samples) 64 %.4f s (%d samples) -> %s'%(r['file'],da,round(da*44100),dc,round(dc*44100),'pass' if ok else 'FAIL'))
        if not ok: fails.append(40)
    if fails:
        print('GATE FAIL', sorted(set(fails))); return min(fails)
    print('GATE PASS 0'); return 0

if __name__=='__main__':
    sys.exit(main())
