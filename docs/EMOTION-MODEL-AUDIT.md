# Dynamical emotion & predictive-coding model: feasibility audit

Status: **analysis only.** No gate threshold, row or test was changed. Date: 2026-11-29.

Evidence labels (as in `docs/NEUROCHEMICAL-AFFECT-PLAN.md`): **[repo]** read in this repository this session;
**[measured]** timed or counted here; **[lit-memory]** cited from memory, *not* re-read this session, so it must go through
Phase 3.3 (R2) before any number depends on it; **[start]** a modelling choice with no measurement behind it.

Not done: `references/mixing/quality-gate.md` was not read in full (CHECKLIST.md section 6 and the plan doc were used for the
gate rules). No audio was rendered: `projects/*/out/` is absent from this checkout, so nothing below was run against a master.

---

## 0. The finding that changes the task

**About 60 % of the proposal already exists**, as `scripts/chem_model/` (features, kinetics, measures, targets),
`scripts/chem_rows.py`, `scripts/affect.py`, `scripts/helpers/chem_report.py` and `docs/NEUROCHEMICAL-AFFECT-PLAN.md`
(status: IMPLEMENTED M1-M6, wired at `quality_gate.py:2247`). It is already a leaky-integrator ODE bank with asymmetric
release/clearance, saturation and depletion (`pools.py`), driven by IDyOM IC/H, Chew tension, Witek BSI, ear-model roughness
and fatigue, loudness/centroid/onset-rate build, a pulse scalar and a declared-arrival `proximity`. Per-piece normalisation,
advisory-only rows (never FAIL), and a promotion rule (plan section 4.1) are decided policy.

| Proposed component | Already in repo | Genuinely new |
|---|---|---|
| 1. Predictive coding (Pi*eps, contrastive valence) | IC/H per bar -> `uncertainty`, `surprise`, `ungrounded`; Chew `tension`; `recovery` | precision weighting as a product; `-d/dt[tension+roughness]` relief term |
| 2. ANS ODE, asymmetric tau | `pools.simulate`: NE/PSNS pools, `tau_rec`, `k` (clearance); `affect.arc` for per-section arousal/valence | a continuous **A(t), V(t)** pair on a fast grid (pools run at 4 Hz, tau_attack 0.3 s is under-sampled); a **time-resolved V** (today: one mode-minus-clash value per section) |
| 3. Hopf oscillator bank | `pulse` = one scalar (autocorrelation peak 0.3-1.2 s, `features.py:267`) | the whole bank; **no Hopf/GrFNN code exists anywhere** (`grep -ri hopf` over scripts/references/knowledgebase/docs: empty) |
| 4. Peripersonal / spatial | near-field DVF and Doppler exist as *render* options (`presets.py:523`, `hoa.py:700`) | any use of r(t), dr/dt, IACC, T60 as an *emotion elicitor* |
| 5. Relative / trajectory scoring | per-piece percentile normalisation; `emotion.arc_arousal` (Spearman vs sheet `energy`); `chem.arc_variety`; `k_des` habituation | rolling z-score events, 15-30 s habituation autocorrelation, narrative-arc correlation at sub-section resolution |

**Recommendation:** do not create a second integrator beside `chem_model`. Two models of "the listener's state" produce two
verdicts and break the one-verdict principle (CHECKLIST.md section 10 rule 1 states it for the video gate; the same logic applies).
`scripts/emotion_model.py` should be a thin facade over `chem_model` plus three new sibling modules (section 3).

---

## 1. Signal availability matrix

"Retained" = the time series exists as an array after the row ran. Almost everything is computed and then collapsed to a scalar
or a row string; **nothing is persisted to disk** (`chem_rows.py`, `chem_report.py` and `quality_gate.py` write no trace; the
ear summary is recomputed per run).

