"""Convert Black Jaguar (SF2/GM, projects/jaguar_chase) to VSCO (SFZ/recorded_wet, this project).

Keeps every note (t, d, p), role, timing, key, tempo, form and spatial staging from the SF2
original. Changes only the backend: instrument presets become VSCO instruments with a written
`art` per note, brass velocities are lifted so the recorded loud layers sound, and out-of-range
pitches / absent articulations are remapped inside the sampled range. The 3 modelled synths and
the night-forest environment carry over unchanged.
"""
import json, os, shutil

SRC = os.path.normpath(os.path.join(os.path.dirname(__file__), '..', '..', 'jaguar_chase'))
DST = os.path.normpath(os.path.join(os.path.dirname(__file__), '..'))

# name: (VSCO instrument, default art, boost rule)
MAP = {
    'jag_violins_trem': ('solo_violin', 'tremolo', None),
    'jag_violins_stac': ('violins', 'staccato', None),
    'jag_violins_harm': ('solo_violin', 'sustain', None),
    'jag_violas_stac': ('violas', 'staccato', None),
    'jag_celli_marc': ('celli', 'staccato', 'marc'),
    'jag_celli_sus': ('celli', 'sustain', None),
    'jag_celli_legno': ('celli', 'spiccato', None),
    'jag_basses_stac': ('contrabass', 'staccato', None),
    'jag_basses_sus': ('contrabass', 'sustain', None),
    'jag_horns_marc': ('horn', 'staccato', 'brass'),
    'jag_horns_sus': ('horn', 'sustain', 'brass'),
    'jag_trombones_marc': ('trombone', 'staccato', 'brass'),
    'jag_trombones_sus': ('trombone', 'sustain', 'brass'),
    'jag_flutes_run': ('solo_violin', 'sustain', None),
    'jag_timpani': ('timpani', 'hit', None),
    'jag_bassdrum': ('orch_perc', 'hit', None),
    'jag_conga': ('orch_perc', 'hit', None),
}

RANGES = {'violins': (55, 86), 'violas': (48, 86), 'celli': (36, 77), 'contrabass': (24, 60),
          'solo_violin': (55, 96), 'horn': (33, 77), 'trombone': (34, 70), 'timpani': (36, 60),
          'orch_perc': (32, 104)}

# spatial staging copied from the SF2 direction sheet (subagents must not redesign)
STAGE = json.load(open(os.path.join(SRC, 'direction', 'direction_chase.json')))['spatial_staging']

score = json.load(open(os.path.join(SRC, 'scores', 'chase_score.json')))
score['title'] = 'Black Jaguar (VSCO)'
score['space'] = 'amazon_jaguar__vsco_room'
score['mix_preset'] = 'amazon_jaguar__vsco_mix'
score['piece_type'] = 'amazon_jaguar__vsco'

for tr in score['tracks']:
    name = tr['name']
    if name in MAP:
        inst, art, rule = MAP[name]
        lo, hi = RANGES[inst]
        for n in tr.get('notes', []):
            p = n['p']
            while p > hi:
                p -= 12
            while p < lo:
                p += 12
            n['p'] = p
            if rule == 'brass' and n['v'] >= 80:
                n['v'] = min(127, n['v'] + 22)
            if rule == 'marc' and n['v'] >= 85:
                n['v'] = min(127, n['v'] + 15)
            n['art'] = art

json.dump(score, open(os.path.join(DST, 'scores', 'main_score.json'), 'w'), indent=2)

GAIN = {'jag_violins_trem': -6, 'jag_violins_stac': -5, 'jag_violins_harm': -8, 'jag_violas_stac': -6,
        'jag_celli_marc': -5, 'jag_celli_sus': -6, 'jag_celli_legno': -7, 'jag_basses_stac': -6,
        'jag_basses_sus': -6, 'jag_horns_marc': -4, 'jag_horns_sus': -6, 'jag_trombones_marc': -6,
        'jag_trombones_sus': -7, 'jag_flutes_run': -7, 'jag_timpani': -5, 'jag_bassdrum': -4,
        'jag_conga': -9}
