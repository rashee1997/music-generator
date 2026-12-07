"""Write the direction sheet and the emotion arc of "Green Call and Answer".

Run from the repository root:
    python projects/afro_forest_compare/scripts/write_direction.py

The score's sha256 is read here and written into predicted_gate_conflicts, because a prediction counts as evidence
only while the score it was made against is the score that was rendered (AGENTS.md 4.3b).
"""
import hashlib
import json
import os

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCORE = os.path.join(PROJECT, 'scores', 'green_call_and_answer_score.json')

with open(SCORE, 'rb') as fh:
    SHA = hashlib.sha256(fh.read()).hexdigest()

SECTIONS = [
    ('First Light, Wet Leaves', 0.0, 7.5, 0.20, 'place',
     'the canopy is still dripping; nothing has moved yet',
     'forest bed alone, then the kora states the cell twice, a low D under it on the cello'),
    ('Kora Call', 7.5, 16.875, 0.52, 'build',
     'a balafon joins from the left, the djembe answers from the right',
     'kora and balafon run the 6/8 kumbengo; the violin speaks in the kora\'s rests, slurred'),
    ('Drum Answer', 16.875, 22.5, 0.82, 'peak',
     'the hands take over and the clearing opens',
     'meter turns to 9/8: djembe and shekere drive, kora runs birimintingo, violin sings the cell inverted and slow'),
    ('The Forest Keeps It', 22.5, 30.0, 0.30, 'button',
     'the forest comes back over the music and stays',
     'everything thins to kora fragments, one cello D and the bed; the last D5 is left to ring'),
]

