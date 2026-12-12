import sys
sys.path.insert(0, 'scripts')
import numpy as np
import presets
presets.add_project('projects/amazon_dawn_ambience')
import environment, soundfile as sf
from scipy import signal

SR, DUR = 44100, 14.0
rng = np.random.default_rng(42)

# render the frogs layer alone, once through the new call, once forced to the old shipped trill
import json
env = json.load(open('projects/amazon_dawn_ambience/presets/environments/amazon_dawn.json', encoding='utf-8'))
layer = dict(next(l for l in env['layers'] if l['name'] == 'frogs'))
layer.pop('gain_curve', None); layer.pop('space', None)

def render(lyr):
    return environment._layer_stereo(lyr, env, SR, rng=np.random.default_rng(7), n=int(DUR*SR), duration_s=DUR)

def report(tag, x):
    m = x.mean(axis=1)
    f, pxx = signal.welch(m, SR, nperseg=4096)
    # energy share per band
    def share(lo, hi):
        sel = (f >= lo) & (f < hi)
        return 100.0 * pxx[sel].sum() / pxx.sum()
    dom = f[int(np.argmax(pxx))]
    # onset envelope: short clicks vs whine contour
    E = int(0.05 * SR)
    env5 = np.sqrt(np.convolve(m**2, np.ones(E)/E, mode='same'))
    print(f'{tag}: dominant {dom:.0f} Hz | 300-1200Hz {share(300,1200):5.1f}% | 1200-3000Hz {share(1200,3000):5.1f}% | >3000Hz {share(3000,22050):5.1f}% | peak-env slope(0-3s) {env5[int(0.2*SR)]:.3f}->{env5[int(3*SR)]:.3f}')

new = render(layer)
old_layer = dict(layer); old_layer['call'] = 'frog_trill'
old = render(old_layer)

sf.write('projects/amazon_dawn_ambience/reports/_frog_new.wav', new, SR)
sf.write('projects/amazon_dawn_ambience/reports/_frog_old.wav', old, SR)
report('NEW physalaemus_whine', new)
report('OLD frog_trill       ', old)
print('wrote reports/_frog_new.wav and _frog_old.wav (14 s, frogs layer alone, no gain_curve/space)')
