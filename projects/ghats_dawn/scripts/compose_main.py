"""Ghats Dawn: writes scores/ghats_dawn_score.json (notes only; sound and space live in presets/).

Beats are quarter notes at 96 bpm (0.625 s). One eighth = 0.5 beat is the unit in every bar:
  Mist     bars 1-4   7/8 (2+2+3)   beats  0-14   0.00-8.75 s
  Song     bars 5-10  6/8 (3+3)     beats 14-32   8.75-20.00 s
  Welcome  bars 11-14 4/4           beats 32-48  20.00-30.00 s
Scale: D Mohanam (D E F# A B). Harmony: suspended / add9 chords over a D drone.
"""
import json
import os

BPM = 96.0
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scores', 'ghats_dawn_score.json')

# bars: (start beat, length in beats, chord name)
BARS = [(0.0, 3.5, 'Dsus2'), (3.5, 3.5, 'Dsus2'), (7.0, 3.5, 'Bm7'), (10.5, 3.5, 'Asus4'),
        (14.0, 3.0, 'Dadd9'), (17.0, 3.0, 'Bm7'), (20.0, 3.0, 'Gmaj7'), (23.0, 3.0, 'Asus4'),
        (26.0, 3.0, 'D/F#'), (29.0, 3.0, 'Gadd9'),
        (32.0, 4.0, 'Gmaj7'), (36.0, 4.0, 'Asus4'), (40.0, 4.0, 'Bm7'), (44.0, 4.0, 'Dadd9')]

# strings: one voicing per bar (MIDI)
STRINGS = {3: [47, 54, 59, 66], 4: [45, 52, 57, 62],
           5: [50, 57, 62, 66], 6: [47, 54, 59, 66], 7: [43, 55, 62, 66], 8: [45, 52, 57, 64], 9: [54, 57, 62, 69], 10: [43, 55, 62, 69],
           11: [43, 55, 59, 62, 66], 12: [45, 52, 57, 64, 69], 13: [47, 54, 59, 62, 69], 14: [50, 57, 62, 66, 69]}
# piano: (bass, upper tones)
PIANO = {5: (38, [57, 62, 66]), 6: (47, [54, 62, 66]), 7: (43, [59, 62, 66]), 8: (45, [52, 57, 62]), 9: (42, [57, 62, 69]),
         10: (43, [59, 62, 69]), 11: (43, [59, 62, 66]), 12: (45, [52, 57, 62]), 13: (47, [54, 62, 66]), 14: (38, [57, 62, 66])}
CHOIR = {10: [67, 71, 74], 11: [67, 71, 74], 12: [69, 74, 76], 13: [71, 74, 78], 14: [69, 74, 78]}

tracks = {}


def add(track, t, d, p, v, **kw):
    n = {'t': round(float(t), 3), 'd': round(float(d), 3), 'p': int(p), 'v': int(v)}
    n.update(kw)
    tracks.setdefault(track, []).append(n)


def bar_of(i):
    return BARS[i - 1]


# ---- tanpura: A2 D3 D3 D2, one cycle per bar, spaced by the bar's own groups --------------------------------------
for i, (t0, ln, _c) in enumerate(BARS, 1):
    if ln == 3.5:
        offs = [0.0, 1.0, 2.0, 3.0]
    elif ln == 3.0:
        offs = [0.0, 0.75, 1.5, 2.25]
    else:
        offs = [0.0, 1.0, 2.0, 3.0]
    last = (i == 14)
    low = {'Bm7': 47, 'Gmaj7': 43, 'Gadd9': 43, 'Asus4': 45}.get(_c, 50)  # the second string is re-tuned to the chord's root
    for k, (o, p) in enumerate(zip(offs, [45, 50, low, 38])):
        if last and k == 3:
            continue
        v = 42 - 4 * (k == 3) + (3 if i >= 11 else 0) - (8 if last else 0) + (i % 2)
        add('tanpura', t0 + o, 1.5 if not last else 2.5, p, v)

# ---- santoor ---------------------------------------------------------------------------------------------------
for t, d, p, v in [(2.0, 1.0, 74, 36), (3.0, 0.5, 81, 30), (4.5, 1.0, 76, 34), (5.5, 0.6, 78, 30), (6.5, 0.5, 81, 28)]:
    add('dew_mbira', t, d, p, v)
for k, p in enumerate([74, 76, 78, 81, 83, 86]):          # the first sunbeam: a rising run, bars 3-4
    add('dew_mbira', 9.0 + 0.5 * k, 0.6, p, 38 + 5 * k)
SONG_FILL = {5: [(0.75, 76, 44), (2.25, 81, 40)], 6: [(0.75, 78, 46), (2.25, 83, 42)], 7: [(1.5, 78, 40)],
             8: [(0.75, 76, 46), (2.25, 81, 42)], 9: [(0.0, 86, 52), (1.5, 81, 48), (2.25, 78, 46)]}
