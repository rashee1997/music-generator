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

old_preset = load(HERON_P)  # v2: ascending smooth roar, for A/B
env = load(ENV_P)
base = dict(next(l for l in env['layers'] if l['name'] == 'heron_river'))
base.pop('gain_curve', None); base.pop('space', None)

new_preset = {
    'name': 'heron_grunt',
    'character': 'Rufescent Tiger-Heron (Tigrisoma lineatum) dawn territorial song, ragged version: low hollow roaring notes that accelerate then fade, each with a sharp attack overshoot then droop, closing in a prolonged bellowing hoot rising markedly at the end. Gravelly: chaotic f0 wander + subharmonic period-doubling + pulse AM, bright hollow formants (1700/2500 Hz) for the long open beak, low rolloff for reedy upper harmonics, aspiration noise for the feathered rasp.',
    'elements': {
        'roar': {
            'f0_hz': [[0.0, 255.0], [0.18, 205.0], [0.7, 215.0], [1.0, 245.0]],
            'ms': [420.0, 560.0],
            'harmonics': 10,
            'rolloff': 0.9,
            'noise': 0.28,
            'subharmonic': 0.45,
            'pulse_hz': 14.0,
            'pulse_duty': 0.62,
            'vibrato_hz': 17.0,
            'vibrato_cents': 35.0,
            'attack': 0.12,
            'release': 0.38,
            'level_db': 0.0,
        },
        'roar_fade': {
            'f0_hz': [[0.0, 265.0], [0.18, 215.0], [0.7, 225.0], [1.0, 255.0]],
            'ms': [380.0, 480.0],
            'harmonics': 10,
            'rolloff': 1.0,
            'noise': 0.32,
            'subharmonic': 0.45,
            'pulse_hz': 15.0,
            'pulse_duty': 0.62,
            'vibrato_hz': 18.0,
            'vibrato_cents': 40.0,
            'attack': 0.12,
            'release': 0.42,
            'level_db': -8.0,
        },
        'bellow': {
            'f0_hz': [[0.0, 230.0], [0.12, 175.0], [0.5, 185.0], [0.8, 230.0], [1.0, 315.0]],
            'ms': [1500.0, 1900.0],
            'harmonics': 12,
            'rolloff': 0.9,
            'noise': 0.22,
            'subharmonic': 0.35,
            'pulse_hz': 11.0,
            'pulse_duty': 0.68,
            'vibrato_hz': 5.0,
            'vibrato_cents': 55.0,
            'attack': 0.18,
            'release': 0.5,
            'level_db': -3.0,
        },
    },
    'sequence': [['roar', 2, 3], ['roar_fade', 2, 3], 'bellow'],
    'gap_ms': [160.0, 380.0],
    'bouts_per_min': 1.0,
    'individuals': 1,
    'formants_hz': [500.0, 1700.0, 2500.0],
    'formant_q': 4.0,
    'formant_mix': 0.75,
    'sources': [
        'Vorstman guide, Rufescent Tiger-Heron voice: LOW HOLLOW ROARING notes that first accelerate then fade (https://vorstman.com/vogelgids_andw/en/species/rufescent-tiger-heron.html)',
        'Hilty (2003) via Wikipedia, Tigrisoma lineatum voice: LOW-PITCHED paired hoot; long hoot transcribed ooooooo-ooh RISES MARKEDLY AT THE END; T. lineatum plays ISOLATED ALWAYS-ASCENDING notes (https://en.wikipedia.org/wiki/Rufescent_tiger_heron)',
        'El Hornero (2015) description of Tigrisoma territorial song: ascending notes ending in a moo-like bellow (https://elhornero.avesargentinas.org.ar/home/article/view/598)',
        'ESTIMATE: absolute f0 values, durations, pulse rates, level steps - no measured spectrogram values taken; structure cited above.',
        'User-directed timbre revision 2026-12-12: jitter/subharmonic roughness, brighter 1.5-3 kHz formants (long open beak vs closed snout cavity), sharper glottal closure (low rolloff) + aspiration noise, sharp-attack/droop pitch contour to break flat rhythmic cadence. Engine limits: formants are fixed per call (no within-element sweep); noise is broadband hiss+f0 wander, not bandpass-gated.',
    ],
}
save(new_preset, HERON_P)
print('heron preset rewritten v3 (ragged)')