SHEET = {
    'title': 'Green Call and Answer',
    'project': 'Freebuff realism comparison cue (performance features on / off)',
    'version': 1,
    'medium': 'album / standalone cue, delivered as two renders of one score',
    'brief': ('"create a 30 sec audio with and without new implemnetation ... full culture mix of westrn and afro , '
              'enviroinemnet is african deep forest us realistic ambience fro resarch" and "be creative dont lock into '
              '4/4 , use dynamic 6/8 like that" - the user\'s words, verbatim'),
    'audience': ('a listener on headphones comparing two renders of the same score; they know the forest is an African '
                 'one and will notice if the pulse squares into 4/4'),
    'purpose': ('put the listener on a Congo-basin forest floor, let a kora and a bowed violin answer each other across '
                'a 6/8 that turns to 9/8, and make the difference between a machine and a player audible in the same '
                'thirty seconds'),
    'point_of_view': ('standing still in the clearing, just off the path, at mid-morning; nobody walks, so no footfalls, '
                      'no engine, no village'),
    'job': ['place the listener in the forest before the first bar ends',
            'hand the call from the kora to the balafon to the violin, one voice at a time',
            'turn the 6/8 into 9/8 for the peak and back, so the meter is the drama'],
    'story': ('First light on wet leaves: the kora states a four-note cell over a cello D; a balafon joins from the left '
              'and a djembe from the right; the meter opens to 9/8 and the hands drive while the violin sings the cell '
              'upside down; the forest returns over everything and the last D is left ringing.'),
    'duration_s': 30.0,
    'in_point_s': 0.0,
    'out_point_s': 30.0,
    'ending': 'tail_out',
    'feel': ['warm', 'alive', 'sunlit', 'unhurried', 'grounded'],
    'avoid_feel': ['synthetic', 'robotic', 'flat', 'harsh', 'epic'],
    'sections': [{'name': n, 'start_s': a, 'end_s': b, 'energy': e, 'role': r, 'action': act, 'music': mus}
                 for n, a, b, e, r, act, mus in SECTIONS],
    'motifs': [{
        'name': 'the call',
        'first_at_s': 0.0,
        'shape': 'A-D-E-D (5-1-2-1 in D dorian): a fifth up, a step up, a step home, the last note falling on the weak part of the bar',
        'returns': ('stated bar 1, varied bar 2 (the first note shortened, the last moved), sequenced up a step at bar 7, '
                    'split between kora and violin at bars 8-9, inverted and augmented on the violin at bars 10-11, '
                    'fragmented and inverted on the kora at bars 13-15'),
    }],
    'instruments': ['kora', 'balafon', 'violin', 'cello_low', 'djembe', 'shekere', 'env:green_forest_deep'],
    'avoid_sounds': ['a 4/4 backbeat', 'a riser or a trailer hit', 'a choir pad', 'a trap hat', 'an engine or a road'],
    'pulse': 'groove',
    'tempo_bpm': [92, 100],
    'meter': {
        'plan': '6/8 for bars 1-9, 9/8 for bars 10-11, 6/8 for bars 12-15, one tempo at 96 bpm throughout',
        'why': ('6/8 is the Mande kumbengo\'s own compound pulse and the djembe\'s; the peak needs one more eighth per '
                'bar to breathe, so the meter opens to 9/8 at the drum answer and closes again for the tail. Nothing '
                'here is 4/4: a square pulse would turn a forest into a march. No metric modulation is declared, so the '
                'quarter note stays 96.'),
    },
    'key': 'D',
    'mode': 'dorian',
    'energy': 0.5,
    'space': 'green_call_and_answer_room',
    'hits_at': [16.875],
    'hits': [{'t': 16.875, 'kind': 'musical', 'sync': 'soft',
              'sound': 'the meter opens to 9/8: the djembe lands on the downbeat as the bar gets longer',
              'why': 'the piece turns here; it is a musical accent, not a cut, so a few milliseconds either way do not matter'}],
    'mix_intent': {'hero': 'kora', 'support': ['balafon', 'cello_low'], 'sits_under': ['green_forest_deep'],
                   'must_hear': ['the kora cell before 2 s', 'the balafon answering under it by 6 s',
                                 'the violin slurring its answer by 9 s'],
                   'leave_free_hz': [900, 3400]},
    'loudness_lufs': -16.0,
    'true_peak_max': -1.5,
    'delivery': {'format': 'wav', 'sample_rate': 48000, 'bit_depth': 24, 'stage': 'web',
                 'output_targets': ['stereo'],
                 'played_on': 'headphones and a laptop speaker; stereo is the only delivered format for this comparison'},
    'references': ['a kora kumbengo under a slow singing line, the colour of a West African field recording rather than a film score',
                   'a forest bed that is heard as a place, not as a pad: cicadas on top, air in the middle, no rumble under the bass',
                   'a 6/8 that limps into 9/8 for the peak instead of getting louder'],
    'spatial_staging': {
        'kora': {'azimuth': -6.0, 'elevation': 2.0, 'distance': 1.8, 'space': 'green_call_and_answer_room'},
        'balafon': {'azimuth': -34.0, 'elevation': 3.0, 'distance': 3.2, 'space': 'green_call_and_answer_room'},
        'violin': {'azimuth': 38.0, 'elevation': 6.0, 'distance': 3.6, 'space': 'green_call_and_answer_room'},
        'cello_low': {'azimuth': 14.0, 'elevation': -4.0, 'distance': 2.4, 'space': 'green_call_and_answer_room'},
        'djembe': {'azimuth': -62.0, 'elevation': -2.0, 'distance': 4.4, 'space': 'green_call_and_answer_room'},
        'shekere': {'azimuth': 58.0, 'elevation': 4.0, 'distance': 4.0, 'space': 'green_call_and_answer_room'},
    },
    'immersive': {'enabled': False,
                  'why': 'the brief asks for a stereo comparison, so the field does no job here; the space preset keeps the four reflections a clearing would have',
                  'engine': 'hoa_bus', 'anchors': ['kora'], 'movers': [], 'height': {},
                  'room_changes': [], 'must_hear': [], 'deliverables': ['stereo'],
                  'notes': 'stereo only, as the brief asks. Nothing here is a trajectory: a forest clearing heard from one place.'},
    'focus': 'melody',
    'intent': {'emotions': ['wonder', 'joyful', 'calm'], 'registers': ['documentary'],
               'scenes': ['establish', 'reveal'], 'tensions': [], 'avoid': []},
    'piece_type': 'green_call_and_answer',
    'gate_reason': ('`melodic` fits because the kora carries a figure the ear can follow; the piece extends it rather than '
                    'relaxing it, and the ambience and percussion are the arrangement the type expects, not faults.'),
    'video': {'enabled': False, 'source': None, 'fps': None, 'cuts': [], 'cut_source': None,
              'cut_sync': {'early_ms': 45, 'late_ms': 125},
              'dialogue': {'present': False, 'duck_db': -9.0, 'snr_min_db': 15.0},
              'master_profile': None, 'deliverable': None, 'preset': 'default',
              'notes': 'music-only cue: no picture.'},
    'idiom': {
        'tradition': ('Mande jeliya (kora kumbengo under a singing line, balafon interlocking, djembe bass-tone-slap) '
                      'laid against a Western bowed chamber sound (one cello pedal, one violin answer)'),
        'why': ('the brief asks for a Western/Afro mix that stays one piece: Mande practice already carries a repeating '
                'figure under a lead voice, which is the same shape a Western ground bass has, so the two inherit one '
                'pulse instead of two'),
        'conventions': [
            'a repeating kumbengo figure under the melody, and the melody itself built from short cells, not long arches',
            'the balafon and the djembe interlock rather than double: each plays the gaps of the other',
            'the violin answers in the kora\'s rests, one voice at a time (call and response)',
            'compound 6/8 felt in two dotted-quarter beats, with the hands placing the offbeats',
            'a hard wooden mallet on the bars: the attack is a knock, not a felt thud',
        ],
        'avoid_conventions': [
            'a pentatonic "African" wash over a 4/4 pop beat',
            'a djembe played as a drum kit (backbeat snare and steady hats)',
            'a Western string pad swelling under everything, which would make the fusion a film cue instead of a conversation',
            'a kora transcribed as an arpeggio generator: the kumbengo is a fixed figure with a shape, not a random pattern',
            'a "tribal" choir or animal whoops used as decoration',
        ],
        'cues': {'mode': 'D dorian, which holds B natural (the kora\'s bright sixth) and F natural (the Western minor third)',
                 'tempo': '96 bpm, the quarter steady through the meter change, no rubato',
                 'articulation': 'plucked and left to ring on the kora; slurred and bowed on the violin; bass-tone-slap on the djembe',
                 'density': 'one to three voices until the drum answer, four there, then two',
                 'ornamentation': 'one grace-note-like pickup at bar 9, never two'},
        'sources': ['knowledgebase/cultures/african.md sections 2.1 and 2.2',
                    'knowledgebase/cultures/western.md',
                    'references/scoring/genre-fusion.md section 1',
                    'reports/research_west_african_kora_and_balafon_with_western_cello_african_rainforest_bio_acoustics_and_ambience.md'],
    },
    'instrumentation': {
        'why': ('six parts that can each be heard alone - a plucked call, a struck answer, a bowed line, a floor, two '
                'hands - plus the place itself'),
        'parts': [
            {'part': 'kora', 'preset': 'kora', 'family': 'plucked', 'role': 'melody', 'bank': 'generaluser_gs (GM harp)',
             'why': 'carries the cell: the only part that states it whole, and the only voice allowed in the first seven seconds',
             'articulations': ['plucked, left to ring', 'one picked pickup at bar 9'],
             'range': 'A3-D5 written (MIDI 57-77), inside the harp\'s playable range and the kora\'s mid register'},
            {'part': 'balafon', 'preset': 'balafon', 'family': 'struck_pitched', 'role': 'ostinato',
             'bank': 'modelled (instrument_engine, instrument/2)',
             'why': 'the kumbengo\'s interlocking partner: repeated D4s that a round robin makes human, and the part the A/B comparison leans on',
             'articulations': ['hard wooden mallet, every note a fresh strike'],
             'range': 'D3-A4 written (MIDI 50-69); the model is declared for MIDI 48-84'},
            {'part': 'violin', 'preset': 'violin', 'family': 'bowed', 'role': 'counter',
             'bank': 'modelled (instrument_engine, instrument/2)',
             'why': 'the Western answer: it speaks only in the kora\'s rests, slurred, and sings the cell inverted at the peak',
             'articulations': ['slurred legato across the barline', 'one held note at the end'],
             'range': 'F4-F5 written (MIDI 65-77); the model is declared for MIDI 55-100'},
            {'part': 'cello_low', 'preset': 'cello_low', 'family': 'bowed', 'role': 'bass', 'bank': 'generaluser_gs (GM cello)',
             'why': 'the floor: one bowed note per bar, retriggered so a sampled sustain never dies, moving D-C-G-A only where the harmony turns',
             'articulations': ['arco, retriggered each bar'],
             'range': 'C2-D3 written (MIDI 36-50), the cello\'s low half'},
            {'part': 'djembe', 'preset': 'djembe', 'family': 'struck_membrane', 'role': 'drum',
             'bank': 'generaluser_gs (standard kit, world drum keys)',
             'why': 'the hands that answer the kora: bass, tone and slap on a 6/8 cycle that widens to 9/8',
             'articulations': ['bass', 'tone', 'slap'],
             'range': 'GM percussion keys 60 (slap), 63 (tone), 64 (bass)'},
            {'part': 'shekere', 'preset': 'shekere', 'family': 'struck_pitched', 'role': 'drum',
             'bank': 'generaluser_gs (standard kit, shaker)',
             'why': 'the air of the cycle: beads on the upbeats, never a hi-hat',
             'articulations': ['down-stroke on the beat', 'up-stroke in the spaces'],
             'range': 'GM percussion key 70 (maracas)'},
            {'part': 'env:green_forest_deep', 'preset': 'green_forest_deep', 'role': 'environment',
             'why': 'the place: the brief asks for the African deep forest, and the bed gives the music a floor and a ceiling',
             'range': 'n/a (no pitch)'},
        ],
        'vocabulary': ['kumbengo (the repeating figure under the lead)', 'birimintingo (the running lead passage)',
                       'bass, tone and slap (the djembe\'s three strokes)', 'arco (bowed)'],
    },
    'acoustics': {
        'why': ('a clearing is not a hall: the music has to sound outdoors, so the room is a short diffuse early '
                'reflection with the top end eaten by leaves, and distance reads as damping rather than as tail'),
        'space': 'green_call_and_answer_room',
        'room': {'geometry': 'open clearing, about 12 m across, canopy at 8-15 m',
                 'rt60_s': 1.6,
                 'materials': 'leaf litter and bare earth underfoot, trunks and foliage around, a canopy overhead that absorbs above about 2.5 kHz'},
        'sources': ['references/spatial/acoustic-laws.md (one room, shared; the space is the glue)',
                    'the shipped forest_canopy room (hf_decay 0.45, rt60 2.8) reduced to a more open clearing',
                    'KB sfx-ambience law 4 (music centred, place around it)'],
        'measurements': ['No measurement found: ESTIMATE - the 1.6 s tail and 0.7 hf_decay are starting values for an open forest, not a measured site'],
    },
    'predicted_gate_conflicts': [
        {'row': 'stem.tick',
         'why': 'the shekere plays a regular offbeat and the djembe a repeating compound cycle; a detected period on those parts is the idiom, not a defect',
         'expected': 'a period detected on the shekere or djembe part',
         'score_sha256': SHA},
    ],
    'expression': {
        'sonic_picture': ('The first ten seconds are wet leaves and a single plucked cell with a low D under it; by the '
                          'middle a wooden bar answers from the left and hands take the pulse; the last note is one D '
                          'left ringing under cicadas.'),
        'performer': ('A kora player whose thumbs keep the figure and whose index fingers take the runs; a balafon player '
                      'with a hard mallet landing a little differently each stroke; a violinist who bows across the '
                      'barline; a cellist changing bow on the bar; two hands on a djembe, one on a shekere.'),
        'producer_moves': ('let the forest duck a little under the peak and come back for the tail; keep the kora dry and '
                           'the balafon further back; no reverb on the djembe beyond the clearing; the last D not faded, '
                           'just let go.'),
        'anti_generic': ('The generic version is a pentatonic flute over a 4/4 loop with a "tribal" percussion sample and a '
                         'rain bed at -12 dB; what stops it is a real compound meter that changes, one voice at a time, '
                         'and a forest that is quieter than the music.'),
        'cues': [
            {'section': 'First Light, Wet Leaves', 'arousal': 'low', 'mode_register': 'dorian, mid',
             'tempo_trend': 'steady, no pulse yet', 'dynamics': 'p to mp', 'articulation': 'plucked, ringing',
             'timbre': 'woody and damp'},
            {'section': 'Kora Call', 'arousal': 'medium', 'mode_register': 'dorian, mid-high on the violin',
             'tempo_trend': 'steady at 96', 'dynamics': 'mp to mf', 'articulation': 'plucked against slurred',
             'timbre': 'warm, close'},
            {'section': 'Drum Answer', 'arousal': 'high', 'mode_register': 'dorian, widest',
             'tempo_trend': 'steady, the bar gets longer', 'dynamics': 'mf to f',
             'articulation': 'hands and bow, runs on the kora', 'timbre': 'bright, forward'},
            {'section': 'The Forest Keeps It', 'arousal': 'low', 'mode_register': 'dorian, low',
             'tempo_trend': 'steady, thinning', 'dynamics': 'mp to p', 'articulation': 'plucked fragments',
             'timbre': 'distant, airy'},
        ],
        'theme': {
            'contour': 'arch with a drop: up a fifth, up a step, back a step, and the second half sags',
            'interval_character': 'one leap of a fifth, otherwise steps',
            'rhythm_cell': 'long, short, short, short (dotted quarter then three eighths)',
            'why_memorable': 'the leap is the first thing heard, and its last note lands late in the bar',
            'variation_plan': 'varied at the second statement, sequenced up a step, split between kora and violin, inverted and augmented on the violin at the peak, fragmented and inverted at the end',
        },
    },
    'harmony_plan': [
        {'section': 'First Light, Wet Leaves', 'root': 'D', 'pedal': True,
         'why': 'Mande practice sits on a fixed tonality; a progression here would sound like a film cue'},
        {'section': 'Kora Call', 'root': 'D', 'move': 'the cello walks D to C and back to D under the answering phrase',
         'counter_hook': 'the violin answers a fourth below the kora\'s line'},
        {'section': 'Drum Answer', 'key': 'D dorian', 'move': 'the bass walks D-G-A across the two 9/8 bars, the widest harmony in the piece',
         'counter_hook': 'the violin sings the inverted cell while the kora runs'},
        {'section': 'The Forest Keeps It', 'root': 'D', 'pedal': True,
         'why': 'the piece has to land on the tonic and stay there while the forest takes over'},
    ],
    'notes': ('The comparison is one score rendered twice: the second render flips only presets/performance/performance.json '
              '(takes 1, variation 0, legato off). Nothing else in the project changes, so any difference in the audio is '
              'the performance layer.'),
}