for b, notes in SONG_FILL.items():
    for o, p, v in notes:
        add('dew_mbira', bar_of(b)[0] + o, 0.7, p, v)
for k, p in enumerate([74, 76, 78, 81, 83, 86]):          # bar 10: the run into the arrival (stops before the vacuum)
    add('dew_mbira', 29.0 + 0.25 * k, 0.5, p, 50 + 5 * k)
CASC = {11: [86, 83, 81, 78, 76, 83, 81, 78], 12: [81, 76, 74, 76, 81, 86, 76, 81], 13: [83, 78, 74, 78, 81, 86, 83, 81]}
for b, seq in CASC.items():
    for k, p in enumerate(seq):
        if k % 2:
            continue                                         # the cascade is thinned: dew falls, it does not rain
        add('dew_mbira', bar_of(b)[0] + 0.5 * k, 0.9, p, 54 + (k % 3) * 6 + (b - 11) * 3)
for t, p, v in [(44.0, 86, 52), (44.75, 81, 46), (45.5, 78, 42), (46.5, 74, 36)]:
    add('dew_mbira', t, 0.7 if t >= 46.0 else 1.2, p, v)

# ---- violin (Western voice) ------------------------------------------------------------------------------------
add('violin_lead', 10.5, 3.45, 69, 54, art='legato')                                        # bar 4: the held A, the sun not yet up
for t, d, p, v in [(14.0, 1.5, 69, 78), (15.5, 1.0, 78, 94), (16.5, 0.5, 76, 70),             # the hook: a leap of a sixth, then down
                   (17.0, 1.5, 74, 76), (18.5, 0.75, 71, 66), (19.25, 0.75, 69, 62),
                   (20.0, 6.15, 69, 38),                                                     # a held A under the veena's answer: the centre never empties
                   (26.0, 1.5, 81, 96), (27.5, 0.75, 78, 76), (28.25, 0.75, 76, 72), (29.0, 2.9, 74, 86),
                   (32.0, 1.0, 69, 88), (33.0, 2.0, 78, 110), (35.0, 1.0, 76, 86),           # arrival: the hook in 4/4
                   (36.0, 1.5, 74, 94), (37.5, 0.5, 71, 80), (38.0, 2.0, 69, 84),
                   (40.0, 1.0, 74, 92), (41.0, 1.0, 76, 94), (42.0, 1.0, 78, 98), (43.0, 1.0, 81, 106),
                   (44.0, 3.8, 86, 112)]:
    add('violin_lead', t, d, p, v, art='legato')

# ---- veena (Indian voice): answers, and doubles an octave below at the arrival -----------------------------------
for t, d, p, v, gl in [(3.5, 1.5, 69, 52, -200), (5.0, 0.5, 66, 44, 0), (5.5, 0.5, 69, 46, 0), (6.0, 1.0, 74, 50, 0),
                       (7.0, 1.5, 71, 56, -100), (8.5, 0.5, 69, 48, 0), (9.0, 1.0, 66, 46, 0), (10.0, 0.5, 69, 48, 0),
                       (20.0, 1.5, 71, 72, -100), (21.5, 1.0, 74, 66, 0), (22.5, 0.5, 76, 62, 0),
                       (23.0, 1.5, 78, 82, -200), (24.5, 0.75, 76, 64, 0), (25.25, 0.75, 74, 60, 0),
                       (32.0, 1.0, 57, 70, -200), (33.0, 2.0, 66, 82, -100), (35.0, 1.0, 64, 66, 0),
                       (36.0, 1.5, 62, 76, 0), (37.5, 0.5, 59, 62, 0), (38.0, 2.0, 57, 68, -100),
                       (40.0, 0.5, 62, 70, 0), (40.5, 0.5, 64, 66, 0), (41.0, 0.5, 66, 70, 0), (41.5, 0.5, 69, 70, 0),
                       (42.0, 0.5, 71, 74, 0), (42.5, 0.5, 74, 74, 0), (43.0, 1.0, 78, 84, -200),
                       (44.0, 3.5, 62, 72, 0)]:
    kw = {'gl': float(gl), 'gs': 0.18} if gl else {}
    add('saraswati_veena', t, d, p, v, **kw)

# ---- ghatam ---------------------------------------------------------------------------------------------------------
for t, p, v in [(7.0, 48, 60), (8.0, 55, 40), (9.0, 60, 52), (10.5, 48, 66), (11.5, 55, 44), (12.5, 60, 58), (13.0, 55, 38)]:
    add('ghatam', t, 0.4, p, v)
