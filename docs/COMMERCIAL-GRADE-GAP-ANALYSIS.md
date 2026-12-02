# Commercial-grade gap analysis: what is missing, and why

## Status (renderer natural-13)

| Roadmap item | Now in the engine |
|---|---|
| 1. A velocity-layered default for orchestral families | the native CPU sampler (`scripts/sampler_engine/`) plays VS Chamber Orchestra 2 CE (CC0) and every catalogued SFZ library, with equal-power velocity crossfades, an expression crossfade inside held notes, round robin, keyswitches, key and duration splits and steady-part looping; AGENTS.md section 5 makes it the default for orchestral parts |
| 2. Measured, licence-clear hall IRs | `room.ir` in a space preset (`scripts/mix_engine/measured_ir.py`); the Detmold Konzerthaus (CC BY 4.0) decoded from its open array by `scripts/helpers/ir_convert.py` |
| 3. Compose first, compliance after | AGENTS.md section 1b; `direction/composer_brief.json` checked by `scripts/composer_brief.py` and on every render by `preflight.composer_brief` |
| 4. A phrase language and an executable idiom library | `scripts/phrase.py`, `scripts/idioms.py`, `references/data/presets/idioms/` |
| 5. Generate many, keep the best | `scripts/candidates.py` (seeded developments, ranked; an exact copy ranks last) |
| 6. Body stage, models fitted to recordings, expressive vibrato | the `body` resonator stage, `spectral/1` (spectral modelling from recordings at several dynamics), vibrato `rate_jitter`, `depth_jitter`, `jitter_s`, `am_db` |
| 7. Phrase-level expression | the dynamics curve drives the expression crossfade of every sustained sampled part (`dyn_xfade`) |
| 8. Spectral-modelling backend | `scripts/spectral_model.py`: on a recorded violin-section note its long-term spectrum is 2.2 dB (soft layer) and 5.5 dB (loud layer) from the recording, against 16.5-17.2 dB for the earlier source-filter violin model |

The worked example is `projects/antigravity_theme_after/` against `projects/antigravity_theme/`. The analysis below is the
diagnosis that led to these items, kept as it was written.

Date: 2026-12-02. Method: code reading, measurements of the committed project scores (14 of 17 parse with a `tracks` list of objects), the shipped bank audit
(`assets/soundfonts/audit/`), the project STATUS files, the git history, and web research (sources at the end).
Nothing was rendered or auditioned for this report.

---

## 0. The short answer

The engine has a lot of *checking* (174 gate rows, 26k words of agent rules, emotion/chem/ear models) and very little
*source material*. Commercial cinema and game music is made from three things this repository does not have:

1. **Recorded performances of real instruments** with many dynamics, alternate takes, recorded note-to-note
   transitions and several microphone positions, in a real hall. The default bank here has **one sample per key and no
   velocity layers** for every orchestral instrument (measured, section 1).
2. **A human (or model) that hears the result and changes the music.** No project has ever been heard by anything:
   `listen.py` ran in "measurements only" mode in all 16 STATUS files, because the listening model (earshot) is not
   installed. The loop is "write numbers, measure numbers", never "hear, judge, rewrite".
3. **Composition and orchestration craft written as music, not as code.** The agent writes Python loops that emit
   notes. The result is 81-100 % of onsets on the 16th grid in the score, and on average 40-60 % of each part's bars are
   exact copies of another bar (measured, section 3).

Everything else (mix polish, spatial formats, gate rows) is fine-tuning on top of these three. Adding more gate rows or
DSP after the sampler will not close the gap, because the missing information (an ff brass sample, a recorded legato,
a hall) is not in the signal to begin with.

---

## 1. Why the instruments do not sound recorded

### 1a. The default path (GM SoundFont via TinySoundFont)

