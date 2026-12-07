import json, os, sys
import numpy as np
sys.path.insert(0,'work'); sys.path.insert(0,'work/tools')
from spans import load16k, measure, measure_full, SR, sha12
from env import runs

ROOT=os.path.abspath('.')
plan=json.load(open('work/plan001.json'))
names=[r['file'][:-4] for r in plan['rows']]
master=load16k(os.path.join(ROOT,'src','fatiha_full.mp3'))
out={}
for ed in ('128','64'):
    y=master
    res={}; cursor=None
    for n in names:
        p=os.path.join(ROOT,ed,n+'.mp3')
        x=load16k(p)
        m=measure_full(x,y) if cursor is None else measure(x,y,cursor)
        m['dur_s']=round(len(x)/SR,3)
        m['start_s']=round(m['start_s'],3)
        m['end_s']=round(m['start_s']+len(x)/SR,3)
        m['sha1_12']=sha12(p); m['file']=n; m['bytes']=os.path.getsize(p)
        R,_=runs(x,0.003,0.010)
        head=R[0] if R and R[0][0]<0.001 else (0.0,0.0,0.0)
        tail=R[-1] if R and abs(R[-1][1]-len(x)/SR)<0.02 else (len(x)/SR,len(x)/SR,0.0)
        m['head_silence_s']=round(head[1]-head[0],3)
        m['tail_silence_s']=round(tail[1]-tail[0],3)
        m['peak']=round(float(np.abs(x).max()),4)
        m['rms']=round(float(np.sqrt((x**2).mean())),5)
        res[n]=m; cursor=m['end_s']
        print('%s %s start %8.3f end %8.3f dur %7.3f cc %.4f ratio %s head_sil %.3f tail_sil %.3f'%(
            ed,n,m['start_s'],m['end_s'],m['dur_s'],m['cc'],m['peak_ratio'],m['head_silence_s'],m['tail_silence_s']),flush=True)
    seams=[]
    for a,b in zip(names,names[1:]):
        d=round((res[b]['start_s']-res[a]['end_s'])*44100)
        seams.append({'seam':'%s|%s'%(a,b),'end_prev_s':res[a]['end_s'],'start_next_s':res[b]['start_s'],'delta_samples':d})
        print('seam %s|%s delta %d samples'%(a,b,d))
    out[ed]={'files':res,'seams':seams}
json.dump(out,open('work/verify001.json','w'),ensure_ascii=False,indent=1)
