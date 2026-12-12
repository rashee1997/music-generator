import sys; sys.path.insert(0,'scripts')
import gate_audio
for p in ['projects/amazon_dawn_ambience/out/amazon_dawn_ambience_v02.wav','projects/amazon_dawn_ambience/out/_draft_amazon_dawn_ambience_binaural.wav']:
    sig = gate_audio.load(p)
    print(p.split('/')[-1], 'tp_by_channel=', [round(float(v),4) for v in sig.true_peak_by_channel])
