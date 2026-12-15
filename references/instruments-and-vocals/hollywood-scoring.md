---
title: Hollywood-level scoring with free SFZ, SF2 and hybrids
summary: The backend order for cinematic and orchestral cues (free SFZ libraries, hybrid presets, SF2 fallback) and how to stage a section from presets rather than code.
tags: [cinematic, orchestral, sfz, sf2, hybrid, vsco, hollywood, staging]
load_when:
  - the brief asks for a cinematic, trailer or orchestral cue
  - choosing between SFZ libraries, hybrid presets and SF2 for a section
---
# Hollywood-Level Scoring with Free SFZ, SF2 & Hybrids

This engine is **preset-driven**. Never hardcode track names, EQ curves, or stage coordinates in Python—declare them in `presets/` and `scores/`.

## 1. Backend Hierarchy for Cinematic / Orchestral Cues
1. **Primary (Recorded Body + Articulations):** Use free open SFZ libraries (`references/data/presets/sfzlib/`: `vsco2_ce`, `vpo`, `sso`, `salamander`, `smolken_double_bass`, `karoryfer_big_rusty_drums`).
   - Declare per-note `art` (`legato`, `spiccato`, `pizz`, `tremolo`, `marcato`) and continuous `dynamics[]` / `cc11` curves.
   - For chamber libraries like VSCO 2 CE, declare `sfz.divisi` (`{players, spread_cents, spread_ms, vel_spread}`) in the preset/track when orchestral weight is needed.
   - Set `"cc1_crossfade": true` on SFZ presets whose `.sfz` patches map CC1 to dynamic layers.
2. **Hybrids (`hybrid:`):** Combine a recorded SFZ body with a physical `model` attack/transient layer (`hollywood_strings`, `hollywood_brass` in `references/data/presets/hybrids/`) using `vel_range`, `vel_xfade`, `env_mode: "attack" | "sustain"`, and `delay_ms` (sub-sample Lagrange-interpolated).
3. **SF2 Fallback:** When using General MIDI SF2, always declare `family` (`references/data/presets/families/families.json`) and `micro_variation` (`{tilt_db}`) so 1-layer samples get velocity-driven brightness, attack shaping, and anti-repeat variation.

## 2. Unified Scoring Stage (`spaudiopy` / `spatial_hrtf`)
- Use `mix_preset: "hollywood_stage"` (`references/data/presets/mix/hollywood_stage.json`), which enables `stereo_stage` (`spatial_hrtf` 1st-order Ambisonic encoding + image-source early reflections + `ortf` virtual microphone pair decode).
- Seat sections using `references/data/mix_defaults.json` (`hollywood_seating.seats`) rather than arbitrary per-part pans.
- Keep `recorded_wet` dryness scaling (`input_dryness: 0.75`) active so wet SFZ stems receive less added room and early reflections than dry `synth:`/`sf2` stems.

- **Preferred: the scoring stage with a real microphone rig.** Set `space: "scoring_stage"` and `mics: {"rig": "decca_tree_scoring", "why": "..."}`: every part gets a seat in metres and is heard by a Decca tree, outriggers and section spots with real distances, arrival times and polar patterns (`scripts/mix_engine/mic_rig.py`, [`references/spatial/mic-rigs.md`](../spatial/mic-rigs.md)). It replaces `stereo_stage` when both are set.

- **Which sections:** the full film orchestra template, its voicings and doublings are in [`references/workflow/film-orchestra.md`](../workflow/film-orchestra.md).

## 3. Setup, Symlinking (Save Disk Space) & Validation Commands
- Check environment, `spaudiopy`, `sfizz_render`, and SFZ libraries:
  `python scripts/helpers/setup_hollywood.py --check`
- **Reuse downloaded SFZ libraries and `sfizz_render` across projects via symlinks:**
  1. Download once into a shared location `<shared>` (or reuse an existing project that already has `libs/sfz` and `libs/engine`):
     - `python scripts/sfz_libs.py engine --project <shared>`
     - `python scripts/sfz_libs.py get vsco2_ce --project <shared>`
  2. Link `<project>/libs/sfz` and `<project>/libs/engine` into any new project `<dir>`:
     - **Windows (no admin required with NTFS Junction):**
       `cmd /c mklink /J "<dir>\libs\sfz" "<shared>\libs\sfz"`
       `cmd /c mklink /J "<dir>\libs\engine" "<shared>\libs\engine"`
     - **Linux / macOS:**
       `ln -s "<shared>/libs/sfz" "<dir>/libs/sfz"`
       `ln -s "<shared>/libs/engine" "<dir>/libs/engine"`
- Scaffold `hollywood_stage` and Decca-tree seating into a project:
  `python scripts/helpers/setup_hollywood.py --project projects/<name> --apply-seating`
- Validate presets and mix schema before rendering:
  `python scripts/presets.py validate --project projects/<name>`
