import json

score = {
    "title": "Ares: Iron Rain", "bpm": 112, "ts": [7, 8], "key": "D", "mode": "phrygian",
    "space": "ares__iron_rain_room", "mix_preset": "ares__iron_rain_mix",
    "piece_type": "ares__iron_rain", "focus": "melody",
    "intent": {"emotions": ["dark_epic", "tense"], "registers": ["cinematic", "hybrid"],
               "scenes": ["battle"], "tensions": ["cluster", "tritone", "ostinato", "pedal"],
               "avoid": ["major_cadence", "four_on_floor"],
               "must_hear": ["the beacon before the machines", "the semitone lift at the counterstrike"]},
    "dynamics": [[0, 0.2], [15, 0.35], [30, 0.55], [37.5, 0.95], [60, 0.9], [67.5, 0.3], [70, 0.15],
                 [78.75, 0.85], [90, 0.95], [97.5, 0.9]],
    "master": {"lufs": -14.0, "true_peak": -1.5, "tone": "theatrical"},
    "output_targets": ["stereo"],
}

sections = [
    {"name": "Red Silence", "from_bar": 1, "to_bar": 8, "tension": 0.35,
     "devices": ["pedal"], "emotion": "mysterious",
     "why": "nothing has arrived: a D pedal under a glassy minor second, no pulse, the beacon alone"},
    {"name": "Contact", "from_bar": 9, "to_bar": 20, "tension": 0.55,
     "devices": ["ostinato_odd_grouping"], "emotion": "tense",
     "why": "the machine tread enters on 2+2+3 under a muted horn; the flat second is present but not yet a cluster"},
    {"name": "Iron Rain", "from_bar": 21, "to_bar": 36, "tension": 0.95,
     "devices": ["semitone_cluster", "tritone_pedal", "minor_ninth_stack"], "emotion": "angry",
     "why": "the ridge is breached: violins hold a staggered semitone cluster, trombone and tuba hold D against Ab, trumpet stabs D against Eb"},
    {"name": "Breach", "from_bar": 37, "to_bar": 42, "tension": 0.85,
     "devices": ["cluster_entry_staggered"], "emotion": "scary",
     "why": "one cluster hit on D-Eb-Ab, then the cue is taken away; the solo violin repeats the beacon into the room"},
    {"name": "Counterstrike", "from_bar": 43, "to_bar": 52, "tension": 0.75,
     "devices": ["minor_ninth_stack", "ostinato_odd_grouping"], "emotion": "dark_epic",
     "why": "everything lifts to Eb phrygian and the flat second becomes the new tonic; Eb against E holds to the last note"},
]

parts = []


def P(bar, notes, **kw):
    d = {"bar": bar, "notes": notes}
    d.update(kw)
    return d


def part(name, role, inst, phrases, unpitched=False, why=""):
    d = {"name": name, "role": role, "instrument": inst, "phrases": phrases, "why": why}
    if unpitched:
        d["unpitched"] = True
    parts.append(d)


