import sys, glob, os
import numpy as np
import soundfile as sf

SR = 44100
def win_db(x, t0, t1):
    mono = x.mean(axis=1) if x.ndim == 2 else x
    a, b = int(t0*SR), int(t1*SR)
    seg = mono[a:b].astype(np.float64)
    return float(20*np.log10(np.sqrt(np.mean(seg**2))+1e-12))

base = 'projects/amazon_dawn_ambience/stems/components'
files = sorted(glob.glob(os.path.join(base, '*.wav')))
print('components:', len(files))
# per-component 0.5s windows 41-47s, and diff between windows straddling 43.5
for f in files:
    x, sr = sf.read(f)
    name = os.path.basename(f)[:44]
    vals = [win_db(x, 41.0+0.5*i, 41.5+0.5*i) for i in range(12)]
    print(name, ' '.join(f'{v:6.1f}' for v in vals))

print()
x, sr = sf.read('projects/amazon_dawn_ambience/out/_draft_amazon_dawn_ambience.wav')
t = 39.9128
i = int(t*SR)
mono = x.mean(axis=1)
print('click ctx mono:', [f'{v:.4f}' for v in mono[i-6:i+10]])
print('L:', [f'{v:.4f}' for v in x[i-6:i+10,0]])
print('R:', [f'{v:.4f}' for v in x[i-6:i+10,1]])
print('max jump near click (1s window):')
seg = mono[int((t-1)*SR):int((t+1)*SR)]
j = np.argmax(np.abs(np.diff(seg)))
print('  t=', t-1+j/SR, 'jump=', float(np.max(np.abs(np.diff(seg)))))
# check stems at that time
for p in ['projects/amazon_dawn_ambience/stems/amazon_dawn.wav',
          'projects/amazon_dawn_ambience/stems/ethereal_voices.wav']:
    y, _ = sf.read(p)
    m = y.mean(axis=1)
    seg2 = m[int((t-0.05)*SR):int((t+0.05)*SR)]
    print(p.split('/')[-1], 'peak 39.86-39.96s:', float(np.max(np.abs(seg2))),
          'maxdiff:', float(np.max(np.abs(np.diff(seg2)))))
