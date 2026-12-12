import sys, json
sys.path.insert(0, 'scripts')
import numpy as np
import presets
presets.add_project('projects/amazon_dawn_ambience')
import environment, soundfile as sf
from scipy import signal

SR, DUR = 44100, 30.0
BASE = 'projects/amazon_dawn_ambience'
ENV_P = f'{BASE}/presets/environments/amazon_dawn.json'
HERON_P = f'{BASE}/presets/calls/heron_grunt.json'

def load(p):
    with open(p, encoding='utf-8') as f: return json.load(f)
def save(obj, p):
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(obj, f, indent=2, ensure_ascii=False); f.write('\n')

preset = load(HERON_P)
e = preset['elements']
e['roar'].update({'f0_hz': [[0.0,190.0],[0.18,150.0],[0.7,160.0],[1.0,185.0]], 'rolloff': 1.15})
e['roar_fade'].update({'f0_hz': [[0.0,200.0],[0.18,158.0],[0.7,170.0],[1.0,192.0]], 'rolloff': 1.2})
e['bellow'].update({'f0_hz': [[0.0,175.0],[0.12,128.0],[0.5,140.0],[0.8,175.0],[1.0,240.0]], 'rolloff': 1.1})
preset['formants_hz'] = [450.0, 1600.0, 2400.0]
preset['formant_q'] = 3.5
preset['formant_mix'] = 0.7
preset['character'] = 'Rufescent Tiger-Heron dawn song v4: low ragged roars (sharp attack overshoot 190 Hz drooping to 150 then recovering), accelerating then fading, closing prolonged bellow drooping then rising markedly to 240 Hz. Rough: f0 wander noise, subharmonic period-doubling, 11-15 Hz pulse AM. Bright hollow beak formants 450/1600/2400 Hz.'
preset['sources'].append('V3 measured dominant 431 Hz (2nd harmonic peak over-boosted by 500 Hz formant + rolloff 0.9); v4 lowers f0 ~25%, rolloff 1.1-1.2, formants 450/1600/2400 Q3.5 mix 0.7 to restore low fundamental dominance while keeping 1.5-3 kHz beak resonance.')
save(preset, HERON_P)
print('heron preset v4 saved')

env = load(ENV_P)
base = dict(next(l for l in env['layers'] if l['name'] == 'heron_river'))
base.pop('gain_curve', None); base.pop('space', None)

def render_layer(lyr):
    return environment._layer_stereo(lyr, env, SR, rng=np.random.default_rng(7), n=int(DUR*SR), duration_s=DUR)

def report(tag, x):
    m = x.mean(axis=1)
    f, pxx = signal.welch(m, SR, nperseg=4096)
    def share(lo, hi):
        sel = (f >= lo) & (f < hi); return 100.0 * pxx[sel].sum() / pxx.sum()
    dom = f[int(np.argmax(pxx))]
    # smoothed spectral-envelope peak in 80-600 (less harmonic-comb jitter)
    sm = signal.savgol_filter(pxx, 7, 2)
    sel = (f>=80)&(f<=600)
    dom_med = f[sel][int(np.argmax(sm[sel]))]
    print(f'{tag}: dom {dom:.0f} Hz (smoothed {dom_med:.0f}) | 100-500 {share(100,500):5.1f}% | 500-1500 {share(500,1500):5.1f}% | 1.5-3k {share(1500,3000):5.1f}% | >3k {share(3000,22050):4.1f}%')

new = render_layer(base)
sf.write(f'{BASE}/reports/_heron_v4.wav', new, SR)
report('NEW v4 ', new)
print('wrote reports/_heron_v4.wav')