part("celli_pulse", "ostinato", "celli_pulse", [
    P(1, "D2:7:44:sustain", cresc=[40, 52], why="the held low pedal of the opening"),
    P(5, "D2:7:48:sustain", cresc=[48, 60], why="the pedal warms as the scan finds something"),
    P(9, "D2:1:72:spiccato Eb2:1:80:spiccato A2:1.5:84:spiccato", repeat=4,
      transpose=[0, 0, 3, 5], vel_step=[0, 4, 8, 12], why="the machine tread: 2+2+3, climbing"),
    P(13, "D2:1:80:spiccato Eb2:1:84:spiccato A2:1.5:88:spiccato", repeat=4,
      transpose=[0, 3, 5, 7], vel_step=[4, 8, 12, 14], why="same cell, new pitches"),
    P(17, "D2:1:88:spiccato Eb2:1:92:spiccato A2:1.5:96:spiccato", repeat=4,
      transpose=[0, 0, 3, 5], vel_step=[10, 12, 14, 16], why="the build thickens"),
    P(21, "D2:0.5:100:spiccato Eb2:0.5:96:spiccato D2:0.5:102:spiccato A2:0.5:104:spiccato G2:0.5:98:spiccato A2:0.5:106:spiccato D2:0.5:108:spiccato",
      repeat=8, transpose=[0, 0, 3, 5, 0, 3, 5, 6], vel_step=[0, 2, 4, 6, 4, 8, 10, 12],
      why="the tread doubles to eighths at the peak"),
    P(29, "D2:0.5:104:spiccato Eb2:0.5:100:spiccato D2:0.5:106:spiccato A2:0.5:108:spiccato G2:0.5:102:spiccato A2:0.5:110:spiccato D2:0.5:112:spiccato",
      repeat=8, transpose=[5, 3, 0, 3, 5, 6, 7, 7], vel_step=[10, 8, 12, 14, 16, 18, 20, 20],
      why="the cell climbs and thickens, never a copy"),
    P(37, "D2:0.5:124:spiccato r:3", why="the breach hit only"),
    P(43, "Eb2:1:100:spiccato E2:1:104:spiccato Bb2:1.5:108:spiccato", repeat=4,
      transpose=[0, 0, 3, 5], vel_step=[0, 2, 4, 6], why="the tread rebuilt a semitone higher"),
    P(47, "Eb2:1:104:spiccato E2:1:108:spiccato Bb2:1.5:112:spiccato", repeat=4,
      transpose=[0, 3, 5, 7], vel_step=[6, 8, 10, 12], why="counterstrike climb"),
    P(51, "Eb2:3.5:118:sustain", why="the last low Eb, left ringing"),
    P(52, "Eb2:3.5:112:sustain", why="the ring decays rather than resolves"),
], why="the machine")

part("contrabass_low", "bass", "contrabass_low", [
    P(1, "D1:7:40:sustain", cresc=[36, 48], why="the bottom under the opening"),
    P(5, "D1:7:46:sustain", cresc=[44, 56], why="the bottom warms"),
    P(9, "D1:1:68:spiccato Eb1:1:74:spiccato A1:1.5:78:spiccato", repeat=4,
      transpose=[0, 0, 3, 5], vel_step=[0, 2, 4, 6], why="tread an octave below the celli"),
    P(13, "D1:1:76:spiccato Eb1:1:80:spiccato A1:1.5:84:spiccato", repeat=4,
      transpose=[0, 3, 5, 7], vel_step=[4, 6, 8, 10], why="same cell, developed"),
    P(17, "D1:1:84:spiccato Eb1:1:88:spiccato A1:1.5:92:spiccato", repeat=4,
      transpose=[0, 0, 3, 5], vel_step=[8, 10, 12, 14], why="build"),
    P(21, "D1:0.5:96:spiccato Eb1:0.5:92:spiccato D1:0.5:98:spiccato A1:0.5:100:spiccato G1:0.5:94:spiccato A1:0.5:102:spiccato D1:0.5:104:spiccato",
      repeat=8, transpose=[0, 0, 3, 5, 0, 3, 5, 6], vel_step=[0, 2, 4, 6, 4, 8, 10, 12], why="peak tread"),
    P(29, "D1:0.5:100:spiccato Eb1:0.5:96:spiccato D1:0.5:102:spiccato A1:0.5:104:spiccato G1:0.5:98:spiccato A1:0.5:106:spiccato D1:0.5:108:spiccato",
      repeat=8, transpose=[5, 3, 0, 3, 5, 6, 7, 7], vel_step=[10, 8, 12, 14, 16, 18, 20, 20], why="climb"),
    P(37, "D1:0.5:118:spiccato r:3", why="breach"),
    P(43, "Eb1:1:92:spiccato E1:1:96:spiccato Bb1:1.5:100:spiccato", repeat=4,
      transpose=[0, 0, 3, 5], vel_step=[0, 2, 4, 6], why="semitone up"),
    P(47, "Eb1:1:96:spiccato E1:1:100:spiccato Bb1:1.5:104:spiccato", repeat=4,
      transpose=[0, 3, 5, 7], vel_step=[6, 8, 10, 12], why="climb"),
    P(51, "Eb1:7:110:sustain", why="the bottom holds to the end"),
], why="the sub owner")

