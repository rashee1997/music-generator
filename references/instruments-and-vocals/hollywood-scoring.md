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

## 3. Setup & Validation Commands
- Check environment, `spaudiopy`, and SFZ libraries:
  `python scripts/helpers/setup_hollywood.py --check`
- Scaffold `hollywood_stage` and Decca-tree seating into a project:
  `python scripts/helpers/setup_hollywood.py --project projects/<name> --apply-seating`
- Validate presets and mix schema before rendering:
  `python scripts/presets.py validate --project projects/<name>`