| Signal | Where | Rate / unit | Retained? |
|---|---|---|---|
| IDyOM IC, H (per viewpoint cpint/degree/ioi, mixed pitch, rhythm) | `expectation.Expectation.analyse` (`expectation.py:143`) | per note (onset in beats) | In memory inside `pattern_audit._melody_lines`; rows keep mean, per-bar min-max, ungrounded share. `chem_model.features` re-bins to bars via `by_bar` (`expectation.py:205`), then to the 0.25 s grid. Not saved |
| Chew spiral tension (CE, cloud diameter) | `pattern_audit._spiral_series` (`:701`) | one value per **2-bar window** (about 3-8 s) | In memory; `spiral_tension_arc` keeps mean momentum and final strain; `tension_ic_row` correlates with IC. Not saved |
| Witek-Vuust BSI | `pattern_audit.bar_syncopation(score, t0, t1)` (`:813`), `witek_groove_curve` (`:879`) | scalar per call / per scene span | Scalar only. A per-bar series is computable by calling it per bar (not done) |
| Cochlear roughness (Plomp-Levelt / Vassilakis) | `naturalness_check.cochlear_roughness_check` (`:349`) | 1.0 s Hann frames, hop 0.5 s | Frame list built internally (`roughness`, `frame_times`); return keeps `mean_roughness`, `max_roughness` |
| Ear model NAP | `ear_model/model.py` (`EarModel.stream`) | 2240 Hz x 48 ERB channels, streamed in chunks | **Never stored whole** (21 MB per 5 s chunk, discarded) |
| Ear summary: excitation (frames x ch), depth, fatigue, roughness (30-150 Hz mod. index), salience, f0, resolved | `ear_model/summary.py`, `ear_rows.summary_for` | **1 Hz** (`frame_s` = 1) | In memory, shared by `ear_rows` and `chem_rows`; not saved. No adaptation *state* beyond depth; no onset envelope is retained |
| IACC | `ear_model.BinauralSummariser` (`summary.py:129`) | 1 s frames, 500-880 Hz | Reduced to its mean in `ear.iacc`; **only for 2-ch masters**. It is a running NAP correlation on programme material, not ISO 3382 IACC_E (see section 2.4) |
| Momentary / short-term loudness | `loudness.Blocks` (`loudness.py:56`) | `z` = 400 ms blocks at **100 ms hop (10 Hz)**; `short_term(hop_s)` 3 s windows; `gated_series`; `lra` | Fully exposed. `arc_report` uses `short_term(0.5)`. Momentary loudness is `Blocks._db(z)` (no public method). Mono-sum K-weighting only: **no sub-bass band** |
| Audio grid features | `chem_model.features` (`:239-264`) | 0.25 s (4 Hz): `loud_db`, `centroid`, `onset_rate`, scalar `pulse` | In memory (`feats['u']`); the pools trace is returned by `chem_model.evaluate` and printed by `chem_report` |
| Pools P, A | `chem_model.pools.simulate` | 4 Hz Euler | Returned; printed by `chem_report` only |
| Source r(t), azimuth, elevation | `spatial_engine/trajectory.path(traj, az, el, dist, n, sr, score)` | PCHIP on a **64-sample** control grid | Computed inside the HOA render, not saved. **Derivable without rendering** from score + preset keyframes (`seconds()` resolves bars/sections), so dr/dt needs no audio |
| Doppler | `hoa.py:700` (`doppler_strength`) | per source, in the render | Applied, not recorded |
| T60 | `spatial_hrtf/room.eyring_rt60(geom)` (`room.py:254`); scene `rt60_s: "auto"` | static per room scene (changes at `room_changes`) | Deterministic from geometry; **no measured time-varying T60** |
| Near-field DVF | `presets.py:523` (`near_field`, `max_m` 1.0, head radius 0.0875 m) | render option | Not an elicitor |
| Section targets | Direction sheet `sections[].energy` (0-1), `role`, `hits_at`, `hits`, `expression.cues[].arousal`, `intent.emotions` -> `valence_arousal.json` coordinates. **Score** `plan.sections[]` already carries `energy`, `start_s`, `end_s`, often `dyn` (checked on 12 projects) | per section | Yes |
| Existing arc comparison | `affect.rows`: Spearman(measured arousal, sheet energy) over >= 3 sections, and valence sign vs intent words | per section | Rows only |
| `arc_report.py` | `helpers/arc_report.py` | integrated LUFS, LRA, crest, per-section mean/max short-term, "pressure share", quiet stretches | **Loudness only.** It reads `plan.sections` for `start_s`/`end_s` and ignores their `energy`, the brief, the sheet and every emotion signal. It never fails |
| `rca.py` | handlers keyed by row prefix (`a_dropout`, `a_roughness`, `a_section_energy`, ...) | per failing row | No emotion/chem handler |

