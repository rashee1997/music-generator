---
title: SFZ libraries
summary: Installing, finding and rendering multisampled libraries, the CPU path without the binary, and the mix and space they still need.
tags: [sfz, orchestra, samples, library, sfizz, sonatina, multisample, pysfizz, pure-python, cpu, vsco, wet]
load_when:
  - the brief asks for real samples or a full orchestra
  - a named library must be installed
---

# SFZ sample libraries (optional, per project)

The default sound is the GM SoundFont. A track can instead be played by a multisampled **SFZ library** that lives in the project.
Nothing is shipped in the skill and nothing downloads unless you run a command. A score with no SFZ track renders exactly as before.

## What it is and is not
- It plays recorded orchestral samples (velocity layers, round-robins, looped sustains, a legato trigger) through `sfizz_render`, offline.
- It is a clear step up from a 32 MB General MIDI bank for strings, brass and woodwinds. It is **not** a top commercial library:
  the free sets are older recordings in different rooms, mostly dry, with looped sustains. Reverb (the project's `space`) is required.
- Measured here: `sfizz_render` is reproducible. Two renders of a patch that uses random round-robin are byte-identical.

## Commands (all `scripts/sfz_libs.py`, run with the skill's venv)

| Command | What it does |
|---|---|
| `list` | libraries in the registry, sizes, licences, what is installed |
| `get <lib> --project D` | download + unpack into `D/libs/sfz/<lib>/` |
| `engine --project D` | install the sfizz engine into `D/libs/engine/` (Windows prebuilt, checksum-verified) |
| `install-local <lib> <zip> --part P` | unpack a zip you downloaded by hand (for hosts that block scripts) |
| `check <lib>` | every `sample=` of every `.sfz` exists (follows `#include`, handles spaces) |
| `find <lib> words...` | patch names |
| `verify` | files still match the checksums taken at install |
| `remove <lib>` | delete that library only |
| `registry` | validate the library presets |

`get` flags: `--part a,b|all`, `--variant standard|performance`, `--dry-run`, `--yes`, `--max-gb`, `--keep-archives`, `--no-extract`,
`--sha256`, `--mirror URL`, `--dest DIR`, `--ref <branch|tag|commit>`, `--all-free`, `--force`. Above 500 MB it asks first (`--yes` skips).
Safety: https only, only the hosts named in the preset, every redirect must be https, archives cannot write outside the library folder,
unpack size is capped, nothing downloaded is executed. The first download of a part records its checksum in `libs/sfz/lock.json`;
a later different file is refused unless `--force`. `libs/sfz/LICENCES.md` lists each library's licence and credit line.

## Libraries in the registry (`references/data/presets/sfzlib/`, project `presets/sfzlib/` adds or overrides)
- **sso**: Sonatina Symphonic Orchestra, CC Sampling Plus 1.0, from GitHub (git sparse checkout: `--part strings,brass,woodwinds,percussion,choir,keys`;
  strings about 550 MB, whole library about 1.4 GB). Patches: sustain, staccato, marcato, pizzicato, tremolo, key-switch (KS) and `Legato`
  (the SFZ `trigger=legato` mechanism: overlapping notes of a line), in "Notation" (velocity = loudness) and "Performance" (mod wheel = loudness) folders.
- **vpo**: Virtual Playing Orchestra 3.3. The two script sets download by script. The 603 MB wave files are hosted on OneDrive, which refuses
  scripted download: download them by hand from the page and run `install-local vpo <zip> --part wave`. Mixed licences, some share-alike.
- **sfizz**: the engine, BSD-2-Clause, pinned to 1.2.3 (the project is archived). Windows prebuilt. On macOS/Linux build it or set `SFIZZ_RENDER`.
- **The optional catalog**: twelve more open libraries (Salamander and Accurate Salamander pianos, VCSL and VCSL Keys, Karoryfer String Cyborgs
  and Big Rusty Drums, jRhodes3c, Smolken Double Bass, Greg Sullivan E-Pianos, FreePats, Open Source Drumkit, Amethyst Imperial Grand, Pianobook).
  They are all `manual` entries: the entry gives the homepage, licence, credit line and families, and `sfz_libs.py install-local <name> <zip> --project <dir>`
  puts the files you downloaded in the project. `verified: true` means someone read the page and the licence; an unverified entry came from a
  search result, so open its page and read the licence before using it. None is required.

## Sonatina (SSO) dynamics

SSO shapes dynamics with filter velocity tracking: the patches set `cutoff`, `fil_veltrack`, `fil_keycenter` and
`cutoff_cc1`, so a louder note opens the filter and a CC1 swell moves the cutoff over the note (PR A1 plays these
opcodes; before it they were skipped and SSO sounded muffled). Play SSO dynamics with velocity (layer) and CC1
together; do not add an extra low-pass or tilt to brighten the patch, and do not reach for `inst_eq` to fix a
muffled SSO part: write the dynamics instead.

SSO Performance patches: set `"cc": "modwheel"` so the dynamics curve drives CC1 (the controller the patch's
`gain_cc1` and `cutoff_cc1` read). In a track's own CC curve, a note's `cc` block, or the dynamics curve,
controller 1 moves the level by `gain_cc1` dB at CC 127.

SSO staccato patches set `ampeg_vel2decay` (98 lines): a louder note decays faster. PR A3 plays it — envelope
velocity terms add `vel2 * vel/127` to the stage, the sfzformat formula measured against sfizz — so a soft off-beat
already rings longer. The same PR plays `ampeg_*_onccN` stage control, `ampeg_dynamic` (re-reads those CC terms
live every 32 samples), `*_shape` bends (0 linear, positive slow start, negative fast start), and the `fileg_*` /
`pitcheg_*` filter and pitch envelopes, all per 32-sample block.

SSO vibrato include (`includes/vibrato.sfz`): `lfo01_pitch_oncc21`, `lfo01_volume_oncc21` and `lfo01_freq_oncc21`
read CC21, with `eq1_freq=2000`, `eq1_bw=3` and `lfo01_eq1gain_oncc21=3`, `lfo01_eq1freq_oncc21=500` (the waves
are `wave=0` triangle, `wave2=1` sine at `ratio2=0.48`, `scale2=0.2`). PR A4 plays them: the LFO waves use the
sfizz/ARIA numbers (0 triangle, 1 sine, 2 pulse-75, 3 square, 4 pulse-25, 5 pulse-12.5, 6 ramp, 7 saw), the pulses
are unipolar (sfizz `LFO.cpp`), EQ is the RBJ cookbook biquad, and the `*_onccN` mods re-read every 32 samples,
so a CC21 vibrato now follows the controller; the depth opcodes read it live. To use it, drive CC21 in the track's
CC curve or a note's `cc` block. The patch's own performance patches set its vibrato in the same include, so no
extra vibrato is needed.

SSO Legato patches choose transitions themselves (PR A5): their regions carry `trigger=first` and `trigger=legato`,
so the patch picks the first-note and the connected-note samples. Write the slurred notes with a small overlap (the
default `legato_overlap_s = 0.04`) and articulation `legato`; the engine slur join is skipped for these patches, and
no portamento bends are added. VSCO has no legato triggers, so the slur join stays the way to phrase it there.

## Optional libraries and the fallback chain (`scripts/sfz_catalog.py`)
No library is required. When one is missing, another can play the part:

```json
"sfz": {"library": "sso", "patch": "Strings - Notation/1st Violins Legato",
        "alternatives": [{"library": "vpo", "patch": "Strings/1st Violins Legato"}]}
```

The renderer plays the first of the block's own library and its `alternatives` whose patch is installed in the project (all other settings of the
block stay), prints which one it used, and raises an error listing every choice if none is installed. The project gate and the linter use the same
rule, so a score with a usable alternative passes and one with none says how to fix it.