part("violins_air", "pad", "violins_air", [
    P(1, "A5+Bb5:7:36:sustain_soft", why="a glassy minor second as the air"),
    P(3, "A5+Bb5:7:40:sustain_soft", why="held"),
    P(5, "A5+Bb5:7:46:sustain_soft", cresc=[42, 52], why="the second widens as contact nears"),
    P(7, "A5+Bb5:7:50:sustain_soft", why="held"),
    P(9, "A5:0.5:62:spiccato Bb5:0.5:60:spiccato C6:0.5:64:spiccato C#6:0.5:62:spiccato D6:0.5:66:spiccato C#6:0.5:62:spiccato C6:0.5:60:spiccato",
      repeat=4, vel_step=[0, 3, 6, 9], why="an octatonic flicker over the tread"),
    P(13, "A5:0.5:64:spiccato Bb5:0.5:62:spiccato C6:0.5:66:spiccato C#6:0.5:64:spiccato D6:0.5:68:spiccato C#6:0.5:64:spiccato C6:0.5:62:spiccato",
      repeat=4, vel_step=[6, 9, 12, 15], why="the same cell, louder"),
    P(17, "A5:3.5:66:sustain", why="the flicker stops and the line holds"),
    P(19, "A5+Bb5:3.5:70:sustain", why="the second returns"),
    P(21, "A5:0.5:76:spiccato Bb5:0.5:78:spiccato B5:0.5:80:spiccato C6:0.5:82:spiccato", repeat=2,
      vel_step=[0, 4], why="the cluster begins to climb"),
    P(23, "A5+Bb5:7:82:tremolo", why="staggered cluster, one voice already held"),
    P(25, "A5+Bb5+B5:7:88:tremolo", why="cluster widens"),
    P(27, "A5+Bb5+B5+C6:7:92:tremolo", why="four semitones, the ceiling of the cue"),
    P(29, "A5+Bb5+B5+C6:7:94:tremolo", why="held at the peak"),
    P(31, "A5+Bb5+B5+C6:7:96:tremolo", why="held, slightly louder"),
    P(33, "D6:7:100:sustain", why="the top line takes over, a high D over the machine"),
    P(35, "C#6:7:104:sustain", why="the semitone above C6 keeps the pressure"),
    P(37, "A5+Bb5:0.5:120:tremolo r:3", why="the breach hit releases everything"),
    P(39, "A5+Bb5:7:56:sustain_soft", why="the room's quiet second"),
    P(43, "Bb5:7:56:sustain_soft", why="the air returns a semitone higher"),
    P(45, "Bb5+B5:7:74:tremolo", why="the counterstrike cluster"),
    P(47, "B5+C6:7:82:tremolo", why="the cluster climbs"),
    P(49, "D6:7:92:sustain", why="the top line at the counterstrike"),
    P(51, "Eb5+E5:7:100:sustain", why="a bare minor second over the last Eb"),
], why="air and cluster")

part("solo_violin_signal", "counter", "solo_violin_signal", [
    P(3, "D5:1.5:50:sustain_soft Eb5:0.5:54:sustain_soft A5:1.5:60:sustain_soft", why="first beacon: the semitone and the tritone"),
    P(4, "G5:1.5:56:sustain_soft D5:2:48:sustain_soft", why="the fall home"),
    P(7, "D5:3.5:44:sustain_soft", why="the beacon held as a signal"),
    P(37, "D5:1.5:78:sustain_soft Eb5:0.5:82:sustain_soft A5:1.5:86:sustain_soft", why="the beacon again after the breach"),
    P(38, "G5:1.5:80:sustain_soft D5:2:70:sustain_soft", why="the fall, quieter"),
    P(45, "D6:1.5:74:sustain_soft C6:0.5:72:sustain_soft G5:1.5:76:sustain_soft", why="the beacon inverted high in the counterstrike"),
    P(46, "A5:3.5:80:sustain_soft", why="it does not land"),
    P(51, "Eb6:7:64:sustain_soft", cresc=[60, 70], why="the last human note, an octave above the machine's Eb-E so it does not beat against the violins"),
], why="the human voice")

