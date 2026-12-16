import json, glob, sys, os, numpy as np, soundfile as sf
sr=48000; dur=int(sys.argv[2]) if len(sys.argv)>2 else 120
pdir=sys.argv[1]
sc=[f for f in glob.glob(pdir+'/scores/*.json')]
best=None
for f in sc:
    try:
        d=json.load(open(f))
        if isinstance(d,dict) and isinstance(d.get('tracks'),list) and d['tracks'] and isinstance(d['tracks'][0],dict):
            if best is None or len(d['tracks'])>len(best['tracks']): best=d
    except Exception: pass
os.makedirs(pdir+'/stems',exist_ok=True)
rng=np.random.default_rng(1)
t=np.arange(sr*dur)/sr
for i,tr in enumerate(best['tracks']):
    n=tr['name']; f0=55*2**(rng.integers(0,36)/12)
    sig=sum(np.sin(2*np.pi*f0*k*t+rng.random()*6)/k for k in range(1,9))
    env=0.5+0.5*np.sin(2*np.pi*(0.1+0.07*i)*t)
    noise=np.convolve(rng.standard_normal(len(t)),np.ones(8)/8,'same')*0.3
    x=(sig*env*0.15+noise*0.1)
    st=np.stack([x, np.roll(x,int(sr*0.0007*(i%5)))],1).astype(np.float32)
    sf.write(f'{pdir}/stems/{n}.wav',st,sr,subtype='PCM_24')
print(pdir,len(best['tracks']),'stems')
