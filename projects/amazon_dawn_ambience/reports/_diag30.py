import glob, os
import numpy as np
import soundfile as sf

SR = 44100
WIN = int(0.5 * SR)

def db(x):
    return 20.0 * np.log10(np.sqrt(np.mean(x.astype(np.float64) ** 2)) + 1e-12)

def windows(x):
    m = x.mean(axis=1) if x.ndim == 2 else x
    return np.array([db(m[i*WIN:(i+1)*WIN]) for i in range(len(m)//WIN)])

print('component 0.5s windows 26-34s (idx 52-68): which layers move at 29.5-30.5')
tot = np.zeros(16)
for p in sorted(glob.glob('projects/amazon_dawn_ambience/stems/components/*.wav')):
    y, _ = sf.read(p)
    ww = windows(y)
    if len(ww) < 70:
        continue
    name = os.path.basename(p).replace('amazon_dawn__', '').replace('.wav', '')
    seg = ww[52:68]
    tot += 10 ** (seg / 10.0)
    print(f'{name:16s} ' + ' '.join(f'{v:6.1f}' for v in seg))
print('POWER-SUM ' + ' '.join(f'{10*np.log10(v):6.1f}' for v in tot))
print('times     ' + ' '.join(f'{26+0.5*i:6.1f}' for i in range(16)))
