# Plans: SSO and VSCO towards BBC Symphony Orchestra realism

Status: plan only. No code changed.
Date: 2026-12-18. Repo state studied: 180708d. Not auditioned: every "gain" below is an estimate.

## The ask

Push both free libraries the engine plays towards BBC Symphony Orchestra quality using maths, physics and modelled
player behaviour, the way a modelled piano stands beside Salamander. The user's ear (2026-12-18): **SSO** (Sonatina
Symphonic Orchestra) carries a concert-hall sound; **VSCO 2 CE** is close, raw and powerful.

## What was found (verified on the files)

- **SSO opcodes the Rust/WASM sampler drops** (`scripts/rust_engine/sfz_core/src/parse.rs`, `region()` line 544):
  `fil_veltrack` (velocity opens the filter; in 223 SSO patch files), `fil_keycenter` (414 lines; the keytrack is
  centred on 60 instead, `render.rs:524`), `gain_cc1` (CC1 loudness of every Performance patch), `cutoff_cc1`,
  `group_volume`/`master_volume`, `off_by`/`off_mode` (SSO's legato self-choke; the parser reads a non-standard
  `off_group`, `parse.rs:601`), `delay` and `delay_random`, `offset_random` (72 groups), `ampeg_vel2decay`,
  `amplfo_*` (120 groups), `lfo01_*` and `eq1_*` (the CC21 vibrato in `includes/vibrato.sfz`), `set_ccN` (controller
  defaults such as `set_cc1=96`), `fil2_type`/`cutoff2_cc1`, `width`, `group_tune`.
  Result today: a 1st-violins note is low-passed at about 1.1 kHz at every velocity; sfizz opens it to about 17.6 kHz
  at velocity 127 (1100 Hz x 2^(4800/1200)).
- **SSO legato regions never play**: `render.rs:704` starts only `trigger=attack` regions at note-on; SSO has 93
  `trigger=first` and 93 `trigger=legato` regions, so its legato patches fall back to the engine's own slur join.
- **VSCO 2 CE** uses only opcodes the sampler reads (one exception, `ampeg_dynamic`). 75 patches: 15 have one velocity
  layer, 39 two, 5 three, 11 four, 4 six. Round robins 1, 2 or 4. Chamber-size sections, no legato, no release samples.
- **Both are routed `recorded_wet`** (`scripts/part_profile.py:46` `library_names`), so the room send is x0.25
  (`input_dryness` 0.75) and `dynamic_tilt` is off (`render_natural.py:783`). That suits SSO, not VSCO.
- **Tools already in the engine that these paths do not use:** `swell.rs:15` `spectral_bloom`, `sfz_core/src/blend.rs:97`
  `phase_align_blend`, `stretch.rs:96` `time_stretch_pitch`, `modal.rs:15` `resonator_sum`, `humanize.rs:33` 1/f drift,
  the scoring stage (`mix_engine/mic_rig.py`), measured room IRs (`mix_engine/measured_ir.py`), `divisi`
  (`sfz_render.py:429`).

## What makes the reference libraries real

- BBC SO: Maida Vale Studio One, 11 microphone positions plus mixes and 5 spill signals, 60-player strings
  (16/14/12/10/8) plus solo leaders, over a million samples, 680 GB (Sound On Sound review).
- Salamander Grand: 16 velocity layers, sampled every minor third, chromatic hammer-noise releases, string-resonance
  releases (sfzinstruments). Its realism is recorded; the modelled counterpart is physics like Pianoteq.

## Can and cannot

Modelled well: brightness that follows dynamics (filter tracking, spectral tilt, brass "brassiness" from nonlinear
wave steepening in the bore), room and stage (early reflections, measured hall IR, instrument directivity), ensemble
timing (between-player SDs of 24-73 ms measured in trios, Rasch) and independent intonation drift, delayed vibrato,
release resonance, bow and breath noise.
Approximated only: legato transitions, a section built from a solo, formants on samples stretched over 3 semitones.
Not possible: the air of 60 players in one hall, microphone spill, recorded performance legato, and removing SSO's
baked hall cleanly. So **VSCO is matched into SSO's hall, never the reverse**.

## The PRs, in order

Two tracks. **Track A** brings the Rust SFZ sampler (`sfz_core`, used by renders and the browser preview) up to
sfizz / sforzando level, then adds player movement. It goes first because SSO's biggest problems are opcodes the
sampler drops. **Track B** adds the room, stage and section models on top.