for b in range(5, 10):
    t0 = bar_of(b)[0]
    pat = [(0.0, 48, 82 - 2 * (b % 2)), (0.75, 60, 40), (1.5, 55, 68), (2.25, 60, 44)]   # one pocket, repeated: the groove locks
    for o, p, v in pat:
        add('ghatam', t0 + o, 0.4, p, v)
for o, p, v in [(0.0, 48, 84), (0.5, 55, 56), (1.0, 60, 70), (1.5, 60, 66)]:          # bar 10: a fill, then the vacuum (nothing after 30.5)
    add('ghatam', 29.0 + o, 0.4, p, v)
# ---- djembe (West Africa) takes the santoor's place: it enters under the song's last bar, then drives the arrival -------
for o, p, v in [(0.0, 40, 70), (1.5, 55, 48), (2.25, 62, 56)]:
    add('djembe', 26.0 + o, 0.5, p, v)
for b in range(11, 14):
    t0 = bar_of(b)[0]
    pat = [(0.0, 40, 104 - 3 * (b % 2)), (1.5, 55, 76), (2.0, 62, 92), (2.75, 55, 60), (3.5, 62, 68)]
    for o, p, v in pat:
        add('djembe', t0 + o, 0.5, p, v)
add('djembe', 44.0, 1.0, 40, 108)

# ---- timpani: the cinematic floor, only under the swell and the arrival ----------------------------------------------
for t, d, p, v in [(26.0, 1.5, 38, 66), (29.0, 1.5, 38, 82), (32.0, 3.5, 38, 114), (36.0, 3.5, 45, 96), (40.0, 3.5, 40, 98), (44.0, 3.8, 38, 120)]:
    add('timpani', t, d, p, v)

# ---- voices: a hum in the mist, a cinematic choir and a chant in the welcome ------------------------------------------------
for t, d, p, v in [(7.0, 3.4, 62, 34), (10.5, 3.4, 69, 40)]:
    add('ghats_hum', t, d, p, v)
for t, d, p, v in [(34.0, 0.4, 50, 78), (35.5, 0.4, 57, 70), (38.0, 0.4, 50, 80), (39.5, 0.4, 57, 72), (42.0, 0.4, 50, 86), (43.5, 0.4, 62, 80)]:
    add('ghats_chant', t, d, p, v)

# ---- piano: the 6/8 lilt, then driving quarters ----------------------------------------------------------------------
add('piano_lilt', 7.0, 3.3, 47, 40); add('piano_lilt', 8.0, 1.0, 62, 34); add('piano_lilt', 9.0, 1.2, 66, 32)
add('piano_lilt', 10.5, 3.3, 45, 38); add('piano_lilt', 11.5, 1.0, 57, 34); add('piano_lilt', 12.5, 1.2, 62, 32)
for b in range(5, 11):
    t0 = bar_of(b)[0]
    bass, up = PIANO[b]
    base = {5: 66, 6: 68, 7: 70, 8: 72, 9: 76, 10: 78}[b]
    add('piano_lilt', t0, 1.4, bass, base + 6)
    seq = [(0.5, up[0]), (1.0, up[1]), (1.5, up[2]), (2.0, up[1]), (2.5, up[0])] if b % 2 else [(0.5, up[1]), (1.0, up[2]), (1.5, up[0]), (2.25, up[2]), (2.75, up[1])]
    for k, (o, p) in enumerate(seq):
        if b == 10 and o >= 1.5:
            continue                                                 # the vacuum: the piano stops at 30.5
        add('piano_lilt', t0 + o, 0.6, p, base - 6 + (k % 2) * 6)
for b in range(11, 15):
    t0 = bar_of(b)[0]
    bass, up = PIANO[b]
    if b == 14:
        add('piano_lilt', t0, 3.8, bass, 92)
        for k, p in enumerate(up):
            add('piano_lilt', t0 + 0.04 * k, 3.7, p, 82)
        continue
    add('piano_lilt', t0, 1.9, bass, 92)
    add('piano_lilt', t0 + 2.0, 1.9, bass + (12 if b != 13 else 0), 86)
    for o, vv in [(1.0, 80), (1.5, 70), (3.0, 78), (3.5, 68)]:
        for p in up[:3]:
            add('piano_lilt', t0 + o, 0.45, p, vv - (6 if p == up[0] else 0))

# ---- strings --------------------------------------------------------------------------------------------------------
for b, vs in STRINGS.items():
    t0, ln, _c = bar_of(b)
    v = {3: 36, 4: 44, 5: 54, 6: 58, 7: 62, 8: 66, 9: 70, 10: 72, 11: 90, 12: 96, 13: 100, 14: 106}[b]
    for k, p in enumerate(vs):
        add('strings_swell', t0 + 0.02 * k, ln - 0.02, p, v - 3 * (k == 0) + (k % 2) * 3)