Answer to the Phase 1 questions: the symbolic signals are computed per note / per window and **collapsed immediately** into row
strings; the NAP is a streaming intermediate; loudness frame series are fully available at 10 Hz; spatial r(t) is available
symbolically; IACC_E and T60 are not measurable from a finished master as defined.

---

## 2. Critique and risk

### 2.1 Parameter grounding (hidden magic numbers)

| Parameter | Grounding | Verdict |
|---|---|---|
| tau_attack 0.3-1.5 s, tau_decay 4-12 s | **Checked 2026-11-29** (`knowledgebase/sound-design/affect-dynamics-sources.md`): the skin-conductance impulse response is a Bateman function with tau1 0.75 s and tau2 2 s [read in source, Benedek & Kaernbach, citing Alexander 2005], with SCRs counted 1-3 s after the stimulus; continuous ratings lag the music by about 1-3 s [abstract only, Schubert 2004]. The 0.75 s attack fits; **4-12 s decay is not an electrodermal value** (the skin kernel decays in about 2 s) and no source read measures it | **[start]**. Attack is supported, decay is a modelling choice; label it so |
| Arousal weights on loudness flux, sub-bass, spectral flux, roughness | No source gives weights. Only a regression on annotated data can (DEAM, 2 Hz arousal; licence to verify) | **Hidden magic numbers.** Fit on DEAM held-out tracks, or fix to equal z-weights and say so |
| Hopf alpha, coupling, drive gain F | alpha < 0 gives a driven damped resonator, alpha > 0 a self-sustained oscillator [lit-memory: Large & Kolen 1994; Large, Herrera & Velasco 2015 on gradient-frequency networks; Nozaradan 2011 for neural beat/meter tagging]. alpha has no physiological value: it sets the bandwidth (Q) of each resonator | **Design choice disguised as physiology.** Fix it by a *tempo-tracking fixture* (a click train with a known step change must lock within N beats and lose lock when the pulse stops), never by an emotion label |
| Sub-bass "vestibular" energy | Vestibular/saccular sensitivity needs high SPL at low frequency [lit-memory: Todd & Cody 2000] | **Not measurable from a normalised master.** A -16 LUFS file has no absolute SPL. The repo has a calibration hook (`roughness.calib_spl_db`) but playback level stays unknown. Use as a *relative* low-end share (as `low_end` already does) and drop the "vestibular" claim |
| `Pi * eps` multiplicative form | Cheung et al. 2019 found liking peaks at high surprise / low uncertainty **or** low surprise / high uncertainty [lit, quoted in the plan doc]. A product of precision and error is monotone and gets that interaction backwards | Use an **interaction term with a saddle**, not Pi*eps. Free-energy language is framing, not an equation here |
| Relief term `-d/dt[tension + roughness] * PeakTension` | ITPRA contrastive valence is real [lit: Huron 2006] but no paper gives this formula | A hypothesis. Tier C. Test it against negative controls before it moves a row |
| Peripersonal threshold (near-field boost, approaching) | PPS about 1 m and looming bias [lit-memory: Canzoneri 2012; Neuhoff 2001] | Direction is supported; the threshold depends on HRTF fit. The repo's DVF `max_m` 1.0 is a render parameter, not an affect parameter |
| Awe from T60 / envelopment | ISO 3382-1 defines IACC_E and T60 [lit-memory]; a link to awe is thin | Tier C at best; do not build a row on it |
| Frisson from z-score spikes | Best published audio model: AUC 0.56-0.60 [lit, de Fleurian 2024, in the plan doc] | A spike detector reports "salient event", never "frisson" |

### 2.2 Edge cases the repo will hit