part("horn_theme", "melody", "horn_theme", [
    P(17, "D4:1.5:80:muted Eb4:0.5:84:muted A4:1.5:90:muted G4:1.5:88:muted D4:2:78:muted", why="the hook, muted, answered to no one"),
    P(19, "D4:1.5:70:sustain Eb4:0.5:74:sustain A4:1.5:80:sustain G4:1.5:78:sustain D4:2:72:sustain", why="the hook, open, still mf"),
    P(21, "D5:1.5:100:sustain Eb5:0.5:104:sustain A4:1.5:112:sustain G4:1.5:108:sustain D5:1.8:116:sustain", why="the carrier at ff: the brassy layer appears above v95"),
    P(23, "D5:1.5:112:sustain A4:0.5:108:sustain Bb4:1.5:114:sustain A4:1.5:110:sustain G4:1.8:116:sustain", why="the hook developed: the tritone replaced by the flat sixth"),
    P(25, "D5:6.5:118:sustain", why="held, the picture cuts"),
    P(27, "F4:1.5:110:sustain G4:0.5:112:sustain A4:1.5:118:sustain Bb4:1.5:116:sustain D5:1.8:120:sustain", why="a sequence up"),
    P(29, "D5:1.5:120:sustain Eb5:0.5:118:sustain A4:1.5:122:sustain G4:1.5:120:sustain D5:1.8:124:sustain", why="the hook at the top"),
    P(31, "D5:6.5:126:sustain", why="the longest loud note, the peak"),
    P(33, "G4:1:118:sustain A4:1:120:sustain Bb4:1.5:124:sustain", why="marcato cells as the ridge gives way"),
    P(34, "D5:3.5:126:sustain", why="held"),
    P(35, "D5:6.5:127:sustain", why="held into the breach"),
    P(37, "D5:0.5:127:sustain r:3", why="the hit, then silence"),
    P(43, "Eb4:3:90:sustain F4:1:94:sustain Bb4:3:100:sustain", why="the hook augmented, a semitone up"),
    P(45, "Ab4:3:104:sustain Eb4:4:96:sustain", why="the answer"),
    P(47, "Eb5:1.5:110:sustain F5:0.5:112:sustain Bb4:1.5:116:sustain Ab4:1.5:114:sustain Eb5:2:118:sustain", why="the hook returns augmented and transposed"),
    P(49, "Bb4:6.5:122:sustain", why="held over the counterstrike"),
    P(51, "Eb4:7:112:sustain", why="the last horn note; the minor second is carried by trombone, tuba and violins"),
], why="the carrier")

part("trumpet_signal", "fx", "trumpet_signal", [
    P(11, "D4:1.5:70:muted Eb4:0.25:74:muted A4:1.5:80:muted G4:1.5:78:muted D4:2:72:muted", why="the beacon answered muted"),
    P(15, "D4:0.25:84:marcato r:0.5 Eb4:0.25:88:marcato r:0.5 A4:0.25:92:marcato r:0.5 G4:0.25:86:marcato", why="contact becomes an alarm"),
    P(19, "D4:0.25:84:marcato r:0.5 Eb4:0.25:88:marcato r:0.5 A4:0.25:92:marcato r:0.5 G4:0.25:86:marcato", repeat=2,
      vel_step=[4, 8], why="the alarm pushes into the peak"),
    P(21, "D4+Eb5:0.25:110:marcato r:1 D4+Eb5:0.25:104:marcato r:1.5", repeat=4,
      transpose=[0, 0, 1, 0], vel_step=[0, 4, 6, 8], why="minor-ninth stabs over the bass"),
    P(25, "D4+Eb5:0.4:114:marcato", repeat=4, vel_step=[0, 2, 4, 6], why="the stab holds and grows"),
    P(29, "D4+Eb5:0.25:120:marcato r:0.5 D4+Eb5:0.25:116:marcato r:0.5 D4+Eb5:0.25:122:marcato r:1", repeat=4,
      vel_step=[4, 6, 8, 10], why="the alarm at the peak"),
    P(33, "D4+Eb5:0.4:124:marcato", repeat=4, vel_step=[0, 2, 4, 6], why="held"),
    P(37, "D4+Eb5:0.25:124:marcato r:3", why="the breach hit"),
    P(43, "Eb4+E5:0.3:100:marcato r:2.5", repeat=4, vel_step=[0, 4, 8, 10], why="minor ninth stab, a semitone up"),
    P(47, "Bb4+B4:0.3:106:marcato r:2.5", repeat=4, vel_step=[4, 6, 8, 10], why="the stab moves to the new flat second"),
    P(51, "Bb4+B4:0.4:110:staccato", why="the last alarm"),
    P(52, "Bb4+B4:0.4:96:staccato", why="it dies away unresolved"),
], why="the answering signal")