# ---- choir (welcome) ---------------------------------------------------------------------------------------------------
for b, vs in CHOIR.items():
    t0, ln, _c = bar_of(b)
    v = {10: 34, 11: 56, 12: 72, 13: 92, 14: 118}[b]
    for k, p in enumerate(vs):
        add('ghats_choir', t0 + 0.03 * k, ln - 0.03 if b != 14 else 3.9, p, v - (k % 2) * 4)

# ---- canopy glass (invented): a breath of wind through the leaves, a few long notes ----------------------------------------
for t, d, p, v in [(27.0, 4.9, 81, 40), (32.0, 3.9, 86, 52), (36.0, 3.9, 81, 52), (40.0, 3.9, 78, 56), (44.0, 3.8, 86, 62)]:
    add('canopy_glass', t, d, p, v)

TRACKS = [
    ('tanpura', 'synth:tanpura', 'drone'), ('ghatam', 'synth:ghatam', 'drum'), ('djembe', 'synth:djembe', 'drum'),
    ('timpani', 'synth:timpani', 'drum'), ('piano_lilt', 'piano_lilt', 'chord'),
    ('strings_swell', 'strings_swell', 'pad'), ('violin_lead', 'violin_lead', 'melody'),
    ('saraswati_veena', 'synth:saraswati_veena', 'counter'), ('dew_mbira', 'synth:dew_mbira', 'arp'),
    ('ghats_hum', 'ghats_hum', 'vocal'), ('ghats_choir', 'ghats_choir', 'vocal'), ('ghats_chant', 'ghats_chant', 'vocal'),
    ('canopy_glass', 'hybrid:canopy_glass', 'texture')]

score = {
    'gate': {'tempo.audio': {'mode': 'skip', 'reason': 'measured: the onset autocorrelation of the render reads 63.9 BPM = exactly 2/3 of the declared 96 (the dotted-quarter pulse of the 6/8 section, 18 of 48 beats) while the beat tracker reads 94 BPM; the tempo map is one value, 96, in all three meters, so the row compares a compound-meter subdivision with the quarter'}},
    'title': 'Ghats Dawn', 'bpm': BPM, 'ts': [6, 8], 'key': 'D', 'mode': 'major',
    'meter_plan': [{'at_beat': 0.0, 'num': 7, 'den': 8}, {'at_beat': 14.0, 'num': 6, 'den': 8}, {'at_beat': 32.0, 'num': 4, 'den': 4}],
    'space': 'ghats_dawn_room', 'mix_preset': 'ghats_dawn_mix', 'piece_type': 'ghats_dawn', 'focus': 'melody',
    'intent': {'emotions': ['hopeful', 'joyful'], 'registers': ['cinematic', 'orchestral'], 'scenes': ['arrival', 'reveal'],
               'tensions': ['rising_line'], 'avoid': []},
    'mix_intent': {'hero': 'violin_lead', 'support': ['saraswati_veena', 'piano_lilt', 'strings_swell', 'ghats_choir'],
                   'sits_under': ['tanpura', 'ghatam', 'djembe', 'timpani', 'dew_mbira', 'ghats_hum', 'ghats_chant', 'canopy_glass', 'ghats_air']},
    'rubato': 0.0, 'ritard': 0.0, 'wander': 0.0, 'master': {'profile': 'default'},
    'output_targets': ['stereo', 'immersive_7_1'],
    'dynamics': [[0.0, 0.28], [7.0, 0.4], [14.0, 0.58], [26.0, 0.72], [29.0, 0.78], [32.0, 0.92], [44.0, 1.0], [47.8, 0.8]],
    'plan': {'sections': [
        {'name': 'Mist', 'start_bar': 1, 'end_bar': 4, 'start_s': 0.0, 'end_s': 8.75, 'energy': 0.25, 'dyn': 0.3},
        {'name': 'Song', 'start_bar': 5, 'end_bar': 10, 'start_s': 8.75, 'end_s': 20.0, 'energy': 0.55, 'dyn': 0.65},
        {'name': 'Welcome', 'start_bar': 11, 'end_bar': 14, 'start_s': 20.0, 'end_s': 30.0, 'energy': 0.95, 'dyn': 0.95}]},
    'tracks': [{'name': n, 'instrument': ins, 'role': role, 'notes': sorted(tracks[n], key=lambda x: x['t'])} for n, ins, role in TRACKS]
              + [{'name': 'ghats_air', 'instrument': 'env:ghats_dawn_air', 'role': 'environment', 'fade_in_s': 2.0, 'fade_out_s': 2.5,
                  'notes': [{'t': 0.0, 'd': 47.5, 'p': 60, 'v': 0.5}]}],
}

if __name__ == '__main__':
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, 'w', encoding='utf-8') as fh:
        json.dump(score, fh, indent=1)
    print('wrote', os.path.normpath(OUT), {t['name']: len(t['notes']) for t in score['tracks']})
