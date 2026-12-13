---
title: Advisory rows, deliverable rows and numbers as data
summary: The rows that inform rather than fail - realism, deliverable and loud-dense measurements - and where each gate number lives.
tags: [gate, advisory, realism, deliverable, thresholds, rows, data, loudness]
load_when:
  - a realism, deliverable or loud-dense row warns
  - deciding where a gate number belongs
  - a loud or layered piece is failing rows that are not faults
---

# Advisory rows, deliverable rows and numbers as data

The continuation of `references/mixing/quality-gate.md`. Section numbers are kept from that page.

## 3h. Realism measurements are advisory, not rows

`python scripts/realism_report.py out/master.wav --score ... --stems out/stems --project .` measures the twelve (eight of the mix, and four of the parts: vibrato, repeated attacks, velocity response and high-band coherence; `knowledgebase/sound-design/theatrical-realism.md`)
qualities in `knowledgebase/sound-design/theatrical-realism.md`: timbre against loudness, section scatter,
transient variety, direct-to-reverberant depth, low-mid against sub, air absorption at distance, air at density and
bar-scale phrasing. It prints `PASS` / `WARN` / `N/A` per dimension. They are **not** gate rows on purpose: the
thresholds are starting values, several need dry stems the gate may not have, and a WARN is a question for the
director, not a faulty render. Report them beside the gate, never instead of it. The gate rows a theatrical change
actually threatens are `cochlear_roughness` (added harmonics), `masking` and `balance` (a lifted air band), `master.dc`
and `fold.mono` (a low-mid stage), and `loudness` / `true_peak` (the air lift). Fix the part or the preset; never
loosen a row to make the realism report look better.

## 3i. Orchestral writing and intentional cuts

Rows judged from the score alone before any render (`orch.range`, `orch.voice_leading`, `orch.playable`, `orch.legato`) and the
direction sheet's hard cuts (`sync: hard` opens a +-150 ms window in which `stem.cut` and `cut.hard` skip the level drop) are in
[`quality-gate-rows.md`](quality-gate-rows.md) sections 7 and 8.

## Deliverable and immersive rows

The rows that judge a delivered format, the immersive probes, the z-axis and mono checks, the extraction gate
and the roughness workflow are in [`quality-gate-rows.md`](quality-gate-rows.md).

### 3i. Cinematic realism rows (advisory, stage 5a)

Seven more dimensions in `scripts/realism_cinema.py`, read by `realism_report.analyse`: `sub_weight` (the 20-60 Hz share the stems carry reaches the
master; WARN when the master is thin and has lost more than 6 dB of it), `air` (8-16 kHz share at least -40 dB; band-limited parts named),
`dynamic_scale` (loudest section mean at least 10 dB over the quietest), `impact_attack` (a `drum`-role or `struck_*` part rises in 30 ms
or less, or carries a click above -18 dB), `foreground` (voices in the score's `foreground` list within 12 dB of the loudest part while they
play), `harmonic_motion` (a section over 20 s moves the bass or declares `pedal`), `hit_contrast` (each planned impact in `plan.hits`
lands 6 dB or more, K-weighted, over the 350 ms before it; the mix preset's `impact` dip widens it). All thresholds are starting values; none can FAIL.
The sheet rows `direction.harmony_plan` and `direction.stinger` are WARN only. Fixes live in presets and notes: `family` blocks, an `air` fx,
`sfx:impact_cinematic`, `mastering.section_levels`, `anticipate_ms`, `bar_breath_ms`.

## 3j. Scenes, thresholds as data, and what to change next

Three files took the last hardcoded judgement out of the engine. None of them adds a verdict: they are read by rows that
already existed or by the scene rows below, and a piece with no scene block is judged exactly as before.

- **Every threshold is data.** `references/data/presets/gate/data/rows.json` holds each row's default, its range or
  choices, its rationale and the `source` that number came from - a citation, or the words "starting value" when no
  published measurement exists. `scripts/gate_profiles.py` builds `ROWS` from it and keeps no second copy;
  `tests/test_gate_thresholds_provenance.py` fails on a number with no provenance and on a default that exists in two
  places. Changing a default is a gate decision and `tests/fixtures/gate/thresholds.json` records it.
- **A scene is the piece's own direction sheet.** A profile may declare `"scene"`, which names the sheet's roles and
  the keys they must state (`references/data/presets/gate/data/scene_roles.json`), and the whole-piece rows that used to
  judge a climax by the piece's median now honour it (`waive_ceiling`, `bsi_mode`, `huron_resolution_gravity`, a declared
  rest). The rows that ask the scene's own questions (`scene.arc_step`, `scene.hit_surprise`, `scene.release_delta`,
  `scene.macro_contrast`, `scene.silence_honoured`, `scene.bed_stability`, `scene.dialogue_mask`) are documented in
  `references/mixing/quality-gate-scenes.md`.