part("trombone_weight", "bass", "trombone_weight", [
    P(1, "D3:7:92:sustain", why="a low presence under the opening"),
    P(5, "D3:7:96:sustain", why="held"),
    P(9, "D3:3.5:70:sustain", repeat=4, vel_step=[0, 3, 6, 9], why="the low bed under contact"),
    P(13, "D3:3.5:80:sustain", repeat=4, vel_step=[4, 6, 8, 10], why="it warms"),
    P(17, "D3+Eb3:3.5:70:sustain", repeat=4, vel_step=[6, 8, 10, 12], why="the flat second enters in the low brass"),
    P(21, "D3+Eb3:3.5:104:sustain", repeat=4, transpose=[0, 1, 0, 1], vel_step=[0, 4, 8, 10], why="the low cluster at the peak"),
    P(25, "D3+Ab3:3.5:110:sustain", repeat=4, transpose=[0, 0, 1, 0], vel_step=[0, 4, 8, 12], why="the tritone pedal"),
    P(29, "D3+Ab3:0.5:114:marcato r:1 D3+Ab3:0.5:110:marcato r:1.5", repeat=4, vel_step=[4, 6, 8, 10], why="tritone stabs"),
    P(33, "D3+Ab3:3.5:120:sustain", repeat=4, vel_step=[0, 2, 4, 6], why="held into the breach"),
    P(37, "D3+Eb3:0.5:124:marcato r:3", why="the breach cluster"),
    P(43, "Eb3+E3:3.5:92:sustain", repeat=4, vel_step=[0, 4, 8, 10], why="the flat second is now the home key"),
    P(47, "Eb3+E3:3.5:108:sustain", repeat=4, vel_step=[4, 6, 8, 10], why="held and louder"),
    P(51, "Eb3+E3:7:112:sustain", why="the last cluster"),
], why="the weight")
parts[-1]["track"] = {"section": True}

part("tuba_foundation", "bass", "tuba_foundation", [
    P(1, "D2:6:86:sustain", why="the floor"),
    P(5, "D2:6:90:sustain", why="the floor"),
    P(9, "D2:3.2:56:sustain", repeat=4, vel_step=[0, 3, 6, 9], why="with the trombone"),
    P(13, "D2:3.2:66:sustain", repeat=4, vel_step=[4, 6, 8, 10], why="warms"),
    P(17, "D2:3.2:70:sustain", repeat=4, vel_step=[6, 8, 10, 12], why="build"),
    P(21, "D2:0.3:100:staccato D2:0.3:94:staccato A1:0.3:104:staccato", repeat=4, vel_step=[0, 4, 8, 12], why="staccato weight with the timpani"),
    P(25, "D2:3.2:108:sustain", repeat=4, vel_step=[0, 2, 4, 6], why="sustained"),
    P(29, "D2:3.2:112:sustain", repeat=4, vel_step=[4, 6, 8, 10], why="the pedal; the tritone is carried by the trombone"),
    P(33, "D2:3.2:118:sustain", repeat=4, vel_step=[0, 2, 4, 6], why="held"),
    P(37, "D2:0.5:120:staccato r:3", why="the breach"),
    P(43, "Eb2:3.2:88:sustain", repeat=4, vel_step=[0, 4, 8, 10], why="a semitone up"),
    P(47, "Eb2:3.2:100:sustain", repeat=4, vel_step=[4, 6, 8, 10], why="the floor; the minor second is in the trombones"),
    P(51, "Eb2:5.6:104:sustain", why="the last floor"),
], why="the lowest weight")