| Command | Does |
|---|---|
| `sfz_catalog.py list [--family piano] [--licence cc0] [--project D]` | every library with families, licence, verified or not, installed or not |
| `sfz_catalog.py info <name>` / `search <words>` | the full entry / libraries whose text contains every word |
| `sfz_catalog.py recommend <score> --project D` | for each SFZ track: what plays, or what is missing and which catalog libraries of that family could fill it (installed first) |
| `sfz_catalog.py install <name> --project D` | downloads parts that have a url; for a part with only a page it prints the page and the `install-local` command |
| `sfz_catalog.py add-alternative <instrument.json> <library> "<patch>"` | appends an alternative to an instrument preset |

Add your own library with a project file `presets/sfzlib/<name>.json` (same keys as the shipped ones), then name it in `alternatives`.

## Using one in a score
An instrument preset (project `presets/instruments/<name>.json`) carries the block, so scores keep readable names:

```json
{"role": "melody", "reverb": 0.3, "spatial": {"azimuth": -50, "distance": 4},
 "sfz": {"library": "sso", "patch": "Strings - Notation/1st Violins Legato",
         "cc": "expression", "controls": {"21": 50}, "tail_s": 3.0, "trim_db": 0, "fallback": null}}
```
or in the score: `"instrument": "sfz:sso/Strings - Notation/1st Violins Legato"`. Keys:

| Key | Meaning |
|---|---|
| `cc` | controller that carries the dynamics curve: `expression` (CC11), `volume` (CC7), `modwheel` (CC1, for Performance patches), `none` |
| `controls` | constant controllers at start (e.g. `{"21": 50}` is Sonatina's vibrato knob) |
| `note_dyn` | the per-note dynamics arch on a monophonic line: `{"enabled": true, "hold_decay_db": 1.5, "release_db": 2.5, "release_s": 0.12, "phrase_gap_s": 0.15}`, or `false` to switch it off |
| `keyswitches` | `{"pizz": 36}`: a note's `art` becomes a key-switch note, for KS patches |
| `bend_wander_cents`, `bend_wander_seed` | per-note pitch-bend wander (cents, default 0 = off) on a **monophonic** line: the honest stand-in for a player's intonation drift when the patch has one take per note. Seed fixes the draw |
| `layer_span`, `layer_span_margin`, `layer_span_hysteresis` | place the part on the patch's velocity layers: `"trim"` (default when set: widen the part about its own mean until its extremes clear the nearest seam), `"span"` (rewrite the range onto the outer edges), `false`/absent = leave the velocities as written. See "Velocity layers" below |
| `legato_overlap_s` | legato patches, scores with no per-note `art`: each note ends this long after the next one starts (default 0.04). Ignored when the patch has its own `trigger=first`/`legato` regions (SSO Legato), which pick their own transitions |
| `slur_overlap_s`, `slur_glide_cents`, `slur_glide_s`, `slur_vel_scale`, `slur_fade_s`, `slur_fade_floor`, `slur_fade_off` | slurred legato for notes marked `"art": "legato"` (defaults 0.025, -20, 0.04, 0.88, 0.025, 0.85, false); see "Slurred legato" below |
| `tail_s` | room for the release (default 3) |
| `trim_db` | stem level; the library's own level differs from the GM bank, set it by measuring |
| `fallback` | `"gm"`: play the SoundFont when the library is missing. Printed, counted in `STATS['sfz_fallback']`, never silent. Default none: a missing library is an error |

Timing and velocity are humanized first (same as the GM path), and the pocket and ensemble-asynchrony fields
apply on both paths because they only move onsets and levels. The dynamics curve is sent as controller values;
controllers go out 50 ms before the first note (a controller on the same tick as a note-on arrives too late for that note).

Per-note intonation reaches the library too: the humanizer's cents (`c`, phrase drift + just intonation +
high-sharp) become pitch bend, a score's `gl`/`gs` become a short glide, and `bend_wander_cents` adds note-level
drift on a monophonic line. What is still absent is a *recorded* scoop, delayed vibrato and bow direction: a bend is
a bend, not a sampled gesture, and the report should say so. Ensemble intonation scatter that must be per-voice
(groups of players, not notes) still has no path here, because one MIDI channel carries the whole track.

## Making it sound natural

A sampled part still sounds played by a machine, and the reason is what the MIDI does not carry. The SFZ path is **one MIDI
channel for the whole track**, so these GM-path features are not sent and their preset keys do nothing here:
`per_note_channels`, `sustained`, `vibrato`, `expression`, `detune_cents`, and the per-note `c` (microtone) and `gl`/`gs`
(glide) note fields. There is no delayed vibrato, no scoop and no bow direction. What is sent is timing, velocity, `art`,
keyswitches, the constant `controls`, one dynamics curve every 15 ms (the written arc plus the per-note arch below), and -
for slurred legato - a pitch-bend glide and a partial gain ramp.

