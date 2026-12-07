"""Writes the Black Jaguar presets: space, immersive mix, players (with heights), night-forest ambience (no foley).
Re-run to regenerate. Positions match direction/direction_chase.json (spatial_staging). Foley and ambience values marked
ESTIMATE in reports/research_amazon_jaguar_chase.md are estimates, not measurements."""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
P = os.path.join(HERE, 'presets')
STAGE = json.load(open(os.path.join(HERE, 'direction', 'direction_chase.json'), encoding='utf-8'))['spatial_staging']


def put(kind, name, body):
    d = os.path.join(P, kind)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, name + '.json'), 'w', encoding='utf-8') as f:
        json.dump(dict(body, name=name), f, indent=2)


def spot(name):  # one place for positions: the direction sheet
    s = STAGE[name]
    return {'azimuth': float(s['azimuth']), 'distance': float(s['distance']), 'elevation': float(s.get('elevation', 0))}


# ---- the place: dense forest at night. Short dull reflections, a low leafy ceiling, a short damp tail. (>= 3 reflection directions for immersive)
put('spaces', 'black_jaguar_room', {
    'character': 'deep Amazon forest at night: trunks and foliage give short dull reflections, a low leafy canopy overhead, '
                 'a short damp tail that loses its highs quickly, so everything feels close and enclosed',
    'room': {'rt60': 1.4, 'pre_delay_ms': 18.0, 'hf_decay': 0.30, 'early_level': 0.24},
    'reflections': {'ground_delay_ms': 8.0, 'ground_gain': 0.30, 'ground_cutoff_hz': 3000,
                    'lateral_delay_ms': 40.0, 'lateral_gain': 0.22, 'lateral_cutoff_hz': 2200,
                    'reverb_decay_s': 1.4, 'ceiling_delay_ms': 22.0, 'ceiling_gain': 0.25,
                    'rear_delay_ms': 60.0, 'rear_gain': 0.15},
    'distance': {'ref_m': 3.0, 'falloff': 0.20, 'air_damping': 0.45, 'min_cutoff_hz': 2200, 'reverb_exponent': 0.80,
                 'pre_delay_law': {'base_ms': 14.0, 'per_m': 2.5, 'max_ms': 45.0}},
    'air': {'temp_c': 28.0, 'rh': 90.0},
    'binaural': {'bed': False, 'spot': True},
})

EQ_STR = [{'type': 'hp', 'f': 80}, {'type': 'peak', 'f': 3800, 'gain': -2.5, 'q': 1.0}, {'type': 'highshelf', 'f': 9000, 'gain': -1.0, 'q': 0.7}]
EQ_HARM = [{'type': 'hp', 'f': 400}, {'type': 'peak', 'f': 5000, 'gain': -2.0, 'q': 1.0}]
EQ_LOW = [{'type': 'hp', 'f': 35}, {'type': 'peak', 'f': 100, 'gain': 1.5, 'q': 0.8}, {'type': 'peak', 'f': 260, 'gain': -2.0, 'q': 1.0}]
EQ_BRASS = [{'type': 'hp', 'f': 70}, {'type': 'peak', 'f': 300, 'gain': -2.0, 'q': 1.0}, {'type': 'peak', 'f': 3600, 'gain': -3.5, 'q': 1.0},
            {'type': 'peak', 'f': 5500, 'gain': -3.0, 'q': 1.2}]
EQ_TIMP = [{'type': 'hp', 'f': 30}, {'type': 'peak', 'f': 400, 'gain': -2.0, 'q': 1.0}, {'type': 'peak', 'f': 3500, 'gain': 1.5, 'q': 1.0}]
EQ_BD = [{'type': 'hp', 'f': 28}, {'type': 'peak', 'f': 60, 'gain': 2.0, 'q': 0.9}, {'type': 'peak', 'f': 350, 'gain': -3.0, 'q': 1.0}]
EQ_CONGA = [{'type': 'hp', 'f': 120}, {'type': 'peak', 'f': 4500, 'gain': -2.0, 'q': 1.0}]

