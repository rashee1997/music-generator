# Prompt for a multimodal AI that can hear audio

Attach the three WAV files, renamed so the model cannot tell which is which:
`sf2_20s.wav` -> **X.wav**, `vsco_20s.wav` -> **Y.wav**, `vsco_matched_20s.wav` -> **Z.wav**.
Keep the key to yourself. Paste everything below the line.

---

You are an orchestral mix engineer and orchestrator doing a blind, critical listening test. Listen to all three
attached files in full, more than once, before you write anything. Answer only from what you actually hear. If you
cannot hear something clearly, write "not audible" or "unsure". Never guess and never fill a gap with general
knowledge about sample libraries.

## What the files are

Three 20-second renders of the same passage of a slow cinematic orchestral cue in D minor, 64 BPM. All three play
**exactly the same notes and velocities**. The only differences are the instrument sounds and their relative levels.
There is no reverb, EQ or compression added in any of them, and each file's overall level is the same (-20 dBFS RMS).
Each instrument has a fixed pan position:

| part | role | pan | what it plays |
|---|---|---|---|
| Horn | the hero melody | centre | the theme, 10 notes |
| Violins (section) | the theme, an octave or two above the horn | left | the same 10-note rhythm |
| Cello | repeated pulse, the motor | hard left | 34 short notes, velocity 37-78 |
| Low trombone | the bass line | left-rear (heard left) | 5 long notes |
| Harp | fast arpeggio, the background shimmer | right | 70 notes, velocity 38-64 |

Timestamps of the main events (seconds into each file), with note and MIDI velocity (1-127):

- Horn: 0.0 D4 v64 | 1.9 G3 v75 | 3.8 A3 **v97** | 5.7 D4 v77 | 7.5 Bb3 v66 | 9.4 D3 v79 | 11.3 G3 **v103** | 13.2 C4 v73 | 18.8 D4 v72 | 19.7 F4 v80
- Violins: 0.0 D5 v55 | 1.9 A5 v65 | 3.8 F5 **v84** | 5.7 D5 v66 | 7.5 G5 v57 | 9.4 D6 v68 | 11.3 A5 **v89** | 13.2 E5 v63 | 18.8 D5 v72 | 19.7 F5 v80
- Low trombone: 0.0 D3 v73 | 4.7 Bb3 v57 | 9.4 G3 v66 | 14.1 A3 **v53 (softest)** | 18.8 D3 **v95 (loudest)**

## Tasks

Do every task for X, Y and Z separately. Cite timestamps (mm:ss.s) for every claim.

1. **Can you hear every part?** For each of the five parts, rate audibility 0-5 (0 = cannot find it, 5 = always clear).
   Say exactly where a part disappears and which part covers it.
2. **Balance.** Is the horn the clear leader? Is the background (harp, cello, trombone) heard *under* the melody or
   lost? Name the part that is too loud and the part that is too quiet, in dB if you can estimate it.
3. **Velocity: loud versus soft.** The score marks the horn at 3.8 s and 11.3 s, and the violins at the same times,
   as the loudest notes, and the trombone at 14.1 s as soft and at 18.8 s as loud. For each of those notes, do you
   hear the difference in (a) loudness and (b) tone colour, where a louder note should sound brighter and more
   forceful? Report any note that sounds the same as its neighbours or *darker* when it should be brighter.
4. **Attack and articulation.** Does the trombone start each note cleanly, or swell in slowly? Do the cello
   pulses have clear fronts or smear into each other? Is the harp crisp or blurred? Give an estimate in ms when you can.
5. **Noise and air.** Between and under the notes, do you hear hiss, bow noise, room noise, breathing, rumble,
   wind-like flutter or pumping? Where and how loud?
6. **Low end and mud.** Is the 200-500 Hz region thick or boxy? Is the bass line defined, or a wash?
7. **Realism.** Does each part sound like real players in a room, or like a General MIDI keyboard? Say what gives it
   away (looped sustain, identical repeated notes, unnatural decay, no breath or bow).
8. **Overall clarity score**, 0-10, and the single biggest problem in each file.

## Then compare

- Rank X, Y and Z for clarity of the background parts, for realism, and for how well loud and soft notes are told apart.
- Y and Z share their instrument sounds and differ only in the level of each part. Say which of your observations
  change between Y and Z (those are balance problems) and which stay the same (those are sound or sample problems).
- For each problem, say whether it is caused by **balance** (part levels), **the instrument sound** (samples, attack,
  noise, velocity response) or **the arrangement** (notes, register, too many parts in one range). Give your evidence.

## Output format

1. One table per file: part x (audibility 0-5, velocity heard yes/no, attack, noise, comment with timestamps).
2. The comparison and rankings.
3. A cause list: problem -> cause (balance / sound / arrangement) -> evidence (timestamp) -> confidence (high / medium / low).
4. Three concrete fixes, most important first.

Do not mention file names other than X, Y, Z. Do not describe what you expect a library to sound like. Only report what
is in these files.