- **A failure says what to change.** `references/data/presets/gate/data/feedback.json` is the one table behind
  `scripts/gate_feedback.py`, `rca.py` ("do next"), `reports/.../feedback.txt` and `debug_audio.py --feedback`: what the
  row asks for, where it is changed, and whether that costs a re-render, a re-performance or a code fix. A tier-1 row
  never falls through to the generic advice.

## 3k. Loud, dense and layered music: what a row may and may not mistake

A row measures a defect. These measurements used to read an arrangement choice as a defect, so a loud, layered or
deliberately silent piece failed for being what it was (the Highway Pursuit cue ended FAILED after 14 attempts, on rows
none of which was a fault in the music). Each is now a row parameter in `rows.json`, set in the project profile with the
measurement as the reason, never in Python:

| Row | Read as a defect before | Parameter | What it does |
|---|---|---|---|
| `roughness` | a median over 0.070 in the default (`legacy`) model, a literal in `naturalness_check.py` | `median_legacy` | the legacy model's median is a profile figure; `median_min` is the `level_aware` model's. The forecast reads the same one. |
| `pattern.velocity_flat` | a spread under 15 % of the part's mean, which asks a part near ff for more than 127 allows | `sd_abs_max` | the demand is capped at 0.09 (11.4 MIDI units: the ASAP 5-95 range of 36.7 divided by 3.29) so only a truly flat loud part is flagged |
| `masking.vs_melody` | more than 8 congested cells, a count that grows with length and number of beds | `max_share` | a FAIL needs the count and this share of the compared cells; either alone is a WARN |
| `stem.tick` | a periodic onset train in a part that is not drums or melody, however the score wrote it | `score_match_share`, `tol_ms` | not a tick when this share of the part's written notes start on that period (or a divisor of it): the pulse is in the score. A defect is not in the score. |
| `stem.dead` | a section more than 12 dB under the sheet's energy ratio, even where the sheet asks for silence | `honour_rests`, `dyn_scale` | a declared rest or a window that waives the row is not judged; `dyn_scale` < 1 states that the bank cannot follow the written ratio (`soundbank_audit.py` reports its velocity layers), with that measurement as the reason |
| `dropout` (master) | a hole of 20-1000 ms anywhere | `honour_rests` | a hole whose middle is inside a rest the sheet declared (`silence_after_s`, `silence_windows`, a section whose words say silence) is the score; `scene.silence_honoured` judges whether the rest is quiet |
| `scene.silence_honoured` | the room tail after the hit that opens the rest, counted as sound | `tail_grace_s` | the level is read after the tail has had this long (0.5 s); the real figure is the space preset's decay |

What is not loosened: clipping (stem and master), true peak, loudness, clicks, DC and the channel rows. A loud brass stem
that clips is turned down at its stem, and the dynamic range the sheet asked for is kept by the other parts rising, not by
flattening velocities (CHECKLIST.md 17b).

Shipped genre profiles (`orchestral`, `rock_band`, `hiphop`, `jazz_ensemble`, `world_percussion`, `game_loop`, with
`dance`, `ambient`, `cinematic`, `tense`, `groove`, `texture`) are starting points for structure: where the genre repeats
or layers by design, which rows ask a different question. Their figures are starting values, not measurements of a piece.
`python scripts/setup_project.py --new-project <dir> --title "<Title>" --genre orchestral` makes the project's own profile
`extend` one, so it inherits the rows and states only where the piece departs.

