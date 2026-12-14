---
title: Self-check
summary: The boxes to answer before delivering, and what to do when one is a no.
tags: [check, delivery, verify, before, report, listening, ask, taste, music]
load_when:
  - before replying with a finished piece
  - deciding what was not checked
  - asking the person how the piece landed
---

# Self-check before you reply

Answer every box with yes/no in `<project>/STATUS.md`, then list in your reply what was **not** checked.
If any box is "no", do not deliver: fix it, or state plainly which step was skipped and why.

- [ ] I read `AGENTS.md` §0 and §1, the `SKILL.md` workflow table and `references/workflow/composer-page.md`, and the sections `find_references.py` returned for this brief.
- [ ] The plan was approved in the person's own words, or skipped because they asked (`plan_gate.py check` passes), and the sketch was played to them before the arrangement.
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

## The music

The gate says the render is not faulty. These boxes are about whether the piece is worth hearing; answer them from
the score and `python scripts/music_critique.py <score>`, and say which ones you could not judge.

- [ ] A listener can name what they notice in the first ten seconds, and it is what the plan said.
- [ ] The tune (or the figure that carries the piece) comes back, and every return is changed.
- [ ] There is one peak, past the middle, and the arrangement is biggest there.
- [ ] Phrases breathe and land; at least the last phrase of each section ends on a stable note.
- [ ] The bass moves against the tune instead of doubling it or holding one note by habit.
- [ ] Each section changes something a listener can hear (register, who has the tune, density, rhythm, chords).
- [ ] The ending was decided, not reached.
- [ ] For a raga or another tradition: the notes, the way up and down and the ornaments follow it (`raga.py check`),
      and I said what still needs a musician's check.

## Ask the person

You cannot hear the piece; they can. After they have listened, ask in everyday words, one or two at a time, never as
a form to fill in:

1. What did you notice first? Was that what you wanted to notice?
2. Is there a moment you would play to a friend? Is there one you would skip?
3. Did it feel like what we planned (read their `in_one_sentence` back)?
4. Too busy, too empty, or about right? Too long, too short?
5. Does the ending feel finished?
6. Would you hum any of it afterwards?

Write their answers in `STATUS.md` in their words. What they liked or disliked goes into their taste file
(`python scripts/taste.py add --like "<their words>"` or `--dislike`), never your summary of their taste. A change
they ask for goes back to the plan or the sketch before it goes to the gate.

A listening model (for example the prompts in `templates/gemini_listener_prompts.md`, written for extraction) can
describe what is in a mix; it is not the person, and its description never answers these questions for them.

