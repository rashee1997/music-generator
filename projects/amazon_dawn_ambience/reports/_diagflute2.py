import numpy as np, soundfile as sf, json
x,sr = sf.read('projects/amazon_dawn_ambience/stems/dawn_flute_trk.wav', always_2d=True)
man=json.load(open('projects/amazon_dawn_ambience/stems/stems_manifest.json',encoding='utf-8'))
off=man['dawn_flute_trk']['span'][0]
print('offset',off,'dur',x.shape[0]/sr)
mono=np.sqrt(np.mean(x.astype(np.float64)**2,axis=1))
def db_at(t0,t1):
    a=int((t0-off)*sr); b=int((t1-off)*sr)
    a=max(a,0); b=max(b,a+1)
    seg=mono[a:b]
    return 20*np.log10(np.sqrt(np.mean(seg*seg))+1e-12)
notes=[(3,7,69),(12,8,66),(24,9,62),(36,8,69),(46,7,66),(54,5,62)]
for t,d,p in notes:
    e=t+d
    print(f'note p{p} {t}-{e}s: pre-end[-0.5,-0.1]={db_at(e-0.5,e-0.1):.1f} near-end[-0.1,+0]={db_at(e-0.1,e):.1f} post[+0,+0.3]={db_at(e,e+0.3):.1f} post[+0.5,+1]={db_at(e+0.5,e+1.0):.1f} post[+1,+2]={db_at(e+1,e+2):.1f}  start[-0.3,0]={db_at(t-0.3,t):.1f} start[0,+0.2]={db_at(t,t+0.2):.1f}')
# worst 100ms drops
blk=int(0.1*sr); vals=[]
for i in range(len(mono)//blk):
    seg=mono[i*blk:(i+1)*blk]
    vals.append(20*np.log10(np.sqrt(np.mean(seg*seg))+1e-12))
vals=np.array(vals)
for i in range(1,len(vals)):
    drop=vals[i-1]-vals[i]
    if drop>12:
        print(f'DROP at {off+i*blk/sr:.1f}s: {vals[i-1]:.1f}->{vals[i]:.1f} ({drop:.1f}dB)')
for i in range(1,len(vals)):
    rise=vals[i]-vals[i-1]
    if rise>15:
        print(f'RISE at {off+i*blk/sr:.1f}s: {vals[i-1]:.1f}->{vals[i]:.1f} ({rise:.1f}dB)')
