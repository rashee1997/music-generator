import numpy as np, soundfile as sf
x, sr = sf.read('projects/amazon_dawn_ambience/stems/woody_piano.wav', always_2d=True)
off = 5.75
def lvl(a,b):
    s=x[int((a-off)*sr):int((b-off)*sr)]
    if len(s)==0: return -999
    return 20*np.log10(np.sqrt(np.mean(s*s))+1e-12)
notes=[(6,12),(18,24),(29,36),(41,48),(52,58)]
secs=[('first_light',0,15),('chorus_rises',15,35),('full_dawn',35,50),('morning_settles',50,60)]
for a,b in notes:
    print(f'note {a}-{b}: 0.5s={lvl(a,a+0.5):.1f} 2s={lvl(a,a+2):.1f} whole={lvl(a,b):.1f}')
for name,a,b in secs:
    lv=[]
    for na,nb in notes:
        aa,bb=max(na,a),min(nb,b)
        if bb>aa: lv.append((aa,round(lvl(aa,min(bb,aa+0.5)),1)))
    print(name, lv, 'median0.5s', round(float(np.median([v for _,v in lv])),1) if lv else None)
# tail: last block above peak-60dB frame level (approx with 20ms frames energy)
peak_db = lvl(0, 48.19+off)
print('approx whole-stem rms', round(peak_db,1))
# per note audible tail: find last 0.5s block within note above -60 rel to note peak block
for a,b in notes:
    blks=[lvl(a+i*0.5, a+(i+1)*0.5) for i in range(int((b-a)/0.5))]
    mx=max(blks)
    last=max(i for i,v in enumerate(blks) if v>=mx-60)
    print(f'note {a}: peakblk {mx:.1f} last>-60rel block ends {a+(last+1)*0.5:.1f}s blocks {[round(v,1) for v in blks]}')
