# Status: Pirate Armada War (`pirate_armada_war`)

## Step 0: Lessons & Backend Declaration
- **Lessons applied:**
  - `E11` (`lessons/engine-notes.md`): VSCO round-robin (`sfizz_render.exe` handles `lorand`/`hirand` properly; `sfz_py` 2.0 also draws 1 take per note).
  - `E12` (`lessons/engine-notes.md`): `vsco2_ce` `auto_loop` prevents long sustained string/horn notes from stopping dead.
  - `E18` (`lessons/render-faults.md`): `recorded_wet` tail gate follows envelope; never bypass or lift master to compensate.
  - `E21` (`lessons/render-faults.md`): Never copy `gain_db` across SF2 and VSCO SFZ backends; measure active RMS and balance per backend.
  - `A10` (`lessons/arrangement.md`): VSCO brass loud layer only sounds above velocity `95`; write climaxes `100–124` and double celli with contrabass an octave down.
- **Measurement note:** `listen.py` is measurement-only (earshot not installed). Never claim "it sounds good"; report measured numbers and what was not auditioned.

| Track | Role | Backend | Profile |
|---|---|---|---|
| `gale_hurdy` | `melody` | `hybrid:gale_hurdy` (`sf2` `hurdy_gurdy` + `sfz` `vsco2_ce:violas` + `model` `violin`) | `recorded_wet` (has sfz layer) |
| `leviathan_horn` | `counter` | `hybrid:leviathan_horn` (`sfz` `vsco2_ce:horn` + `model` `trumpet` + `sf2` `tuba`) | `recorded_wet` |
| `hollywood_strings` | `lead` | `hybrid:hollywood_strings` (`sfz` `vsco2_ce:violins` + `model` `violin`) | `recorded_wet` |
| `celli_ostinato` | `ostinato` | `sfz:vsco2_ce:celli` | `recorded_wet` |
| `contrabass_anchor` | `bass` | `sfz:vsco2_ce:contrabass` | `recorded_wet` |
| `vsco_trombones` | `chord` | `sfz:vsco2_ce:trombone` | `recorded_wet` |
| `abyssal_hull_drum` | `drum` | `hybrid:abyssal_hull_drum` (`sfz` `vsco2_ce:orch_perc` + `model` `timpani` + `sf2` `taiko`) | `recorded_wet` |
| `epic_percussion` | `drum` | `hybrid:epic_percussion_ensemble` (`sfz` `vsco2_ce:orch_perc` + `model` `timpani`) | `recorded_wet` |
| `storm_rigging_bell` | `texture` | `hybrid:storm_rigging_bell` (`model` `cristal_baschet` + `sfz` `vsco2_ce:tubular_bells` + `sf2` `harpsichord`) | `recorded_wet` |
| `sea_swell_organ` | `pad` | `hybrid:sea_swell_organ` (`sfz` `vsco2_ce:organ` + `model` `flute` + `sf2` `bowed_pad`) | `recorded_wet` |

---

## Phase 4.9 Craft Pass (6 Answers)
1. **Hook:** `gale_hurdy` at bar 17 (20.0 s): D4 rising a P5 to A4, stepping to Bb4, leaping down a d4 to F#4, resolving G4–A4 in a 6/8 sea-gallop.
2. **Arc:** `horizon_mist` (0.22, 0–20 s) -> `armada_approach` (0.48, 20–50 s) -> `first_broadside` (0.74, 50–90 s) -> `eye_of_the_maelstrom` (0.34 lull, 90–115 s) -> `boarding_clash` (0.92 peak, 115–160 s) -> `sovereign_of_the_seas` (0.35->0.18 resolve, 160–180 s).
3. **Density map:** `horizon_mist` (3 parts: `sea_swell_organ`, `leviathan_horn`, `celli_ostinato` at bar 9) -> `armada_approach` (6 parts: adds `gale_hurdy`, `contrabass_anchor`, `epic_percussion` at bar 25) -> `first_broadside` (9 parts: adds `vsco_trombones`, `hollywood_strings`, `abyssal_hull_drum`, `storm_rigging_bell`) -> `eye_of_the_maelstrom` (4 parts: drums, brass, and `gale_hurdy` rest; `sea_swell_organ`, `celli_ostinato`, `storm_rigging_bell`, `hollywood_strings` tremolo) -> `boarding_clash` (all 10 parts) -> `sovereign_of_the_seas` (thins to 4 parts: `gale_hurdy`, `leviathan_horn`, `sea_swell_organ`, `celli_ostinato`).
4. **Lanes:** Carrier = `gale_hurdy` (bars 17–40, 129–144) & `hollywood_strings` (bars 57–72, 93–128); Answer = `leviathan_horn`; Pulse = `celli_ostinato` + `abyssal_hull_drum` + `epic_percussion`; Bed = `sea_swell_organ`; Colour/Tension = `storm_rigging_bell` + `vsco_trombones`.
5. **Contrast:** Dynamic room shifts at bars 41 (`galleon_hull_deck`), 73 (`smoke_below_deck`), and 93 (`storm_arena_sea`); drums drop out in `eye_of_the_maelstrom`; hemiola 2+2+2 vs 3+3 enters at `boarding_clash`; key lifts to F minor at bar 109.
6. **Ending:** Heroic D Dorian `bVII -> IV -> i` cadence at bars 129–136, motif liquidation to open D–A fifth on `gale_hurdy` & `leviathan_horn` fading into the `storm_arena_sea` tail (`tail_out`).

