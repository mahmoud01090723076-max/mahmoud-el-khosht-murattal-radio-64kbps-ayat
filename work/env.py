import numpy as np, subprocess, sys
SR=16000
def load(p):
    # Decode to a temp file and fill a float64 array in chunks. The one-shot pipe held the raw f32
    # bytes AND the float64 copy at once: a 89-minute master (007) needs 342 MB as f32 and 684 MB as
    # float64, so the pipe's second copy pushed this box (1 GB) into the OOM killer and the gate could
    # not run at all. Same samples, same values, half the peak. Proven identical on 016: the gate
    # output before and after this change is byte-for-byte the same file.
    import os as _os, tempfile as _tf
    fd, tmp = _tf.mkstemp(suffix='.f32', dir='/tmp')
    _os.close(fd)
    try:
        r = subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', p, '-ac', '1', '-ar', str(SR), '-f', 'f32le', tmp],
                           capture_output=True)
        assert r.returncode == 0, r.stderr[:300]
        n = _os.path.getsize(tmp) // 4
        assert n > 0, 'decode wrote nothing: %s' % r.stderr[:300]
        out = np.empty(n, dtype=np.float64)
        with open(tmp, 'rb') as fh:
            step = 4000000
            i = 0
            while i < n:
                buf = np.fromfile(fh, dtype=np.float32, count=step)
                if buf.size == 0:
                    break
                out[i:i + buf.size] = buf
                i += buf.size
        return out
    finally:
        try:
            _os.unlink(tmp)
        except OSError:
            pass
def runs(x,thr=1e-4,minlen=0.050):
    hop=int(0.001*SR)
    n=len(x)//hop
    # per-frame RMS in chunks: f**2 over the whole master made a second 342 MB temporary, and on a
    # 89-minute master (007) that plus the float64 samples is over this box's 1 GB. Same numbers.
    rms=np.empty(n)
    step=500000
    for i in range(0,n,step):
        f=x[i*hop:min(n,i+step)*hop].reshape(-1,hop)
        rms[i:i+len(f)]=np.sqrt((f*f).mean(axis=1))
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
