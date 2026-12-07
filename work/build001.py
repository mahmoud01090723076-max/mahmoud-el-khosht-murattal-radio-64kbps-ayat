import json, os, subprocess, sys, hashlib
import numpy as np
sys.path.insert(0,'work')
from env import load, runs, SR

ROOT=os.path.abspath('.')
SRC=os.path.join(ROOT,'src','fatiha_full.mp3')
THR=0.003; MINLEN=0.30

x=load(SRC)
R,_=runs(x,THR,MINLEN)
# pauses with their neighbours; label by the speech segment that follows
labels=['head','istihadha|basmala','1|2','2|3','3|4','4|5','5|6','6|7','7|closing','tail']
assert len(R)==10, (len(R),R)
pauses={}
for lab,(a,b,m) in zip(labels,R):
    pauses[lab]={'start_s':round(a,3),'end_s':round(b,3),'dur_s':round(b-a,3),'max_rms_in_run':round(m,8),
                 'mid_s':round((a+b)/2,3)}
B=[0.0]
for lab in ['1|2','2|3','3|4','4|5','5|6','6|7','7|closing']:
    B.append(pauses[lab]['mid_s'])
names=['001001','001002','001003','001004','001005','001006','001007']
plan=[(names[i],B[i],B[i+1]) for i in range(7)]
print('cut plan:')
for n,s,e in plan: print('  %s %8.3f -> %8.3f  (%.3f s)'%(n,s,e,e-s))

# master PCM 44.1k stereo
wav=os.path.join(ROOT,'work','master_44100.wav')
if not os.path.exists(wav):
    r=subprocess.run(['ffmpeg','-v','error','-i',SRC,'-ar','44100','-ac','2','-c:a','pcm_s16le',wav,'-y'],capture_output=True,text=True)
    assert r.returncode==0, r.stderr[-500:]
def dur(p):
    r=subprocess.run(['ffprobe','-v','error','-show_entries','format=duration','-of','default=nw=1:nk=1',p],capture_output=True,text=True)
    return float(r.stdout.strip())
md=dur(wav); print('master_44100.wav %.4f s (source %.4f)'%(md, len(x)/SR))
assert abs(md-len(x)/SR)<0.1

rows=[]
for ed,br in (('128','128k'),('64','64k')):
    os.makedirs(os.path.join(ROOT,ed),exist_ok=True)
for i,(n,s,e) in enumerate(plan):
    out128=os.path.join(ROOT,'128',n+'.mp3')
    if not os.path.exists(out128):
        r=subprocess.run(['ffmpeg','-v','error','-i',wav,'-ss',f'{s:.3f}','-t',f'{e-s:.3f}',
                          '-ar','44100','-ac','2','-c:a','libmp3lame','-b:a','128k',out128,'-y'],capture_output=True,text=True)
        assert r.returncode==0, r.stderr[-500:]
    out64=os.path.join(ROOT,'64',n+'.mp3')
    if not os.path.exists(out64):
        # the owner's ruling: 64k is built from the 128k cut, so it inherits whatever 128 carries
        r=subprocess.run(['ffmpeg','-v','error','-i',out128,'-ar','44100','-ac','2','-c:a','libmp3lame','-b:a','64k',out64,'-y'],capture_output=True,text=True)
        assert r.returncode==0, r.stderr[-500:]
    row={'file':n+'.mp3','start_s':round(s,3),'end_s':round(e,3),'plan_span':round(e*44100)-round(s*44100)}
    for ed in ('128','64'):
        p=os.path.join(ROOT,ed,n+'.mp3')
        pr=subprocess.run(['ffprobe','-v','error','-select_streams','a:0','-show_entries','stream=sample_rate,channels,bit_rate',
                           '-show_entries','format=duration','-of','json',p],capture_output=True,text=True)
        j=json.loads(pr.stdout); st=j['streams'][0]; d=float(j['format']['duration'])
        row[ed]={'sr':int(st['sample_rate']),'ch':int(st['channels']),'br':int(st['bit_rate']),
                 'dur_s':round(d,4),'samples':round(d*44100),'delta_samples':round(d*44100)-row['plan_span'],
                 'bytes':os.path.getsize(p),'sha1_12':hashlib.sha1(open(p,'rb').read()).hexdigest()[:12]}
    rows.append(row)
json.dump({'pauses':pauses,'rows':rows},open('work/plan001.json','w'),ensure_ascii=False,indent=1)
for r in rows: print('%s %s dur128 %.4f dur64 %.4f delta %d'%(r['file'],r['start_s'],r['128']['dur_s'],r['64']['dur_s'],r['128']['delta_samples']))
