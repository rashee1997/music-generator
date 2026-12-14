---
title: Lessons first — never start blind
summary: Before scaffolding any project the agent must read lessons and references, not write notes from habit.
tags: [lessons, workflow, creative, genre, discovery]
load_when:
  - at the start of every new project, before step 1
  - a render fails or sounds generic
---

# Lessons first — never start blind

Blind start = writing a 4/4 GM pad and calling it a cue. This gate prevents it.

## Mandatory preflight (before setup_project, before any note)

1. **Find lessons:**
   ```bash
   python scripts/lessons.py find "<brief in plain words + expected hard parts>"
   python scripts/find_references.py "<brief>" --top 5
   ```
   Read the returned lessons (`lessons/*.md` sections) and reference sections. Write the ids in `STATUS.md` as the opening lines. If no lesson matches, say so — don't invent one.

2. **Read the lesson files, not just the finder output:**
   - `lessons/render-faults.md` — E16-E23 (VSCO wind, tail gate, legato join, gain vs SF2)
   - `lessons/mixing.md` — Y07 double-room, Y08 dry tails
   - `lessons/spatial.md` — SP02 elevation, SP03 low-end anchoring
   - `lessons/arrangement.md` — climax layers, tension devices
   - `lessons/engine-notes.md` — sfz_py lorand, auto_loop, keyswitch

3. **Declare backend before notes:**
   - VSCO/SFZ (`recorded_wet`) vs SF2/GM (`sf2_dry`) vs modelled `synth:` vs hybrid. `part_profile` resolves it; the STATUS table already says which. Never copy gain_db across backends (E21). Measure wet RMS, set gains from measurement.
   - For VSCO, read `references/instruments-and-vocals/scoring-with-vsco.md` before writing a note: the recorded ranges, the `art` per note, and how velocity reaches the loud layer. That file also carries the backend choice table and the anti-clash arrangement rules; a hybrid's `sfz` layer is how a model smooths a recorded library's velocity steps, and `part_profile` resolves a hybrid with an sfz layer as `recorded_wet` automatically.
   - `listen.py` is measurement only (earshot not installed). Never claim "it sounds good". Report what was measured, what was not heard.

4. **Creative obligation (any genre):**
   - Run `palette.py --suggest` + `meter.py --suggest` + `composer_brief.py` brief. One to three bold choices, one generic version it is NOT.
   - Generate many (`candidates.py`, `--n 32`), rank, choose with a musical reason. Exact copies rank last by design.
   - Idioms per genre (`references/data/presets/idioms/`): pick a figure, vary it every repeat. A copied bar is a defect unless `copy_ok` names it.
   - Cinematic: braam_swell, string_ostinato, hybrid_pulse, timpani_roll_to_hit. EDM/dance: hybrid_pulse + percussion_bridge with swing. Lo-fi/jazz: piano_minimal_arp + choir_breath_pad. World: drone_pedal + percussion_bridge in odd meter. Game loop: string_ostinato + cello_pulse_8ths with a 4-bar variation (never 60% copy).
   - Film/TV cue: dialogue-safe (-14 to -16 LUFS, centre-clear), 48k deliverable, stems per section.

## After every render

- On FAIL: `lessons.py suggest --log <log>` before editing anything. One lever at a time.
- After a fix: `lessons.py update|add` (CHECKLIST rule 22). The next agent reads what you learned.
- Director's second review in STATUS.md: what a producer would change first, what was not measured. Green gate ≠ review.

## Backend rules (both must work to Hollywood level)

| Concern | SF2/GM (sf2_dry) | VSCO/SFZ (recorded_wet) |
|---|---|---|
| Velocity | 1 layer: family laws apply (velocity_brightness/attack) | Real layers: treatment = off; vel_curve remaps into layers; horn top v>=95 must be written loud |
| Legato | Bank legato samples if built, else humanize overlap | `art: legato` contiguous runs; transition is a glide, not a recording — say so |
| Pedal | CC64 in render_natural | `play.pedal: true` in sfz_py (phrase-gap pedal-up) |
| Room | Full send + stereo_room | Send x (1-dryness), stereo_room skipped above 0.5, HOA reflections x (1-dryness), air from baked distance |
| Air | One-pole distance if no temp/rh, else ISO9613 (once) | ISO from baked distance outward, min_cut 7000, never re-air the baked tail |
| Channels | stereo/mono/5.1/7.1/HOA/ADM from one mix — `output_targets` | Same. Wet stems keep pair in HOA even when dual-mono |
| Hybrid (both at once) | model + sf2, or model + sfz, under one `hybrid:<name>` preset | Every layer plays the same humanized performance; an sfz layer resolves `recorded_wet`, so the stem takes the wet send and the dry layers keep their own laws. Band each layer (`hpf_hz`/`lpf_hz`) to its register; two full-gain layers in one octave is a clash |

## What "Hollywood level" means here (honest)

Engine fixes can remove double-room, double-air, mono-fold, and re-bow legatos. They cannot invent a large-orchestra recording, recorded transitions, or mic positions VSCO never captured. When a part needs those, say so, double at the octave with the loud layer written, or choose a different library via `library_ingest.py`. EQ is not a substitute for a missing band.