### Track A: SFZ engine to sfizz / sforzando level, then player movement

| # | Plan | Size | Sound change? |
|---|---|---|---|
| A0 | [Conformance harness against sfizz, opcode report, `sfz` schema](sfz-parity-00-conformance-and-schema.md) | M | no |
| A1 | [Filters: velocity, key centre, CC, second filter, random](sfz-parity-01-filters.md) | M | yes, SSO opens up when loud |
| A2 | [Amplitude, gain and pan controllers; volume hierarchy](sfz-parity-02-amplitude-and-cc.md) | M | yes, SSO CC1 dynamics work |
| A3 | [Envelopes: amp, filter, pitch, with velocity and CC](sfz-parity-03-envelopes.md) | M | yes |
| A4 | [LFOs (SFZ v1 and v2) and per-region EQ](sfz-parity-04-lfo-and-eq.md) | M | yes, SSO CC21 vibrato |
| A5 | [Voices and triggers: legato triggers, choke, delay, offsets, polyphony, pedal](sfz-parity-05-voices-and-triggers.md) | L | yes, SSO legato patches as designed |
| A6 | [Curves, controller defaults, pitch opcodes, closing the gap list](sfz-parity-06-curves-pitch-and-status.md) | M | yes |
| A7 | [Player movement: delayed vibrato, bow attack and release, legato blend](sfz-parity-07-player-movement.md) | L | opt-in for old projects |
| A8 | [Fix SFZ patches once, per project: JSON fix presets](sfz-parity-08-patch-fixes.md) | S-M | yes, where a fix is written |

**A5 is merged** as PR #171 (`5c8f2b23`, 2026-12-18). The shared `scripts/` modularization is tracked in
[scripts-modularization.md](scripts-modularization.md): A6-A8 keep their named SFZ paths stable, unrelated
domains may be reorganized independently, and the SFZ implementation is considered for migration only after A8
in a separate compatibility-preserving change.

A0-A6 make the sampler play every opcode SSO and VSCO use the way sfizz plays them, checked by renders of the same
notes through both engines (the app can already render a part through `sfizz_render` with `"engine": "sfizz"`).
A7 goes past sfizz: it adds what a player does, with one owner per movement so nothing doubles the humaniser or
render_natural (its owner table lists who does what today). A8 is separate: each project keeps a JSON fix preset (mandatory: a `review` line per library, or a reason to turn it off, checked by `preflight.sfz_fixes`) and gets its own fixed copies of patches
(selector overrides, layer crossfades, VSCO delayed-vibrato pairs, tuning, levels, loop and tail repair, defaults) for anything that never changes per
render; it can follow A0 at any point.

Rasheedh's opcode list (2026-12-18), checked against `scripts/rust_engine/sfz_core/src/parse.rs` and the plans:

| Opcodes | Where |
|---|---|
| `#define`, `#include` (with `\` to `/`), `<global>` > `<master>` > `<group>` > `<region>` inheritance, `default_path` | done in `sfz_core` (`parse.rs:658`, `:690`, `:880`, `:1315-1332`) |
| `xfin_loccN` / `xfout_hiccN`, `xf_cccurve=gain\|power`, `xf_velcurve` | done (`parse.rs:1047-1056`, `render.rs:378`) |
| `<curve>` tables, `smoothccN`, `pitch_onccN` | A6 |
| `group` / `off_by` / `off_mode=normal\|fast\|time`, `trigger=release\|first\|legato`, `sw_previous`, `loop_crossfade` | A5 |
| `cutoff_onccN` | A1 |
| `amplitude_onccN` (and volume / pan on CC) | A2 |
| `ampeg_attack_onccN` (and every envelope stage on CC) | A3 |
| SFZ v2 `lfoN_*` (SFZ has no `<lfo>` header; v2 LFOs are `lfoN_` opcodes), v1 `pitchlfo_depth` | A4 |

His patch-system design (selectors by key range, group and sample name; overrides before the region table; loop and
tail repair computed once and stored in the project) is in A8. Divisi from region copies is owned by B7, stage
position by the track's placement keys and radiation by B3 (A8 item 6).

### Track B: room, stage and section realism

| # | Plan | Size | Libraries | Sound change? |
|---|---|---|---|---|
| B1 | [Measured dryness per patch](orch-realism-B01-measured-dryness.md) | M | both | yes, VSCO gets its room |
| B2 | [Match VSCO into SSO's hall on the scoring stage](orch-realism-B02-hall-match.md) | M | both | yes |
| B3 | [Instrument directivity on the room send](orch-realism-B03-directivity.md) | M | both | yes, subtle |
| B4 | [Per-voice spectral dynamics](orch-realism-B04-spectral-dynamics.md) | M | both | yes |
| B5 | [Smooth VSCO velocity-layer seams](orch-realism-B05-layer-seams.md) | S-M | VSCO | yes |
| B6 | [Close + hall blend (VSCO close, SSO tree)](orch-realism-B06-close-hall-blend.md) | S-M | both | opt-in |
| B7 | [Divisi v2: real sections from solos and chamber sections](orch-realism-B07-divisi-v2.md) | M | both | opt-in |
| B8 | [Modelled legato transitions (beyond A7)](orch-realism-B08-legato-transitions.md) | L | VSCO | opt-in |
| B9 | [Formant-keeping pitch stretch](orch-realism-B09-formant-stretch.md) | M | SSO mostly | opt-in |
| B10 | [Release ring and player noise](orch-realism-B10-release-and-noise.md) | M | both | opt-in |

Order of value: A0, A1, A2, A5, A4, B1, B2, A7, B4, then the rest. A1-A6 are fixes (the sampler plays SSO as SSO
was written) and change old SSO projects on purpose; every model (A7, Track B) lands behind a key, off for old
projects and on for new ones.

Every plan has: **Problem (verified)** with file:line, **Changes**, **Schema**, **UI**, **Agent instructions**
(what an AI is told, because engine code alone teaches a headless run nothing), **References** (documents to
update and sources), **Tests**, **Risks**.

Shared rules for every PR:
- `sfz_core` is shared by the native engine and the browser preview (`wasm_preview` depends on it), so a change there
  reaches both. `scripts/sfz_py.py` is the numpy reference and stays in step: same opcode, same arithmetic, and
  `tests/test_sfz_rs.py` compares the two.
- New keys are declared through `preset_schema.register_fields('sfz', rows)` (added in A0); unknown keys stay errors
  for new projects and warnings for old ones.
- One owner per movement (A7): timing, velocity and micro-tuning belong to the humaniser; vibrato belongs to the
  track `vibrato` object on every path; nothing in these PRs adds a second copy.
- No new panels (his rule): UI changes go into existing menus and fields only.
- Each Track A PR adds analytic fixtures to `tests/fixtures/sfz_parity/` and runs `scripts/sfz_conformance.py` on
  one SSO and one VSCO patch before and after; the PR text gives the worst three bands.
- The user tests locally; agents state "not auditioned" and run the targeted tests named in each plan, not the full
  suite.

## Sources

- sfzformat.com opcode reference, e.g. https://sfzformat.com/opcodes/fil_veltrack
- Sound On Sound, BBC Symphony Orchestra review: https://www.soundonsound.com/reviews/spitfire-audio-bbc-symphony-orchestra
- Salamander Grand Piano: https://sfzinstruments.github.io/pianos/salamander
- SSO: https://github.com/peastman/sso ; VSCO 2 CE (SFZ branch): https://github.com/sgossner/VSCO-2-CE
- Directivity database, TU Berlin (41 instruments, SOFA, CC BY-SA 4.0): https://arxiv.org/html/2307.02110v1
- Ensemble asynchrony (Rasch 1979/1998, cited): https://pmc.ncbi.nlm.nih.gov/articles/PMC4196478
- Brass timbre and nonlinear propagation (Stevenson & Campbell): https://www.ioa.org.uk/system/files/proceedings/s_stevenson_dm_campbell_effects_of_non-linear_propagation_on_timbre_of_brass_instruments.pdf
- Voice solo to unison choir (Bonada, AES 2005): https://www.aes.org/e-lib/browse.cfm?elib=13078
- Reconstructive phrase modelling (Lindemann, IEEE SPM 2007): https://researchr.org/publication/Lindemann07-0/bibtex
- sfizz opcode status: https://sfz.tools/sfizz/development/status/opcodes/ ; sforzando: https://www.plogue.com/products/sforzando.html
