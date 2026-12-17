---
title: Vocal performance engine
summary: Every knob of the singing voice: formants, breathing, vibrato, expression, and the gate rows that judge it.
tags: [vocal, formant, vowel, breath, vibrato, choir, singer, expression]
load_when:
  - a piece has a sung or hummed part
  - a vocal gate row fails
---

# Vocal performance engine: how it works and how to configure it

Code: `scripts/vocals.py` (public facade) and `scripts/vocal_engine/`. Data: `references/data/vocal-engine-data/`.
Short version for a project: `references/instruments-and-vocals/vocals-and-choirs.md`. Everything here is synthesised from maths: no samples, no
recordings, no models, no network. Whether it sounds human has **not** been listened to (see section 11).

## Choosing the choir for this piece (read before rendering)

Every vocal part names a `style` (8 styles in
`references/data/vocal-engine-data/styles.json`), an `expression` (10
expression profiles in `expression/*.json`), and a `role` (6 roles in
`defaults.json` `phrasing.role_profiles`), plus `voices` and
`formant_scale`. The agent says why that combination fits this brief and
records one rejected alternative in the sheet's `vocal_casting` field. Never
default to the same aah choir: the same choir in every cue is a direction
failure. The gate measures the mechanics of whatever was chosen; it does not
measure taste.

## 2. Files

| Part | File | Job |
|---|---|---|
| Facade | `scripts/vocals.py` | `render_choir`, `sing`, `add_vocal_harmonies`, `add_vocal_chorus`, `apply_vocal_dsp`, `selftest`, `demo`, `hum` |
| Config | `vocal_engine/config.py` | defaults, migration of old keys, range clamping, validation |
| Source | `vocal_engine/source.py` | glottal flow pulse (open quotient, speed quotient, closure), tilt, shimmer, aspiration, subharmonic, whistle |
| Tract | `vocal_engine/tract.py`, `waveguide.py`, `geometry.py` | resonators with exact unity gain at the centre, moving formants, `harmonic_lock`; the physics that measures their bandwidth and gain |
| Hum | `vocal_engine/nasal.py` | nasal poles, anti-formant, oral coupling, lip-closure low-pass, nasal airflow, `nasalize` |
| Voice | `vocal_engine/voice.py` | f0 track to signal (no envelope, no normalisation) |
| Phrase | `vocal_engine/performance.py` | pitch curve, portamento, overshoot, vibrato, articulation, dynamics, phrase contours, micro-timing |
| Context | `vocal_engine/context.py` | tempo, phrase position, direction, register, energy, expression, role: the input to the phrasing choices |
| Breath | `vocal_engine/breath.py` | aspiration, exhaustion, inhale and release events |
| Expression | `vocal_engine/expression.py` | profiles from `references/data/vocal-engine-data/expression/*.json` |
| Singer | `vocal_engine/singer.py` | per-singer identity from `singer_variation` |
| Ensemble | `vocal_engine/ensemble.py` | independent singers, cohesion, stems, report, soft limiter |
| Data | `references/data/vocal-engine-data/{defaults,styles}.json`, `expression/*.json`, `vocal.schema.json` | every number |

## 3. Signal path

```
events -> split into monophonic lines (chords become lines) -> for each singer (own identity) -> for each line
  -> split into phrases (long gap, or hum<->vowel change)
  -> pitch curve (cents): note targets + portamento + anticipation + overshoot/settle + drift + jitter + arch + end sag + vibrato
  -> glottal source (continuous phase) -> tract (vowel) or nasal hum -> x calibration x level x phrase arc x flutter x gate x pressure
  -> + inhale / release (breath stem) -> binaural placement (mix only) -> sum -> DC block -> soft limiter -> (N,2) float32
```

- **Source.** Flow pulse rises (raised cosine) for the first part of the open phase, then closes. `closure` 0 = abrupt (more high
  harmonics, chest/pressed), 1 = smooth (fewer, falsetto/breathy). The radiated source is the flow derivative. Tilt is a
  two-pole low-pass (`source.tilt_poles` 2, -12 dB/oct; 1 reproduces the old one-pole sound) that follows level
  (`dynamics.timbre_follow`: louder = brighter). Per-cycle shimmer, aspiration noise
  modulated by the flow, optional Kargyraa subharmonic and Sygyt whistle. Each singer may scale the register's open
  quotient (`source.open_quotient_scale`, from `singer_variation`), so a choir is not one larynx copied `source.model: "lf"`, `source.oversample` and the `syl` note key: `vocal-tract-physics.md`, last section.