## Phase 4.9c Development Plan
- **Statement:** Bar 17 (`gale_hurdy`), answered a fifth lower at bar 25 (`leviathan_horn`).
- **Sequence & Fragmentation:** Bars 41–72 (`first_broadside`) fragment the 4-bar hook into 2-bar climbing octatonic sequences.
- **Liquidation / Suspension:** Bars 73–92 (`eye_of_the_maelstrom`) suspend the motif over a D–G# tritone pedal.
- **Inversion & Augmentation:** Bars 93–128 (`boarding_clash`) invert and augment the hook across `hollywood_strings` and `leviathan_horn`, lifting a minor third to F minor at bar 109.
- **Return:** Bars 129–144 (`sovereign_of_the_seas`) liquidate back to the bare D–A fifth.

## Phase 4.9g Fx Plan (Mandatory, Project-Specific)
fx_plan
  sea_swell_organ / all: sea_swell_motion @ 0.0-180.0s, mix 0.75, automate filter_sweep; why: ocean wave swell without foley
  gale_hurdy / armada_approach-sovereign_of_the_seas: hurdy_deck_grit @ 20.0-176.0s, mix 0.65; why: wooden wheel rosin bite + horizon echo
  abyssal_hull_drum / first_broadside-boarding_clash: hull_broadside_punch @ 50.0-160.0s, mix 0.80; why: oak hull transient + soft clip
  storm_rigging_bell / eye_of_the_maelstrom-boarding_clash: rigging_shimmer_sway @ 90.0-155.0s, mix 0.75; why: mast sway + octave shimmer
  leviathan_horn / first_broadside-boarding_clash: horn_war_flare @ 50.0-160.0s, mix 0.70; why: air exciter + tilt for brass cut
  celli_ostinato / all: dry; why: VSCO2 CE recorded_wet hall already on sample
  contrabass_anchor / all: dry; why: VSCO2 CE recorded_wet hall already on sample
  vsco_trombones / all: dry; why: VSCO2 CE recorded_wet hall already on sample
  hollywood_strings / all: dry; why: VSCO2 CE + physical bow-bite model already carry hall and bite
  epic_percussion / all: dry; why: VSCO2 CE + physical timpani modal layer already carry snap and sub
  mix.fx: @drum: mix_armada_drums_ny; why: parallel compression glue on battle percussion bus
  mastering.fx: none; why: shipped theatrical curve + crest_floor_db 8.0 handle master cohesion

## Checklist Progress
- [x] Phase 0: Lessons first & references read
- [x] Phase 1: Brief & `composer_brief.json` (`[PASS]`)
- [x] Phase 2: Project scaffolded, junctions linked to `jaguar_vsco/libs`, `metadata.json` filled
- [x] Phase 3: Research completed (`reports/research_pirates_naval_war.md`)
- [x] Phase 4: Direction sheet, craft pass, harmony/development/meter/palette/fx/emotion_arc completed
- [ ] Phase 4.9f: Notes plan (`direction/notes.json`)
- [ ] Phase 5: Presets (instruments, hybrids, space with dynamic scenes, mix)
- [ ] Phase 6: Gate profile (`pirate_naval_war`)
- [ ] Phase 7: Score (`scores/pirate_armada_war_score.json`)
- [ ] Phase 8: Render & gate (`pipeline.py`)
- [ ] Phase 9: Deliver & reports
