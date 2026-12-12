import numpy as np, soundfile as sf
info = sf.info('projects/amazon_dawn_ambience/stems/woody_piano.wav')
print(info)
x, sr = sf.read('projects/amazon_dawn_ambience/stems/woody_piano.wav', always_2d=True)
print('shape', x.shape, 'sr', sr, 'dur', x.shape[0]/sr)
for c in range(x.shape[1]):
    s = x[:4000, c]
    print('ch', c, 'first4000 max', np.max(np.abs(s)), 'rmsdb', 20*np.log10(np.sqrt(np.mean(s*s))+1e-12))
# 0.5s blocks mono-energy (sum squares, not mean cancel)
blk = int(0.5*sr)
n = x.shape[0]//blk
for i in range(n):
    seg = x[i*blk:(i+1)*blk]
    rms = np.sqrt(np.mean(seg*seg))
    db = 20*np.log10(rms+1e-12)
    pk = np.max(np.abs(seg))
    if db > -80 or i % 10 == 0:
        print(f'{i*0.5:5.1f}s rms {db:7.1f} dB peak {pk:.4f}')
