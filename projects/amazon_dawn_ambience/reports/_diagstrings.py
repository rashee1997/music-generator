import numpy as np, soundfile as sf, json
x,sr = sf.read('projects/amazon_dawn_ambience/stems/dawn_strings_trk.wav', always_2d=True)
man=json.load(open('projects/amazon_dawn_ambience/stems/stems_manifest.json',encoding='utf-8'))
off=man['dawn_strings_trk']['span'][0]
print('offset',off,'dur',x.shape[0]/sr)
mono=np.sqrt(np.mean(x*x,axis=1))
blk=int(0.1*sr)
for i in range(x.shape[0]//blk):
    seg=mono[i*blk:(i+1)*blk]
    db=20*np.log10(np.sqrt(np.mean(seg*seg))+1e-12)
    t=off+i*blk/sr
    if db<-68:
        print(f'{t:6.1f}s {db:7.1f} dB')
print('--- notes: 17-27 D5, 28-37 A5, 38-48 E5, 48-57 A4')
