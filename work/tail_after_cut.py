import json, sys, subprocess
import numpy as np
SR = 16000
def load(p):
    r = subprocess.run(['ffmpeg','-v','error','-i',p,'-ac','1','-ar',str(SR),'-f','f32le','-'], capture_output=True)
    assert r.returncode == 0, r.stderr[:300]
    return np.frombuffer(r.stdout, dtype=np.float32).astype(np.float64)
s = sys.argv[1]
x = load('work/master_%s_44100.wav' % s)
d = json.load(open('work/bounds_%s.json' % s))
out = []
for r in d['rows']:
    cut = r['cut_s']; i0 = int(round(cut*SR))
    w50 = x[i0:i0+int(0.050*SR)]
    w200 = x[i0:i0+int(0.200*SR)]
    n = (len(w200)//16)*16
    fr = w200[:n].reshape(-1,16)
    fr_rms = np.sqrt((fr**2).mean(axis=1))
    out.append({'surah': s, 'boundary': r['boundary'], 'cut_s': cut,
                'rms_50ms': float(np.sqrt((w50**2).mean())) if len(w50) else None,
                'rms_200ms': float(np.sqrt((w200**2).mean())) if len(w200) else None,
                'max_frame_rms_200ms': float(fr_rms.max()) if len(fr_rms) else None,
                'peak_200ms': float(np.abs(w200).max()) if len(w200) else None,
                'samples_available_200ms': len(w200)})
json.dump(out, open('work/tail_%s.json' % s, 'w'), indent=1)
print('%s rows %d | rms50 == 0 at 6dp: %d | worst rms50 %.6f | worst max_frame_rms_200ms %.6f | worst peak200 %.6f'
      % (s, len(out), sum(1 for o in out if round(o['rms_50ms'],6) == 0.0),
         max(o['rms_50ms'] for o in out), max(o['max_frame_rms_200ms'] for o in out),
         max(o['peak_200ms'] for o in out)))