| What a commercial library has | What this engine has | Evidence |
|---|---|---|
| 3 to 13 velocity layers per note, crossfaded | **0 velocity zones** for every orchestral program in GeneralUser GS, MuseScore General and TimGM6mb | `docs/REALISM-ENHANCEMENT-PLAN.md` §1b; `assets/soundfonts/audit/generaluser_gs.json` (`layers: 0` for violin, cello, brass, reeds) |
| ff brass is a different spectrum (harmonics above the 9th rise > 45 dB) | ff = the same sample louder; per-note brightness is a filter that can only *darken* | `family_dsp.py` `velocity_brightness`; plan §1b |
| Dynamic range of a real instrument ~30-40 dB | measured **9.2-9.8 dB** per program in the audit | `generaluser_gs.json` `dynamic_range_db` |
| Round robin (2-8 takes) | `rr_count: 0` on every shipped program | same audit |
| Recorded legato transitions | `legato_ok: false` on every program | same audit |
| Release / key-off samples | `release_ok: false` | same audit |
| Close / tree / room microphone sets | `mic_count: 0` | same audit |
| Air above 8 kHz | brass and string stems measured at -56 to -83 dB in 8-16 kHz | plan §1 |
| Sample-accurate interpolation | TinySoundFont uses linear interpolation (+11 to +19 dB aliasing on transposed notes, measured); oversampling patches it | `ENGINE_ARCHITECTURE_AUDIT.md` §1.4 |
| CC74 / filter modulators | **TinySoundFont ignores CC74** (measured: centroid unchanged) | audit, status table |
| Articulation patches (spiccato, marcato, sfz, tremolo, falls, col legno) | GM has one sustain, one pizz, one tremolo per family | plan §2b |

**Consequence.** Every "less synthetic" feature built so far (family laws, velocity brightness, strike droop, bow and
breath noise layers, sympathetic bed, micro-ITD) is processing applied to a sample that never recorded the thing being
imitated. It can make GM sound less bad. It cannot make it sound recorded.

**State of the fix.** `soundbank_build.py`, `soundbank_audit.py`, `sfz_render.py`, `sfz_catalog.py` and the
`performance.json` feature contract exist and are good. But: no multi-layer bank is in the container, no project uses
the SFZ path (0 of 14 parseable scores), and the plan's P-B ("a default bank with real dynamics") is still marked PROPOSED.
**The single most valuable change in this repository is to finish P-B on a machine with network access**: build a
velocity-layered default from VSCO 2 CE (CC0), VCSL (CC0), Iowa MIS (three dynamics per note) and Sonatina, or play
those libraries directly through `sfizz_render`, and make the audited winner the default.

### 1b. The custom instruments (`synth:` models)

`instrument_engine/render.py` and `sound_model.py` implement a **feed-forward source-filter** model:
an exciter is generated once for the whole note, then passed through a fixed, linear chain of resonators, then
peak-normalised. Read from `references/data/presets/instruments/violin.json`:

```
violin = sawtooth (1/h, 26 harmonics) + 2 % noise
       -> 16 string modes -> 3 formant peaks (290 Hz, 900 Hz, 3 kHz)
       + pink noise band-passed 1.8-9 kHz at -30 dB ("bow")
       vibrato: one sine, 5.6 Hz, 18 cents, fixed
```

That is a subtractive-synthesizer violin. The reasons it cannot sound like a recording:

| Missing physics / behaviour | Why the ear notices | Where in code |
|---|---|---|
| **No body impulse response.** A real violin/guitar/sitar body has hundreds of dense resonances. The standard fix in physical modelling is commuted synthesis: convolve the excitation with a *measured* body IR. Here the body is 3 formant peaks. | The "wooden", "boxy" colour of a real instrument is exactly this dense response; 3 peaks sound like a filtered synth. | `resonate.py` `formant` stage; no `kind: body_ir` exists |
| **No closed-loop interaction.** Bow-string stick-slip, reed-bore and lip-bore feedback are what make the attack scratch, the tone wobble with pressure, and the timbre change with dynamics. Here the source is an ideal sawtooth that ignores the resonator. | Attacks are clean and identical; there is no pre-Helmholtz scratch, no squeak, no overblow, no "cuivre" flare. | `excite.py` `build_exciter`; audit P1 |
| **Velocity = fewer harmonics.** `harmonics = h * (1 - b * (1 - v))` is a low-pass by integer steps. A real ff changes the *shape* of the spectrum and the attack, not the count of partials. | Loud and soft differ like a filter knob. | `excite.py:50-53` |
| **Peak normalisation per note**, then gain. Real level relationships between registers and notes are erased. | Every note "speaks" at the same strength; no weak or strong strings, no register colour. | `render.py:139-142` |
| **Perfectly periodic vibrato.** One sine, fixed rate and depth; jitter is a tiny smoothed noise on f0 only. Real vibrato varies rate (±10-20 %) and depth per note, and moves the *spectrum* (formant sweep, amplitude modulation), not only pitch. | The single most recognisable "synth string" tell. | `excite.py` `vibrato_curve` |
| **No note-to-note behaviour.** A modelled legato is a glide of the output, not a string that keeps vibrating while the finger moves. No portamento shape library, no bow change noise, no breath between phrases. | Lines sound like separate notes stitched together. | `render.py` `glide`, `render_events` |
| **Few modes** (8-16 for strings, many presets similar). Low-register notes of piano/harp/strings need dozens of partials with measured inharmonicity and two-stage decay (prompt + after-sound from coupled strings). | Thin low notes, synthetic decay. | presets, `modal_bank` |
| **Starting-value numbers.** Body modes, detune and damping are mostly "starting value", not fitted to a recording. `clone_instrument.py` and `sound_fit.py` exist but the 16 shipped models are not fitted to measured notes. | The model is plausible, not *matched*. | preset `notes`/`sources` |
| **Simulated microphones on a dry source.** `mic_array.py` delays and filters the same mono signal; a real stereo/tree recording captures different radiation from each direction of the instrument. | Little true width or depth. | `mic_array.py` |

