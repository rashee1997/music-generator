---
title: Self-check
summary: The boxes to answer before delivering, and what to do when one is a no.
tags: [check, delivery, verify, before, report]
load_when:
  - before replying with a finished piece
  - deciding what was not checked
---

# Self-check before you reply

Answer every box with yes/no in `<project>/STATUS.md`, then list in your reply what was **not** checked.
If any box is "no", do not deliver: fix it, or state plainly which step was skipped and why.

- [ ] I read `AGENTS.md` and `SKILL.md`, and every file in my READ TABLE rows.
- [ ] `reports/research_*.md` cites KB `id`s AND has web sources with URLs (or says why the web was not needed).
- [ ] Every ambience (`env:`) and tuned effect (`sfx:`) in the score has a "Real-world references: <slug>" section (two sources, licence, measured or ESTIMATE with a reason) and lists the slug in its preset's `sources`. No ambience runs through `sfx:`.
- [ ] If any track plays an SFZ library: it is installed in the project (`sfz_libs.py list`), the credit line is in the project credits, the space has reverb, the render finished inside its timeout (CHECKLIST.md section 3b.1), and I said the sound is a free sample set and was not auditioned.
- [ ] I chose the gate profile from the brief (Step D2), wrote a project profile if the piece changes character, declared it as `piece_type`, and every relax/skip row has a reason that names a measurement.
- [ ] The direction sheet is complete: `feel` and `avoid_feel`, `sections` that do not overlap, `hits` that agree with `hits_at` (each with a reason), `spatial_staging`, `piece_type`, and a `video` block that is either `enabled: false` or names its picture; the score declares `piece_type` (`gate_profiles.py list`). A flagged row in a tense/ambient/dance/effects piece is explained or fixed, never loosened by hand: change it only through a gate profile with a reason.
- [ ] Every non-built-in instrument or vocal has an exact-name project preset with a real `character`.
- [ ] If the score has a voice: the vocal preset passes `presets.py validate`, phrases leave breathing room, the seven `vocal.*` rows are in the report with no loosened row unexplained, and I said the voice was not auditioned (or `listen.py` ran).
- [ ] The `fx_plan` (CHECKLIST 4.9g) is in STATUS.md: every stem × section has a treatment or a deliberate dry with a `why`, every treatment points at a project-authored `presets/fx/<name>.json` (no shipped chain placed verbatim), and the mix `fx`/`mastering.fx` decisions are in the same plan.
- [ ] The piece's mix preset passes `presets.py validate` (no unknown mix key, no out-of-range value), and every strategy I turned on (`adaptive`, `dsp`, a spectral profile, `sidechain.mode`, a mastering profile) is named in STATUS.md with the measurement that justified it.
- [ ] If the mix was diagnosed (`mixer.py --diagnose`, `mix_and_master(..., diagnose=True)`), every WARN is listed with its cause, no WARN was "fixed" by changing a threshold, and I said the diagnostics measure but cannot hear.
- [ ] If the piece is immersive: its mix preset has the `immersive` block, the space has reflections from 3+ directions, the `imm_*` rows ran, I said which of `field_dynamics`, `decoder_bands`, `hrtf.covariance_constraint` and `render: "direct"` were on, I checked placed against heard with `spatial_map.py` for an AmbiX master, and I said height with a dummy head is weak and not listened to.
- [ ] If a binaural deliverable was asked for: one route served the whole piece (`hrtf` or `analytic`, chosen by
      `hrtf.fallback` - no half-and-half), the head set is named (mine from `presets/hrtf/`, or the bundled one) and was
      measured with `scripts/headsets.py measure` rather than assumed, `hrtf.symmetrise` is on for a new piece,
      `bass_head` is on with a reason if it is not, `imm.head_bass` ran on the file, and the report says the two masters
      of the piece are the same programme (theatrical block in, mid/side width out).
- [ ] If the piece was scored to a video file: the four `video.*` rows are in `reports/ci_report.json`, the mux report says `video_identical: true`, `cut_source` is quoted when it is a fallback, and I said the program was not auditioned.
- [ ] The project's `emotion_arc.json` (in its `presets/gate/chem/` folder) quotes the user's brief, cites research notes that exist, and gives each plan section one or two vocabulary emotion words with a `why`; no valence or arousal is typed, and a changed threshold has its own `why`. Every `section_emotion` FLAG from `arc_report.py --emotion` is reported with what was done; I did not edit the arc or a threshold to clear it.
- [ ] `pipeline.py` ended with 0 FAIL; any WARN is listed with its cause.
- [ ] The score carries its own variation: no part plays one bar for the whole piece (`pattern` clean, `pattern.track_flags_max`), every part's velocity moves with its section (`pattern.velocity_flat`), and the quietest and loudest sections differ in level or density (`shape.contrast`). A part that loops by design is named in the type's profile with its reason.
- [ ] The room is one room: if the space has a `geometry`, its Eyring decay matches `room.rt60` (and I said which measurement I used), `mix.room_rt60` PASSes or its WARN has a cause, and a measured IR's `t30` was compared with the declared `rt60`. If the space has no geometry, I said why (a plate, an open field, a canopy is not a box).
- [ ] Every ambience/biome track's parts, and every effects (`sfx:`) track's hits, are in `stems/components/` with `components.json` (track, place, start), and I did not leave a layer or a hit that exists only inside the mix.
- [ ] I measured balance (per-track levels), not only the gate.
- [ ] I ran `listen.py`, or I said the ears did not run.
- [ ] A new or changed ambience/effect is a `scene` (or a `model`) in its preset, not a new Python generator; its materials, interactions and calibration are in the preset and `physical.py check` reports no problem. A byte change to an existing sound is intended and explained, or `physical.py verify` still says identical.
- [ ] If the score has a `scene` or `scene_layers` ambience: `physical.py check` passes on every scene, the place has a bed (`scene_layers`, or a continuous mechanism — a one-shot scene alone does not satisfy the gate), and the ambience renders above the mix floor in the `ambient_bed` row.
- [ ] My reply uses the template and lists what was NOT checked.
