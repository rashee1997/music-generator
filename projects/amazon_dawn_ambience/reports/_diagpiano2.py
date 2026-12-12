import numpy as np
try:
    import soundfile as sf
    x, sr = sf.read('projects/amazon_dawn_ambience/stems/woody_piano.wav')
except Exception as e:
    print('sf fail', e)
    import wave
    raise
print(x.shape, sr, x.dtype)
mono = x.mean(axis=1) if x.ndim > 1 else x
def lvl(a,b):
    s=mono[int(a*sr):int(b*sr)]
    rms=np.sqrt(np.mean(s*s)) if len(s) else 0
    return 20*np.log10(rms+1e-12)
notes=[(6,12),(18,24),(29,36),(41,48),(52,58)]
secs=[('first_light',0,15),('chorus_rises',15,35),('full_dawn',35,50),('morning_settles',50,60)]
for a,b in notes:
    seg=mono[int(a*sr):int(b*sr)]
    print(f'note {a}-{b}: 0.5s={lvl(a,a+0.5):.1f} 1s={lvl(a,min(b,a+1)):.1f} 2s={lvl(a,min(b,a+2)):.1f} peak={np.max(np.abs(seg)):.4f}')
for name,a,b in secs:
    lv=[]
    for na,nb in notes:
        aa,bb=max(na,a),min(nb,b)
        if bb>aa: lv.append((aa,bb,round(lvl(aa,min(bb,aa+0.5)),1)))
    print(name, lv)
peak=float(np.max(np.abs(mono)))
print('global peak', peak)
for a,b in notes:
    seg=np.abs(mono[int(a*sr):int(b*sr)])
    idx=np.where(seg> peak*10**(-60/20))[0]
    print(f'note {a}: last>-60dBrel at {a+idx[-1]/sr:.2f}' if len(idx) else f'note {a}: none')
