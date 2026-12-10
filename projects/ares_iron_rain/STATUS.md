# Project Status: Ares: Iron Rain

## Flow (SKILL.md)
- [x] 1. Project scaffolded (`projects/ares_iron_rain`)
- [x] 1b. Compose first: `direction/composer_brief.json`, hook/development decided before notes
- [x] 2. Research: `reports/research_mars_war_hybrid.md` (KB `cinematic-hybrid-scoring`; no new web claim added)
- [x] 3. Direction sheet: `direction/direction_ares_iron_rain.json`
- [x] 4. Presets: 12 instrument presets (10 VSCO, 2 invented/models), project mix and space
- [x] 5. Score: `scores/ares_iron_rain_score.json` built from `direction/notes.json`
- [ ] 6. Pipeline render and 0 FAIL
- [ ] 7. Revise one lever at a time
- [ ] 8. `listen.py`

## Brief
"create new musical project with vsco, concept hi tech mars war, dont copy old if any, create from scratch. use dynamic, no 4/4"

- New project, no material reused from `projects/mars_war_red_dust` or `projects/antigravity_vsco`.
- Duration: 97.5 s (52 bars of 7/8 at 112 BPM).
- No 4/4: every section is 7/8 as 2+2+3.
- Dynamic: pp opening, ff at 37.5 s, near-silence at the breach, ff counterstrike, unresolved last note.

## Craft pass (six answers, before any note)
1. **Hook**: `horn_theme` at bar 17, D-Eb-A-G-D, 1.5+0.5+1.5+1.5+2, phrased 4+3 across the machine's 2+2+3.
2. **Arc**: 0.2 -> 0.5 -> 0.95 -> 0.25 -> 0.9; the last section is a second peak, not the fade of the first.
3. **Density map**: Red Silence = solo violin, theremin, low pedal only; Contact adds celli/contrabass/rail/percussion; Iron Rain = everyone; Breach drops everyone but solo violin, violins pp and the room; Counterstrike rebuilds everyone.
4. **Lanes**: carrier = horn; answer = solo violin and trumpet; pulse = celli/contrabass/rail; bed = violins and low brass; colour = theremin and timpani.
5. **Contrast at boundaries**: 15 s adds pulse and metal; 37.5 s adds full brass; 67.5 s removes the band; 78.75 s changes key and timbre together.
6. **Ending**: a deliberate open ending on an unresolved Eb-E minor second, declared as a cliffhanger in the dynamics, not a cut mid-phrase.

**Anti-generic**: the generic version is a 4/4 trailer with a braam, taiko and a choir pad; this cue is in 7/8, develops a five-note theme through augmentation and a semitone key lift, and ends without a major cadence.

## Development plan
- Statement: solo violin, bars 3-4 (pp).
- Answer: muted trumpet, bars 11-12; muted horn bars 17-18.
- Open statement: horn, bars 19-20; full horn at bars 21-22.
- Sequence/fragmentation: horn bars 23-29 (tritone replaced by flat sixth, then climbing); re-barred onsets against the 2+2+3.
- Withheld return: Breach, solo violin bars 37-38 (augmented).
- Return transposed: horn bars 43-47 in Eb phrygian, augmented; last note Eb-E.

## Meter decision
- Chosen: 7/8 as 2+2+3, all sections. The uneven tread is the machine army; the human hook is 4+3, permanently off its grid.
- Rejected: 4/4 (generic march; puts the hook on the beat it argues against); 5/4 as 3+2 (reads as swagger/dance and leaves too little room for the three-eighth rail cell).

## Lessons applied
- `A09`: tension written as devices and pitches in `direction/notes.json` (clusters, tritone pedal, minor ninth), not as triads; `notes_plan.py report` shows 100 %, 100 %, 57 %, 100 % tense in the four tense sections.
- `A10`: VSCO climax velocities 100-127 on brass, celli doubled by contrabass an octave down, high line above D6.
- `Y07`: VSCO is a recorded library; each part is left to resolve `recorded_wet` and gets no second hall.
- `E21`: VSCO levels are set by the part's role and measured by the mixer, not copied from an SF2 twin; `velocity_timbre` is not asked of an SFZ track.

## Palette and backend
| Part | Backend | Preset |
|---|---|---|
| celli_pulse | VSCO 2 CE / sfz_py | celli_pulse |
| contrabass_low | VSCO 2 CE / sfz_py | contrabass_low |
| violins_air | VSCO 2 CE / sfz_py | violins_air |
| solo_violin_signal | VSCO 2 CE / sfz_py | solo_violin_signal |
| horn_theme | VSCO 2 CE / sfz_py | horn_theme |
| trumpet_signal | VSCO 2 CE / sfz_py | trumpet_signal |
| trombone_weight | VSCO 2 CE / sfz_py | trombone_weight |
| tuba_foundation | VSCO 2 CE / sfz_py | tuba_foundation |
| timpani_hits | VSCO 2 CE / sfz_py | timpani_hits |
| percussion_march | VSCO 2 CE / sfz_py (GM-style kit) | percussion_march |
| rail_harp_iron | modelled `synth:` INVENTED | rail_harp_iron |
| theremin_scan | modelled `synth:` (theremin physics) | theremin_scan |

The library is stored on F: and junctioned at `projects/ares_iron_rain/libs` because D: ran out of space during the 3.6 GB download.

## Failure log
(none yet)