with open(os.path.join(PROJECT, 'direction', 'direction_green_call_and_answer.json'), 'w',
          encoding='utf-8', newline='\n') as f:
    json.dump(SHEET, f, indent=2, ensure_ascii=False)
    f.write('\n')

ARC = {
    'name': 'emotion_arc',
    'character': ('Wonder at a place that is alive, then delight when the hands answer, then calm: the forest is the '
                  'constant and the music is what visits it.'),
    'provenance': ('The words come from the brief (quoted), from the sheet\'s feel list and section roles, and from the '
                   'research notes listed under `research`. Valence and arousal are read from '
                   'references/data/presets/intent/valence_arousal.json, never typed here.'),
    'brief': ('"create a 30 sec audio ... full culture mix of westrn and afro , enviroinemnet is african deep forest us '
              'realistic ambience fro resarch its" and "be creative dont lock into 4/4 , use dynamic 6/8 like that"'),
    'research': [
        'reports/research_west_african_kora_and_balafon_with_western_cello_african_rainforest_bio_acoustics_and_ambience.md',
        'reports/research_african_deep_forest_ambience_canopy_air_cicadas_leaf_drip_distant_birds.md',
        'knowledgebase/cultures/african.md',
    ],
    'sections': [
        {'section': 'First Light, Wet Leaves', 'emotions': ['wonder', 'calm'],
         'why': ('the brief asks for the African deep forest, and the first section is the place alone: the kora states '
                 'one cell and the forest is louder than the music, which is what makes a listener look around')},
        {'section': 'Kora Call', 'emotions': ['hopeful'],
         'why': ('the balafon and djembe enter as an answer, which is the fusion\'s turn: the research\'s call-and-response '
                 'shape (one voice at a time) is what carries the lift here rather than a louder chord')},
        {'section': 'Drum Answer', 'emotions': ['joyful'],
         'why': ('the meter opens to 9/8 and the hands take over: the brief asks for a dynamic 6/8, and its peak is the '
                 'moment the compound pulse widens, not a hit')},
        {'section': 'The Forest Keeps It', 'emotions': ['calm', 'dreamy'],
         'why': ('the brief asks for the forest as the environment, so the piece ends inside it: one D left ringing under '
                 'the cicadas, nothing resolved by force')},
    ],
}
with open(os.path.join(PROJECT, 'presets', 'gate', 'chem', 'emotion_arc.json'), 'w',
          encoding='utf-8', newline='\n') as f:
    json.dump(ARC, f, indent=2, ensure_ascii=False)
    f.write('\n')

print('score sha256', SHA)
print('wrote direction/direction_green_call_and_answer.json and presets/gate/chem/emotion_arc.json')