That leaves six levers, in this order:

1. **Patch per articulation.** A staccato note and a held note must be different recordings. Mark the notes `"art"` and map
   the names to keyswitches for a KS patch, or give the articulation its own track and patch. One sustain patch across a whole
   phrase is the strongest sample tell there is.
2. **The right controller for the patch family.** "Notation" patches read loudness from CC11 (`"cc": "expression"`, the
   default); "Performance" patches read it from the mod wheel (`"cc": "modwheel"`). Send the wrong one and the dynamics curve
   is applied to a controller the patch ignores - the part plays flat while the score looks correct.
3. **A written dynamics arc.** `dyn_level` is the score's `dynamics` times the track's `dynamics`, and with neither it is a
   constant 1.0: one CC value for the whole piece, which is the organ-like sustain. The crescendo has to exist in the score.
4. **Phrase each note.** A monophonic line also gets a per-note arch (`note_dyn`): a slow loss of support across a held
   note and, at a phrase end, a taper over its last `release_s`, because a sustaining player varies the dynamic level
   while the note sounds and a library models that with CC crossfades (the sfzformat.com Sustained note basics
   tutorial). The taper needs a rest after the note
   (`phrase_gap_s`): a continuous line is not ducked before every new note. One MIDI channel carries the whole track, so
   a chord would have every voice shaped together: the arch is applied only when no note outlasts the next onset by more
   than 60 ms. `note_dyn: false` switches it off. The numbers are starting values until a project measures its line.
5. **Slurred legato where a player slurs.** Two consecutive `"art": "legato"` notes become one bow stroke (25 ms overlap,
   -20 cents glide, velocity x0.88, 25 ms partial ramp on a monophonic track). Leave staccato, marcato, pizzicato, tremolo,
   spiccato, col legno and harmonics out of it.
6. **Velocity layers.** A recorded patch changes timbre by switching sample at its `lovel`/`hivel` seams, and two things
   break that silently. A part written inside one layer (measure it: `python scripts/sfz_layers.py <score> --project <dir>`)
   never changes colour, however wide the humanizer's velocity spread is; and a part whose velocities land either side of a
   seam switches layer note to note, which is the sample zipper a player never makes. `layer_span: "trim"` widens the part
   about its own mean until its extremes clear the nearest seam - it keeps the conductor's dynamic - and no velocity within
   `layer_span_hysteresis` of a seam survives, so adjacent notes cannot flip. `"span"` is the blunt version (rewrite the
   range onto the outer edges) and is a deliberate compositional rewrite, never a default. Neither helps a one-layer patch;
   that is a bank problem, reported by `realism.air` and the layer report.
7. **Level and room, measured.** `trim_db` set by measurement (libraries differ by many dB and sit well below the GM bank),
   the project `space` for reverb (the free sets are mostly dry), a unique azimuth/distance per part, and the mix preset's
   `inst_eq` for the 3-5 kHz brightness these libraries share.

Library defects are fixed at their own key, only after measuring them: `attack_fade_s` when a sample begins on a hard step,
`dc_hp_hz` when the patch carries a DC offset. `slur_fade_off` turns the ramp off for a polyphonic track where it would cut a
neighbouring voice.

What is still missing, and should be said rather than worked around: an SFZ stem does **not** pass through
`dsp.enhance_sf2_dynamics`, the GM path's level-following tilt and saturation, so a soft sampled passage keeps the same
brightness as a loud one unless the track carries a `dynamic_tilt` block (the tick applies per note there too). Vibrato,
a scoop and a bow-direction swell still belong to the GM path or the vocal engine: the arch above moves level, not pitch or
colour. Judge the result with `naturalness_check.py` (`spec_flux`, `flatness`) and the `modulation_flutter` gate row, and
report that neither is an ear.

## Scoring with a recorded library

For the step-by-step for VSCO 2 Community Edition — which `art` to write, how to write velocity so
the loud layer sounds, how to make a chamber library read as an orchestra, and how to mix the part —
read `references/instruments-and-vocals/scoring-with-vsco.md`. The rules below are the engine half
of the same job.

## An sfz layer inside a hybrid