- **Consonants.** They share the singer's source: the voiced buzz is `source.glottal_source` tilted at
  `consonants.buzz_tilt_hz` (1500) with two poles, not a bright additive sine bank, and turbulent sounds pass a share
  (`consonants.tract_mix` 0.35) of their energy through the following vowel's formants.
- **Tract.** Parallel two-pole resonators, each with gain exactly 1 at its centre (the old code's normalisation was
  evaluated at the wrong point). Formants can move inside a phrase (vowel changes blend over `performance.vowel_blend_ms`).
- **Bandwidth and gain** come from a solved tube (`waveguide.mode: physical`, the default; `table` keeps the old fixed
  lists, an explicit `bandwidths=`/`gains=` always wins). `references/instruments-and-vocals/vocal-tract-physics.md`.
- **Formant tuning.** `technique.formant_tuning` (1.0) moves F1 toward f0 once f0 passes `tuning_threshold` (0.9) x F1,
  and `tuning_f2_share` (0.5) carries F2: Sundberg's R1:f0 tuning, so a high note keeps its fundamental on a formant
  instead of in a valley. `tuning_upper_share` (0) carries F3-F5 too; it is off because no existing render should change,
  and 0.46 (R4-on-f0 regression in sopranos, Joliveau, Smith & Wolfe 2004) is where a preset should start. Moving F3-F5
  together shifts the singer's-formant cluster without widening it, so `vocal.ring` still reads one cluster.
- **Loudness.** One calibration constant per timbre **and pitch** (`dynamics.pitch_compensation`; 0 = raw resonance). It
  is not a per-note normaliser: velocity, phrase arc and dynamics sit on top. Without it, a harmonic landing near a
  formant made some pitches 6 dB louder (found by the gate test, fixed).

## 4. Humming (the priority feature)

A note whose vowel is `m`, or any note when `hum: true`, goes through `nasal.hum_branch` instead of the vowel tract.

| Part | Config (`humming.*`) | Default |
|---|---|---|
| Nasal murmur poles | `nasal_poles` [{hz, bw, gain}] | 270 Hz (bw 70), 1000 (180, 0.25), 2200 (300, 0.10); `physical` measures 204/1480/2148 and the 822 Hz zero from the junction |
| Oral anti-formant | `antiformant_hz`, `antiformant_bw`, `antiformant_depth` | 1000 Hz, 160, 0.85; `physical` takes the frequency from the junction, `antiformant_from_junction: false` restores the constant |
| Oral cavity coupling | `oral_coupling`, `oral_formants`, `oral_bandwidths` | 0.25, 300/870/2240 |
| Lip closure low-pass | `lip_closure_hz` (moved by `brightness`) | 2400 Hz |
| Nasal brightness | `brightness` 0..1 (0.5 neutral) | 0.5 |
| Murmur level | `murmur_gain` | 1.0 |
| Nasal airflow | `airflow`, `airflow_hz` | 0.02, 900 Hz (2-pole low-pass, flow-modulated) |
| Hum register | `register` | `hum` (Oq 0.65, soft closure, tilt 2200 Hz) |
| Vibrato / breath when `hum` | `vibrato_cents`, `breathiness` | 18 cents, 0.01 |
| Nasality on open vowels | `nasality_vowels` 0..1 | 0 |

Tests check the spectrum: the hum is darker than "a", more than 90% of its energy is below 500 Hz, removing the anti-formant
puts back at least 4x the energy at the junction zero, brightness moves the energy above 800 Hz at least 3x. These prove the
structure works as designed, not that it sounds like a person humming.

## 5. Phrase performance (`performance.*`, `vibrato.*`, `articulation.*`)

- **Connected vs detached.** Notes closer than `connect_gap_s` (0.10 s) are joined: pitch glides over `portamento_ms`
  (`+ portamento_interval_ms` per semitone beyond 2 st when a preset sets it, §5c), starting
  `anticipation_ms` early, overshooting by a fraction (`overshoot_frac`, up to `overshoot_cents`) and settling over
  `settle_ms`. A note's `art` (`legato` | `non_legato` | `detached`/`staccato`) or `articulation.mode` chooses how.
- **The moves that make a pitch line sound sung** (Saitou, Unoki & Akagi 2005): before a joined change the voice dips
  away from the coming note (`preparation_frac` 0.04 of the interval, up to `preparation_cents` 20, over the last
  `preparation_ms` 110 ms), then overshoots it (`overshoot_frac` 0.13, up to `overshoot_cents` 40: a fourth overshoots
  by about 35 cents) and settles. Fine fluctuation (`jitter_cents` 6 at `jitter_hz` 11) keeps a held note alive between
  vibrato cycles. Before Dec 2026 these were 10 c overshoot, no preparation and 3 c jitter at 7 Hz, which listeners hear
  as a keyboard line; a preset that wants that back writes those values. A plain, steady style (Sopanam, Byzantine
  ison) lowers them in its own preset.