ROLE = {'jag_violins_trem': 'pad', 'jag_violins_stac': 'melody', 'jag_violins_harm': 'lift',
        'jag_violas_stac': 'chord', 'jag_celli_marc': 'bass', 'jag_celli_sus': 'bass',
        'jag_celli_legno': 'chord', 'jag_basses_stac': 'bass', 'jag_basses_sus': 'bass',
        'jag_horns_marc': 'melody', 'jag_horns_sus': 'chord', 'jag_trombones_marc': 'chord',
        'jag_trombones_sus': 'chord', 'jag_flutes_run': 'counter', 'jag_timpani': 'drum',
        'jag_bassdrum': 'drum', 'jag_conga': 'drum'}
WET = {'jag_violins_trem': 0.15, 'jag_violins_stac': 0.12, 'jag_violins_harm': 0.2, 'jag_violas_stac': 0.12,
       'jag_celli_marc': 0.1, 'jag_celli_sus': 0.12, 'jag_celli_legno': 0.1, 'jag_basses_stac': 0.08,
       'jag_basses_sus': 0.1, 'jag_horns_marc': 0.15, 'jag_horns_sus': 0.16, 'jag_trombones_marc': 0.15,
       'jag_trombones_sus': 0.16, 'jag_flutes_run': 0.15, 'jag_timpani': 0.16, 'jag_bassdrum': 0.14,
       'jag_conga': 0.15}

os.makedirs(os.path.join(DST, 'presets', 'instruments'), exist_ok=True)
for name, (inst, art, _rule) in MAP.items():
    s = STAGE[name]
    preset = {
        'name': name,
        'character': f'{name} of the VSCO chase orchestra: VSCO {inst} ({art}).',
        'description': f'{name} played by VSCO 2 Community Edition {inst}, articulation {art} (recorded, chamber room in the sample). Notes carry art={art}; velocities are written to the recorded layers.',
        'family': 'bowed' if inst in ('violins', 'violas', 'celli', 'contrabass', 'solo_violin') else
                  ('blown_brass' if inst in ('horn', 'trombone') else 'percussion'),
        'role': ROLE[name],
        'humanize': {'preset': 'natural', 'timing_ms': 12.0 if ROLE[name] == 'drum' else 8.0, 'drift_ms': 8.0,
                     'vel_sigma': 7.0 if ROLE[name] == 'drum' else 5.0},
        'spatial': {'azimuth': float(s['azimuth']), 'distance': float(s['distance']),
                    'elevation': float(s.get('elevation', 0))},
        'sfz': {'library': 'vsco2_ce', 'instrument': inst, 'articulation_default': art,
                'cc': 'none', 'trim_db': GAIN[name], 'tail_s': 2.5},
        'gain_db': GAIN[name],
        'reverb': WET[name],
        'sources': [
            'VSCO 2 Community Edition (CC0 1.0, Versilian Studios): references/data/presets/sfzlib/vsco2_ce.json, ranges measured from the patch regions. No GM fallback.',
            'Libs symlinked from projects/ares_iron_rain (F:/music-generator-libs/ares_iron_rain/libs); no samples downloaded.',
            'STARTING VALUE: gain_db is a starting level for the recorded layer balance; measure against the SF2 twin and adjust from measurement (lessons E21, A10).',
        ],
    }
    json.dump(preset, open(os.path.join(DST, 'presets', 'instruments', name + '.json'), 'w'), indent=2)

# carry over modelled synths + night-forest env from the SF2 project
for p in ('jag_synth_cluster', 'jag_synth_drone', 'jag_synth_breath'):
    shutil.copy(os.path.join(SRC, 'presets', 'instruments', p + '.json'),
                os.path.join(DST, 'presets', 'instruments', p + '.json'))