# name: (patch, role, gain dB, eq, seating, reverb wet, sfz extras)
PERC = {'cc': 'none', 'controls': {}}
SECTIONS = {
    'jag_violins_trem': ('Strings - Notation/1st Violins Tremolo', 'pad', -4.0, EQ_STR, -0.45, 0.22, {}),
    'jag_violins_stac': ('Strings - Notation/1st Violins Staccato', 'melody', -3.0, EQ_STR, -0.30, 0.18, {}),
    'jag_violins_harm': ('Strings - Notation/1st Violins Harmonics', 'lift', -7.0, EQ_HARM, -0.20, 0.30, {}),
    'jag_violas_stac': ('Strings - Notation/Violas Staccato', 'chord', -5.0, EQ_STR, 0.10, 0.18, {}),
    'jag_celli_marc': ('Strings - Notation/Celli Marcato', 'bass', -4.0, EQ_LOW, 0.35, 0.16, {}),
    'jag_celli_sus': ('Strings - Notation/Celli Sustain', 'bass', -5.0, EQ_LOW, 0.35, 0.18, {}),
    'jag_basses_stac': ('Strings - Notation/Basses Staccato', 'bass', -5.0, EQ_LOW, 0.55, 0.14, {}),
    'jag_basses_sus': ('Strings - Notation/Basses Sustain', 'bass', -5.0, EQ_LOW, 0.55, 0.16, {}),
    'jag_horns_marc': ('Brass - Notation/Horns Marcato', 'melody', -4.0, EQ_BRASS, 0.40, 0.24, {}),
    'jag_horns_sus': ('Brass - Notation/Horns Sustain', 'chord', -5.0, EQ_BRASS, 0.40, 0.26, {}),
    'jag_trombones_marc': ('Brass - Notation/Trombones Marcato', 'chord', -5.0, EQ_BRASS, 0.50, 0.24, {}),
    'jag_trombones_sus': ('Brass - Notation/Trombones Sustain', 'chord', -6.0, EQ_BRASS, 0.50, 0.26, {}),
    'jag_flutes_run': ('Woodwinds - Notation/Flutes Staccato', 'counter', -6.0, EQ_STR, -0.35, 0.22, {}),
    'jag_celli_legno': ('Strings - Notation/Celli Col Legno', 'chord', -6.0, EQ_LOW, 0.20, 0.16, {}),
    'jag_timpani': ('Percussion/Timpani', 'drum', -5.0, EQ_TIMP, 0.00, 0.24, {}),
    'jag_bassdrum': ('Percussion/Bass Drum & Snare', 'drum', -4.0, EQ_BD, 0.00, 0.20, PERC),
    'jag_conga': ('Percussion/Conga', 'drum', -8.0, EQ_CONGA, 0.25, 0.22, PERC),
}

put('mix', 'black_jaguar_mix', {
    'character': 'Immersive tense forest chase heard from inside it: a close, dark, narrow orchestra (staccato and marcato strings, short brass, '
                 'timpani, bass drum and conga) with a thin forest bed far under it, overhead. The jungle is told by the music itself (col legno rattle, flute runs, '
                 'timpani, a minor-second pulse). Drums follow the strings and sit back; low strings and '
                 'bass drum carry the weight; the free-sample brightness at 3-5 kHz is cut; one shared forest room joins everything; the forest '
                 'dips under the big hits.',
    'lead_band_hz': 2000,
    'carve_db': -4.0,
    'max_boost_db': 9.0,
    'lead_db_margin': 3.0,
    'level_by_role': {'melody': -3, 'counter': -6, 'chord': -8, 'pad': -10, 'bass': -6, 'drum': -6, 'lift': -8, 'fx': -3, 'environment': -20.0},
    'widen_by_role': {'pad': 0.40, 'chord': 0.30, 'counter': 0.20, 'arp': 0.20, 'melody': 0.0, 'bass': 0.0, 'drum': 0.0, 'lift': 0.30, 'fx': 0.0},
    'inst_eq': {n: v[3] for n, v in SECTIONS.items()},
    'seating': {n: v[4] for n, v in SECTIONS.items()},
    'spatial': {'air_absorption_ref_distance': 3.0, 'air_absorption_damping': 0.45, 'min_air_cutoff_hz': 2200.0,
                'direct_falloff_scale': 0.20, 'reverb_distance_scale': 0.80},
    'immersive': {
        'enabled': True,
        'height_by_role': {'melody': 8, 'pad': 20, 'lift': 30, 'environment': 38, 'chord': 5, 'counter': 0, 'bass': 0, 'drum': 0, 'fx': 10},
        'max_elevation': 60,
        'min_height_tracks': 2,
        'gate': {'max_late_iacc': 0.4},
    },
})

GM = {'jag_violins_trem': 'tremolo_strings', 'jag_violins_stac': 'violin', 'jag_violins_harm': 'violin', 'jag_violas_stac': 'viola',
      'jag_celli_marc': 'cello', 'jag_celli_sus': 'cello', 'jag_celli_legno': 'pizzicato_strings', 'jag_basses_stac': 'contrabass',
      'jag_basses_sus': 'contrabass', 'jag_horns_marc': 'french_horn', 'jag_horns_sus': 'french_horn', 'jag_trombones_marc': 'trombone',
      'jag_trombones_sus': 'trombone', 'jag_flutes_run': 'flute', 'jag_timpani': 'timpani', 'jag_bassdrum': 'orchestral', 'jag_conga': 'standard'}