- **Vibrato.** One continuous phase per phrase; depth develops after `delay_s` over `onset_s`; rate and depth wander
  (`rate_var`, `depth_var`); a join keeps `carry_floor` of the depth.
- **Intonation.** Slow drift, micro jitter, a small arch (sharper mid-phrase) and a sag at the phrase end. All scale with
  `pitch_stability` (a singer trait).
- **Articulation vs dynamics.** The gate (attack, release, dips at joins, phrase-end tail) and the level curve (velocity, arc,
  flutter) are separate. Legacy per-note keys still work: `attack`, `release` (seconds), `vib_*`, `breath`, `gl`, `c`
  (cents; it was divided by 100 twice before, now fixed), `formants`, `vowel`, `style`, `formant_scale`, `voices`.
- **Microtones and slides are the singer's.** `c` puts a note that many cents off its midi (a Carnatic shruti, a maqam
  neutral third, a blue note); a fractional midi in a vocal arrangement or a designer audition is the same thing
  (64.3 = E4 + 30 c). `gl` starts the note that many cents off and slides in; `gs` is how long that slide takes in
  seconds (default 0.24, the old fixed speed; a meend wants 0.3 to 0.6). `vib_cents: 0` holds a note
  plain, as a Sopanam or Bulgarian line does.
- **Ornaments are written pitch shapes.** `bend: [[ms, cents], ...]` is added to a note's pitch, eased between points
  and held flat outside them; a negative ms counts back from the note's end (`[[-60, 0], [-1, -35]]` is a droop at the
  end). `orn` names a shape in `references/data/vocal-engine-data/ornaments.json` (Carnatic kampita, jaru, nokku,
  sphurita, odukkal; Tamil scoop and oppari sob_droop; Hindustani meend, kan, sparsh, andolan, murki; Arabic cry_break
  and qafla; sean_nos_cut; enka kobushi), or `{name, cents, ms}` to set its reach and speed. A kampita shakes between
  the note and the one above with holds at both ends (Viraraghavan et al. 2017), not a wide vibrato; its `cents` is the
  distance to that upper note, which `raga.py ornament` fills from the raga. An ornament sets how much of the note's
  vibrato remains (`vibrato` per row). The rows are starting values from the papers and culture files, not tuned by
  ear.
- **World singing styles are habits, not timbres.** A note's or a track's `style` may name a habit row in `styles.json`
  that keeps the vowels and sets how the singer moves: `pitch` (performance overrides: portamento, overshoot,
  preparation, jitter), `technique` (bulgarian_chant tunes F1 to the 2nd harmonic: `technique.tuning_harmonic` 2,
  Henrich, Kiek, Smith & Wolfe 2007), `orn_long` (a named ornament on every note at least `min_s` long) and `orn_last`
  (one on a phrase's last note). Rows: carnatic_vocal (little vibrato; write the raga's kampita per note),
  tamil_folk, tamil_oppari (scoop and the lament droop), tamil_film, kerala_sopanam (plain, step-like notes, no
  vibrato, little overshoot), malayalam_folk, hindustani_khayal, arabic_maqam (cry and qafla), sean_nos (cuts, almost
  no vibrato), enka (kobushi, late wide vibrato), west_african_lead. A note's own `orn`/`bend` wins over the habit.
  Tuning (shruti, maqam quarter tones) is still written per note with `c`, because it depends on the scale degree.
- **Tamil and Malayalam sounds.** `syl` is case-sensitive: `T D N L` are the retroflex stop, nasal and lateral
  (ட ண ள, ട ണ ള), `Zh` is the zha (ழ, ഴ), all with F3 lowered toward F2 (Narayanan, Byrd & Kaun 1999), and `U` is the
  unrounded final short u (avanU, paattU). Lower-case `t d n l` stay the alveolar English sounds and `zh` stays the
  "measure" fricative. One syllable per note: "Zha", "maa", "Lai", "kaN", "NU". Long vowels are long notes (or `aa`).
  These are starting values from the measurements, not checked by a Tamil or Malayalam singer. All of these pass through a vocal arrangement (`vocal_arrangement/1`),
  Send to score and the designer's audition.
- A note shorter than a ramp, overlapping notes, and extreme registers (E1 to E7) are handled and tested.