part("timpani_hits", "drum", "timpani_hits", [
    P(1, "D2:7:30:roll", why="a distant roll, almost dust"),
    P(5, "D2:7:34:roll", why="the roll grows"),
    P(9, "D2:0.5:80:hit r:1.5 A2:0.5:86:hit r:1", repeat=4, vel_step=[0, 4, 8, 12], why="two drums a tritone apart"),
    P(13, "D2:0.5:88:hit r:1.5 Ab2:0.5:92:hit r:1", repeat=4, vel_step=[4, 6, 8, 10], why="the tritone takes over"),
    P(17, "D2:0.5:96:hit r:1 Ab2:0.5:100:hit r:1.5", repeat=4, vel_step=[4, 6, 8, 10], why="the build"),
    P(21, "D2:0.5:112:hit r:1 Ab2:0.5:114:hit r:1.5", repeat=4, vel_step=[0, 2, 4, 6], why="the ridge break"),
    P(25, "D2:0.5:116:hit r:0.5 Ab2:0.5:118:hit r:0.5 D2:0.5:120:hit r:1", repeat=4, vel_step=[0, 2, 4, 6], why="the peak pattern"),
    P(29, "D2:0.5:120:hit r:0.5 Ab2:0.5:122:hit r:0.5 D2:0.5:124:hit r:1", repeat=4, vel_step=[0, 2, 4, 6], why="louder"),
    P(33, "D2:7:104:roll", why="the roll under the held brass"),
    P(35, "D2+Ab2:7:112:roll", why="both drums roll into the breach"),
    P(37, "D2+Ab2:0.5:124:hit r:3", why="the breach hit"),
    P(39, "D2:7:40:roll", why="the room only"),
    P(43, "Eb2:0.5:96:hit r:1.5 Bb2:0.5:100:hit r:1", repeat=4, vel_step=[0, 4, 8, 10], why="the counterstrike tread"),
    P(47, "Eb2:0.5:110:hit r:0.5 Bb2:0.5:112:hit r:0.5 Eb2:0.5:114:hit r:1", repeat=4, vel_step=[0, 2, 4, 6], why="the counterstrike peak"),
    P(51, "Eb2:7:110:roll", why="the last roll under the unresolved chord"),
], why="the hits")

snare_roll = " ".join(["38:0.25:%d:hit" % v for v in [90, 80, 86, 76, 92, 82, 84, 78, 94, 84, 88, 80, 96, 86]])
part("percussion_march", "drum", "percussion_march", [
    P(9, "38:0.5:70:hit 38:0.5:56:hit 38:0.5:66:hit 38:0.5:54:hit 38:0.5:72:hit 38:0.5:58:hit 38:0.5:64:hit", repeat=4,
      vel_step=[0, 4, 8, 12], why="a varied snare tread"),
    P(13, "38:0.5:76:hit 38:0.5:60:hit 38:0.5:70:hit 38:0.5:58:hit 38:0.5:78:hit 38:0.5:62:hit 38:0.5:68:hit", repeat=4,
      vel_step=[6, 10, 14, 18], why="the same cell, louder, accents moved"),
    P(17, "36:0.5:92:hit 38:0.5:76:hit 38:0.5:70:hit 36:0.5:88:hit 38:0.5:78:hit 38:0.5:72:hit 49:0.5:84:hit", repeat=4,
      vel_step=[0, 4, 8, 12], why="bass drum and crash join"),
    P(21, "36:0.5:110:hit 38:0.5:90:hit 38:0.5:80:hit 36:0.5:104:hit 38:0.5:92:hit 38:0.5:82:hit 49:0.5:100:hit", repeat=4,
      vel_step=[0, 4, 8, 12], why="the army's full tread"),
    P(25, "36:0.5:112:hit 38:0.5:88:hit 49:0.5:96:hit 36:0.5:106:hit 38:0.5:90:hit 49:0.5:98:hit 38:0.5:84:hit", repeat=4,
      vel_step=[4, 6, 8, 10], why="more metal"),
    P(29, snare_roll, repeat=4, vel_step=[0, 2, 4, 6], why="a 14-sixteenth snare roll with moving accents"),
    P(33, "36:0.5:116:hit 38:0.5:96:hit 49:0.5:110:hit 36:0.5:108:hit 38:0.5:94:hit 49:0.5:106:hit 38:0.5:98:hit", repeat=4,
      vel_step=[0, 2, 4, 6], why="the peak"),
    P(37, "36:0.5:124:hit 49:0.5:118:hit r:2.5", why="the breach hit"),
    P(43, snare_roll, repeat=2, vel_step=[0, 6], why="the counterstrike roll"),
    P(45, "36:0.5:108:hit 38:0.5:88:hit 38:0.5:80:hit 36:0.5:102:hit 38:0.5:90:hit 38:0.5:82:hit 49:0.5:98:hit", repeat=4,
      vel_step=[0, 4, 8, 12], why="the rebuilt march"),
    P(49, "36:0.5:114:hit 38:0.5:94:hit 49:0.5:108:hit 36:0.5:106:hit 38:0.5:92:hit 49:0.5:104:hit 38:0.5:96:hit", repeat=2,
      vel_step=[4, 8], why="the last push"),
    P(51, "36:0.5:120:hit r:3", why="the final downbeat, then the room"),
], unpitched=True, why="the constant layer")