extra = '''

## Heron v3 timbre revision 2026-12-12 (user-directed)

User: previous version still too clean/meaty. Applied within engine capabilities
(scripts/env_engine/calls.py): (1) roughness - noise 0.22-0.32 (engine wanders
f0 chaotically, not just hiss), subharmonic 0.35-0.45 (period doubling),
vibrato 17-18 Hz/35-40 cents on roars as fast AM/FM jitter, pulse AM kept;
(2) formants - replaced 60 cm tube (143/429/715 Hz...) with explicit
500/1700/2500 Hz at Q4, mix 0.75, brightening the 1.5-3 kHz hollow-beak
resonance; (3) sharper glottal closure - rolloff 1.5-1.6 -> 0.9-1.0, harmonics
10-12, attack 0.12-0.18, more aspiration noise; (4) pitch contour - sharp
attack overshoot (255 Hz) drooping to ~205 Hz then recovering, bellow
230->175 droop then marked rise to 315 Hz at the end. Engine limits stated
honestly: formants fixed per call (no sweep), no LF Ra parameter (rolloff is
the proxy), noise is broadband not bandpass-gated.
'''
with open(RESEARCH_P, 'a', encoding='utf-8') as f:
    f.write(extra)
print('research appendix appended')

def render_layer(lyr):
    return environment._layer_stereo(lyr, env, SR, rng=np.random.default_rng(7), n=int(DUR*SR), duration_s=DUR)

def report(tag, x):
    m = x.mean(axis=1)
    f, pxx = signal.welch(m, SR, nperseg=4096)
    def share(lo, hi):
        sel = (f >= lo) & (f < hi)
        return 100.0 * pxx[sel].sum() / pxx.sum()
    dom = f[int(np.argmax(pxx))]
    E = int(0.02 * SR)
    nfr = len(m) // E
    seg_audio = m[:nfr*E].reshape(nfr, E)
    spec = np.fft.rfft(seg_audio * np.hanning(E), axis=1)
    freqs = np.fft.rfftfreq(E, 1.0/SR)
    pwr = np.abs(spec)**2
    cen = (pwr * freqs).sum(axis=1) / (pwr.sum(axis=1) + 1e-12)
    rms = np.sqrt((seg_audio**2).mean(axis=1))
    loud = rms > 0.15 * rms.max()
    idx = np.where(loud)[0]
    if len(idx):
        c0, c1 = cen[idx[0]], cen[idx[-1]]
        dyn = rms[idx].max() / (np.median(rms[idx]) + 1e-12)
        jit = np.std(np.diff(np.log(cen[idx] + 1e-9))) * 100.0
    else:
        c0 = c1 = dyn = jit = float('nan')
    print(f'{tag}: dom {dom:.0f} Hz | 100-500 {share(100,500):5.1f}% | 1.5-3k {share(1500,3000):5.1f}% | >3k {share(3000,22050):4.1f}% | centroid {c0:.0f}->{c1:.0f} Hz | dyn {dyn:.1f}x | centroid jitter {jit:.1f}%')

new = render_layer(base)
sf.write(f'{BASE}/reports/_heron_v3.wav', new, SR)
report('NEW v3 ragged ', new)

old_layer = dict(base)
old_layer['elements'] = old_preset['elements']
old_layer['sequence'] = old_preset['sequence']
old_layer['gap_ms'] = old_preset['gap_ms']
old_layer['bouts_per_min'] = old_preset['bouts_per_min']
old_layer['formants_hz'] = ()
old_layer['tract_cm'] = old_preset.get('tract_cm', 60.0)
old_layer['formant_mix'] = 0.7
old = render_layer(old_layer)
sf.write(f'{BASE}/reports/_heron_v2.wav', old, SR)
report('OLD v2 smooth ', old)
print('wrote reports/_heron_v3.wav and _heron_v2.wav (30 s, heron layer alone)')
