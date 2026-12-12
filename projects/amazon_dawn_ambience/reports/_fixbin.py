import soundfile as sf, numpy as np, sys
sys.path.insert(0,'scripts')
src='projects/amazon_dawn_ambience/out/_draft_amazon_dawn_ambience_binaural.wav'
x,sr=sf.read(src)
print('before shape',x.shape,'peak',float(np.max(np.abs(x))))
g=10**(-0.2/20.0)
y=(x*g).astype(np.float32)
sf.write(src,y,sr,subtype='PCM_24')
import gate_audio
sig=gate_audio.load(src)
print('after tp_by_channel', [round(float(v),4) for v in sig.true_peak_by_channel])
dst='projects/amazon_dawn_ambience/out/amazon_dawn_ambience_binaural.wav'
import shutil; shutil.copyfile(src,dst)
shutil.copyfile(src,'projects/amazon_dawn_ambience/out/amazon_dawn_ambience_binaural_v02.wav')
print('copied to',dst,'and _v02')
raw,_=sf.read(dst); print('dst peakFS',float(np.max(np.abs(raw))))
