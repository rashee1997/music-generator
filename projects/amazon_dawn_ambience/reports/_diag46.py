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

# gate logic on the REAL stem (quality_gate ambient_bed): 0.5s RMS, median-clamped +2dB, limit 3.8 + 0.5*slope
stem, _ = sf.read('projects/amazon_dawn_ambience/stems/amazon_dawn.wav')
w = windows(stem)
med = np.median(w)
clamped = np.minimum(w, med + 2.0)
jumps = np.abs(np.diff(clamped))
worst = np.argsort(jumps)[-8:][::-1]
print(f'stem median {med:.2f} dB, worst clamped jumps:')
for i in worst:
    print(f'  {i*0.5:.1f}->{(i+1)*0.5:.1f}s  raw {w[i]:.2f} -> {w[i+1]:.2f}  clampedjump {jumps[i]:.2f} dB')

print('\n--- 44-49 s per component (0.5 s windows, which layers drop) ---')
for p in sorted(glob.glob('projects/amazon_dawn_ambience/stems/components/*.wav')):
    y, _ = sf.read(p)
    ww = windows(y)
    if len(ww) < 100:
        continue
    name = os.path.basename(p).replace('amazon_dawn__', '').replace('.wav', '')
    seg = ww[88:100]
    print(f'{name:16s} ' + ' '.join(f'{v:6.1f}' for v in seg) + f'   range {seg.max()-seg.min():.1f} dB')

print('\n--- click hunt on draft master ---')
d, _ = sf.read('projects/amazon_dawn_ambience/out/_draft_amazon_dawn_ambience.wav')
mono = d.mean(axis=1)
diff = np.abs(np.diff(mono))
for i in np.argsort(diff)[-10:][::-1]:
    print(f'  t={i/SR:7.3f}s jump={diff[i]:.4f}  val {mono[i]:.3f}->{mono[i+1]:.3f}')