os.makedirs(os.path.join(DST, 'presets', 'environments'), exist_ok=True)
shutil.copy(os.path.join(SRC, 'presets', 'environments', 'amazon_night_forest.json'),
            os.path.join(DST, 'presets', 'environments', 'amazon_night_forest.json'))

# remove scaffold demo instruments (not part of this piece)
for p in ('lead_flute', 'warm_piano', 'acoustic_bass'):
    f = os.path.join(DST, 'presets', 'instruments', p + '.json')
    if os.path.exists(f):
        os.remove(f)

# space: same night forest, renamed for this project
space = json.load(open(os.path.join(SRC, 'presets', 'spaces', 'black_jaguar_room.json')))
space['name'] = 'amazon_jaguar__vsco_room'
json.dump(space, open(os.path.join(DST, 'presets', 'spaces', 'amazon_jaguar__vsco_room.json'), 'w'), indent=2)

# mix: same intent as the SF2 mix, VSCO track names already match; levels are starting values
mix = json.load(open(os.path.join(SRC, 'presets', 'mix', 'black_jaguar_mix.json')))
mix['name'] = 'amazon_jaguar__vsco_mix'
mix['character'] += ' VSCO recorded_wet: samples carry their room, so reverb sends stay small (the engine scales them by 1-dryness) and the recorded stereo pairs are kept.'
json.dump(mix, open(os.path.join(DST, 'presets', 'mix', 'amazon_jaguar__vsco_mix.json'), 'w'), indent=2)

# gate profile: same chase rows as the SF2 project's, renamed for this piece
gate = json.load(open(os.path.join(SRC, 'presets', 'gate', 'cinematic_chase.json')))
gate['name'] = 'amazon_jaguar__vsco'
gate['character'] = 'a pure-music cinematic chase (stare, build, climax, outro) on a locked tempo, played by recorded VSCO samples: ostinati and dissonance are the point, but the cue must stay smooth enough to be pleasant and must end on a clear release into the forest'
json.dump(gate, open(os.path.join(DST, 'presets', 'gate', 'amazon_jaguar__vsco.json'), 'w'), indent=2)

# emotion arc: adapt the SF2 one
arc = json.load(open(os.path.join(SRC, 'presets', 'gate', 'chem', 'emotion_arc.json')))
arc['brief'] = 'recreate the Amazon Jaguar SF2 chase cue in VSCO (symlinked libs from ares), add Hollywood magic to avoid retro game style'
arc['research'] = ['reports/research_amazon_jaguar_chase_cinematic_vsco.md']
json.dump(arc, open(os.path.join(DST, 'presets', 'gate', 'chem', 'emotion_arc.json'), 'w'), indent=2)

# direction sheet: adapt the SF2 one
sheet = json.load(open(os.path.join(SRC, 'direction', 'direction_chase.json')))
sheet['title'] = 'Black Jaguar (VSCO)'
sheet['project'] = 'jaguar_vsco / amazon-jaguar-vsco'
sheet['piece_type'] = 'amazon_jaguar__vsco'
sheet['space'] = 'amazon_jaguar__vsco_room'
sheet['brief'] = 'recreate the Amazon Jaguar SF2 chase cue in VSCO, symlinked libs from the ares project, Hollywood magic to avoid retro game style'
sheet['gate_reason'] = 'cinematic chase: the piece\'s own gate profile (presets/gate/amazon_jaguar__vsco.json) extends tense and targets low roughness with a clear outro release'
sheet['notes'] = 'VSCO (recorded_wet) recreation of the Black Jaguar SF2 chase. Soul kept: D minor, 134 BPM, D-Eb pulse, stare/build/chase/climax/close/outro, night-forest bed. Backend changed: SoundFont orchestra -> VSCO 2 CE via symlinked libs (F:/music-generator-libs/ares_iron_rain/libs). 3 modelled synths kept for cluster/drone/breath tension.'
sheet['instrumentation']['why'] = 'VSCO recorded orchestra carries the soul (recorded velocity layers replace the SF2 velocity law); three modelled synths add high tension the bank cannot make (cluster, sine drone, breath noise). Solo violin replaces flute runs (Woodwinds part not in the symlinked library); strings play the run line as doubling.'
for part in sheet['instrumentation']['parts']:
    name = part['part']
    if name == 'flute runs':
        part['part'] = 'solo violin runs (flute replacement)'
        part['why'] = 'the run line doubled in solo violin: Woodwinds samples are not in the symlinked library, so the top line is strings (VSCO)'
    elif name in ('strings', 'col legno cellos', 'brass', 'timpani', 'bass drum', 'conga'):
        part['why'] = part['why'].replace('(SoundFont)', '(VSCO recorded)')
