import sys; sys.path.insert(0,'scripts')
import json, numpy as np, bank_performance, instrument_synth as isyn
s=json.load(open('projects/amazon_dawn_ambience/scores/main_score_v02.json',encoding='utf-8'))
tr=[t for t in s['tracks'] if t['name']=='dawn_flute_trk'][0]
p=isyn.preset('synth:dawn_flute')
perf=bank_performance.for_model(tr,p)
print('perf:',perf)
# events as written (no humanize: t/d/p/v seconds) - close enough for envelope test
ev=[{'t':n['t'],'dur':n['d'],'p':n['p'],'v':n['v']} for n in tr['notes']]
buf=isyn.render_events(p,ev,sr=44100,pan=0.0,performance=perf)
m=np.sqrt(np.mean(buf.astype(np.float64)**2,axis=1))
blk=int(0.1*44100); vals=[]
for i in range(len(m)//blk):
    seg=m[i*blk:(i+1)*blk]; vals.append(20*np.log10(np.sqrt(np.mean(seg*seg))+1e-12))
vals=np.array(vals)
worst=0
for i in range(1,len(vals)):
    d=vals[i-1]-vals[i]; r=vals[i]-vals[i-1]
    if vals[i-1]>-45 and d>10: print(f'DROP @{i*blk/44100:.1f}s {vals[i-1]:.1f}->{vals[i]:.1f} ({d:.1f}dB)'); worst=max(worst,d)
    if r>12 and vals[i]>-45: print(f'RISE @{i*blk/44100:.1f}s {vals[i-1]:.1f}->{vals[i]:.1f} ({r:.1f}dB)')
for t,dur,pitch in [(n['t'],n['d'],n['p']) for n in tr['notes']]:
    a=int(t*44100); b=int((t+1.5)*44100)
    seg=m[a:b]; print(f'note p{pitch} @{t}: first1.5s {20*np.log10(np.sqrt(np.mean(seg*seg))+1e-12):.1f} dB')
print('worst audible drop (dB):',worst)
print('overall peak',float(np.max(np.abs(buf))))
np.save('projects/amazon_dawn_ambience/reports/_flute_test_buf.npy', buf)
