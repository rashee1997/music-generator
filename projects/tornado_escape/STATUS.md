# Project Status: Tornado Escape

A sample cue for the SSO + SoundFont hybrid workflow: an orchestra, no sound effects, no ambience, running from a tornado.
Every part is a project-owned `hybrid:` (recorded SSO layer + SoundFont layer, and a model layer where the physics earns it).
SFZ (SSO) is the **secondary** source of the skill: here it is always a layer inside a hybrid, never a bare part. The SFZ engine is
`sfizz_render` (the default); the gate report says which back-end played each part.

## Flow (SKILL.md): tick each step, note decisions below
- [x] 1. Project scaffolded
- [x] 2. Lessons read (`lessons.py find`): A06 (every piece lands in 4/4: chose 7/8 with a reason), E06 (CC74 is dead on GM: brightness comes from the SSO layer's CC and family law, not CC74 on the SoundFont), P07 (no relaxing a row without a measurement)
- [x] 3. Research: `reports/research_tornado_escape_pursuit_orchestral_cinematic.md` (KB ids hybrid-sf2-sso-mixing, cinematic-hybrid-scoring, soundfont-velocity-and-realism, orchestral-writing; decisions at the end)
- [x] 4. Direction sheet (`direction/direction_tornado.json`), composer brief (`direction/composer_brief.json`), emotion arc (`presets/gate/chem/emotion_arc.json`)
- [x] 5. Presets: 15 hybrids scaffolded from `instrument_notes.json` recipes (`presets/hybrids/`), own mix, room and gate profile
- [x] 5b. Hybrid layer balance: `hybrid_balance.py <hybrid> --project projects/tornado_escape --apply` on all 15 (probe velocities 63/100/121 from the score, set in the mix preset's `hybrid_balance`); a second run reports every layer `balanced`
- [ ] 6. Score `scores/tornado_score.json` (written by `scripts/compose_tornado.py`), `preflight_lint.py`
- [ ] 7. `pipeline.py` to 0 FAIL (max 5 attempts)
- [ ] 8. `listen.py`, director's review, version record

## The idea (one sentence)
Someone in a car on an open road sees a green sky, the funnel drops, the road throws debris at them, they reach a
ditch, the eye passes over in terrible silence, and the back wall hits before daybreak.

## Decisions (what a producer would ask about)
- **Duration 88 s, 60 bars** of 7/8 at 144 quarter-note BPM (bar = 3.5 beats = 1.458 s). The user did not state a length: chosen so
  a cue has seven sections and a real silence, and so a four-core render finishes. Say so in the report.
- **7/8, grouped 2+2+3** (`meter.py --suggest`): a gait that limps forward and never settles, which is what running on a wet road
  from something behind you feels like. Rejected: **4/4** (the generic chase; the pulse is not the subject here, the lurch is),
  **6/8** (a gallop: reads as horse chase or pirate, and the swing has no limp). 7/8 holds all the way; the daybreak resolves by
  leaving the lurch (long 7-eighth chord held across the bar), not by changing meter.
- **Palette: all parts hybrid, SSO + SF2 (+ a model on timpani and choir).** the SSO parts installed here have no choir, so the choir is SF2 + a modelled theremin
  wail (INVENTED layer); the timpani is three-source (SSO drum + SF2 taiko + modelled membrane sub). Strings carry SSO under SF2 because
  SSO's recorded bow stops sounding like the SoundFont's synthetic sustain at the attacks; the SoundFont layer holds the tail and the weight.
  Parts weighed and **rejected**: trumpets (`alarm_trumpets`: too heroic for people running; the horns and trombones carry the alarm),
  solo piano (SSO has none, and the cue has no room for a pedalled sustain), a synth riser (the brief is orchestral: the sub is the timpani model).
- **Key D Phrygian (D Eb F G A Bb C), lifted to Eb for the wall.** The flat second D-Eb is the "gust cell" and the engine of the ostinato.
- **No SFX, no ambience.** The wind is told by flutes, tremolo, harp glissandi and the choir wail; the storm's roar by horns and the sub.

## Craft pass (director-craft s1)
1. **Hook:** the *gust cell* in 7/8 (2+2+3): A Bb | A F | D Eb D (a neighbour push, a drop of a third, a flat-second wobble home). First stated by the cor anglais at bar 2 (4 s in), alone over a D pedal.
2. **Arc:** green sky (held breath) -> sighting (dread builds) -> run (full chase) -> debris (the road attacks) -> eye (sudden silence, the cell as a choir wail) -> wall (the climax, a semitone up) -> daybreak (the cell resolves to D major).
3. **Density map:** green sky 3 voices; sighting 6; run 11; debris 13 then a stop-time slam (silence for a bar); eye 3 (choir, glock, cor anglais); wall 15 (everything); daybreak 3 (harp, violins, a held D chord).
4. **Lanes:** celli ostinato = the engine (low); violas grit = the road; violins staccato = panic; violin legato = the human voice (theme); horns/trombones = the storm's weight; flutes/harp = the wind; timpani = thunder; choir = the eye.
5. **Contrast:** the stop-time bar at the end of the debris and the eye are the two silences; the wall is loud *because* of them.
6. **Ending:** a held D major chord (violins legato, harp rising, cor anglais on F#) fading: relief that is not a fanfare.

## Development plan (4.9c)
Statement (cor anglais, green sky) -> sequence (violin staccato, sighting: the cell climbs one scale step per bar) -> fragmentation (run: only the last three notes `D Eb D`
under the ostinato, passed between violas and flutes) -> augmentation (debris: horns state the cell at half speed) -> inversion/liquidation (eye: the choir sings it inverted and slow)
-> return transposed (wall: tutti, a semitone up, rhythm displaced by one eighth) -> resolution (daybreak: the neighbour note F# lifts `D Eb D` to `D F# A`). Never a copy.

## Rejected generic version
A 4/4 trailer riser: a synth drone, a whoosh, a hit on every downbeat, a GM string-ensemble pad and a taiko; it would pass the gate and sound like every other cue.

## What I could not hear
No ear. `listen.py`'s numbers and the gate are the only evidence; nothing in this cue was auditioned.

## Render log (not certified)
Stem gate FAIL count over six renders: 8 -> 5 -> 3 -> 2 -> 1 -> 0. Causes found by measurement, each fixed in the score (`scripts/compose_tornado.py`):
harp notes above the SSO key map (MIDI 93/98 silent), quiet-section velocities too low for the steep recorded layers, a harp run on a fixed grid (`stem.tick`),
a harp note written longer than its decay (`stem.edge`), a tremolo patch speaking ~27 ms late (played 0.07 beat ahead), and an inaudible celesta tail truncation
(-128 dBFS) that landed on a section boundary (`stem.cut`; user chose retiming over a waiver, so the row passes by timing, not because the truncation went away).

Attempt 6 passed the stem gate (0 FAIL) and failed the full gate at **6 FAIL, not certified**:
- `pattern` and `pattern.track_flags_max` (`snap_staccato` carries 2 repetition flags)
- `silence` (gaps >= 1 s at 9.5 s, 57.5 s, 64.5 s) and `dropout` (longest hole 895 ms, 23 holes)
- `tempo.audio` (measured 140.1 BPM vs 144.0)
- `spatial.z_separation` (three part pairs 23 deg apart, limit 25 deg or 15 deg of height)
No root-cause run (`rca.py`) has been done on these yet; the user asked to stop rendering at this point. Nothing was listened to (`listen.py` not run).