part("rail_harp_iron", "ostinato", "synth:rail_harp_iron", [
    P(9, "D3:0.5:66:hit r:0.5 Eb3:0.5:72:hit r:0.5 A3:0.5:78:hit r:1", repeat=4, vel_step=[0, 4, 8, 12], why="the rail in the celli's cell"),
    P(13, "D3:0.5:74:hit r:0.5 Eb3:0.5:78:hit A3:0.5:82:hit r:0.5 D3:0.5:76:hit A3:0.5:84:hit", repeat=4,
      vel_step=[4, 6, 8, 10], why="the same cell, developed"),
    P(17, "D3:0.5:88:hit r:0.5 Eb3:0.5:92:hit A3:0.5:96:hit r:0.5 D3:0.5:90:hit A3:0.5:98:hit", repeat=4,
      vel_step=[0, 4, 8, 10], why="the foundry wakes"),
    P(21, "D3:0.5:100:hit r:0.5 Eb3:0.5:104:hit A3:0.5:108:hit r:0.5 D3:0.5:102:hit A3:0.5:110:hit", repeat=8,
      transpose=[0, 0, 3, 5, 0, 3, 5, 6], vel_step=[0, 2, 4, 6, 4, 8, 10, 12], why="the railgun at the peak"),
    P(29, "D3:0.5:104:hit r:0.5 Eb3:0.5:108:hit A3:0.5:112:hit r:0.5 D3:0.5:106:hit A3:0.5:114:hit", repeat=8,
      transpose=[5, 3, 0, 3, 5, 6, 7, 7], vel_step=[10, 8, 12, 14, 16, 18, 20, 20], why="climbing metal"),
    P(33, "D4+Eb3:7:110:hit", why="a dissonant ring under the held brass"),
    P(35, "D4+Eb3:7:116:hit", why="held"),
    P(37, "D4+Eb3:0.5:120:hit r:3", why="the breach"),
    P(43, "Eb3:0.5:90:hit r:0.5 E4:0.5:96:hit Bb4:0.5:100:hit r:1", repeat=4, vel_step=[0, 4, 8, 10], why="the rail rebuilt a semitone up"),
    P(47, "Eb3:0.5:98:hit r:0.5 E4:0.5:104:hit Bb4:0.5:108:hit r:0.5 Eb3:0.5:100:hit Bb4:0.5:110:hit", repeat=4,
      vel_step=[4, 6, 8, 10], why="the counterstrike railgun"),
    P(51, "Bb3:7:104:hit", why="the last unresolved metal"),
], why="the invented metal")

part("theremin_scan", "texture", "synth:theremin_scan", [
    P(1, "A5:7:30", why="the scanner above the plain"),
    P(3, "D6:7:34", why="it answers above; the semitone stays in the violins"),
    P(5, "A5:6.5:38", why="it settles"),
    P(7, "D6:3.5:40", why="it finds the battery"),
    P(9, "A5:7:38", why="scanning under contact"),
    P(13, "Bb5:7:44", why="scanning"),
    P(17, "A5:7:50", why="closer"),
    P(21, "D6:3.5:70", why="the machine over the peak"),
    P(22, "Eb6:3.5:74", why="a semitone above"),
    P(25, "A5:7:60", why="held"),
    P(29, "D6:7:64", why="held over the climb"),
    P(31, "Eb6:7:76", why="the scanner rises"),
    P(33, "D6:7:80", why="held at the top"),
    P(35, "Eb6:7:86", why="the highest scan"),
    P(37, "D6:0.5:100 r:3", why="the breach cuts the scan"),
    P(39, "Bb5:7:36", why="it returns very quietly"),
    P(43, "Eb6:7:40", why="the scan survives the counterstrike"),
    P(47, "E6:7:48", why="now a semitone above the new key"),
    P(51, "Eb6+E6:7:56", why="the last machine tone, unresolved"),
], why="the scanner")

doc = {
    "_what": "The notes of every instrument for Ares: Iron Rain (7/8, 2+2+3, no 4/4), built by notes_plan.py.",
    "score": score,
    "sections": sections,
    "parts": parts,
}
with open("projects/ares_iron_rain/direction/notes.json", "w", encoding="utf-8") as fh:
    json.dump(doc, fh, indent=1, ensure_ascii=False)
    fh.write("\n")
print("parts", len(parts))