A hybrid preset (`hybrid:<name>`) can carry an `sfz` layer as easily as an `sf2` one. The layer names
`library` + `instrument` (the library's `articulations` map picks the patch per note `art`) or a single
`patch`, and plays through the same dispatch as a plain sfz track: humanized timing, `art` per note,
velocity layers, the CPU path. Use it when a model needs a recorded body under it, or when a recorded
line's velocity layers step and a quiet model sustain banded to that register fills the gaps (see
`references/instruments-and-vocals/scoring-with-vsco.md`, "When to hybridise"). The project gate
reports a hybrid's sfz library as missing the same way it reports a plain track's, and the stem cache
key includes every sfz layer's patches, so installing a library re-renders the hybrid stems.

## A library that already carries its room

Some libraries are recorded in a hall or a chamber and the sample is the room: VSCO 2 Community Edition, most orchestral
sets, and any bank whose audit reports three or more velocity layers. Feeding such a part to the room generators a second
time stacks two halls under one note. The engine classifies every track before the mix (`scripts/part_profile.py`, logged
once as `[mix] project mode sf2|vsco|hybrid: n/m recorded_wet`) and holds two profiles:

| Profile | How a track resolves | What the mix does |
|---|---|---|
| `sf2_dry` | everything else: the GM SoundFont, a one-layer bank | unchanged: family laws, `dynamic_tilt`, 120 Hz reflection high-pass, full send and stereo room |
| `recorded_wet` | an explicit `library_profile` / `input_dryness`; an `sfz` backend; a known recorded library name; a bank audit with 3+ layers or `recorded_room: true` | send and stereo-room taps x `(1 - input_dryness)`, reflection band 300 Hz - 6 kHz, air floor 7 kHz, recorded tail gated before loudness, boost capped at 6 dB, stereo kept as a pair, synthetic family laws and mechanics skipped |

A piece can hold both, and each part is routed by its own profile. The numbers are the `recorded_wet` section of
`references/data/mix_defaults.json` (`input_dryness` 0.75 is a starting value, not a measurement of any one library). The
`space` preset is still an arrangement decision - a wet library needs less of it, not none. Override a part only on a
measurement or the user's word:

```json
"library_profile": "recorded_wet"      // or "sf2_dry", or "auto" (the default detection)
"input_dryness": 0.6                   // 0 = a dry sample, 1 = the room is the sound
```

## The gate
Project gate: an SFZ track needs its library installed, the patch to exist, and the engine (the message names the command, and the
CPU path satisfies it). Warnings: the credit line of each library used (and a share-alike reminder), and an SFZ track with no reverb - a
`recorded_wet` track is exempt, because its room is on the sample. The mix of such a piece still needs its own `mix_preset`.

## Example
`<project_dir>/grand-canyon/` is an example project with a Grand Canyon style orchestra: `<project_dir>/grand-canyon/presets/mix/grand_canyon_mix.json`,
`<project_dir>/grand-canyon/presets/spaces/canyon_open.json` and 13 instrument presets (`canyon_violins1`... `canyon_timpani`) on Sonatina patches.

## What these patches cannot do
- True legato-transition samples (commercial libraries record them; the free sets here use the legato trigger on ordinary samples).
- Convolution with a real hall impulse response (the `space` presets are the engine's own reverb).
- Nothing here was auditioned by ear: levels and behaviour are measured.

## Safe rendering (required)

`sfizz_render` must be given **`--use-eot`**. Without it the render never ends: measured here, a 65.8 s MIDI
produced a WAV that was still growing after 400 s (340 s of audio at q=10, 1353 s at q=1), so the pipeline
waits forever and no stem is ever written. `scripts/sfz_render.py` passes `--use-eot` and a timeout
(`120 s + MIDI length x 6`; q=10 measured at ~0.6-1.5x realtime) and raises `SfzUnavailable` by name when a
render does not finish. Never call the binary by hand without both.

- **Diagnosing a stall:** the log stops at `rendering N SFZ track(s) across W workers ...`, no stem is printed,
  and `%TEMP%/tmp*/out.wav` keeps growing. Check the flag before blaming the hardware or the worker count.
- **Workers:** `MUSICGEN_SFZ_WORKERS` (default 4). Each process loads its own copy of the library, so raising it
  costs memory and disk on a cold page cache.
- **Stem cache:** `<project>/.cache/stems`, keyed on the track, tempo map, seed, resolved presets, the SoundFont
  and a hash of `render_natural.py` + `dsp.py`. Editing either file re-renders every stem.

## The CPU path: a renderer of our own

`sfz_render.py` plays a patch through `scripts/sfz_rs.py` by default: the Rust port (crate
`scripts/rust_engine/sfz_core`, built into `musicgen_dsp_rs` by `setup_skill.py`) of `scripts/sfz_py.py`, a renderer
written here. It parses the `.sfz` itself, decodes WAV natively (other formats through soundfile) and renders the
voices on every core, with no binary and no libsfizz. `sfz.engine` selects a fallback: `"sfizz"` (`sfizz_render`,
pinned to 1.2.3), `"sfz_py"` (the numpy engine below, same rules) or `"sfz_cpu"`. Without the Rust module the old order
holds (`sfizz_render` when installed, else `sfz_py.py`). The mixer's browser preview runs the same `sfz_core` in WASM
and fetches only the samples a part's notes hit.

The opcode semantics are sfzformat.com's (its opcode reference, and the `loop_mode`, `ampeg` and `amp_veltrack`
pages). What it reads:

| Area | Opcodes | Behaviour |
|---|---|---|
| structure | `<control>`/`default_path`, `<global>`, `<master>`, `<group>`, `<region>`, `#include`, `#define $X v` | inheritance in file order; a value may hold spaces; macros substituted, includes followed |
| mapping | `key`, `lokey`/`hikey` (numbers or `c#4`), `lovel`/`hivel`, `pitch_keycenter`, `pitch_keytrack`, `tune`, `transpose` | ratio `2^(((p-c)*keytrack + tune + 100*transpose)/1200)`; a region plays only inside its key and velocity range |
| variation | `seq_length`/`seq_position`, `sw_last`/`sw_lokey`/`sw_hikey` | round robin advances once per note-on; a note inside the switch range sets the active `sw_last` |
| life | `group`, `off_group`, `off_time`, `trigger=release`, `rt_decay` | a `group` chokes every sounding `off_group` of that number; release regions play at note-off with the note-on's velocity |
| sample | `loop_mode` (`no_loop`, `one_shot`, `loop_continuous`, `loop_sustain`), `loop_start`, `loop_end`, `offset`, `end`, `direction=reverse` | linear interpolation at the playback ratio; loop end inclusive; `one_shot` ignores note-off |
| amp | `volume`, `amplitude`, `pan`, `amp_veltrack`, `ampeg_delay/hold/attack/decay/sustain/release`, `ampeg_start`, `ampeg_vel2*`, `ampeg_*_onccN`, `ampeg_dynamic`, `ampeg_*_shape`, `fileg_*`, `pitcheg_*` | velocity gain is the documented `(v/127)^2` at `amp_veltrack=100`; envelope times take seconds or `%` of the sample; `vel2` adds `vel2 * vel/127` to a stage (sfzformat, measured against sfizz), `_onccN` adds seconds or percent at CC 127 (frozen at note-on unless the envelope's `*_dynamic=1`), shapes bend linear (0) to slow/fast start, `fileg`/`pitcheg` add cents to the cutoff and the read rate in 32-sample blocks |
| expression | `play.pedal`, `play.vel_curve`, `play.bend_range_cents` | sustain pedal, velocity remap into layers, and per-note bend range. Set a `vel_curve` when a written velocity must reach the patch's loud layer |
| filter | `fil_type` (`lpf_1p/2p`, `hpf_1p/2p`, `bpf_2p`, `brf_2p`), `cutoff`, `resonance`, `fil_keytrack` | an RBJ biquad per voice; resonance in dB, `0` is Butterworth |
| controllers | `loccN`/`hiccN`, `xfin_loccN`/`xfin_hiccN`/`xfout_loccN`/`xfout_hiccN`, `xfin/xfout_lovel/hivel`, `xf_cccurve`, `xf_velcurve` | controller N is the note's own `cc` curve, else the block's `cc_curves`, else the dynamics curve on its `cc` controller, else `controls`, else MIDI's power-on value |
| LFOs + EQ (PR A4) | `amplfo_*`, `fillfo_*`, `pitchlfo_*` (delay/fade/freq/depth + `_*ccN`/`_*onccN`), `lfoN_*` (freq/delay/fade/phase/count/wave/offset/scale and sub-waves `wave2/ratio2/scale2/offset2`, targets pitch/volume/amplitude/pan/width/cutoff/cutoff2/resonance/resonance2/eqNGain/eqNFreq/eqNBw + `_onccN`), `eq1-3` (freq/bw/gain/type/vel2freq/vel2gain + controller terms) | evaluated once per 32-sample block; waves use the sfizz/ARIA numbers (0 triangle, 1 sine, 2 pulse-75, 3 square, 4 pulse-25, 5 pulse-12.5, 6 ramp, 7 saw) with unipolar pulses; pitch in cents into the read rate, volume in dB and amplitude in percent into the gain, pan/width into the pan stage, cutoff/resonance in cents/dB, EQ is the RBJ cookbook biquad; `*_depthchanaft` is not read (no aftertouch) and stays in the unread report |

Output is one stereo float32 stem with every voice at its onset, deterministic for the same events and library.
Nothing is written to disk and no audio device opens.

What this path cannot send, and what must therefore not be claimed:

| Missing | What happens instead | What to do |
|---|---|---|
| pitch bend, glide | each note's `c` cents offset bends that voice within `play.bend_range_cents` (plus/minus 200 cents by default); the engine writes a per-note bend marshal so a `legato` run still glides | mark the phrasing `legato` as usual; do not describe a multi-note scoop or a recorded portamento |
| sustain pedal | `play.pedal: true` holds releases until the phrase gap; without it, a release follows the note-off | set `play.pedal` on a legato piano or harp line; write the length the player would hold otherwise |
| ARIA-only modulations | not applied; the region plays without them | if a patch depends on one, set `sfz.engine: "sfizz"` with `sfizz_render` installed |
| a progress line | stdout is quiet until the stem returns | do not kill it: parsing and loading the samples take the first seconds |

**CC1/CC11 crossfades.** A patch with `xfin_locc1`/`xfout_locc1` layers (or CC11) moves through its recorded dynamics
when the controller moves. Draw the ride on the track, or on one note:
```json
"sfz": {"library": "vsco2_ce", "patch": "...", "cc_curves": {"1": [[0, 30], [4, 115], [7, 60]]}}
{"t": 2.0, "d": 3.0, "p": 64, "v": 0.7, "cc": {"1": [[0, 40], [2.5, 120]]}}
```

Times are seconds (from the track start, or from the note's onset for `cc`), values 0-127, held flat past both ends.

The Rust engine renders the voices on every core; the numpy engine (`sfz_py`) costs one interpolated voice per note,
so a dense part is slower there. Neither needs an install step or an external process.

## Slurred legato (the user's rule)


- Two or more consecutive `"art": "legato"` notes are **one bow stroke**. Overlap the first note's release into
  the next note's attack by **20-30 ms**.
- On the second and later notes of the slur, **skip the hard attack**: a **25 ms fade-in**, or a sample offset
  that skips the first **15 ms** (the rosin "bite").
- Pair it with a tiny pitch glide into the new note: **-20 cents, glide time 0.04 s**.
- The **first note of each phrase keeps its real bow bite** (no fade, no glide). A phrase starts after a rest or
  a note that is not `legato`.
- Do not apply it to staccato, marcato, pizzicato or tremolo patches.

**Implemented per note** in `sfz_render.py`: a note is slurred into the next when both carry `"art": "legato"`,
the gap is under 150 ms, and the patch is not staccato, marcato, pizzicato, tremolo, spiccato, col legno or
harmonics. Overlap 25 ms (`slur_overlap_s`), glide -20 cents to 0 over 40 ms as MIDI pitch bend
(`slur_glide_cents`, `slur_glide_s`), velocity x0.88 (`slur_vel_scale`), and a 25 ms gain ramp from 0.55 to 1.0
on the continuation onset (`slur_fade_s`, `slur_fade_floor`, only on a monophonic track). A score with no
per-note `art` keeps the older behaviour, where the patch name decides (`legato_overlap_s`).

Limits to state: the ramp is a partial gain ramp, not a true sample-offset skip (sfizz cannot do that from
MIDI), and the glide is a pitch bend on the whole patch. Not auditioned unless `listen.py` ran.
