import numpy as np, subprocess, sys
SR=16000
def load(p):
    r=subprocess.run(['ffmpeg','-v','error','-i',p,'-ac','1','-ar',str(SR),'-f','f32le','-'],capture_output=True)
    assert r.returncode==0, r.stderr[:300]
    return np.frombuffer(r.stdout,dtype=np.float32).astype(np.float64)
def runs(x,thr=1e-4,minlen=0.050):
    hop=int(0.001*SR)
    n=len(x)//hop
    f=x[:n*hop].reshape(n,hop)
    rms=np.sqrt((f**2).mean(axis=1))
    q=rms<thr
    out=[];s=None
    for i,v in enumerate(q):
        if v and s is None: s=i
        if not v and s is not None:
            out.append((s,i)); s=None
    if s is not None: out.append((s,n))
    return [(a*hop/SR,b*hop/SR,float(rms[a:b].max()) if b>a else 0.0) for a,b in out if (b-a)*hop/SR>=minlen], rms
if __name__=='__main__':
    x=load(sys.argv[1]); thr=float(sys.argv[2]) if len(sys.argv)>2 else 1e-4
    R,rms=runs(x,thr)
    print('dur %.4f samples %d'%(len(x)/SR,len(x)))
    print('global rms %.6f peak %.4f'%(np.sqrt((x**2).mean()),np.abs(x).max()))
    print('silences (thr %g):'%thr)
    for a,b,m in R: print('  %8.3f - %8.3f  dur %6.3f  maxrms_in_run %.8f'%(a,b,b-a,m))
    prev=0.0
    print('speech segments:')
    for a,b,m in R:
        if a-prev>0.02: print('  %8.3f - %8.3f  dur %6.3f'%(prev,a,a-prev))
        prev=b
    if len(x)/SR-prev>0.02: print('  %8.3f - %8.3f  dur %6.3f'%(prev,len(x)/SR,len(x)/SR-prev))
