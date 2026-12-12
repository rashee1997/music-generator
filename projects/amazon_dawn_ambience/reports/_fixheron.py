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
RESEARCH_P = f'{BASE}/reports/research_amazon_dawn_ambience.md'

def load(p):
    with open(p, encoding='utf-8') as f:
        return json.load(f)

def save(obj, p):
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)
        f.write('\n')

# ---------- old preset, for the A/B test ----------
old_preset = load(HERON_P)
env = load(ENV_P)
layer = dict(next(l for l in env['layers'] if l['name'] == 'heron_river'))
layer.pop('gain_curve', None); layer.pop('space', None)
print('layer keys:', sorted(layer.keys()))

# ---------- new preset: Rufescent Tiger-Heron dawn territorial song ----------
new_preset = {
    'name': 'heron_grunt',
    'character': 'Rufescent Tiger-Heron (Tigrisoma lineatum) dawn territorial song: a series of low hollow roaring notes that accelerate then fade (always ascending), closing in a prolonged bellowing hoot that rises markedly at the end. NOT a flat grunt: every note ascends, level falls across the bout, pulses roughen the roar.',
    'elements': {
        'roar': {
            'f0_hz': [[0.0, 150.0], [0.55, 195.0], [1.0, 240.0]],
            'ms': [420.0, 560.0],
            'harmonics': 7,
            'rolloff': 1.6,
            'noise': 0.12,
            'subharmonic': 0.25,
            'pulse_hz': 14.0,
            'pulse_duty': 0.65,
            'attack': 0.25,
            'release': 0.45,
            'level_db': 0.0,
        },
        'roar_fade': {
            'f0_hz': [[0.0, 170.0], [0.55, 215.0], [1.0, 255.0]],
            'ms': [380.0, 480.0],
            'harmonics': 7,
            'rolloff': 1.6,
            'noise': 0.15,
            'subharmonic': 0.25,
            'pulse_hz': 15.0,
            'pulse_duty': 0.65,
            'attack': 0.25,
            'release': 0.5,
            'level_db': -8.0,
        },
        'bellow': {
            'f0_hz': [[0.0, 140.0], [0.45, 175.0], [0.78, 215.0], [1.0, 300.0]],
            'ms': [1500.0, 1900.0],
            'harmonics': 9,
            'rolloff': 1.5,
            'noise': 0.10,
            'subharmonic': 0.3,
            'pulse_hz': 11.0,
            'pulse_duty': 0.7,
            'vibrato_hz': 4.5,
            'vibrato_cents': 45.0,
            'attack': 0.35,
            'release': 0.55,
            'level_db': -3.0,
        },
    },
    'sequence': [['roar', 2, 3], ['roar_fade', 2, 3], 'bellow'],
    'gap_ms': [160.0, 380.0],
    'bouts_per_min': 1.0,
    'individuals': 1,
    'tract_cm': 60.0,
    'sources': [
        'Vorstman guide, Rufescent Tiger-Heron voice: LOW HOLLOW ROARING notes that first accelerate then fade (https://vorstman.com/vogelgids_andw/en/species/rufescent-tiger-heron.html)',
        'Hilty (2003) via Wikipedia, Tigrisoma lineatum voice: LOW-PITCHED paired hoot; long hoot transcribed ooooooo-ooh RISES MARKEDLY AT THE END; T. lineatum plays ISOLATED ALWAYS-ASCENDING notes (https://en.wikipedia.org/wiki/Rufescent_tiger_heron)',
        'El Hornero (2015) description of Tigrisoma territorial song: ascending notes ending in a moo-like bellow, bovine-like (https://elhornero.avesargentinas.org.ar/home/article/view/598)',
        '10,000 Birds account: Rufescent Tiger-Heron night song mistaken for a mammal, recordings XC221587/XC109010/XC206497/XC2268 (https://www.10000birds.com/the-sounds-of-a-tiger-heron.htm)',
        'ESTIMATE: absolute f0 values (140-300 Hz), durations, pulse rate, level steps - no measured spectrogram values taken; shape/structure from the sources above only.',
    ],
}
save(new_preset, HERON_P)
print('heron preset rewritten')

# ---------- env layer: seat it in the fog, give it room ----------
for l in env['layers']:
    if l['name'] == 'heron_river':
        l['gain_db'] = -25.0
        l['bouts_per_min'] = 1.4
        l['spatial'] = {'azimuth': -25, 'elevation': 2, 'distance': 40.0}
        l['space'] = {'rt60_s': 2.4, 'hf_ratio': 0.3, 'predelay_ms': 32.0, 'size': 1.4,
                      'mix': 0.3, 'diffusion': 0.62, 'low_cut_hz': 120.0}
        base = dict(l)
        break