Research behind these figures, and what it did not find: EBU R 128 sets no loudness-range limit and says LRA may be limited
for style or genre, and that it is not recommended for programmes under a minute (EBU Tech 3342, R 128); no published
loudness-range table by genre was found, so no genre profile carries one. Streaming targets (-14 LUFS Spotify and YouTube,
-16 Apple Music, AES TD1008 -16 LUFS music, -1 dBTP) were found only in secondary sources and stay as the delivery profile's
starting values until read from the platforms' own pages. ASAP velocity statistics were not found on the web; the 0.09 cap
is a derivation from the corpus range already cited in `shape.contrast`, not a fitted value.

`python scripts/threshold_audit.py` lists the numbers still compiled into the gate modules; `tests/test_gate_literals.py`
fails when a new one appears. A new threshold goes in `rows.json` with a default, a range and a source.

### 3k.1 Loudness is data and follows the register

The master's loudness used to fall back to -14.0 in `mix_schema.py`, `mastering.py`, `quality_gate.py`, `spatial_gate.py` and
`gate_report.py`: Spotify's normalisation level (`standards.py`), not a mastering default, and not what AGENTS.md says (-16).
It is now `references/data/master_targets.json` (the default and the named profiles, each with its source). Order of
authority: the score's `master.lufs`, a mastering profile the piece's mix preset chose, then the middle of the intersection of
the declared registers' `lufs` bands (`intent.register_loudness`; `cinematic` with `hybrid` is -16.0, `natural` -14.5), then the
shipped default. Registers whose bands do not overlap give no target and the default stands. The band edges are starting values.

### 3k.2 Who decides a loosening

An agent does not loosen, relax, waive or skip a row on its own judgement (CHECKLIST.md rule 20). The route is: measure (`rca.py`),
try the material fix, and where the verdict is `mismatch` or the fix would cost something very important to the piece, ask the
user with the row, the measured value and limit, the cost of the fix and what the relaxation would hide. On a clear yes, use
`gate_profiles.py relax` - with `--user-approved` when the row is a tier-1 `"ask"` row, which writes `"waiver": true` - or a
scene `waive_ceiling`, with the measurement and the approval in the reason.

What each answer is worth is decided by the tier, and the tier is not negotiable in the conversation: a protected row and any
tier-1 row that `rows.json` does not mark `"relax": "ask"` stay as they are even after a yes, because those failures are ones
the piece can fix (`dropout`, `stem.duplicate`, `meta.tags`, `delivery.channels`, `end.abrupt`). The 17 `ask` rows are the ones
where the bank, the engine or a codec is the plausible cause, and a waiver there is a fact about the render, recorded per piece.
Tier 2 is where a musical argument is heard. A loop that keeps not coming down is stopped by `scripts/gate_guard.py`, which
records the attempt in `<project>/presets/gate/data/attempts.json` and exits 3 after five renders without a lower
FAIL count.

### 3k.3 Where a number lives

| Number | Home | Override |
|---|---|---|
| What a row judges a piece by | `references/data/presets/gate/data/rows.json` (default, range, source) | the project profile's `rows`, with a reason (`gate_profiles.py relax`) |
| A window or cut-off a measurement is made with (breath gap, masking window, click step, unison length, roughness spike ratio) | `references/data/presets/gate/data/constants.json` | `<project>/presets/gate/constants.json`, `{"name": value}` |
| The mixer's defaults (gain staging, dynamics, spectral profiles, space, sidechain, master chain, role chains) | `references/data/mix_defaults.json` (every section with its provenance); `mix_schema.py` holds the ranges, enums and validation | the project's own mix preset lists only what the piece changes; `project_gate.mix_preset_problems` requires that preset to be the project's, with a written `character` |
| The master's loudness | score `master.lufs`, the mix preset's profile, the declared registers, then `references/data/master_targets.json` (`default`, `profiles`, per-genre `genres`, `voiceover`) | each step overrides the next |
| A game or film-scene score's states, families and mixing | `references/data/media/game_score.json`, `film_scene_score.json` (read with `scripts/media_profile.py`) | the sheet states the choice |

Algorithm constants (sample rates, filter orders, FFT sizes, epsilons) stay in code and are listed by `scripts/threshold_audit.py`.
