"""Build the project's presets that are not instrument presets.

Run from the repository root:  python projects/afro_forest_compare/scripts/build_presets.py
Every value here is a preset value: the forest bed's layers, the clearing's room, the mix's changes,
the performance declaration the A/B comparison flips, and the piece's gate profile.
"""
import json
import os

B = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'presets')


def w(rel, d):
    path = os.path.join(B, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(d, f, indent=2, ensure_ascii=False)
        f.write('\n')
    print('wrote', os.path.relpath(path))


ENV_NOTE = (
    'KB sfx-ambience, laws 1, 2 and 4 (a continuous bed is high-passed at 140 Hz and notched around 2.2 kHz so the '
    "kora's band stays clear; discrete events step forward in the musical rests; the place sits around the listener, "
    'the band in front) | Berman 2026, Global Ecology and Biogeography: tropical soundscapes stratify into narrow '
    'continuous bands - frog and cricket choruses on a fixed narrow frequency, cicadas as continuous drones, '
    'https://onlinelibrary.wiley.com/doi/full/10.1111/geb.70224 | Hart et al. 2015, Behavioral Ecology 26(3): cicadas '
    'mask bird communication in a tropical rainforest and birds sing in non-overlapping bands, so the birds here sit '
    'at 1.2-3 kHz, under the 4.2-8.6 kHz cicada band | Kirschel et al. 2004, JASA 116 (Cameroon): African rainforest '
    'ambient noise rises from low to high frequency with distinctive bands, so the air bed is quiet above 1.7 kHz and '
    'the cicadas own the top | Virunga anuran soundscape 2024: anuran calls dominate 1-5 kHz | tropical gryllid '
    'dominant frequencies 3-7 kHz, IISc evergreen-forest study 2007 | No measurement found: ESTIMATE of levels, pulse '
    'rates, bout rate and positions - nothing here was auditioned and no field recording was analysed'
)

w('environments/green_forest_deep.json', {
    'name': 'green_forest_deep',
    'character': ('A Congo-basin forest floor at mid-morning: air and leaf-hiss through the canopy, a cicada drone that '
                  'never stops, a narrow katydid band answering it, water still coming off the leaves, and a bird two '
                  'trees away.'),
    'description': 'African deep forest: canopy air, cicada drone, katydid band, leaf drip, distant birds.',
    'layers': [
        {'name': 'canopy_air', 'primitive': 'noise_bed', 'kind': 'bed', 'gain_db': -25.0,
         'color': 'pink', 'low_hz': 110.0, 'high_hz': 1700.0, 'mod_rate_hz': 0.05, 'mod_depth': 0.14,
         'mod_turbulence': 0.7, 'decorrelate': 0.5,
         'spatial': {'azimuth': 0.0, 'elevation': 45.0, 'distance': 10.0}},
        {'name': 'cicada_drone', 'primitive': 'stridulation_bed', 'kind': 'bed', 'gain_db': -28.0,
         'low_hz': 4200.0, 'high_hz': 8600.0, 'pulse_rate_hz': 7.5, 'pulse_depth': 0.3,
         'spatial': {'azimuth': 55.0, 'elevation': 32.0, 'distance': 16.0}},
        {'name': 'katydid_band', 'primitive': 'stridulation_bed', 'kind': 'bed', 'gain_db': -31.0,
         'low_hz': 4600.0, 'high_hz': 5500.0, 'pulse_rate_hz': 21.0, 'pulse_depth': 0.7,
         'spatial': {'azimuth': -72.0, 'elevation': 12.0, 'distance': 20.0}},
        {'name': 'leaf_drip', 'primitive': 'impulse_cluster', 'kind': 'spot', 'gain_db': -31.0,
         'event_rate': 2.2, 'freq_low': 1100.0, 'freq_high': 3400.0, 'decay_ms': 22.0,
         'spatial': {'azimuth': 24.0, 'elevation': 42.0, 'distance': 7.0}},
        {'name': 'far_birds', 'primitive': 'fm_chirp_cluster', 'kind': 'spot', 'gain_db': -27.0,
         'f0_low': 1200.0, 'f0_high': 3000.0, 'event_rate': 0.35, 'dur_low': 0.12, 'dur_high': 0.35,
         'echo_ms': 45.0, 'echo_db': -14.0, 'echo_lp_hz': 2500.0,
         'spatial': {'azimuth': -35.0, 'elevation': 15.0, 'distance': 24.0}},
    ],
    'blending': {'high_pass_hz': 140.0, 'vocal_pocket_notch_hz': 2200.0, 'vocal_pocket_notch_db': -3.0,
                 'overall_gain_db': -13.0},
    'sources': ['rainforest_canopy_bio_acoustics'],
    'note': ENV_NOTE,
})

w('spaces/green_call_and_answer_room.json', {
    'name': 'green_call_and_answer_room',
    'character': ('A forest clearing, not a hall: almost no tail, a leafy early reflection from every side and a canopy '
                  'that eats the top end, so distance reads as damping rather than as reverb.'),
    'room': {'rt60': 1.6, 'pre_delay_ms': 16, 'hf_decay': 0.7, 'early_level': 0.3},
    'reflections': {'ground_delay_ms': 9.2, 'ground_gain': 0.3, 'ground_cutoff_hz': 2600.0,
                    'lateral_delay_ms': 22.0, 'lateral_gain': 0.26, 'lateral_cutoff_hz': 2000.0,
                    'reverb_decay_s': 1.5, 'ceiling_delay_ms': 18.0, 'ceiling_gain': 0.24,
                    'rear_delay_ms': 28.0, 'rear_gain': 0.22},
    'distance': {'ref_m': 1.5, 'falloff': 0.22, 'air_damping': 0.55, 'min_cutoff_hz': 2700.0,
                 'reverb_exponent': 0.55, 'pre_delay_law': {'base_ms': 30.0, 'per_m': 3.0, 'max_ms': 40.0}},
    'binaural': {'bed': False, 'spot': True},
    'sources': ['The shipped forest_canopy room carries hf_decay 0.45 and a 2.8 s tail; a clearing is more open, so this '
                'one carries hf_decay 0.7 and rt60 1.6',
                'KB sfx-ambience law 4 (the music sits in the centre with no pre-delay; the place sits around it)',
                'STARTING VALUE: rt60, reflection delays and distance law are estimates for an open forest, not '
                'measurements of a site'],
})

w('mix/green_call_and_answer_mix.json', {
    'name': 'green_call_and_answer_mix',
    'character': ('A 30-second Western/Afro fusion cue at 96 bpm in 6/8 turning to 9/8: a kora and a balafon carry the '
                  'front, a cello holds the floor, djembe and shekere do the pulse, and a forest bed wraps around all of '
                  "it. The mix keeps the kora's 900 Hz-3.4 kHz band free of the ambience and lets the leaf bed live in "
                  'the sides.'),
    'carve_db': -4.0,
    'max_boost_db': 12.0,
    'lead_carve': {'enabled': True, 'from_intent': True},
    'inst_eq': {
        'kora': [{'type': 'hp', 'f': 190.0}, {'type': 'peak', 'f': 2600.0, 'gain': 1.5, 'q': 1.0}],
        'synth:balafon': [{'type': 'peak', 'f': 1100.0, 'gain': -1.5, 'q': 1.2}],
        'cello_low': [{'type': 'hp', 'f': 55.0}],
    },
    'level_by_role': {'melody': 0.0, 'counter': -2.0, 'ostinato': -3.0, 'bass': -4.0, 'drum': -5.0,
                      'environment': -9.0},
    'mastering': {'crest_floor_db': 9.0},
    'note': 'only what differs from references/data/mix_defaults.json; mastering.highpass_hz stays the shipped 24 Hz',
})

w('performance/performance.json', {
    'name': 'performance',
    'character': ("Three takes of every repeated note and slurred joins on the bowed line: the balafon's hard mallet "
                  'lands on a slightly different part of the bar each time, and the violin phrase is bowed across the '
                  'barline instead of re-attacked. This is the file the A/B comparison flips.'),
    'round_robin': {'roles': ['ostinato', 'counter'], 'takes': 3, 'variation': 0.22},
    'legato': {'roles': ['counter'], 'window_s': 0.12, 'crossfade_ms': 30.0, 'articulations': ['legato', 'slur']},
    'release': {'enabled': False},
    'mics': {'enabled': False},
    'note': ('deep-merges over references/data/presets/performance/performance.json. The roles are narrowed to the two '
             'parts that can deliver: the modelled balafon (ostinato) and the modelled violin (counter). A SoundFont part '
             'here plays GeneralUser GS, which holds one sample per key and no key-off, transition or second microphone '
             'set - measured by soundbank_audit.py - so `release` and `mics` are turned off for this project instead of '
             'being a promise the bank cannot keep, and `preflight.performance_features` would name each part that '
             'asked for one. The A/B comparison flips `takes`, `variation` and the legato articulation list, nothing '
             'else.'),
})

w('gate/green_call_and_answer.json', {
    'name': 'green_call_and_answer',
    'character': ('A 30-second Western/Afro fusion cue: a kora and a balafon carry a 6/8 figure that turns to 9/8, a '
                  'bowed violin answers, a cello holds the tonic, djembe and shekere carry the pulse, and an African '
                  'forest bed sits under it. Judged as a melodic piece because the kora carries a figure, with a '
                  'percussion section and a continuous ambience that the rows must treat as the arrangement, not as a '
                  'fault.'),
    'flags': [],
    'focus': {'roles': ['melody', 'lead', 'vocal'], 'label': 'a line the ear can follow',
              'reason': 'the kora carries the cell, so a piece that declares this type must carry a figure; a lead or a '
                        'vocal is checked exactly like a melody'},
    'rows': {},
    'extends': 'melodic',
})