Commercial modelled instruments (SWAM, Pianoteq) close this gap by combining physical modelling with **behavioural
modelling and sample-derived data** (SWAM's vendor description: physical + behavioural modelling + phase-synchronous
sample morphing). That is the missing ingredient here: the models are physics from textbooks, not physics fitted to
recordings.

**What would make the custom instruments sound recorded, in order of payoff:**
1. **Body IR stage** (`kind: body_ir`): convolve each modelled string/bore with a measured or licence-clear body IR
   (commuted synthesis). Cheapest large gain for violin, cello, guitar, sitar, oud, veena, santoor.
2. **Fit every model to a reference recording** with `sound_fit.py` (partials, decays, inharmonicity, attack noise)
   and store the fitted numbers with the recording's source; reject a model that does not match within a measured
   spectral distance.
3. **Expressive vibrato and attack model**: rate/depth random walk per note, spectral (formant) vibrato, attack noise
   bursts whose length and level follow velocity.
4. **Spectral modelling from recordings** (section 4): for instruments where physics is too expensive or too hard to
   tune, analyse real notes into sinusoids + noise at several dynamics and resynthesise them. CPU only, no neural model.

---

## 2. Why the mix and space are not cinema grade

| Cinema / game mix practice | Here |
|---|---|
| Orchestras recorded or placed in a real scoring stage; mockups use convolution with IRs captured with a Decca tree in a real stage (VSL Synchron, Spitfire AIR) or a positioning engine (VSL MIR) | The reverb IR is **synthetic**: band-passed white noise with exponential decay plus sparse taps (`mix_engine/dsp_utils.py` `make_ir`). It is a clean generic tail with no real hall's modal colour, early pattern or low-end response. |
| Each instrument sits at its real stage position with its real directivity in that room | Placement = pan + micro-ITD + generic early reflections on the stereo route; full HRTF/HOA only on immersive routes |
| Engineer rides faders and automation per phrase; dynamics are performed | Per-stem processing is static (one EQ/comp per role); section levels are the only automation |
| Layered hybrid sound design (designed braams, risers, hits from recorded sources) | `sfx:` impacts are procedural (click + body + sub + tail from noise and sines) |

**Missing:** a library of licence-clear measured hall IRs (several stages, several mic sets), per-section seating
templates (strings left to right, brass behind, percussion at the back) that read real distances into the IR choice,
and phrase-level automation of expression (CC1/CC11 drawn per phrase, as a mockup artist does).

---

## 3. Why the agent is not creative

### 3a. Measured on the 14 parseable committed scores

| Measure | Result |
|---|---|
| Meter | 12 of 14 scores in 4/4 (2 in 6/8), even though AGENTS.md now asks for a meter decision |
| Backends | 11 of 14 scores are only GM programs plus env/sfx; 3 use `synth:` models (2 mostly) |
| Onsets on the 16th grid (score, before humanising) | 81-100 % |
| Share of a part's bars that are exact copies of another bar | 39-61 % in 9 of 14 measurable scores |
| Typical bass line (`palace_chase`, first track) | the same pitch (MIDI 33) every 4 beats, velocity 0.67-0.72 |
| Harmonic rhythm | one chord per bar from a `PLAN = {bar: chord}` table (`highway_pursuit/scripts/build_piece.py`) |
| Git history (169 commits) | 47 messages about gate/rows/fail/pass/rca/relax; **7** about melody/theme/harmony/motif/counterpoint |
| `listen.py` ears | never ran in any project |

