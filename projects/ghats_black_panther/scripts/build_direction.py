#!/usr/bin/env python3
"""build_direction.py - writes direction/direction_sheet.json, direction/composer_brief.json and the emotion arc for Karimpuli.
Intent only: sections, hits, parts and why. Notes are scores/; sounds are presets/."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import piece_data as P

NOTE = 'reports/research_western_ghats_kerala_night_rainforest_black_panther_chase_chenda_orchestral_action.md'
BRIEF = ("Delete the project, create from scratch, every sec should be twists and turns, escape, forest ambiance alive in full length and end with "
         "forest ambience only by zeroing the instruments because chase over; change the forest to western ghats deep forest in Kerala and use chendai, "
         "and western mix like pulimurugan action movies. (earlier, same piece: a 2 minute immersive black panther chase in deep night forest, the listener is the one chased, "
         "stereo and 8 channel, ambisonic, ADM objects; hybrid instruments; real orchestra, no SFX, only ambience and music; not crying instruments.)")

TITLE = 'Karimpuli: Black Panther in the Ghats'
secs_text = {
    'eyes': ('You stand still under the canopy. Something dark has been looking at you.', 'A sub swell, a high string shiver, the first chenda ticks. The forest is full around you.'),
    'bolt': ('It comes. You run.', 'The 144 bpm engine starts on bar 3: chenda uruttu sixteenths, cello and bass ostinato, snare, bass drum. The grouping changes every bar.'),
    'dodge': ('Roots, a stream bank, a fallen trunk: every few seconds a new turn.', 'Stop-time swipe at 16.7 s, then a key lift at the fork; breaks where only chenda and snare run; ledge bars where the strings thin to cellos.'),
    'ravine': ('Downhill into the ravine, the cat on the slope above and then beside you.', 'Tutti brass stabs on the group starts, climbing ostinati, a hit at 33.3 s and the dive at 46.7 s.'),
    'hide': ('You wedge under a root. The cat circles. You cannot stop breathing.', 'Energy falls to a tremolo, a low chenda ghost and the sub; the forest steps forward; no pulse is allowed to settle.'),
    'flank': ('It has cut across the hill and is in front of you.', 'The engine comes back off the beat: new grouping, key lifted, solo violin stabs circling behind, a hit at 73.3 s.'),
    'leap': ('The last slope: open ground, the cat on your shoulder, a gorge.', 'Everything, tutti, climbing; a hit at 90 s; the whole orchestra locks on the downbeats into the final jump.'),
    'final': ('You jump the gorge. It does not.', 'One last braam at 98.75 s. The last chord rings and decays into the forest; by 103.5 s every instrument is at zero.'),
    'forest': ('Nothing is left but the night.', 'No instrument at all: the Western Ghats forest alone, frogs and insects first, then the owl and the deer.'),
}
sections = []
for n, a, z, e, r in P.sec_times():
    act, mus = secs_text[n]
    sections.append({'name': n, 'start_s': round(a, 3), 'end_s': round(z, 3), 'energy': e, 'role': r, 'action': act, 'music': mus})

PARTS = [
 ('ghats_night', 'ghats_night', 'synth', 'environment', 'the only ambience: a modelled Kerala forest, alive for all 120 s and alone for the last 20', 'biome/1 modelled fauna and physics (env:ghats_night)', [('a stock rainforest loop', 'it would be dead air between loops and cannot answer the score')], ['sustained'], 'n/a'),
 ('chenda_uruttu', 'chenda_uru', 'struck_membrane', 'drum', 'the treble chenda is the melam engine of the chase: sixteenths, accents on the changing groups, rolls into every turn', 'hybrid:chenda_uru (modelled chenda head + sampled tom body) INVENTED', [('GM taiko / tom kit', 'a Japanese or Western drum: the brief names the chenda'), ('a hand drum sample', 'no recorded chenda library is available')], ['staccato', 'marcato', 'roll'], 'A3-C6 (three stroke types)'),
 ('chenda_veekku', 'chenda_vee', 'struck_membrane', 'drum', 'the bass chenda keeps the thalam: one low stroke on every group start, so the listener can follow the twist by ear', 'hybrid:chenda_vee (modelled bass chenda + sampled taiko body) INVENTED', [('timpani only', 'it keeps no Kerala grammar')], ['marcato'], 'E2-D4'),
 ('contact_sub', 'contact_sub', 'struck_membrane', 'bass', 'weight under every turn and each hit: the low end the references carry', 'hybrid:contact_sub (timpani model + sampled timpani)', [('synth sub', 'says thriller, not forest')], ['marcato'], 'D2-A2'),
 ('braam', 'braam', 'blown_brass', 'drone', 'the Western action hit at each contact: a modelled low brass swell on a sampled body', 'hybrid:braam (trumpet model + sampled tuba) INVENTED', [('a synth braam', 'less physical')], ['marcato'], 'D3-G3'),
 ('violin_tense', 'violin_stab', 'bowed', 'counter', 'the cat circling: short stabs, never a held or crying line', 'hybrid:violin_stab (bowed-string model + sampled violin) INVENTED', [('a held solo violin', 'it cries; the brief forbids it')], ['spiccato', 'staccato'], 'G4-G6'),
 ('basses_spic', 'orch_basses_spic', 'bowed', 'bass', 'the sixteenth-note engine under everything', 'VSCO 2 CE basses spiccato (SFZ, CPU renderer, recorded_wet)', [('synth bass', 'it is the game version')], ['spiccato'], 'E1-G2'),
 ('basses_sus', 'orch_basses_sus', 'bowed', 'bass', 'a held root under the hide and the contacts', 'VSCO 2 CE basses sustain (SFZ, recorded_wet)', [('a pad', 'a pad is a bed with no bow')], ['sustained'], 'E1-G2'),
 ('cellos_spic', 'orch_cellos_spic', 'bowed', 'ostinato', 'the octave-leaping ostinato that carries the grouping', 'VSCO 2 CE cellos spiccato (SFZ, recorded_wet)', [('piano ostinato', 'the brief left the piano behind')], ['spiccato'], 'C2-C4'),
 ('cellos_trem', 'orch_cellos_trem', 'bowed', 'texture', 'the shimmer under the hide and the ledge bars', 'VSCO 2 CE cellos tremolo (SFZ, recorded_wet)', [], ['tremolo'], 'C2-C4'),
 ('violins_spic', 'orch_violins_spic', 'bowed', 'ostinato', 'off-beat sixteenths against the cellos: the second hand of the engine', 'VSCO 2 CE violins spiccato (SFZ, recorded_wet)', [], ['spiccato'], 'G3-G6'),
 ('violins_trem', 'orch_violins_trem', 'bowed', 'counter', 'tremolo swells into each turn and the high shiver in the eyes', 'VSCO 2 CE violins tremolo (SFZ, recorded_wet)', [], ['tremolo'], 'G4-G6'),
 ('solo_spic', 'orch_violin_solo_spic', 'bowed', 'counter', 'a recorded solo violin shadowing the hybrid violin stabs', 'VSCO 2 CE solo violin spiccato (SFZ, recorded_wet)', [], ['spiccato'], 'G3-G6'),
 ('solo_trem', 'orch_violin_solo_trem', 'bowed', 'counter', 'the solo tremolo on the contacts', 'VSCO 2 CE solo violin tremolo (SFZ, recorded_wet)', [], ['tremolo'], 'G4-G6'),
 ('horns_stac', 'orch_horns_stac', 'blown_brass', 'chord', 'the horn stabs and the brass motif that answer each hit', 'VSCO 2 CE horns staccato (SFZ, recorded_wet)', [], ['staccato'], 'C2-C5'),
 ('horns_sus', 'orch_horns_sus', 'blown_brass', 'counter', 'a held horn fifth in the eyes and the hide', 'VSCO 2 CE horns sustain (SFZ, recorded_wet)', [], ['sustained'], 'C2-C5'),
 ('trombones_stac', 'orch_trombones_stac', 'blown_brass', 'chord', 'the low brass stabs on the group starts', 'VSCO 2 CE trombones staccato (SFZ, recorded_wet)', [], ['staccato'], 'E1-G4'),
 ('trombones_sus', 'orch_trombones_sus', 'blown_brass', 'pad', 'the sustained brass chord on each contact', 'VSCO 2 CE trombones sustain (SFZ, recorded_wet)', [], ['sustained'], 'E1-G4'),
 ('tuba_stac', 'orch_tuba_stac', 'blown_brass', 'bass', 'tuba stabs with the bass drum on the biggest group starts', 'VSCO 2 CE tuba staccato (SFZ, recorded_wet)', [], ['staccato'], 'D1-F3'),
 ('tuba_sus', 'orch_tuba_sus', 'blown_brass', 'bass', 'the sustained tuba root on each contact', 'VSCO 2 CE tuba sustain (SFZ, recorded_wet)', [], ['sustained'], 'D1-F3'),
 ('snare', 'orch_snare', 'struck_membrane', 'drum', 'the western snare: backbeats and ghost sixteenths under the chenda, rolls into each hit', 'VSCO 2 CE snare (SFZ, recorded_wet)', [], ['marcato', 'roll'], 'n/a'),
 ('bass_drum', 'orch_bass_drum', 'struck_membrane', 'drum', 'the bass drum on the group starts: the weight of a western action cue', 'VSCO 2 CE bass drum (SFZ, recorded_wet)', [], ['marcato'], 'n/a'),
]
parts = []
for part, preset, fam, role, why, backend, rej, arts, rng in PARTS:
    rej = rej or [('the General MIDI program of the same name', 'a one-layer SoundFont is the fallback; the VSCO 2 CE recording carries a real hall and real dynamics layers')]
    parts.append({'part': part, 'preset': preset, 'family': fam, 'role': role, 'why': why, 'backend': backend,
                  'rejected': [{'instrument': a, 'because': b} for a, b in rej], 'articulations': arts, 'range': rng})
names = [p[0] for p in PARTS]

SP = {k: {'azimuth': a, 'elevation': e, 'distance': dist, 'space': 'karimpuli__black_panther_in_the_ghats_room'} for k, (a, e, dist) in P.SP.items()}

d = {
 'title': TITLE, 'project': 'Standalone 2-minute immersive cue (stereo, 7.1, AmbiX, ADM)', 'version': 1,
 'medium': 'immersive audio piece for headphones and speakers: a hybrid-orchestral action cue with chenda over a Kerala night-forest ambience',
 'brief': BRIEF,
 'audience': 'A listener on headphones or a speaker array, eyes closed; no picture; no knowledge of the story beyond the title.',
 'purpose': 'Put the listener inside the body of the person being hunted, with a turn, a dodge or a hit every second, ending in the forest alone.',
 'point_of_view': 'First person: the listener is the one chased. The chase is told by the music (the chenda and the orchestra) over a living forest; nothing is a sound effect or foley.',
 'job': ['Change something every bar: the grouping of the sixteenths, the root, the texture or the place in the field',
         'Land five near-misses and the final jump as hits with a clear stop and re-entry',
         'Keep the Western Ghats forest alive for the whole length and alone for the last 20 s',
         'Sound like a Malayalam action film cue: a hybrid-orchestral engine with the chenda in front'],
 'story': 'A melanistic leopard hunts you through a Kerala evergreen forest at night: you dodge, drop into a ravine, hide, are flanked and jump a gorge at 100 s, and when the music is set to zero the forest closes over everything.',
 'duration_s': P.DUR_S, 'in_point_s': 0.0, 'out_point_s': P.DUR_S, 'ending': 'tail_out',
 'feel': ['hunted', 'relentless', 'twisting', 'close', 'dark', 'powerful'],
 'avoid_feel': ['crying', 'lamenting', 'sad', 'grief', 'triumphant', 'comic', 'flat', 'robotic', 'game-like', 'cautious'],
 'sections': sections,
 'motifs': [{'name': 'karimpuli call', 'first_at_s': round(P.bar_t(11) + P.BEAT_S, 3),
             'shape': 'horns and trombones in unison: D, Eb, D, G (a fourth up), long-short-short-long over the stop-time beats of a hit bar',
             'returns': 'at every hit bar (21, 29, 45, 55), inverted at 29 and lifted a minor third at 45; at 98.75 s it is the last thing played'}],
 'instruments': names,
 'avoid_sounds': ['any sound effect or foley: paws, steps, breath, claws, a cat voice, splashes', 'crying or lamenting strings (a held vibrato violin line, duduk, erhu)',
                  'a General MIDI pad or choir as a bed', 'any instrument after 100.0 s', 'a piano or a taiko kit standing in for the chenda'],
 'pulse': '4/4 at 144 bpm: sixteenth-note engine; the accents regroup every bar (3+3+3+3+2+2, 3+3+2+3+3+2, 2+2+3+3+3+3, 4+4+4+4, 5+3+5+3 and others)',
 'tempo_bpm': [144, 144],
 'meter': {'plan': '4/4 at 144 bpm throughout (60 bars of 1.667 s = the chase, 12 bars of forest)',
           'why': 'The pulse is the subject: an action engine that must stay readable while it twists. The twist is the grouping of the sixteenths inside a steady bar, so the listener can always find the downbeat and still never hear the same bar twice.',
           'considered': [
               {'meter': '7/8 (2+2+3)', 'rejected_because': 'the previous version of this cue ran it at 84 bpm and the user heard a cautious walk, not a chase; a fixed odd bar also repeats its own twist'},
               {'meter': '6/8 or a changing talam bar by bar', 'rejected_because': 'it fits the chenda but breaks the hard downbeat the brass and the hits need; changing the grouping inside 4/4 twists faster'},
               {'meter': '5/4', 'rejected_because': 'a limp: right for a wounded animal, wrong for a burst'}]},
 'key': 'D', 'mode': 'phrygian', 'energy': 0.85, 'space': 'karimpuli__black_panther_in_the_ghats_room',
 'hits_at': P.HITS_S,
 'hits': [{'t': t, 'kind': 'musical', 'sync': 'soft', 'sound': 'braam, contact_sub, tutti brass and the call', 'why': w}
          for t, w in zip(P.HITS_S, ['first near-miss: the cat swipes and you are one step ahead', 'second swipe at the end of the stream bank', 'the dive over the ridge into the hide',
                                     'the flank: it is in front of you', 'the leap onto your back misses by a hand', 'the jump of the gorge'])],
 'mix_intent': {'hero': 'chenda_uruttu', 'support': ['snare', 'bass_drum', 'cellos_spic', 'violins_spic', 'horns_stac', 'braam', 'contact_sub'], 'sits_under': ['ghats_night'],
                'must_hear': ['the chenda rolls into each turn', 'the grouping changing every bar', 'five near-miss hits with a stop', 'the forest alive underneath all of it', 'nothing but the forest from 100 s'],
                'leave_free_hz': []},
 'loudness_lufs': -16.0, 'true_peak_max': -1.5,
 'delivery': {'format': 'wav', 'sample_rate': 48000, 'bit_depth': 24, 'stage': 'cinema / immersive headphone and speaker', 'output_targets': ['stereo', 'immersive_7_1', 'ambix', 'adm_bw64']},
 'references': ['Malayalam action-film scoring (the Pulimurugan soundtrack, Gopi Sundar): a Western hybrid-orchestral engine with Kerala percussion in front (the brief names it; no source analysed the score, see the research note)',
                'chenda melam: the uruttu and veekku roles (Wikipedia, Kerala Tourism)'],
 'idiom': {'tradition': 'Kerala chenda melam inside a Western hybrid-orchestral action cue',
           'why': 'the region supplies the drum and the night forest; the Western action vocabulary supplies the engine, the brass hits and the stops',
           'conventions': ['the veekku keeps the thalam and the uruttu plays the fast figures (Kerala Tourism, Wikipedia)', 'an ostinato keeps its shape and its accents move', 'a hit is a stop: the world stops for a beat, then the engine re-enters'],
           'avoid_conventions': ['a generic tribal drum loop', 'a sustained mournful violin line', 'a sacred temple repertoire used as a prop'],
           'cues': {'mode': 'D phrygian: the Eb is the cat; lifts of a minor third at the forks', 'tempo': '144 bpm constant: the chase accelerates by density and regrouping, not by tempo',
                    'articulation': 'short and driven: spiccato, staccato, marcato; no legato', 'density': 'full engine, break, thin ledge, tutti, hide, full again, then nothing but the forest',
                    'ornamentation': 'chenda rolls into every second turn'},
           'sources': [NOTE]},
 'instrumentation': {'why': 'recorded orchestral sections (VSCO 2 CE) give the Western action body; the hybrids (modelled chenda, braam, sub, violin) are the voices no library has; the biome is the bed', 'parts': parts},
 'acoustics': {'why': 'a person under a dense evergreen canopy at night: short, damp, absorbent; the tail comes from trunks, not from a hall', 'space': 'karimpuli__black_panther_in_the_ghats_room',
               'room': {'geometry': 'forest interior about 30 m wide, trunks as scatterers, a 30 m canopy, a soft floor of litter', 'rt60_s': [0.5, 1.0], 'materials': 'wet leaf litter (absorbent), thick trunks, dense foliage'},
               'sources': [NOTE], 'measurements': ['No measurement found: ESTIMATE the reverberation time from the brief; foliage attenuation 0.019 dB/kHz/m from a French Guiana measurement (https://arxiv.org/pdf/2211.16077), applied to a Kerala evergreen canopy as a stand-in']},
 'predicted_gate_conflicts': [],
 'spatial_staging': {n: SP.get(n, {'azimuth': 0, 'elevation': 0, 'distance': 6.0, 'space': 'karimpuli__black_panther_in_the_ghats_room'}) for n in names},
 'immersive': {'enabled': True, 'why': 'the cat is a violin and a chenda that circle you; the orchestra is a wall in front and the forest is everything else. Stereo can only say behind; the field says where.',
               'engine': 'hoa_bus', 'anchors': [n for n in names if n not in ('violin_tense', 'chenda_uruttu')],
               'movers': [{'part': 'violin_tense', 'why': 'the cat: you hear which way it closes from', 'path': 'ahead-left at 4 s, behind-left at 30 s, behind-right at 60 s, right at 85 s, overhead at 98 s'},
                          {'part': 'chenda_uruttu', 'why': 'the uruttu runs round you like the runner turning', 'path': 'a slow circle, left to behind to right, reversing at each hit'}],
               'height': {'violin_tense': 8.0}, 'room_changes': [], 'must_hear': ['the violin behind you at 30 s and 60 s', 'the chenda circling', 'the forest all round in the last 20 s'],
               'deliverables': ['stereo', 'immersive_7_1', 'ambix', 'adm_bw64'],
               'notes': 'stereo first; immersive_7_1 is the 8-channel (7.1) file; ambix is the 36-channel fifth-order sound field; adm_bw64 is the object file.'},
 'expression': {'sonic_picture': 'First 3 s: a close, damp Kerala night, frogs on the left, insects all round, a sub swell under it; at 3.3 s the engine bursts in. Middle: chenda in front, strings and brass pushing, snare behind; the forest never leaves. Last 20 s: only the forest.',
                'performer': 'The melam player plays the uruttu hard and just ahead of the beat on the accents; the snare player is under stress; the brass attacks the downbeats.',
                'producer_moves': 'Five stop-time hits; two breaks with only chenda and snare; a hide with the orchestra pulled back to tremolo; a key lift at the fork; every instrument set to zero at 100.0 s.',
                'anti_generic': 'The generic version is a 4/4 taiko-and-strings chase with a riser. What stops this being it is a regrouping of the sixteenths every bar, a chenda that leads, a forest that stays alive and a full stop at 100 s.',
                'cues': [{'section': n, 'arousal': a, 'mode_register': m, 'tempo_trend': t, 'dynamics': dy, 'articulation': ar, 'timbre': tb} for n, a, m, t, dy, ar, tb in [
                    ('eyes', 'low', 'D pedal, high shiver', 'no pulse', 'pp', 'tenuto', 'sub, shiver, ticks'),
                    ('bolt', 'high', 'D phrygian, low register', 'engine starts', 'f', 'staccato', 'chenda, cellos, snare'),
                    ('dodge', 'high', 'D then F after the fork', 'regrouping every bar', 'f to ff', 'staccato', 'chenda, brass stabs'),
                    ('ravine', 'peak', 'D and Eb, climbing', 'hits and dives', 'ff', 'marcato', 'tutti'),
                    ('hide', 'mid', 'D pedal, tremolo', 'pulse refused', 'p', 'tremolo', 'strings, sub, ghosts'),
                    ('flank', 'peak', 'G and Bb lifts', 'off the beat', 'ff', 'marcato', 'tutti, solo violin'),
                    ('leap', 'peak', 'Bb to D climb', 'locked downbeats', 'fff', 'marcato', 'everything'),
                    ('final', 'peak', 'D and Eb', 'the last hit', 'fff', 'marcato', 'braam, tutti'),
                    ('forest', 'low', 'none', 'none', 'natural', 'none', 'the forest alone')]]},
 'harmony_plan': [{'section': 'eyes', 'root': 'D pedal', 'pedal': True, 'why': 'nothing has moved yet; a sub D and a high shiver'},
                  {'section': 'bolt', 'move': 'D with an Eb at the dodges', 'why': 'the semitone is the cat'},
                  {'section': 'dodge', 'move': 'D to F at the fork, back to D', 'why': 'a minor-third lift is the turn in the path'},
                  {'section': 'ravine', 'move': 'D, Eb, D descending in the dive', 'why': 'down the slope'},
                  {'section': 'hide', 'root': 'D pedal', 'pedal': True, 'why': 'the pulse is refused; the root stays still'},
                  {'section': 'flank', 'move': 'G then Bb lifts', 'why': 'the cat is ahead of you, so the harmony turns'},
                  {'section': 'leap', 'move': 'Bb climbing to D', 'why': 'the gorge: everything leans toward the final D'},
                  {'section': 'final', 'root': 'D', 'why': 'the last hit lands on the home note'},
                  {'section': 'forest', 'root': 'none', 'why': 'only the forest'}],
 'focus': 'groove',
 'intent': {'emotions': ['tense', 'scary'], 'registers': ['cinematic'], 'scenes': ['build', 'arrival'], 'tensions': ['ostinato', 'silence_before'], 'avoid': ['joyful', 'playful']},
 'piece_type': 'karimpuli__black_panther_in_the_ghats',
 'gate_reason': "the piece's own profile (extends tense): a dense, pulse-led, regrouping chase with five declared stops and 20 s of forest only",
 'video': {'enabled': False, 'source': None, 'fps': None, 'cuts': [], 'cut_source': None, 'cut_sync': {'early_ms': 45, 'late_ms': 125}, 'dialogue': {'present': False, 'duck_db': -9.0, 'snr_min_db': 15.0}, 'master_profile': None, 'deliverables': []},
 'notes': 'Restart from scratch on a new brief (Kerala Ghats, chenda, Western action). Music and ambience only: no SFX or foley. Every instrument stops at 100.0 s; 100-120 s is the biome alone.',
}
(HERE / 'direction').mkdir(exist_ok=True)
json.dump(d, open(HERE / 'direction' / 'direction_sheet.json', 'w'), indent=1)

cb = {'idea': 'A person is hunted by a black leopard through a Kerala evergreen forest at night; the sixteenth-note engine regroups every bar so no second is the same, five near-misses stop the world, and at 100 s every instrument is set to zero and the forest is all that is left.',
      'hook': {'track': 'horns_stac', 'at_bar': 11, 'shape': 'the karimpuli call: D, Eb, D, G in unison horns and trombones, long-short-short-long, over the stop-time beats of the first hit'},
      'form': ['eyes (bars 1-2): sub, shiver, chenda ticks', 'bolt (3-10): the engine and the first turns', 'dodge (11-20): hit, fork and key lift, a break and a ledge',
               'ravine (21-29): tutti and the dive', 'hide (30-34): tremolo and ghosts', 'flank (35-46): the engine returns off the beat',
               'leap (47-59): everything, climbing', 'final (60): the last hit; zero at 100 s', 'forest (61-72): the biome alone'],
      'orchestration': ['chenda uruttu and veekku in front: sixteenths, rolls, the thalam', 'cellos and basses spiccato as the engine; violins off the beat', 'brass stabs on the group starts, braam on the hits',
                        'snare backbeats and rolls; bass drum on the downbeats', 'violin_tense and the solo violin circle', 'the ghats_night biome under all of it'],
      'bold_choices': [{'choice': 'Regroup the sixteenths every bar (3+3+3+3+2+2, 3+3+2+3+3+2, 2+2+3+3+3+3, 4+4+4+4, 5+3+5+3...)', 'why': 'the twist is the accent, not the meter: the downbeat stays findable and the bar is never repeated', 'evidence': 'scores/ tracks chenda_uruttu, chenda_veekku, cellos_spic by bar'},
                       {'choice': 'Set every instrument to zero at 100.0 s and leave the forest alone for 20 s', 'why': 'the chase is over: the ending is what the forest does without us', 'evidence': 'no track has a note after 100.0 s; ghats_night runs the full length'},
                       {'choice': 'Chenda hybrid in front of a recorded Western orchestra', 'why': 'the brief wants chenda and a Pulimurugan-like Western action mix: one grid, two worlds', 'evidence': 'chenda_uruttu/chenda_veekku with the orch_* parts'}],
      'generic_version': 'A 4/4 taiko-and-strings chase with a riser, a rainforest loop under it and a fade-out.',
      'copy_ok': ['chenda_veekku', 'basses_spic', 'bass_drum', 'snare', 'contact_sub', 'cellos_spic', 'violins_spic', 'chenda_uruttu'], 'max_copy_share': 0.6}
json.dump(cb, open(HERE / 'direction' / 'composer_brief.json', 'w'), indent=1)

ARC = [('eyes', ['mysterious', 'tense'], 'the stare before the chase: something is wrong'), ('bolt', ['energetic', 'scary'], 'the brief: it starts chasing at once'),
       ('dodge', ['tense', 'energetic'], 'twists and turns every second: dodges and a swipe'), ('ravine', ['dark_epic', 'tense'], 'the descent and the dive: weight and speed'),
       ('hide', ['scary', 'mysterious'], 'the false calm: arousal falls, tension does not'), ('flank', ['tense', 'energetic'], 'the cat in front: the engine returns off the beat'),
       ('leap', ['epic', 'scary'], 'the last slope and the gorge: everything at once'), ('final', ['dark_epic'], 'the jump and the cut to zero'),
       ('forest', ['calm', 'mysterious'], 'the brief: forest ambience only, the chase over')]
arc = {'name': 'emotion_arc', 'character': 'Hunted, relentless and twisting, with one false calm, ending in an alive and indifferent forest.',
       'provenance': 'The brief (quoted below), the direction sheet and the research note. Valence and arousal are read from references/data/presets/intent/valence_arousal.json (starting values, not measurements of a listener).',
       'brief': BRIEF, 'research': [NOTE, 'knowledgebase/genre-and-feel/cinematic-hybrid-scoring.md'],
       'sections': [{'section': s, 'emotions': e, 'why': w} for s, e, w in ARC]}
(HERE / 'presets' / 'gate' / 'chem').mkdir(parents=True, exist_ok=True)
json.dump(arc, open(HERE / 'presets' / 'gate' / 'chem' / 'emotion_arc.json', 'w'), indent=1)

gate = {'name': 'karimpuli__black_panther_in_the_ghats', 'character': 'A tense, dense, pulse-led chase judged as tense music (extends tense): a pressure, an ostinato and unresolved harmony are the point; no row is relaxed here before a measurement and a root-cause verdict say it must be.',
        'extends': 'tense', 'flags': [],
        'focus': {'roles': ['drum', 'ostinato', 'bass', 'texture'], 'fallback': 'balance.layers', 'label': 'the chenda and the orchestral engine regrouping every bar over a living forest',
                  'reason': 'the piece is carried by a regrouping groove, not by a tune, so a lead is not demanded'}, 'rows': {}}
json.dump(gate, open(HERE / 'presets' / 'gate' / 'karimpuli__black_panther_in_the_ghats.json', 'w'), indent=1)

mix = {'name': 'karimpuli__black_panther_in_the_ghats_mix',
       'character': 'A dense, driving hybrid-orchestral chase with the chenda in front and a dry close forest around it: the beds stay under the music, nothing is carved, and the room is one damp forest.',
       'carve_db': -4.0, 'max_boost_db': 12.0,
       'immersive': {'enabled': True, 'engine': 'hoa_bus', 'order': 5,
                     'height_by_role': {'environment': 40.0, 'texture': 25.0, 'drone': 10.0, 'counter': 6.0, 'ostinato': 0.0, 'bass': 0.0, 'fx': 0.0}, 'max_elevation': 60.0},
       'note': 'list only what differs from references/data/mix_defaults.json; the immersive block turns on the ambisonic bus (needed for the circling parts); mastering and gain staging stay at the shipped defaults (AGENTS.md section 1b)'}
json.dump(mix, open(HERE / 'presets' / 'mix' / 'karimpuli__black_panther_in_the_ghats_mix.json', 'w'), indent=1)

room = json.load(open(HERE / 'presets' / 'spaces' / 'karimpuli__black_panther_in_the_ghats_room.json'))
room['character'] = 'A forest interior at night: a leaf ceiling about 30 m up that damps the highs, a soft litter floor and trunk walls that scatter more than they echo, so the tail is short and damp.'
room['room'].update({'rt60': 0.8, 'pre_delay_ms': 22, 'hf_decay': 0.4, 'early_level': 0.38})
room['reflections'].update({'reverb_decay_s': 0.8, 'ground_gain': 0.3, 'ceiling_gain': 0.18, 'lateral_gain': 0.3, 'rear_gain': 0.22, 'ceiling_delay_ms': 60.0, 'lateral_delay_ms': 26.0, 'rear_delay_ms': 34.0})
room['sources'] = ['rt60 0.5-1.0 s: ESTIMATE, a leafy forest is far drier than a hall (research note)', 'foliage attenuation from a French Guiana measurement (arXiv 2211.16077) used as a stand-in', NOTE]
json.dump(room, open(HERE / 'presets' / 'spaces' / 'karimpuli__black_panther_in_the_ghats_room.json', 'w'), indent=1)
print('direction, brief, arc, gate, mix and space written')
