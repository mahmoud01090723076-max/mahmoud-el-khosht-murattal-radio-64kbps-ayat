import json, os, sys
import numpy as np
sys.path.insert(0,'work')
from env import load, runs
plan=json.load(open('work/plan001.json'))
rows=plan['rows']
out={'source_pauses':plan['pauses'],'files':[]}
print('%-8s %8s %8s %7s | %s'%('file','start','end','dur','head/tail silence 128 (-46dB) | head/tail 64'))
for r in rows:
    n=r['file'][:-4]
    rec={'file':n,'start_s':r['start_s'],'end_s':r['end_s'],'dur_s':r['128']['dur_s']}
    for ed in ('128','64'):
        x=load(os.path.join(ed,n+'.mp3')); R,_=runs(x,0.005,0.010)
        h=R[0] if R and R[0][0]<0.001 else (0,0,0)
        t=R[-1] if R and abs(R[-1][1]-len(x)/16000)<0.02 else (0,0,0)
        rec[ed]={'head_silence_s':round(h[1]-h[0],3),'tail_silence_s':round(t[1]-t[0],3),
                 'head_floor_rms':round(h[2],6),'tail_floor_rms':round(t[2],6)}
    out['files'].append(rec)
    print('%-8s %8.3f %8.3f %7.3f | head %.3f tail %.3f | head %.3f tail %.3f'%(
        n,rec['start_s'],rec['end_s'],rec['dur_s'],
        rec['128']['head_silence_s'],rec['128']['tail_silence_s'],
        rec['64']['head_silence_s'],rec['64']['tail_silence_s']))
print()
print('source pauses (1 ms frames, -50 dB, min 0.30 s):')
for k,v in plan['pauses'].items():
    print('  %-16s %8.3f - %8.3f  dur %6.3f  mid %8.3f  floor %.6f'%(k,v['start_s'],v['end_s'],v['dur_s'],v['mid_s'],v['max_rms_in_run']))
json.dump(out,open('work/summary001.json','w'),ensure_ascii=False,indent=1)
