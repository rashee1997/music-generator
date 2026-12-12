import sys; sys.path.insert(0,'scripts')
import soundfile as sf, numpy as np, gate_audio
def tp(p):
    s=gate_audio.load(p); return [round(float(v),4) for v in s.true_peak_by_channel]
for p in ['out/amazon_dawn_ambience.wav','out/amazon_dawn_ambience_v02.wav','out/_v02_stereo_backup_before_guardfix.wav','out/_draft_amazon_dawn_ambience_binaural.wav']:
    full='projects/amazon_dawn_ambience/'+p
    try: print(p, tp(full))
    except Exception as e: print(p,'ERR',e)
a,_=sf.read('projects/amazon_dawn_ambience/out/amazon_dawn_ambience.wav')
b,_=sf.read('projects/amazon_dawn_ambience/out/_v02_stereo_backup_before_guardfix.wav')
print('stereo==backup?', a.shape==b.shape, 'maxdiff', float(np.max(np.abs(a-b))) if a.shape==b.shape else 'shape diff')
c,_=sf.read('projects/amazon_dawn_ambience/out/_draft_amazon_dawn_ambience_binaural.wav')
print('binaural shape', c.shape, 'stereo shape', a.shape)
if c.shape==a.shape:
    print('binaural==certified stereo?', float(np.max(np.abs(c-a))))