save(env, ENV_P)
print('heron_river layer updated (gain -25, 40 m, fog space)')

# ---------- research appendix ----------
extra = '''

## Heron fix 2026-12-12 (user: "pig sounding, no dynamic modulation")

Old preset modelled one flat element repeated 3-5x: f0 320->210 Hz (descending!),
ms 280-420, noise 0.35, subharmonic 0.3, level_db 0 on every note, fixed gaps
280-520 ms. Flat amplitude + descending pitch + high noise = pig grunt. Real
Rufescent Tiger-Heron (Tigrisoma lineatum) dawn/night territorial song is the
opposite: a series of low, hollow, roaring notes that first ACCELERATE then
FADE, always ASCENDING (paired in T. fasciatum, isolated in T. lineatum),
closing in a prolonged bellowing hoot ("ooooooo-ooh") that rises markedly at
the end, ending in a moo-like bellow (Vorstman guide; Hilty 2003 via Wikipedia;
El Hornero 2015). New preset: roar (150->240 Hz, 0 dB), roar_fade (170->255 Hz,
-8 dB), bellow (140->300 Hz rising tail, 1.5-1.9 s, -3 dB, 4.5 Hz vibrato
45 cents), 11-15 Hz pulse AM + subharmonic roughness for the roar, gaps
160-380 ms (accelerando feel), tract 60 cm. Absolute pitches/durations are
ESTIMATE (no measured spectrogram taken); structure cited above. Layer moved
to 40 m, gain -25 dB, dark FDN space, so it sits in the river fog.
'''
with open(RESEARCH_P, 'a', encoding='utf-8') as f:
    f.write(extra)
print('research appendix appended')

# ---------- A/B measure: old vs new, layer alone ----------
def render_layer(lyr):
    return environment._layer_stereo(lyr, env, SR, rng=np.random.default_rng(7), n=int(DUR*SR), duration_s=DUR)

def report(tag, x):
    m = x.mean(axis=1)
    f, pxx = signal.welch(m, SR, nperseg=4096)
    def share(lo, hi):
        sel = (f >= lo) & (f < hi)
        return 100.0 * pxx[sel].sum() / pxx.sum()
    dom = f[int(np.argmax(pxx))]
    # 20 ms frames: RMS + spectral centroid -> dynamic envelope and pitch contour
    E = int(0.02 * SR)
    nfr = len(m) // E
    rms = np.empty(nfr)
    spec = np.fft.rfft(m[:nfr*E].reshape(nfr, E) * np.hanning(E), axis=1)
    freqs = np.fft.rfftfreq(E, 1.0/SR)
    pwr = np.abs(spec)**2
    cen = (pwr * freqs).sum(axis=1) / (pwr.sum(axis=1) + 1e-12)
    rms = np.sqrt((m[:nfr*E].reshape(nfr, E)**2).mean(axis=1))
    loud = rms > 0.15 * rms.max()
    seg = np.where(loud)[0]
    if len(seg):
        c0, c1 = cen[seg[0]], cen[seg[-1]]
        dyn = rms[seg].max() / (np.median(rms[seg]) + 1e-12)
    else:
        c0 = c1 = dyn = float('nan')
    print(f'{tag}: dominant {dom:.0f} Hz | 100-500 Hz {share(100,500):5.1f}% | 500-1500 Hz {share(500,1500):5.1f}% | >3000 Hz {share(3000,22050):4.1f}% | centroid {c0:.0f}->{c1:.0f} Hz | peak/median dyn {dyn:.1f}x')

new = render_layer(base)
sf.write(f'{BASE}/reports/_heron_new.wav', new, SR)
report('NEW tiger-heron', new)

old_layer = dict(base)
old_layer['elements'] = old_preset['elements']
old_layer['sequence'] = old_preset['sequence']
old_layer['gap_ms'] = old_preset['gap_ms']
old_layer['bouts_per_min'] = old_preset['bouts_per_min']
old_layer['tract_cm'] = old_preset['tract_cm']
old = render_layer(old_layer)
sf.write(f'{BASE}/reports/_heron_old.wav', old, SR)
report('OLD flat grunt  ', old)
print('wrote reports/_heron_new.wav and _heron_old.wav (30 s, heron layer alone, no gain_curve)')