### 3b. Causes

1. **The instruction load buries the music.** AGENTS.md is 104 KB (about 26k tokens), SKILL.md 29 KB, and the
   reference tree another ~208k words. Before a note is written the agent must run about 40 checked steps, fill a
   direction sheet, an emotion arc, a gate profile, a palette, a meter block and research notes. Creativity research
   on LLMs names a *knowing-doing gap*: the model states good ideas in its plan and does not realise them in the
   artifact (Music Atelier, IJCAI 2026). This repository makes the plan longer and the artifact the smallest part of
   the work. The sheet for `highway_pursuit` is excellent writing; the notes are block chords per bar.
2. **Notes are written as code.** A Python loop that emits `{t, d, p, v}` naturally produces grids, block chords and
   copied bars. Composers think in phrases, voice-leading, breath and gesture. There is no phrase-level language
   (motif → phrase → period → section) that the agent writes *in*; `motivic.py`, `counterpoint.py` and `theory.py`
   exist as libraries, but the agent still has to assemble everything by hand in a loop.
3. **Success is defined as "0 FAIL".** The loop in every STATUS file is render → read FAIL rows → `rca.py` → change one
   thing → render (tenkasi: 14 renders). Every fix moves the piece toward what the gate likes (safer levels, fewer
   clashes, shorter tails), and none toward what a listener likes. Tier-3 musical rows (`feature.theme`, `feature.form`,
   `feature.meter`) only WARN, so the incentive gradient points at audio hygiene.
4. **No ears.** The agent cannot hear (AGENTS.md says so), the listening model is not installed, and there is no
   comparison with reference music. So the agent cannot learn that a cue is boring, only that it is compliant.
5. **No idiom library.** Commercial composers draw on learned vocabulary: string ostinato patterns, brass swell and
   stab writing, trailer three-act structure, Hans-Zimmer-style pulse beds, game combat loop grammar, idiomatic
   orchestration (doublings, voicing by register, who carries the melody at which dynamic). The knowledge base
   *describes* these in prose; there is no executable pattern bank the agent can pick from and vary.
6. **LLMs have weak symbolic-music skill.** Published evaluations find LLMs grasp rudimentary structure but are
   limited by lack of explicit musical context (Shin & Kaneko, LREC 2026; Zhou et al. 2024). Expecting an LLM to
   hand-write 2000 notes per cue and have them feel composed is the wrong division of labour.

### 3c. What would make the agent creative

- **Split the instructions.** A short "composer brief" (one page: the idea, the hook, the form, the orchestration,
  three bold choices) written and *realised first*, then the compliance pipeline. Move most of AGENTS.md behind
  tool-enforced checks the agent does not have to read up front.
- **Write music in a musical language.** Let the agent write ABC / MusicXML / a compact phrase DSL (motif, transform,
  voicing, rhythm template, articulation) that compiles to the score, instead of Python loops emitting notes.
- **An executable idiom and orchestration library**: data presets of ostinati, accompaniment figures, brass/string
  gestures, drum grooves per genre, trailer and game-loop forms, voicing rules per register and dynamic, with
  variation operators. The agent chooses and develops; the library supplies idiomatic surface.
- **Generate many, keep the best.** Produce several candidate themes or sections, score them with the existing
  feature reports (`features_report.py`, `expression_report.py`, bar-copy share, harmonic motion) *and* a DSP
  comparison with reference cues the user approves (`reference_match.py`: loudness arc, spectrum, density, onset
  rate), keep the best, then develop it. All CPU, no model.
- **Make musical rows matter.** Promote `feature.theme`, `feature.form`, harmonic motion and bar-copy share to tier 2
  with real thresholds, so a boring piece fails the same way a clipped one does.
- **Require one reference comparison per piece** with the DSP measures above. Optional, only if wanted: earshot's
  audio-text and tagger models are inference-only and small enough to run on CPU (seconds per clip; measure before
  relying on it). Nothing in this list needs it.
- **Rule-based variation generators instead of a music model**: the idiom library's operators (sequence, invert,
  fragment, re-voice, re-rhythm, re-orchestrate) driven by a seeded Markov/grammar chooser propose variants the agent
  then edits. Deterministic, CPU, no training.

---

## 4. CPU-only techniques that give recorded realism (no neural models)