1. **IC measures self-repetition, not cultural expectation.** `expectation.py` has no long-term corpus ("the long-term model is
   empty unless the caller trains it"), so a looped groove scores near-zero IC forever and reads "flat" even when the loop is
   the point (dance, minimal, ostinato). A through-composed piece scores high. Gate the IC drive on the sheet's `focus`.
2. **Microtonal and non-12-TET music.** `viewpoints()` rounds the interval to an integer semitone and the degree to a pitch
   class, so maqam / Carnatic / Hindustani pitch (`c` cents) is quantised away. `indo_afro_sunrise` will under-read surprise.
3. **A line, not a texture.** `line_of` keeps the highest note per onset: a drone or texture piece has no line, so IC/H is empty
   (`_melody_lines` needs >= 8 pitched notes). Those pieces must be driven by audio-side signals only, and the row must say so.
4. **Rolling z-score on a near-flat series amplifies noise.** An ambient underscore's loudness varies by under 1 dB; z-scoring it
   manufactures "events". Floor the scale at a perceptual JND (loudness about 1 dB), not at the series' own std.
5. **`ear.mod_roughness` under-reads loud material** (hair-cell saturation; documented in `ear_rows.py`), so a roughness drive
   from the NAP is biased low exactly in the loud sections where the brief wants menace. The Plomp-Levelt `level_aware` model is
   the better driver for loud cues.
6. **Mixed time bases.** Symbolic IC is per note, Chew is per 2 bars, the ear summary is 1 Hz, loudness is 10 Hz, the pools are
   4 Hz. Every resample must be explicit and interpolating (no zero-order hold: it creates false edges).
7. **A limiter fakes an arrival** (plan section 8, loudness confound). Read arrivals from stems or pre-master where possible.
8. **Dataset bias.** DEAM and oChiM are Western, self-selected. Cultural pieces may read low for non-compositional reasons.
9. **KTH micro-timing.** The repo's timing is *generated* (`humanize_engine`, ground truth known; `humanize_report.py` already
   prints tempo-adjusted deviation). Re-estimating push/pull from audio only detects renderer offsets (SoundFont attack
   latency). Useful as a render check, not as an emotion driver.

### 2.3 Computational cost

Timed here with a throwaway numpy benchmark (single run, vectorised over oscillators, 120 s cue) **[measured]**:

| Piece | Config | Time |
|---|---|---|
| Hopf bank | 96 oscillators, 0.5-8 Hz log-spaced, 50 Hz control | 0.05 s |
| Hopf bank | 96 oscillators, 100 Hz | 0.10 s |
| Hopf bank | 96 oscillators, 200 Hz | 0.23 s |
| Asymmetric ANS integrator | 100 Hz, python loop | 0.005 s |
| Existing 7-pool kinetics | 4 Hz, 480 steps x 7 pools (`pools.simulate`) | milliseconds (not timed; same order as the ANS loop) |

The ODEs are free. The cost is in **feature extraction**, which is already paid: the ear model is documented at about 6 s per
minute of mono audio (`ear_rows.py:49`; **not re-timed here**), about 12 s for a 120 s cue, shared between `ear.*` and `chem.*`.
A Hopf driver from the ear model needs one new reduction inside `Summariser` (sum of NAP across channels, half-wave-rectified
derivative, decimated to 50 Hz; about 6000 floats per 120 s). Net added runtime: **under 1 s** on top of the existing pass; added
memory is negligible. Do not run it on stems (rca already loads 2-3 GB of them): master only. The 50 Hz minimum follows from
the highest oscillator (8 Hz) needing at least 4 samples per cycle, and from tau_attack 0.3 s; use the exact exponential
discretisation `z <- z*exp((alpha + i*w)*dt) + dt*(F - z|z|^2)` so it stays stable at any dt.

### 2.4 Determinism and cross-genre calibration