## 5b. Context-aware phrasing (`phrasing.*`)

A phrase is not one shape with one dynamic. `phrasing` makes the phrase respond to the music around it. Every term
is blended by `phrasing.amount` (0 = the previous phrase exactly, 1 = shipped defaults), so an old render can be
reproduced byte for byte with one key.

| Part | Key | Default | What it does |
|---|---|---|---|
| Blend | `amount` | 1.0 | 0 = static arc, no accents, no micro-timing, no articulation glide, time-locked inhales |
| Tempo | `tempo_bpm`, `beats_per_bar`, `tempo_reference_bpm` | 0, 4, 96 | `render_natural` fills tempo from the score's TempoMap; 0 = unknown (metric accents are skipped, never guessed) |
| Contours | `contours` | swell, fall, rise, hairpin, late_swell, settle | Named level shapes `[[position 0..1, level], ...]`, chosen by weight |
| Context choice | `expression_bias`, `role_profiles` | 10 expression profiles, 6 roles | Weight multipliers for the contour, and multipliers on `amount`, `depth`, `timing`, `vibrato` |
| Depth | `contour_depth` | 1.0 | Scales the contour *around its mean*, so the phrase's mean level never moves |
| Accents | `accent.*` | 1.6 dB, 240 ms | A short level bump on a group onset: bar line > beat > off-grid, plus 0.7 dB on long notes, plus 0.6 dB note-to-note variation; the curve's mean is removed |
| Micro-timing | `timing.*` | 8 ms sigma, 14 ms bend, 10 ms metric lag | Phrase bend (arrives, holds, closes), per-note jitter, strong beats slightly late, short notes a touch early; clamped to 45 % of the gap, first note anchored |
| Pitch | `pitch.*` | 3.5, 4, 0.7, 7 cents | Stress on accented notes, a lean with the melodic direction, arch scaled down, terminal fall on the last phrase only |
| Vibrato | `vibrato.*` | short 0.55, long 1.2, asymmetry 0.12 | Depth follows note length; delay and onset shorten on short notes; a second-harmonic term removes the clean-LFO timbre; rate scales with tempo |
| Articulation | `formants.*` | glide 0.05, settle 130 ms | Formants start toward the previous vowel (toward neutral on a phrase's first note) and settle; very long notes drift slightly |

Order of choices: defaults < expression profile < preset's explicit `phrasing` block. Later wins, as everywhere else
in `config.resolve`. Unknown contours, unknown profile keys and non-positive weights are reported by `config.check`
(so `presets.py validate` and the project gate see them); they are never silently replaced.

Measured A/B (`tests/vocal_expression_report.py`, 7-note line, same seeds, `amount` 0 vs 1):

| Metric | Before | After |
|---|---|---|
| Contour correlation, first vs last phrase | 1.000 | 0.080 |
| Micro-timing std / max | 0 / 0 ms | 12.3 / 35.1 ms |
| Accent depth | 0 dB | 2.26 dB |
| Vibrato on a 0.35 s note (peak-to-peak) | 2.3 cents | 11.6 cents |
| Vibrato on a 0.6 s note (peak-to-peak) | 9.5 cents | 19.1 cents |
| Formant movement at a note onset | 0 Hz | 16.5 Hz |
| Choir inhale spread (identical singer timing) | 0 ms | 16.3 ms |
| Pitch error vs the score (median inside a note) | 4.1 cents | 4.8 cents |
| Solo stem RMS | −27.46 dBFS | −27.79 dBFS |

## 5c. Soft, intimate delivery (`consonants.*` gains, `source.breath_*`, `dynamics.presence_*`, `phrasing.timing.*`)

Intimate is not "the same voice, quieter". A close, soft delivery changes the consonants, the breath, the glide
shapes and the timing together, and every one of those is data here — no engine constants. All shipped defaults are
neutral (gains 1.0, dB 0, couplings 0), so an existing render is unchanged until a preset or an expression profile
opts in. `tests/test_vocal_soft_delivery.py` measures each effect on the signal; none of this has been listened to (§11).

| You hear | Key | Shipped | Intimate range | intimate profile |
|---|---|---|---|---|
| softer articulation | `consonants.softness_db` (over `gain_db`), `burst_gain`, `aspiration_gain`, `voiced_gain`, `fricative_gain`, `fricative_dur` | 0 dB, 1.0 | −3…−8 dB, gains 0.55–0.85, dur 0.75–0.9 | −7 dB, burst 0.55, aspiration/fricative 0.7, fricative_dur 0.8 |
| subtle breathiness that follows dynamics | per-note `breath` key; `source.breath_level_coupling`, `source.breath_phrase_end` | 0, 0 (constant from `source.breathiness`) | coupling 0.5–0.9, phrase_end 0.3–0.5 | coupling 0.9, phrase_end 0.4 |
| smoother transitions | `performance.portamento_interval_ms`; `articulation.onset_scoop_cents` | 0 ms/st, 0 cents | 8–12 ms/st beyond 2 st; scoop 8–25 cents | 10 ms/st, scoop 12 |
| less aggressive presence | `dynamics.presence_dip_db`, `presence_dip_start` | 0 dB (off) | 1.5–2.5 dB from level 0.6 | 2.5 dB from 0.6 |
| natural phrasing and timing | `phrasing.timing.wander_ms`, `final_lengthen_frac` | 0, 0 | wander σ 4–6 ms; final 0.08–0.15 | 6 ms, 0.12 |

- **Consonants** (`vocal_engine/consonant.py`): every recipe multiplies its burst / aspiration / voiced buzz /
  fricative by the section gain, or by a per-recipe `<part>_gain_db` row in `consonants.inventory` when present.
  Fricative duration scales by `fricative_dur`. `_place_consonants` adds `softness_db` to the global `gain_db`.
  Softening a consonant past about −10 dB total stops reading as speech; that is the weak/muffled failure, not intimacy.
- **Breathiness is per note now.** A note's own `breath` key was read only from the first note; it is honoured on
  every note (held per note, joined over 30 ms). With `breath_level_coupling > 0` soft notes get breathier and full
  notes clearer (`clip(1 + coupling·(0.65−level)/0.65, 0.2, 3)`); `breath_phrase_end` adds air on the last legato
  group. `breath.aspiration_track` accepts a per-sample contour as well as a scalar.
- **Portamento scales with the interval** when `portamento_interval_ms > 0`: `portamento_ms + interval_ms·max(0, |st|−2)`,
  capped at 300 ms — a step and an octave no longer glide in the same time. The onset scoop (§5) shipped at 0; profiles
  set 10–25 cents, 40+ is a deliberate sob, not polish.
- **Presence dip**: above `presence_dip_start`, the source tilt corner is pulled down by up to `presence_dip_db`
  (×10^(−dB·frac/20)), so a loud attack darkens instead of turning harsher. It shapes the voice, not the mix level:
  the phrase mean is untouched, the same guarantee as the contours in §5b.
- **Timing**: `wander_ms` adds a slow AR(1) rubato (ρ 0.6) under the iid jitter of §5b, so timing drifts and
  returns; `final_lengthen_frac` holds each legato group's last note longer, capped at the next onset. Both are
  `phrasing.amount`-gated like every §5b term: `amount 0` still reproduces the previous phrase.
- **Writing the notes**: `syl` (e.g. `"la"`, `"sha"`), `consonant`, `vowel`, `breath`, `art`, `attack`, `release`,
  `vib_cents/hz/delay`, `formant_scale` on a score note now survive `humanize_track` (`humanize_engine/track.py`
  passes them through) — before this they were dropped silently, so a written syllable never reached the singer.
  The Vocal designer audition (`mixer-ui/api/designer.py`) accepts the same keys as a note's 5th element or dict
  keys and rejects unknown ones loudly; its "soft line" and "syllables" audition phrases sing them. New numeric
  sections appear in the designer rack automatically from `defaults.json` ranges + `vocal.schema.json` descriptions.
- **Profiles**: `intimate`, `gentle`, `melancholic`, `ethereal` carry the values above; blend with
  `expression_intensity`. Do not soften everything at once past these ranges — that is the weak/muffled render this
  section exists to avoid. Soften the consonants and the presence, keep attack/release and level honest, and let
  `breathiness` stay subtle (0.05–0.09); the register (`breathy`/`head`) does more than the noise gain.

## 6. Breathing (`breathing.*`)

**The breath is a continuous airflow, not an event.** `breath.bed()` builds one envelope for the whole line:
`inhale_floor_db` (-44) of air in every gap, an inhalation that fills `inhale_gap_frac` (0.45) of the gap and peaks
`inhale_lead_ms` before the next phrase, a `inhale_crossfade_ms` (60) tail that passes *under* the voice's attack,
and a release after each phrase that grows over 120 ms before decaying. The envelope is smoothed over 30 ms and never
reaches zero, so a gap is air rather than digital silence with a burst in it — the failure mode that reads as a
footstep, and the first version's measured gap profile was -240 dB (silence) for 2 s and then 0.28 s at -48 dB. Length
and level follow the gap (`inhale_min_s`/`inhale_max_s`, `inhale_peak_db`, -6 dB per doubling of the breath), because
singers shorten the inspiration as the phrase comes faster.

The noise itself is shaped air: `inhale_body_hz` (520) is the low chest part, the air band (`inhale_band_hz`) sits
above it held down by `inhale_tilt_db` (-11 dB) because real inhalation spectra fall with weak peaks below 3 kHz
and `turbulence_hz`/`turbulence_depth` (10.5 Hz, 0.4) flutter the level. Measured on the
inhale alone: the old flat band had a centroid of 2211 Hz with as much energy above 2 kHz as below; the shaped breath
sits at 719 Hz and puts the air band 17 dB down. A preset overrides any of those keys.

Three separate gains. **Aspiration** (inside the voiced signal): an aspirated onset (`aspirate_gain`, `aspirate_attack_ms`)
and a rise as the breath runs out. Per-note breathiness (§5c): a note's `breath` key, `breath_level_coupling` and
`breath_phrase_end` shape the aspiration contour before exhaustion multiplies it. **Inhalation**: band noise (`inhale_band_hz`) of `inhale_ms`, ending `inhale_lead_ms`
before a phrase, only when the gap is at least `inhale_min_gap_s` and there is room (never before time 0). **Release**: an
exhale puff after the phrase. **Exhaustion**: past `capacity_s * exhaust_start` the pressure falls by up to
`pressure_drop_db` and breathiness rises to `exhaust_breath` times. Inhale and release go to the **breath stem**, about 20 dB
under the voice by default (`inhale_gain` 0.08 of `ref_rms`; it was 0.5 and louder than the voice, fixed after a measured step).

Breaths are **per singer**, not per ensemble. `plan_inhales_detailed` decides *whether* a phrase gets a breath;
the ensemble decides *when* (`inhale_timing_jitter_ms` 90, clamped to 35-160 ms and to the gap it belongs to), *how long*
(`inhale_duration_var`) and *through which end* (`inhale_character_var`: −1 nasal and slow, +1 mouth and quick). The
jitter is drawn **per gap** inside `breath.airflow_env`, so one singer's reaction time moves the inhalation but not
their exhale; shifting the whole bed would drag every release with it. A phrase that lasted `catch_breath_after_s`
gets a quicker, brighter catch breath. A phrase with no room for an inhale gets an `onset_puff` — the air that escapes
before the first voiced note — and the release after a long phrase carries `release_scale_by_phrase` more air than
after a short one. With `phrasing.amount` 0 the plan is applied exactly as before (one character, no jitter).

## 7. Expression (`expression`, `expression_intensity`)

`gentle reflective melancholic hopeful ethereal cinematic devotional powerful intimate mysterious` are JSON files in
`references/data/vocal-engine-data/expression/` (a project adds or overrides one with `<project>/presets/vocals/expression/<name>.json`, found
automatically once the project is added; or give an inline object). Each moves several sections: attack and release, vibrato depth/rate/delay, portamento, overshoot, phrase
arc, level scale, register, breathiness, breathing, scoop, tail, consonant softness and presence dip (§5c). `expression_intensity` blends every number between the current
value (0) and the profile (1), and can exceed 1. **Order:** defaults, then the profile, then the preset's explicit values, so a
preset that says `attack: 0.5` keeps its attack under any profile. The profiles are design choices, not measurements.

## 8. Singers and the ensemble (`ensemble.*`, `singer_variation`)

Each singer gets a deterministic identity from `seed` and index, by perturbing `singer_variation` entries (formant scale,
breathiness, vibrato rate/depth/onset/delay, tuning, pitch stability, portamento, hum brightness, anti-formant, nasal
scale and murmur, attack, release, level, timbre follow, breath capacity, glottal open quotient, vowel blend and
coarticulation timing). Edit that table to change who the singers are; rows are drawn in order, so append a new row
rather than inserting one. `diversity` (default 1.1) scales the whole table, 0 makes identical singers.
`ensemble.singers` is a list of explicit per-singer override objects (wraps around). **`cohesion`**: 1 = tight (no timing or
pitch spread, less identity variation), 0 = loose (up to `timing_spread_ms`, `pitch_spread_cents`, `onset_spread_ms` and
`pitch_drift_cents`).

Intonation is a **tendency plus a slow wander**, not a rung on a pitch ladder: each singer draws a tuning bias
(`pitch_spread_cents` 12) and a mean-reverting walk (`pitch_drift_cents` 8, corner `pitch_drift_hz` 0.35, Ornstein-
Uhlenbeck shape from `utils.drift_walk`). Onsets are staggered by `onset_spread_ms` (30, clamped to 15-45 ms), zero at
cohesion 1, so a section does not start on one edge.

The mix is placed binaurally in `binaural.place`, weighted by `|pan|` so a centred singer is unchanged:
interaural time difference up to `itd_ms` (0.65 ms, the Woodworth rigid-sphere limit), a one-pole head shadow
(`head_shadow_hz` 3000, down to `head_shadow_db` 6 on the far ear), and `reflection_taps` (2) early reflections
between `reflection_ms` (8-24 ms) at `reflection_gain` 0.1, scaled by `(1 - 1/n)` so a solo singer keeps the old pan law.
Every singer renders every line (as before), so chords are sung by all.

## 9. Interface for the spatial engine (mix cues, dry stems)

`render_choir(..., return_stems=True)` returns `(mix, info)`:

- the **mix** carries the binaural cues above (ITD, head shadow, early reflections); anything that folds it to mono
  throws them away
- `info['stems']`: one dry mono `float32` array per singer (before pan, binaural placement and breath)
- `info['breath_stems']`: one breath-only dry array per singer
- `info['voices'][i]`: `index`, `pan`, `azimuth_deg`, `distance_m`, `detune_cents`, `timing_bias_ms`, `group`, `identity`,
  `itd_ms`, `shadow_db`, `reflection_gains`
- `info['report']`: the numbers the quality gate reads (section 10)

The stems stay dry on purpose: `spatial.spatialize_stem(audio, azimuth_deg, elevation_deg, distance_m, ...)` must receive
one unprocessed singer, not a signal that already contains a head shadow and two reflections. Use either path — the
engine's mix, or the stems through your own spatial engine — not both.

`render_natural` takes the stereo mix. The spatial routes that fold stereo to mono (`mixer.py`, for a preset with a
`spatial` block) remove the width of the mix; `vocal.spatial` measures that when it happens.

## 10. Quality gate rows (`gate_profiles.py rows`)

`quality_gate.vocal_rows` reads `render_natural.REPORT[track]['vocal']` (copied from `vocals.LAST`) and the raw stem.

| Row | Checks | Default |
|---|---|---|
| `vocal.integrity` (protected) | finite, DC offset, limiter hit | DC at most 0.005 |
| `vocal.clicks` | single-sample jumps in the stem (`find_clicks`) | 0 |
| `vocal.breath` | longest phrase against breath capacity (the old "choir breath gaps not enforced") | factor 1.0 |
| `vocal.ensemble` | 3+ voices that are one voice copied (max stem correlation) | below 0.6 |
| `vocal.intonation` | pitch against the score, vibrato excluded | mean 60 cents |
| `vocal.dynamics` | note level follows velocity (no per-note normalisation) | correlation at least 0.5 |
| `vocal.hum_tone` | a hum stays dark | at most 2% above 1.5 kHz |
| `vocal.ring` | the singer's formant is an F3-F5 cluster (measured spread of the produced pole track) | at most 400 Hz |
| `vocal.formant_tuning` | level at f0 against the F1 band on notes whose f0 is above F1 | deficit at most 6 dB |
| `vocal.consonant` | consonant centroid inside its declared band, stop VOT inside tolerance | VOT ±30 %, centroid inside |
| `vocal.coarticulation` | the formant track moves toward the next vowel before the note boundary | at least 20 ms early |
| `vocal.perturbation` | local period jitter measured on the signal (not smooth flutter) | 0.3-2 % |
| `vocal.passaggio` | register parameters stay continuous across the break | step at most 0.01 |
| `vocal.vibrato` | amplitude modulation present and correlated with the f0 modulation | r at least 0.5, depth at least 0.2 dB |
| `vocal.identity` | two singers' tracts differ (length × pharynx scale) | at least 2 % |
| `vocal.spatial` | the mix keeps binaural cues: L/R correlation and the mono sum | corr below 0.98, mono sum above −3 dB |

Every number above is a starting value, measured on the engine's own output and never on the config that asked for it.

`project_gate` also checks vocal presets and a track's `vocal` block: unknown style, register, vowel or expression, numbers out of
range, and a placeholder `character`. Relaxing a row needs a reason, in a gate profile or the score's `gate` block; `vocal.integrity`
cannot be relaxed. A PASS means the measurable faults are absent, not that the voice is good.

`report` also carries the measured technique numbers (`ring_spread_hz`, `tuning_deficit_db`, `coart_lead_ms`, `jitter_pct`,
`passaggio_step`, `vib_am_db`, `vib_am_corr`, `consonants`, `identity_pct`) so the rows above judge the signal, not the preset.

`vib_am_db`/`vib_am_corr` are read from the realised glottal cycles, one note at a time, only where the vibrato is
developed and outside rests/creak, and only in the band around that note's own modulation peak; an ensemble reports the
phrase where the coupling is fully developed. They are never read off the `vibrato` config.

`report['phrasing']` (contours used, timing std/max, accent depth, inhale spread, onset jitter, tempo) is
**informational**. No gate row judges it: these numbers say what the phrase did, not whether it was good.
`report` also carries `stereo_corr`, `mono_loss_db` and `itd_ms_max`, measured on the mix (the dry stems cannot show them).

## 11. Limits (read before promising anything)

- **Not listened to.** All checks are objective. Realism, emotion and phrasing are unjudged. Run `listen.py` and use your ears.
- Numbers are literature-informed starting points, not from the knowledge base, not tuned by ear (`defaults.json` lists the sources).
- **Syllables, not words.** `consonants` adds the missing syllable layer (stops, fricatives, nasals, liquids, a trill), but
  there is no lexicon, no language and no text setting. A sung text still needs a recording or a speech model, which this
  skill forbids.
- The singer's formant, formant tuning, vowel cover, creak and the consonant recipes are literature-informed starting
  values (Klatt 1980, Sundberg 1975/1987, Peterson & Barney 1952, Ladefoged & Johnson). They are unmeasured as a *whole
  voice*; `listen.py` is the only judge of whether the result reads as a person.
- **Soft delivery (§5c) is measured, not heard.** The tests prove the gains move burst/aspiration/fricative level,
  breathiness follows level and phrase end, wide intervals glide longer, loud moments darken, timing wanders
  correlatedly and endings lengthen. They do not prove it sounds intimate rather than merely quieter.
- `technique.tuning_upper_share` rests on a measurement of the *tract* (Joliveau, Smith & Wolfe 2004: R4 rises with f0,
  regression 0.46), not on a measurement of this engine's output. The default is 0 and nothing has been listened to, so
  treat a non-zero value as a preset experiment, not as a proven improvement. The regression is an average over sopranos:
  it says the direction and roughly the size, not what one singer does.
- Anti-formants are one notch at the junction's first null: the frequency is physical, the null is still one zero-pair.
- A hum-to-vowel change inside one phrase starts a new phrase (no crossfade between the two models).
- A first phrase at time 0 has no room for an inhale.
- The binaural cues are **not an HRTF**. ITD is a fractional delay, head shadow is one pole, and the two reflections
  are not a room: they give the mix width and a sense of a shared space, they do not localise a singer like a measured
  HRTF or place them in a real venue. Folding the mix to mono removes them by design; the dry stems are for a project
  that does its own spatialisation.
- The ensemble's intonation is statistical (bias + slow wander), not a model of a particular singer's ear.
- Styles are synthesis profiles, not claims of authentic reproduction of any tradition.
- Ensemble level follows velocity less tightly than a single voice (timing spread smears note windows).
- The contour set, weight multipliers and expression/role bias tables are design choices, not measurements. The
  A/B proves they change timing, level, vibrato extent, formant movement and breath timing; it does not prove they
  sound better.
- Metric accents need the score's tempo. A render that never passes tempo (a bare `vocals.render_choir` call) uses
  phrase structure only.
- The phrase's mean level is preserved by construction (±0.35 dB measured), but a contour that is loud early and
  quiet late can still read differently against a bed than the old symmetric arch.
- Pedalboard (`add_vocal_*`, `apply_vocal_dsp`) is imported on use and needs the skill venv. `dsp.space` (off at `mix` 0) is the preset's own FDN hall or shimmer, applied in `render_choir` (`references/spatial/ambience-texture.md`).

## 12. Compatibility, migration and layers

Old flat keys, the old nested keys (`formant_profile`, `articulation.attack_ms/vib_*/tremolo_*`) and the style identifiers still work (`config.resolve`); `waveguide.mode: table` restores the old tables with an unchanged API. Audible changes: no per-note peak normalisation, notes connect, `c` in cents, chorus mix 0.25, `qawwali_devotional` saturated, and `harmonic_lock`/`bandwidths`/style registers acting. The shipped presets were converted (they had no effect before) and `tests/legacy_vocals.py` keeps the old code for A/B.

`ensemble.layers` renders each section with its own config, seed offset and velocity band; `info.layers` and each voice's `group` say which section sang, and without layers the render is bit-identical to before (`vocals-and-choirs.md` section 6).