Constraint: no neural model in the default path; anything optional must run on CPU. Every technique below is
classical DSP, runs on CPU, and most of the work is offline analysis done once per instrument.

| Technique | What it does | CPU cost | Status here |
|---|---|---|---|
| **Multi-layer samples with velocity crossfade** | real pp/mf/ff recordings, crossfaded by velocity and by CC1 inside a held note (mockup practice) | lowest: playback + a gain curve | engine supports layers (`soundbank_build`, SFZ `xfin/xfout`); no layered bank installed |
| **Phase-aligned layer morphing** | crossfade between dynamic layers after aligning their phase, so a swell has no comb/phasing (the "sample-morphing" half of SWAM's description) | low | none |
| **Concatenative synthesis with transition units** | play recorded note-to-note transitions (legato, portamento, repetition) cut from real phrases, chosen by interval and speed | low | `legato_ok` contract exists; no transition samples |
| **Spectral modelling (sinusoids + noise, Serra's SMS)** | analyse real notes at several dynamics into partial tracks + a noise envelope; resynthesise with any pitch, length, vibrato, dynamic interpolated between analysed layers | offline analysis once; playback = additive + filtered noise, numba-fast | `clone_instrument.py`/`sound_fit.py` do part of the analysis; no per-dynamic partial tables or noise residual |
| **Commuted synthesis (body IR)** | convolve the string/bore excitation with a measured body impulse response | one FFT convolution per note | none (body = 3 formant peaks) |
| **Measured hall IRs** | convolution with real stage/hall responses, per seat | one FFT convolution per send | synthetic noise IR only |
| **Behavioural expression models** | rule-based vibrato rate/depth walk, bow/breath pressure curves, attack noise by velocity, fitted to recordings | negligible | partial (sine vibrato, fixed attack) |

The one neural approach that would fit the constraint, only if ever wanted: a DDSP-style decoder (harmonic + noise
synthesiser driven by a small network) is light; the 2021 DDSP paper shipped it as a real-time plug-in, which is
CPU-class. Diffusion refinement (CoSaRef), codec language models (TokenSynth) and text-to-music models are GPU-scale
and are **out of scope**. Spectral modelling above gives most of DDSP's benefit (recorded spectra, interpolated
dynamics) without any network.

A realistic CPU target architecture: **symbolic composition (agent + idiom library) → rule-based performance model →
multi-layer samples, or spectral-modelled / body-IR instruments → measured-IR room → mix with automation → master**.
The repository is strong at the ends (planning, gating, mastering, delivery formats) and weakest in the middle three
boxes.

---

## 5. Cinema-grade specifics still missing

- Real velocity-layered brass and strings (section 1a); without these no cue reaches trailer or film level.
- Recorded or designed hybrid elements (braams, risers, whooshes from recorded sources), not only procedural ones.
- Real choir samples or a vocal model fitted to recordings (the formant engine is synthetic).
- Measured stage IRs and seating (section 2).
- Phrase-level expression automation (mod-wheel crossfades between layers, as mockup artists draw by hand).
- Delivery: film stems (dialogue-safe music stems per section), 48 kHz/24-bit as default for picture.

## 6. Game-grade specifics still missing

- **Middleware integration.** `adaptive_export.py` writes a JSON contract, not a Wwise or FMOD project. Games need
  horizontal re-sequencing segments with bar-quantised transitions, vertical layers (intensity stems) that sum
  correctly at any combination, stingers, and loop points verified in the middleware.
- **Loudness for platforms.** PlayStation guidance is about -24 LUFS integrated (±2 LU) for console and about -18 LUFS
  for portable, with a -1 dBTP ceiling (Audiokinetic). Check that game media profiles in
  `references/data/media/` use these and that stems are delivered un-mastered for in-engine mixing.
- **48 kHz** as the default rate for game and film (the engine runs at 44.1 kHz internally and converts at delivery).
- **Variation over hours of play.** Game music repeats for hours; it needs many variations per layer and
  randomised segment order. The 40-60 % exact-bar-copy share is a much bigger problem in a game than in a 2-minute cue.

---

## 7. What is already good (do not rebuild)

Planning and direction sheets; the humaniser (1/f timing, ensemble asynchrony, phase correction); the waveguide string
(Thiran tuning, stiffness); the SFZ path with keyswitches and CC curves; `soundbank_build`/`soundbank_audit`; HOA,
ADM, binaural and loudspeaker deliverables; the mastering chain; root-cause tooling. These are ahead of many hobby
engines. The gap is source quality and musical authorship, not infrastructure.

---

## 8. Ranked roadmap

| # | Change | Fixes | Effort |
|---|---|---|---|
| 1 | Finish P-B: a velocity-layered default bank (VSCO 2 CE + VCSL + Iowa MIS + Sonatina), or SFZ via `sfizz_render` as default for orchestral families | 1a, most of "sounds like MIDI" | medium; needs a networked machine |
| 2 | Measured, licence-clear hall IRs (several stages, mic sets) replacing `make_ir` noise tails for the default spaces | 2 | low-medium |
| 3 | Agent workflow split: one-page composer brief first, compliance after; musical rows to tier 2 | 3b.1, 3b.3 | low (docs + tiers.json) |
| 4 | Phrase DSL / ABC input + executable idiom and orchestration library | 3b.2, 3b.5 | medium-high |
| 5 | DSP reference comparison per piece + generate-many-keep-best with rule-based variation (no model) | 3b.4 | medium |
| 6 | `body_ir` stage + fit all 16 models to recordings + expressive vibrato/attack | 1b | medium |
| 7 | Phrase-level CC automation (layer crossfade, expression) drawn from the score's phrases | 1a, 2 | medium |
| 8 | Spectral-modelling instrument backend (per-dynamic partial tables + noise residual analysed from CC0 recordings, numba playback) and phase-aligned layer morphing | 1, 4 | medium-high; CPU only |
| 9 | Wwise/FMOD export, platform loudness, 48 kHz default for media | 6 | medium |

---

## 9. Not checked

- Nothing was rendered or heard for this report; the audible size of each gap is inferred from code and measurements.
- Bar-copy and grid figures are measured on the *score*, before the humaniser moves timing; they say the material
  repeats, not that the render sounds mechanical.
- Web sources are mostly reviews, vendor pages and paper abstracts; numbers from them are starting values.
- The candidate free libraries were not downloaded here (network blocked); their layer counts are from the plan, not
  measured.

## Sources

- Sound On Sound, how virtual instruments work: https://soundonsound.com/techniques/how-virtual-instruments-work
- Sound On Sound, Berlin Symphonic Strings review: https://www.soundonsound.com/reviews/orchestral-tools-berlin-symphonic-strings
- Sound On Sound, CineBrass review: https://www.soundonsound.com/reviews/cinesamples-cinebrass
- Sound On Sound, EastWest QL Symphonic Orchestra review: https://www.soundonsound.com/reviews/east-west-ql-symphonic-orchestra
- Sound On Sound, SWAM String Sections review: https://www.soundonsound.com/reviews/audio-modeling-swam-string-sections
- KVR, Audio Modeling (SWAM description): https://kvraudio.com/developer/audio-modeling
- J. O. Smith, physical modelling overview (CCRMA): https://ccrma.stanford.edu/~jos/jnmr/jnmr.pdf
- MIDI-DDSP (arXiv 2112.09312): https://arxiv.org/pdf/2112.09312
- CoSaRef, annotation-free MIDI-to-audio (arXiv 2410.16785): https://arxiv.org/abs/2410.16785
- TokenSynth (arXiv 2502.08939): https://arxiv.org/html/2502.08939v1
- Real-time DDSP timbre transfer (arXiv 2103.07220): https://arxiv.org/pdf/2103.07220
- Music Atelier, knowing-doing gap (IJCAI 2026): https://www.ijcai.org/proceedings/2026/614
- Shin & Kaneko, LLM MIDI generation (arXiv 2507.12808): https://arxiv.org/abs/2507.12808v1
- Zhou et al., Can LLMs reason in music (arXiv 2407.21531): https://arxiv.org/pdf/2407.21531
- Sound On Sound, VSL Synchron Stage Reverb: https://www.soundonsound.com/reviews/vsl-synchron-stage-reverb
- Sound On Sound, Spitfire AIR Studios Reverb: https://www.soundonsound.com/reviews/spitfire-audio-air-studios-reverb?amp
- VSL MIR Pro manual: https://www.vsl.co.at/manuals/mir-pro/think-mir
- Audiokinetic, mastering a game with Wwise part 1: https://audiokinetic.com/en/mastering-a-game-with-wwise-part1
- Audiokinetic, Mastering Suite story: https://www.audiokinetic.com/en/blog/the-story-behind-the-mastering-suite