json.dump(sheet, open(os.path.join(DST, 'direction', 'direction_sheet.json'), 'w'), indent=2)

brief = {
    'idea': 'A jaguar stares in the Amazon night and the chase runs until the forest alone is left: recorded VSCO strings hammer a D-Eb minor-second heartbeat under brass and drums, with three modelled synths carrying the breath of the jungle overhead.',
    'hook': {'track': 'jag_celli_marc', 'at_bar': 6, 'shape': 'D-Eb repeated: minor-second pulse, quarters into eighths into sixteenths; never resolved until the outro'},
    'form': ['Stare: low D drone, rising solo-violin tremolo, glassy harmonic; nothing moves.',
             'Build: the pulse starts in celli/basses, quarters then eighths.',
             'Chase: marcato eighths, horn/trombone accents, drums follow the strings, solo-violin runs.',
             'Climax: sixteenth spiccato, syncopated conga/timpani, synth cluster and drone at full tension; two stop-time slams.',
             'Close: same pulse a semitone up; outro: one slam and the forest alone.'],
    'orchestration': ['Celli + contrabass carry the D-Eb pulse, doubled at the octave; solo violin carries the tremolo and the run line.',
                     'Horn/trombone marcato accents behind the strings; climaxes written at top velocity so the brassy layer sounds.',
                     'Timpani, bass drum (GM kit slot) and conga-slot percussion follow the strings; one hit shape per part.',
                     'Forest bed thin and ducked under hits; synth cluster/drone/breath overhead only on the pulse peaks.'],
    'bold_choices': [
        {'choice': 'Recreate the SF2 cue in VSCO recorded_wet instead of another GM render.',
         'why': 'A one-layer SoundFont cannot do recorded dynamics; VSCO velocity layers, round robin and recorded room are the Hollywood difference, not EQ.',
         'evidence': 'every VSCO part resolves recorded_wet in the render log; brass climaxes written >= v95'},
        {'choice': 'Solo violin plays both the tremolo and the flute-run line.',
         'why': 'The Woodwinds part is not in the symlinked library; the run line as strings doubling keeps the chase exposed without a download.',
         'evidence': 'jag_violins_trem and jag_flutes_run both on solo_violin, different spatial positions'},
        {'choice': 'Marcato and col legno become staccato/spiccato at written top velocity.',
         'why': 'VSCO has no marcato or col-legno patch; the library\'s staccato/spiccato recordings at ff carry the attack without a fake articulation.',
         'evidence': 'jag_celli_marc and jag_celli_legno on celli staccato/spiccato; stated in the report, not hidden'}],
    'generic_version': 'A 4/4 trailer with a braam on the downbeat, taiko and a choir pad, a riser into every cut and a heroic major cadence.',
    'copy_ok': ['jag_basses_sus', 'forest_night'],
    'max_copy_share': 0.5,
}
os.makedirs(os.path.join(DST, 'direction'), exist_ok=True)
json.dump(brief, open(os.path.join(DST, 'direction', 'composer_brief.json'), 'w'), indent=2)

print('wrote score + presets + direction to', DST)