* **Determinism:** no randomness anywhere; Hopf initial state z = 0; float64; fixed resampling; preset hashed into the report
  (the repo's `stem_cache.code_hash` pattern). A golden-fixture test pins every output.
* **Quiet solo piece vs trailer:** never compare levels across pieces (already policy: per-piece percentile normalisation). Judge
  the **shape of A(t) and V(t) against the piece's own declaration**: the sheet's `sections[].energy` (also in `plan.sections`),
  `expression.cues[].arousal`, the intent words' valence coordinates, and `hits_at`. A drone declared flat passes by being flat
  (low variance *is* the target); a declared build fails only if A does not rise. Variance floors come from JND, not from the
  piece.
* **Comparison metrics that are level-invariant:** Spearman (as `emotion.arc_arousal` already does), normalised cross-correlation
  with lag, dynamic time warping for tempo-shifted sections, and event-aligned response (lag and amplitude of A after each
  declared hit).
* **IACC_E and T60 cannot be measured from programme material.** ISO 3382 defines them on an impulse response (early 0-80 ms,
  octave bands). From a master one can only run a running IACC (what `ear.iacc` does) and *read* T60 from the preset's room
  scene (Eyring from geometry). Treat envelopment and reverberance as **symbolic elicitors from presets**, with running IACC as a
  render check.
* **Calibration data does not exist yet.** Nothing in the repo is fitted to annotated data (every chem number is `[start]`). The
  three named projects have no rendered audio in this checkout, so cross-genre behaviour cannot be demonstrated until they are
  rendered. Plan M7/M8 (DEAM held-out, listening pilot) is still the only route to a promotable row.

### 2.5 Advisory vs hard gate

**Advisory only.** CHECKLIST.md section 6 and the plan (section 4.1) already forbid `chem.*` from failing a piece, and the
predictive evidence (AUC 0.56-0.60; recovery effect g = 0.15 n.s.) would not survive a FAIL. A new hard gate would also
violate rule 19 (a row must be satisfiable) in the cases where the sheet declares silence, a flat bed or a deliberate dissonance.

**Do not feed it back automatically into compose / humanize / mix.** `humanize` already consumes `expectation.note_z`, which is
symbolic and inside the composition loop. Audio-derived affect driving the mixer or the composer is a reward function: it
produces the riser-impact cliche the plan section 5 warns about (Goodhart), and creates a loop whose stability nobody has
analysed. The loop that is allowed is the existing human one: report -> a named lever -> one change -> re-render.

---

## 3. Minimal viable architecture

### 3.1 Layout (extend, do not fork)

```
scripts/chem_model/ans.py       A(t), V(t) on a 50 Hz grid, asymmetric leaky integrators (new)
scripts/chem_model/entrain.py   Hopf bank + phase-locking + groove-lock series (new)
scripts/chem_model/space.py     r(t), dr/dt, approach flag, scene T60, running IACC (new; symbolic from presets)
scripts/emotion_model.py        facade: evaluate(score, path, sheet, summary, gp) -> traces + trajectory metrics
references/data/presets/gate/chem/ans.json, entrain.json, space.json   every number with `why` and [start]/[lit] provenance
tests/test_emotion_model.py     fixtures and negative controls (section 3.5)
```

`emotion_model.evaluate` calls `chem_model.evaluate` for the pools and adds the three traces. No change to `quality_gate.py`
until a row is promoted. New rows, when added, go under the existing `emotion.*` namespace (`emotion.arc_arousal` and
`emotion.arc_valence` already live there, `affect.py`), registered in `rows.json` with default, range and `source`
(`tests/test_gate_thresholds_provenance.py`, `test_gate_literals.py` apply).

### 3.2 Inputs and rates

| Input | From | Native rate | Resampled to |
|---|---|---|---|
| Momentary loudness L | `loudness.Blocks._db(z)` | 10 Hz | 50 Hz (linear) for ANS |
| Loudness flux `max(0, dL/dt)` | derived | 10 Hz | 50 Hz |
| Low-end share (not SPL) | band energy of the master, 20-80 Hz over total, per-piece percentile | new, STFT hop 100 ms | 50 Hz |
| Spectral flux, centroid | `chem_model.features` | 4 Hz | 50 Hz |
| Roughness | `level_aware` model (loud cues) and `ear.roughness` | 0.5-1 Hz | 50 Hz |
| Onset envelope for Hopf | `Summariser` reduction (new) or `nc.onsets` flux | 50 Hz | native |
| IC, H, tension | `expectation`, `_spiral_series` | per note / 2 bars | linear on beats -> seconds via the tempo map |
| r(t) | `trajectory.path` on score + presets | 64-sample grid | 50 Hz |
| T60 | scene geometry via `room.eyring_rt60` | per room scene | step per `room_changes` section |
| Targets | sheet `energy`, `cues.arousal`, intent words, `hits_at` | per section | step |

Control rates: **ANS and Hopf at 50 Hz, pools and rows at 4 Hz** (decimate by block mean, not by dropping samples).

### 3.3 Equations (all coefficients `[start]` until section 4 step 3)

1. **Arousal (ANS):** `A' = (A* - A) / tau(t)`, `tau = tau_a if A* > A else tau_d`, with
   `A*(t) = sigma( sum_k w_k * zhat_k(t) )` over loudness flux, relative low-end share, spectral flux and roughness, where
   `zhat` = value minus the piece's median over `max(MAD, JND)` (JND floor, edge case 4). tau_a, tau_d: ranges in 2.1; start at
   the geometric means (0.67 s, 6.9 s).
2. **Valence:** `V(t) = mode(t) - clash(t) + r * Relief(t)`, `mode`/`clash` from `affect.mode_score`/`clash` on a sliding 6-8 s
   chroma window (today they exist per section only); `Relief = max(0, -d/dt[Tension + Roughness]) * PeakTension` with a
   decay, Tier C.
3. **Predictive drive:** `E(t) = f(IC, H)` as the Cheung saddle: high where (IC high, H low) or (IC low, H high), low in the
   diagonal. Replaces Pi*eps. Per-note values are binned to the grid with `expectation.by_bar` semantics.
4. **Entrainment (Hopf):** `dz_k/dt = z_k (alpha + i*w_k - |z_k|^2) + F(t)`, with `w_k` log-spaced 0.5-8 Hz (30-480 BPM). Outputs:
   `groove_lock(t) = max_k |z_k| / sum_k |z_k|` (single dominant pulse vs diffuse) and `pulse_loss` events where it collapses.
   This is a time-resolved replacement for the one `pulse` scalar. alpha, F gain: tempo-tracking fixture (2.1).
5. **Spatial elicitors (symbolic):** `approach(t) = max(0, -dr/dt)` per source, weighted by `1/r` inside the near-field range;
   `envelopment(t) = 1 - IACC_run(t)`; `T60(t)` from the section's room scene. All three only add terms to NE/CORT/DA_ant pools and
   to V; none drive a row alone.
6. **Trajectory metrics (these are the row candidates):** (a) rank/NCC of per-section mean A against sheet `energy`; (b) response of A
   to each declared hit (lag, rise, relief after); (c) novelty (Foote 2000 self-similarity) at 15-30 s, and the autocorrelation of A
   at that lag as a habituation index; (d) V excursion against the intent words' valence sign; (e) event density from
   z > threshold crossings, reported as "salient events", never "frisson".

### 3.4 How `arc_report.py` and `rca.py` use it

* **`arc_report.py --emotion`** (additive; default output unchanged): after the loudness table, print per section the sheet's
  `energy`, measured mean A, rank/NCC, peak A and its time against `hits_at`, V sign against the intent target, groove-lock share,
  and the habituation index. It already reads `plan.sections`, which carries `energy`, so the target is available without the
  sheet.
* **"Technically passing but emotionally flat" becomes five measurable flags** (each a FLAG line, never a FAIL):
  1. A(t) spread under the JND floor while the sheet's energy range is above 0.4 (the piece does not move);
  2. fewer than N salient events per minute and no response (lag, rise) after a declared hit;
  3. high A autocorrelation at 15-30 s with low novelty (it repeats; habituation);
  4. V never leaves the neutral band although the intent words imply a sign;
  5. groove-lock collapses in a section whose `role`/`focus` is a groove.
  A flag whose sheet declares the opposite (a drone declared flat; a silence declared) is reported as *matches declaration*, not a defect.
* **`rca.py`:** add `a_emotion(ctx, row, stem, detail)` (read-only, writes only `presets/gate/data/rca.*`). The cause classes map to
  the levers that already exist in `feedback.json`: flat velocities (`pattern.velocity_flat`, `shape.contrast`), a density map that
  never moves (`mastering.section_levels`, `plan.sections.energy`), a hit that is not a change (`chem.reward_arrival` lever),
  a harmonic pedal (`harmony_plan`, `realism.harmonic_motion`). Verdicts follow the existing scheme: `fault` (the notes or presets
  caused it), `mismatch` (the sheet declares it; a bounded relax with a measurement and, per rule 20, the user's yes), `unknown`.
* **Persist the traces** to `presets/gate/data/emotion.json` (the gate-artefact directory), so `rca`, `arc_report` and
  `listen.py` stop recomputing the ear pass, and so a regression is diffable between versions.

### 3.5 Tests and negative controls (the plan's own rule: a row that cannot fail is not a row)

Reuse the plan's C0 synthetic fixtures (8 x 24 s, one dimension each) and add:
* **time reversal:** an asymmetric integrator must give a different A(t) for a reversed build (attack != decay); if it does not,
  the asymmetry is not wired;
* **flat 60 s pad** must produce zero salient events and a `groove_lock` of None (not 1);
* **click train with a step tempo change** pins the Hopf lock time, then **stops** to pin `pulse_loss`;
* **shuffled sections** must lower the section-energy rank correlation;
* **step response** peaks then decays; **no pool negative**; **convergence** 50 Hz vs 100 Hz within a stated tolerance;
* **determinism:** two runs byte-identical; unknown preset key raises; every constant has `why`.

---

## 4. Recommended order of work

1. **No code first.** Run R2 (Phase 3.3) on every `[lit-memory]` item in section 2.1; write the verified ones into
   `knowledgebase/` with the standard header (`python tests/check_kb.py`), and add `lessons.py` entries only for mistakes made.
2. Persist the existing traces (`emotion.json`) and add `arc_report --emotion` using only what exists today: per-section A from
   `affect.arc`, loudness at 10 Hz, `plan.sections.energy`, `hits_at`. This is cheap and already answers "flat but passing".
3. Add `ans.py` (A, V at 50 Hz) with fixtures; then `entrain.py`; then `space.py` (symbolic only).
4. Render the three reference projects (and a minimal ambient cue) so cross-genre behaviour can be shown, and run the plan's M7
   (DEAM held-out) before any weight is described as anything but `[start]`.
5. Promote a row only through plan section 4.1 (held-out AUC/rho, shuffled-label control at chance, a profile reason that names the
   dataset). Never FAIL; never an optimisation target.

## 5. What was and was not checked

Checked: the files in section 1 (read in full or in the cited ranges), `chem_model/pools.py`, the preset `model.json`, the
direction-sheet template, plan sections of 12 project scores, and a throwaway cost benchmark (not committed, not the final code).
Not checked: the quality-gate doc in full, any rendered audio, the ear model's runtime on this machine, any
literature item marked [lit-memory], and anything about what a listener would feel.

## 6. Status of section 4, steps 1 and 2 (2026-11-29)

* **Step 1 (done, partly):** `knowledgebase/sound-design/affect-dynamics-sources.md` records what was read. Read in source: the SCR
  response function (Bateman, tau 0.75 s / 2 s, response window 1-3 s), the Large 2015 oscillator equation (alpha = 0 is the Hopf
  critical point; pulse 0.5-4 Hz), and the Foote checkerboard kernel. Abstract only: Schubert 2004, Nozaradan 2011, Canzoneri 2012,
  Neuhoff 2001, Large & Kolen 1994 (two pages returned a bot challenge, two hosts are not allowed here). **Corrections to this
  audit:** the 4-12 s decay constant is not an electrodermal value, and the "about 1 m" peripersonal boundary is unverified.
* **Step 2 (done):** `scripts/emotion_trace.py` persists the traces to `presets/gate/data/emotion.json` (written by `chem_rows`
  during the gate pass); `arc_report.py --emotion` reads them. Two deliberate differences from section 3.4: the habituation flag
  is the strongest self-correlation over 15-30 s (a loop's period rarely lands on one lag) and novelty is reported beside it, not
  required, because a periodic trace has periodic novelty; and `groove_lock` uses per-section pulse clarity, since the oscillator
  bank (step 3) does not exist yet.

* **Step 3 (done, 2026-11-29):** the 56 Hz onset edge, `chem_model/entrain.py` (a damped Hopf bank with a harmonic-sum tempo), `chem_model/space.py`
  (symbolic looming), the predictive-drive and relief elicitors, a time-resolved valence and the relative diagnostics are implemented. What was built, the deviations
  from section 3 and the measurements are in `docs/EMOTION-4-STAGE-AUDIT.md` section 7. One correction to the "5 flags" of section 3.4: the pinned set of six is unchanged and
  the new diagnostics live inside it. Steps 4-5 (render the reference projects, DEAM calibration) are still open.
