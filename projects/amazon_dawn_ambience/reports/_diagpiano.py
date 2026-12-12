import numpy as np, wave, contextlib
p='projects/amazon_dawn_ambience/stems/woody_piano.wav'
with contextlib.closing(wave.open(p)) as w:
    sr=w.getframerate(); n=w.getnframes(); ch=w.getnchannels(); sw=w.getsampwidth()
    raw=w.readframes(n)
print(sr,n,ch,sw)
if sw==2:
    x=np.frombuffer(raw,dtype=np.int16).astype(float)/32768
elif sw==4:
    x=np.frombuffer(raw,dtype=np.int32).astype(float)/2147483648
else:
    x=np.frombuffer(raw,dtype=np.uint8).astype(float)
x=x.reshape(-1,ch)
mono=x.mean(axis=1)
def lvl(a,b):
    s=mono[int(a*sr):int(b*sr)]
    if len(s)==0: return float('nan')
    rms=np.sqrt(np.mean(s*s))
    return 20*np.log10(rms+1e-12)
notes=[(6,12),(18,24),(29,36),(41,48),(52,58)]
secs=[('first_light',0,15),('chorus_rises',15,35),('full_dawn',35,50),('morning_settles',50,60)]
for a,b in notes:
    print(f'note {a}-{b}: 0.5s={lvl(a,a+0.5):.1f} 1s={lvl(a,a+1):.1f} 2s={lvl(a,a+2):.1f} peak={np.max(np.abs(mono[int(a*sr):int(b*sr)])):.4f}')
for name,a,b in secs:
    lv=[]
    for na,nb in notes:
        aa,bb=max(na,a),min(nb,b)
        if bb>aa: lv.append((aa,bb,lvl(aa,min(bb,aa+0.5))))
    print(name, lv, 'median', float(np.median([v for _,_,v in lv])) if lv else None)
# audible end per note (within 60dB of global peak frame?)
peak=np.max(np.abs(mono))
print('global peak',peak)
for a,b in notes:
    seg=np.abs(mono[int(a*sr):int(b*sr)])
    idx=np.where(seg> peak*10**(-60/20))[0]
    print(f'note {a}: last above -60dBrelpeak at {a+idx[-1]/sr if len(idx) else None}')