for name, (patch, role, gain, _eq, _seat, wet, extra) in SECTIONS.items():
    put('instruments', name, {
        'description': f'{name.replace("jag_", "")} of the chase orchestra, played by the General MIDI SoundFont sound "{GM[name]}" (no SFZ)',
        'role': role,
        'gm': GM[name],
        'humanize': {'preset': 'natural', 'timing_ms': 12.0 if role == 'drum' else 8.0, 'drift_ms': 8.0, 'vel_sigma': 7.0 if role == 'drum' else 5.0},
        'spatial': spot(name),
        'gain_db': gain,
        'reverb': wet,
    })

# ---- the forest at night (ambience). Measured from one real recording (XC564865): the insect wall peaks at 3.7, 5.5, 4.6, 2.9 kHz and pulses
# slowly (~3 and ~7.5 Hz); birds, insects and frogs share 3-8 kHz (PMC9170030). Frogs, drips, far bird are estimates.
put('environments', 'amazon_night_forest', {
    'character': 'Amazon forest at night: a steady insect wall around 3.7 and 5.5 kHz that pulses slowly, over a low canopy-air bed, sparse frogs low '
                 'to one side, rare canopy drips, one far bird; always there, never loud, overhead and around, so the music and foley stay on top',
    'sources': ['insect_chorus_night', 'frog_chorus', 'forest_recording_xc564865'],
    'duck_by': 'jag_bassdrum', 'duck_db': -1.0,
    'layers': [
        {'name': 'canopy_air', 'primitive': 'noise_bed', 'kind': 'bed', 'color': 'brown', 'low_hz': 60.0, 'high_hz': 500.0,
         'mod_rate_hz': 0.05, 'mod_depth': 0.2, 'gain_db': -26.0, 'spatial': {'azimuth': 0.0, 'distance': 6.0, 'elevation': 35.0}},
        {'name': 'insect_wall_low', 'primitive': 'stridulation_bed', 'kind': 'bed', 'low_hz': 3300.0, 'high_hz': 4300.0,
         'pulse_rate_hz': 7.5, 'pulse_depth': 0.15, 'gain_db': -27.0, 'spatial': {'azimuth': 0.0, 'distance': 8.0, 'elevation': 38.0}},
        {'name': 'insect_wall_high', 'primitive': 'stridulation_bed', 'kind': 'bed', 'low_hz': 5000.0, 'high_hz': 6200.0,
         'pulse_rate_hz': 3.0, 'pulse_depth': 0.15, 'gain_db': -30.0, 'spatial': {'azimuth': 0.0, 'distance': 9.0, 'elevation': 35.0}},
        {'name': 'insect_left', 'primitive': 'stridulation_bed', 'kind': 'bed', 'low_hz': 2800.0, 'high_hz': 3100.0,
         'pulse_rate_hz': 5.2, 'pulse_depth': 0.15, 'gain_db': -32.0, 'spatial': {'azimuth': -70.0, 'distance': 10.0, 'elevation': 15.0}},
        {'name': 'insect_right', 'primitive': 'stridulation_bed', 'kind': 'bed', 'low_hz': 4400.0, 'high_hz': 4800.0,
         'pulse_rate_hz': 6.1, 'pulse_depth': 0.15, 'gain_db': -33.0, 'spatial': {'azimuth': 65.0, 'distance': 12.0, 'elevation': 20.0}},
        {'name': 'frogs', 'primitive': 'syllable_bouts', 'kind': 'spot', 'bouts_per_min': 9.0, 'syl_per_bout': [3, 7],
         'f_start_hz': 1500.0, 'f_end_hz': 900.0, 'gain_db': -33.0, 'spatial': {'azimuth': -55.0, 'distance': 14.0, 'elevation': 0.0}},
        {'name': 'canopy_drips', 'primitive': 'impulse_cluster', 'kind': 'spot', 'event_rate': 2.0, 'freq_low': 900.0, 'freq_high': 2600.0,
         'decay_ms': 28.0, 'gain_db': -35.0, 'spatial': {'azimuth': 25.0, 'distance': 7.0, 'elevation': 30.0}},
        {'name': 'far_bird', 'primitive': 'fm_chirp_cluster', 'kind': 'spot', 'event_rate': 0.12, 'f0_low': 1800.0, 'f0_high': 3600.0,
         'gain_db': -37.0, 'spatial': {'azimuth': 40.0, 'distance': 20.0, 'elevation': 40.0}},
    ],
})


print('wrote presets to', P)
