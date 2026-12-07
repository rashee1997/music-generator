# Four-stage auditory-to-limbic model: codebase audit and literature-verified design

Status: **analysis (sections 0-6) and its implementation (section 7).** The analysis changed no gate threshold, `rows.json` entry or test; the implementation adds elicitors, preset blocks and diagnostics inside `scripts/chem_model/` and `scripts/emotion_trace.py` and still adds no gate row. Date: 2026-11-29.
This extends `docs/EMOTION-MODEL-AUDIT.md` (same day, steps 1-2 done) and `docs/NEUROCHEMICAL-AFFECT-PLAN.md`; it does not replace them.

Tags: **[repo]** read in a file (`file:line`); **[measured]** counted or timed by code in this session;
**[lit-verified]** found by live search or fetch in this session (the depth read is stated: *full text*, *abstract/snippet* or
*secondary*); **[start]** an engineering starting value with no physiological measurement behind it.

## 0. What changes the brief (read first)

1. **A prior audit and half of the work already exist.** `docs/EMOTION-MODEL-AUDIT.md` covers about 60 % of this task, and
   `scripts/emotion_trace.py` is shipped: persisted traces, Foote novelty (`:302`), a habituation autocorrelation flag (`:429-453`),
   a section-emotion flag (`:491-507`). Run by `pipeline.py:922-928`. [repo] Remaining open: its section 4 steps 3-5 (the 50 Hz
   layers, a Hopf bank, symbolic space).
2. **Three premises in the task are wrong or inexact.** (a) The pool is `DA_con`, not `DA_cons` (`chem_model/config.py:21`).
   (b) There is no `kinetics.py`; the ODE is `chem_model/pools.py`. (c) **`d(ILD)/dt` is not a looming detector.** ILD is an
   azimuth cue; a source approaching dead ahead has ILD ~ 0 throughout. The cues that carry approach are the rate of rise of level
   in both ears, DRR and spectral change. In a finished master, a level rise from a looming source and one from a crescendo are
   indistinguishable (a confound this report keeps); only the symbolic path `dr/dt` from `spatial_engine/trajectory.py` separates them.
3. **`ear.mod_roughness` does not "compress loud climaxes" by design; it under-reads them as a side effect.** The hair cell
   saturates (`ear_model/model.py:157`, `v/(v+sat)`, `sat` 0.05) and an AGC compresses level (`:142-143`), so modulation depth falls as
   level rises. The repo says so (`ear_rows.py:13-14`). The level-aware Plomp-Levelt model (`naturalness_check.py:349-460`, `roughness.model`,
   `calib_spl_db`) is the one that rises with level.
4. **Environment limits this session.** `scipy` is not installed here, so `tests/` and the `chem_model` package (imports scipy via
   `measures.py:15`) were **not run**; measurements below load `pools.py` and `config.py` directly (`/tmp/.../scratchpad/measure.py`, throwaway,
   not committed). PubMed and `journals.plos.org` are blocked by the proxy. I once guessed a PMC id for Canzoneri 2012 and it was an
   unrelated oncology paper; nothing from it is used. The Cheung 2019 paper and the Canzoneri distance figure were therefore **not read** (see section 2).
5. `python scripts/lessons.py find` for `chem`, `ear` and `affect` returned "no lesson matches" [repo]. No mistake was fixed, so no lesson was added.

## 1. Four-stage codebase matrix [repo] unless marked

### Stage 1 - binaural ear

| Item | Status | Evidence |
|---|---|---|
| Cochlea, hair cell, adaptation, NAP | Built. Mono NAP at 2240 Hz x 48 ERB channels; adaptation fast 10 ms / slow 60 ms | `ear_model/model.py:47-167`, preset `ear/model.json` |
| Per-frame summary | **1 s frames**: excitation, depth, fatigue, roughness (30-150 Hz modulation depth, squared, excitation-weighted, channels above 200 Hz), salience, f0 | `summary.py:29-106` |
| High-SPL handling | Saturating `v/(v+sat)` + feed-forward AGC; roughness therefore under-reads loud material. No level calibration in the NAP | `model.py:142-143,157`; `ear_rows.py:13-14` |
| Level-aware roughness (Plomp-Levelt, partials) | Built, 1 s Hann frames hop 0.5 s, file loudness placed at `calib_spl_db`; legacy model still default | `naturalness_check.py:349-460` |
| IACC | **1 s frames**, 500-880 Hz, lag +-1 ms, only for 2-channel masters; reduced to one mean | `summary.py:109-149`; `ear_rows.py:152-170` |
| `d(ILD)/dt`, `d(DRR)/dt` | **Absent.** The only ILD is a two-point HRTF probe in `imm_cues` (`quality_gate.py:291-346`). DRR appears only as a static realism row that needs dry stems (`realism_report.py:32,224`) and a disabled preset key (`presets.py:344`) | grep of `scripts/` for `ild`, `drr`, `looming` |
| Symbolic `r(t)`, azimuth | Exists inside the HOA render path (`spatial_engine/trajectory.path`), not saved, derivable from score + preset | `EMOTION-MODEL-AUDIT.md` section 1 |

### Stage 2 - brainstem and subcortex (10-250 ms)

| Item | Status | Evidence |
|---|---|---|
| Onset detector | Spectral flux of `log1p(|S|*50)`, then **z-scored against the file's own flux**, peaks above 1.2 sigma, min 60 ms apart. The log is compressive with a fixed gain (an implicit fixed E0), but the threshold is relative to the piece, not to a Weber fraction or a JND | `naturalness_check.py:218-226` |
| `onset_rate` | Count of those peaks per 0.25 s, unnormalised | `chem_model/features.py:260-263` |
| Weber-normalised edge `dE/(E+E0)` | **Absent** | grep `weber` finds only a roughness mask citation (`naturalness_check.py:53`) |
| Rhythm | `pulse` = peak of the onset train's autocorrelation, lag 0.3-1.2 s, 20 ms bins, needs >= 4 onsets; halved outside the Witek BSI window; BSI is a scalar per piece | `features.py:267-283,421-427`; `pattern_audit.py:813,879` |
| Hopf / GrFNN bank | **Absent** (grep over `scripts/` finds only unrelated "resonator"/"oscillator" in `biome/`, `sound_fit.py`) | prior audit repeats this |
| Spectral-flux/centroid | Centroid per 0.25 s on the grid; flux only inside the onset detector | `features.py:256-263` |

### Stage 3 - auditory cortex predictive coding

| Item | Status | Evidence |
|---|---|---|
| IDyOM-style IC and H | PPM-C, three viewpoints, entropy-weighted mixing, **no long-term corpus** (so IC measures self-repetition); melodic line only; microtones rounded to semitones | `expectation.py:7-30,143,205,219` |
| How they enter the model | `uncertainty = norm01(H)`, `surprise = norm01(IC) * (1 - ungrounded_share)`; drive is a **weighted sum**: `R_i = sum_j w_ij u_j`. Weights: `DA_ant.uncertainty 0.5`, `DA_con.surprise 0.5`, `CORT.ungrounded 0.6`, `OXT.surprise -0.3`, `NE.surprise 0.8` | `features.py:409-419`; `pools.py:56-60`; `model.json` weights |
| Cheung uncertainty x surprise interaction | **Not implemented.** [measured] The weight table has no cross-term key; the drive is linear in each | `model.json`; `pools.py:58-60` |
| Timbral/spectral novelty (Foote) | Exists in `emotion_trace.novelty` (`:302`), on three z-scored 1 s features (arousal proxy, momentary loudness, onset rate), kernel half-width 8 s, taper 0.25/s; **reported for context only** and not in `chem_model`. No MFCC or chroma self-similarity | `emotion_trace.py:302-326,429-453`; preset `habituation` block |
| Tension | Chew spiral strain per 2 bars | `features.py:191-198` |

### Stage 4 - limbic and ANS pools

| Item | Value | Evidence |
|---|---|---|
| State | 7 pools, each phasic `P` and availability `A`: `DA_ant`, `DA_con`, `NE`, `CORT`, `OXT`, `END`, `PSNS` | `config.py:21`; `pools.py:42-77` |
| Equations | `dP/dt = R*A - Vmax*P/(Km+P) - k*P`; `dA/dt = (1-A)/tau_rec - k_des*P*A`; explicit Euler, `step_s` **0.25 s (4 Hz)**, `P` clipped to 0..vmax, `A` to 0..1 | `pools.py:72-75`; `model.json` |
| Constants `k, tau_rec_s, k_des, vmax, km` | DA_ant 0.15/8/0.6/1/0.4; DA_con 0.25/12/0.8/1/0.35; NE 0.08/20/0.2/1/0.5; CORT 0.002/600/0.02/1/0.6; OXT 0.004/300/0.05; END 0.01/120/0.1; PSNS 0.05/60/0.1 (all `[start]`) | `model.json` |
| Convergence | `pools.convergence()` compares step vs finer step | `pools.py:80-84` |
| `DA_ant` vs `DA_con` | Separate pools with different drivers (build/proximity/tension/uncertainty vs arrival/surprise/low_end/vocal) | `model.json` weights |
| Contrastive valence | **Absent.** Valence is one value per section, `mode - 1.0 * clash` (`CLASH_WEIGHT` is a starting value); `recovery` is the fall of the arousal proxy after its peak, feeding `PSNS`. No setup-to-payoff integral | `affect.py:33,60-114`; `features.py:375-381` |
| ANS time constants | `CORT/NE` constants are not electrodermal values; a 4 Hz grid cannot represent a 0.75 s attack faithfully | `affect-dynamics-sources.md` section 1 |
| `rca.py` | **No emotion/chem handler**; handlers are keyed by row prefix, unknown rows fall to `a_generic` | `rca.py:240-517` |

### Existing behaviours confirmed by measurement [measured] (numpy-only reproduction, not the test suite)

| Test | Result |
|---|---|
| Time-reversal of a 20 s ramp into `build, proximity, tension, density, roughness` | The pools are asymmetric: `DA_ant` peak 0.624 (forward) vs 1.000 (reversed input); max pointwise difference to the time-reversed trace 0.449 (`DA_ant`), 0.519 (`NE`), 0.843 (`CORT`) |
| Same arrival twice, 10 s apart | `DA_con` peaks 1.000 then **0.556**: depletion (`k_des`) works |
| 1-sample (0.25 s) impulse, 4 Hz vs 16 substeps | `DA_con` peak 0.600 vs 0.482: a 0.118 divergence, over the plan's 0.05 tolerance. The real `arrival` input is smoothed over 3 s (`features.py:369-373`), so this applies to any new fast input, not to existing ones |
| Flat drone (0.43 dB loudness range, 0.05 dB noise), the `build` arithmetic of `features.py:355-360` reproduced | z has std 1.00; `build` mean 0.35, **36 % of frames above 0.5**. The JND-free normalisation manufactures a build from a sub-JND ripple |

## 2. Literature grounding

Read depth: **FT** = full text read; **AB** = abstract or snippet only; **SEC** = only later papers citing it; **KB** = read in source in an earlier session and recorded in `knowledgebase/sound-design/affect-dynamics-sources.md` (not re-fetched now).

| Mechanism | Verified result (exact as read) | Depth | Repo use |
|---|---|---|---|
| Roughness band for alarm/scream | Arnal, Flinker, Kleinschmidt, Giraud & Poeppel (2015), *Curr. Biol.* 25(15):2051-2056, doi:10.1016/j.cub.2015.06.043: screams "cluster ... between ~30-150 Hz modulation rates". fMRI, **n = 16**, unpleasantness rated 1-5: unpleasant sounds raised responses in bilateral anterior amygdala and primary auditory cortex; reverse correlation: "the amygdala - but not auditory cortex - is specifically sensitive to temporal modulations in the roughness range"; cluster-corrected P < 0.05; **no effect size in the text read**. Behaviour: scream roughness vs fear rating r = 0.65, P = 1e-8 (11 participants); roughness vs reaction time r = -0.35, P = 0.005; natural vs synthetic 100 Hz-AM screams did not differ in localisation efficiency (P = 0.789; n = 21) | **FT** (via PMC4562283; the stimulus count is in the supplement, not read) | `summary.py` band `[30,150]` matches. The paper shows band sensitivity, not level dependence |
| Uncertainty x surprise and pleasure | Cheung, Harrison, Meyer, Pearce, Haynes & Koelsch (2019), *Curr. Biol.* 29(23):4084-4092, doi:10.1016/j.cub.2019.09.067: pleasure highest for an unexpected chord after a predictable setup (low uncertainty, high surprise) **or** an expected chord in an uncertain context (high uncertainty, low surprise); amygdala, hippocampus and auditory cortex reflect the interaction, nucleus accumbens only uncertainty; about 80,000 Billboard chords | **AB** (search summaries; coefficients, N and statistics **not read**; PubMed blocked) | Direction only. The functional form below is `[start]` |
| Predictability/uncertainty and pleasure | Gold, Pearce, Mas-Herrero, Dagher & Zatorre (2019), *J. Neurosci.* 39(47):9397-9409, doi:10.1523/JNEUROSCI.0428-19.2019 (PMC6867811): IDyOM; monophonic folk/Bach-style melodies. Study 1: 43 analysed, 55 stimuli, 1906 trials; "significant quadratic effects of IC and entropy on liking that outperformed linear effects" (IC linear beta -0.21, quadratic -0.09, both p < 0.001, R^2 26.3 %; entropy linear -0.09 p = 0.009, quadratic -0.06 p = 0.003). Interaction: F(1.71, 70.21) = 3.17, partial eta^2 = 0.07, **p = 0.06**, "suggested". Study 2: N = 27, 12 stimuli, no interaction tested. No fMRI | **FT for the first ~40 k characters; the statistics above come partly from a model summary of the remainder** | Says each of IC and entropy is **inverted-U** on its own, which a monotone additive weight contradicts; and that the interaction is marginal here, firm only in Cheung |
| Reward prediction error | Gold et al. (2019), *PNAS* 116(9):3310-3315: reward prediction errors correlated with nucleus accumbens activity (20 volunteers, per a university press release); author list not confirmed | **SEC/AB** | Already cited by the plan doc |
| Beat/meter oscillators | Large, Herrera & Velasco (2015), *Front. Syst. Neurosci.* 9:159, doi:10.3389/fnsys.2015.00159: canonical network, `alpha = 0` critical point, beta terms saturate amplitude, pulse about 0.5-4 Hz, subdivisions 4-8 Hz | **KB** (equation 2 read in PMC4658578); this session confirmed bibliographic data and "derived from the Hopf normal form" through a later paper | Bank band 0.5-8 Hz. Coupling terms and `alpha`, `beta`, `eps` values were not found: `[start]` |
| Neural beat/meter tagging | Nozaradan, Peretz, Missal & Mouraux (2011), *J. Neurosci.* 31(28):10234-10240, doi:10.1523/JNEUROSCI.0411-11.2011: SS-EPs at the beat frequency; imagining a binary or ternary meter adds a response at the meter frequency | **AB**. The "2.4 Hz" in my search query was recalled from memory and is **not verified**; no tagged frequency was read | A fixture idea only |
| Looming bias | Neuhoff (2001), *Ecol. Psychol.* 13(2):87-110: looming sounds judged closer and as arriving sooner than equivalent receding sounds. A later study challenges the adaptive-bias account in favour of a speed prior | **SEC** (the 2001 abstract was not found) | Asymmetry direction is `[start]`-grade support |
| Peripersonal boundary | Canzoneri, Magosso & Serino (2012), *PLoS ONE* 7(9):e44306: a moving sound speeded tactile reaction time on the hand only within a limited distance; stronger for approaching than receding sounds | **AB**. **No distance in cm was obtained**; "about 1 m" is unverified | No threshold distance may be written as `[lit]` |
| ANS kinetics | SCR latency, rise time, half-recovery are the standard parameters; Bateman impulse response tau1 0.75 s, tau2 2 s (Benedek & Kaernbach; Alexander 2005 as cited) | **KB** (PMC2904901, PMC2892750). Boucsein (2012, *Electrodermal Activity*) was **not read**. A lab handout (secondary, not Boucsein) gives typical latency <= 3 s, rise 1-3 s, half-recovery 2-10 s | The 4-12 s `tau` stays `[start]` |
| Rating lag | Schubert (2004), *Music Percept.* 21(4):561-585, doi:10.1525/mp.2004.21.4.561: 67 participants, four Romantic pieces, five coded features, models explained 33-73 % of variance; loudness dominated arousal; a later review says valence is predicted worse than arousal. The paper says the method identifies the lag; **the lag value was not found this session** (the KB's 1-3 s is from a secondary summary) | **AB** | Alignment window `[start]` |

Parameters with no empirical grounding (all `[start]`, each needs the stated fixture, section 4): Weber `E0` and the JND floors; looming weights;
the saddle's centre and gain; Hopf `alpha`, drive gain, and any coupling; the setup-to-payoff window and gain; surrogate percentile for habituation.

## 3. Extension blueprint (inside `scripts/chem_model/`, one model)

**One-verdict rule.** Every new signal is computed in `chem_model.evaluate` (one `rep`), persisted by the existing `emotion_trace.build/save`,
and read by `arc_report.py --emotion`, `listen.py` and `rca.py` from `presets/gate/data/emotion.json`. No second hook in `quality_gate.py`,
no second integrator, no row that can FAIL. Every number is a block with a `why` in a preset
(`references/data/presets/gate/chem/*.json`, `config.py` already rejects a number without one) and, if a gate row reads it, in `rows.json`
with a `source` (CHECKLIST.md rule 18). The control rate is 56 Hz, not 50 Hz: the NAP rate is 22400/10 = 2240 Hz [repo], and 2240/50 = 44.8 is not an
integer, whereas 2240/40 = 56 is.

### 3.1 Weber onset edge (stage 2)
- `Summariser` (`summary.py:41-61`) gains one reduction inside the existing stream (no second ear pass): the NAP summed over channels, block-mean
  decimated by 40 to 56 Hz, `E(t)`; edge `w(t) = max(0, dE) / (E + E0)`. `E0` is a preset value `ear/model.json summary.onset.e0` `[start]`, set from the
  middle-ear threshold the model already builds (`model.py:65-67`), never typed per piece.
- Output `onset_edge` (56 Hz) -> a new elicitor in `config.ELICITORS`; keep `nc.onsets` for `pulse` until the fixtures below show the order of results is the same.
- Scale invariance is the test: the same click train at -60 and -20 dBFS gives equal edge peaks (+-10 %); a 0.4 dB ripple on a drone gives edges under the preset JND, count 0.

### 3.2 Binaural and symbolic looming (stage 1)
- `BinauralSummariser`-style reduction at 56 Hz: band level per ear, `L(t)`, `R(t)`; report `level_rise = d(mean(L, R))/dt` (audio) and `ild(t) = L - R`
  separately. **Name the audio one `level_rise`, not looming**, because of the crescendo confound (section 0.2).
- New `chem_model/space.py`: `looming(t) = max(0, -dr/dt) / max(r, r0)` from `trajectory.path` on score + presets (symbolic, no render), `r0` a preset value.
  DRR comes from the space preset only (a master has no dry/wet separation, `realism_report.py:224`). Feeds `NE` and `DA_ant`; weights `[start]`.
- Retain nothing the render did not make: no IACC_E or T60 from programme material (prior audit section 2.4).

### 3.3 Cheung/Gold reward term (stage 3)
- New elicitor `predictive_drive` from per-bar `U = norm01(H)`, `S = norm01(IC) * (1 - ungrounded)`, both already built (`features.py:412-413`). Two candidate shapes in
  `chem/model.json`, chosen by fixtures, never by taste: saddle `E_s = 4 (S - s0)(u0 - U)` (positive at high S / low U and at low S / high U, as Cheung describes the
  corners) and inverted-U `E_u = 1 - ((S - s*)/w)^2` (Gold). `s0, u0, s*, w` are `[start]`. Replace the linear `surprise -> DA_con` weight with the chosen shape; keep
  `uncertainty -> DA_ant` (Cheung puts accumbens activity on uncertainty alone).
- Hard limits stated in the row text: IC/H come from one melodic line with **no long-term corpus** (a loop reads flat), Cheung used chords, Gold monophonic melodies, and
  microtonal music is quantised. When no line exists the term is `measured = False`, never 0.
- Timbral novelty: reuse `emotion_trace.novelty` (move the function into `chem_model/novelty.py`; `emotion_trace` imports it) on chroma + MFCC-like band features, kernel half-width
  in the preset (the task's 4-8 s echoic window is a `[start]`; the shipped 8 s half-width spans 16 s).

### 3.4 Entrainment bank (stage 2)
- New `chem_model/entrain.py`, 96 oscillators log-spaced 0.5-8 Hz, exact exponential step `z <- z e^{(alpha + i w) dt} + dt (F s - z|z|^2)`, drive = `onset_edge`.
  [measured] prototype on a 120->150 BPM click train (100 s, 56-equivalent loop at 50 Hz): **0.030 s** for 96 oscillators; zero drive gives max|z| = 0.0;
  the dominant oscillator moved to 2.49 Hz (149 BPM) **4 s after the 40 s step**; after the clicks stop at 80 s the amplitude halved by **85 s** (`alpha = -0.1`).
- **Two prototype findings the design must absorb.** (1) Before the step the dominant oscillator was **8.0 Hz**, the 4th harmonic of 2.0 Hz at the band edge, so "dominant
  oscillator" is not "tempo": a tempo read needs a harmonic-sum (comb) salience, and the fixture must include a pulse whose harmonic is not on the band edge. (2) The audit's
  `groove_lock = max|z| / sum|z|` was **0.06-0.11 throughout** (chance with 96 oscillators is 0.0104): it discriminates little; use the comb salience or a ratio of the
  best tempo to its octave neighbours instead.
- The prototype is a damped driven resonator bank, **not a GrFNN**: no coupling `c_ij`, `alpha < 0` rather than the critical `alpha = 0`. Calling it Large 2015 would be wrong.
  Replace `u['pulse']` (`features.py:426`) only after the tempo-step and pulse-loss fixtures pass, and feed the `groove_lock` flag per section
  (`emotion_trace.py:471-480` today uses per-section pulse clarity).

### 3.5 Contrastive valence (stage 4)
- `setup(t)` = leaky integral of rising `tension + roughness + uncertainty` (preset window `[start]`); at each declared or detected arrival,
  `relief = max(0, setup_before - setup_after_over_window) * arrival_strength`, a new elicitor into `PSNS` and `DA_con`. Tier C hypothesis (the plan doc cites Huron's ITPRA as a framework; the
  formula itself has no source).
- Time-resolved `V(t) = mode - clash` from `affect.mode_score/clash` (`affect.py:41-58`) over a sliding 6-8 s chroma window (today per section), reported with its weakness (audio valence).
- Order the build before the pool step; at 56 Hz the pool grid stays 4 Hz by block mean (not by dropping samples), and any 56 Hz input must be low-passed first (the 0.118 divergence above).

### 3.6 Relative diagnostics instead of hard thresholds (`arc_report.py --emotion`, `rca.py`)
| Today | Replacement | Why it is not a new magic number |
|---|---|---|
| `_z` by standard deviation (`features.py:45`, `emotion_trace.py:_z`) | `z = (x - median) / max(1.4826 MAD, JND_x)`, `JND_x` per feature in the preset: loudness (about 1 dB is the prior audit's figure, **unverified**), centroid in octaves, Weber fraction for edges | The floor is a sensory limit, the preset states it and its `why`; the flat-drone fixture proves it |
| Habituation: `max_autocorr 0.8` (`emotion_trace.json`) | Flag only if the best lag-15-30 s self-correlation exceeds the 95th percentile of the same statistic on **deterministic circular-shift surrogates** of the trace (no RNG; shifts outside the lag window) and novelty is below its own surrogate median | The ceiling is the piece's own null, not a constant; determinism preserved |
| Single-channel spikes | Cross-modal coherence: an event counts when >= 3 of {loudness, `onset_edge`, centroid, roughness, symbolic tension} rise together within 1-3 s (the 1-3 s lag is `[start]`) | Reports "salient event", never "frisson" |
| Spearman of section means vs `energy` (`affect.py:116-160`) | Plus the **shape correlation** of the 56 Hz `A(t)` against the piecewise arc from `emotion_arc.json` (arousal read from `valence_arousal.json`, never typed), normalised cross-correlation within a 0-3 s lag; DTW only if a tempo change is declared | Still advisory; the declaration decides, as in `emotion_trace` flags |
| `rca.py`: none | `a_emotion(ctx, row, stem, detail)`: reads `emotion.json`, maps `chem.*`/`emotion.*`/`section_emotion` rows to the existing levers in `feedback.json`, verdicts `fault`/`mismatch`/`unknown`; writes only `presets/gate/data/rca.*` | Rule 20 and 17d unchanged: a `mismatch` still needs the user's yes |

## 4. Negative controls and fixtures (a row that cannot fail is not a row)

| Fixture | Pins | Pass condition | Already true? |
|---|---|---|---|
| Time-reversed build (and reversed approach trajectory) | asymmetry of attack vs decay; `looming` approach > recede | forward and reversed traces differ by more than a stated margin; static `r` gives 0 | Pools: [measured] yes. Looming/Weber: new |
| Flat 60-120 s drone, 0.2-0.4 dB ripple | JND floor | `onset_edge` count 0, `build` mean < 0.05, zero salient events, `groove_lock = None`; **today** `build` mean 0.35 | [measured] fails today |
| Click train, step tempo 120 -> 150 BPM, then stop | Hopf lock time and `pulse_loss`; harmonic ambiguity | tempo read (comb) correct before and after, switch within N beats, loss within M s; N, M fixed after the first run | Prototype: switch 4 s, loss half-life 5 s, wrong 8 Hz dominance before the step |
| Same click train at -60 and -20 dBFS | Weber scale invariance | edge peaks within 10 % | New |
| Shuffled sections | section-energy and shape correlation | both fall versus the ordered piece | Spearman part exists |
| Setup then resolution vs resolution then setup vs setup with no release | contrastive valence | `relief` > 0 only for the first | New |
| Repeated identical arrival, 10 s apart | depletion | second `DA_con` peak under the first | [measured] 0.556 vs 1.0 |
| Loop (period inside 15-30 s) vs through-composed piece | habituation surrogate ceiling | loop flagged, through-composed not | The 0.8 limit exists; surrogate version new |
| Pool invariants | mass balance, convergence | no negative pool; 56 Hz block-mean vs 4 Hz agree within 0.05 on smooth inputs | Existing tests (not run here) |
| Determinism | two runs byte-identical; unknown preset key raises; each constant has `why` | | Existing pattern |

## 5. Phased order

1. **Source reading first (no code).** Obtain the full text of Cheung 2019 (coefficients, N), Canzoneri 2012 (cm figures), Nozaradan 2011 and Neuhoff 2001 on a machine that can reach them; write each into `affect-dynamics-sources.md`; `python tests/check_kb.py`.
2. **Fixtures and JND floor** (flat drone, scale invariance, time reversal) with the current `_z` as the failing baseline; install `scipy` in the project venv so the suite runs.
3. **Weber `onset_edge`** in `Summariser`; add the `ear/model.json` block with `why`; run the two scale/ripple fixtures.
4. **`entrain.py`** against the tempo-step/stop and harmonic-ambiguity fixtures; swap `pulse` only then.
5. **`predictive_drive`**: both shapes behind a preset switch; choose by fixtures; keep unmeasured states honest.
6. **`space.py`** (symbolic looming), then `relief` and time-resolved `V`.
7. **Relative diagnostics** in `emotion_trace` / `arc_report --emotion`; then `rca.a_emotion`.
8. **Calibration (plan M7/M8)**: DEAM held-out and a listening pilot are the only route to promote any row (plan section 4.1). Until then everything here is Tier C, advisory, never FAIL, and never a generator reward (AGENTS.md; plan section 5).

## 6. Not checked

Rendered audio, the ear model's runtime and level behaviour (no scipy, no master in this checkout), the whole test suite, Cheung 2019 coefficients, Canzoneri's distances,
Nozaradan's frequencies, Neuhoff's abstract, Boucsein 2012, Schubert's lag value, the Arnal supplement (stimulus count), the complete Gold 2019 statistics beyond the first part of the page, and anything about what a listener would feel.

## 7. What was implemented (2026-11-29)

Files: `scripts/ear_model/summary.py` (onset edge, drive), `scripts/chem_model/entrain.py` and `space.py` (new), `chem_model/features.py`, `config.py`,
`scripts/emotion_trace.py`, `scripts/rca.py`, `scripts/helpers/arc_report.py`, presets `ear/model.json`, `gate/chem/model.json`, `gate/chem/emotion_trace.json`;
tests `tests/test_chem_entrain.py` (25 controls) and additions to `tests/test_rca.py`. Not touched: `rows.json`, every `chem.*` row, `quality_gate.py`, the threshold snapshot.

| Blueprint item | Built as | Where it differs from section 3 |
|---|---|---|
| 3.1 Weber edge | `Summariser` also returns `drive` and `onset_edge` at **56 Hz** (40 NAP samples), `dE/(E+E0)`, `E0 = 0.75` = the summed NAP of a -50 dBFS tone [measured] | `nc.onsets` is kept for `pulse`; the edge feeds `onset_edge` (NE 0.3) and the bank |
| 3.2 looming | `space.looming`: symbolic `max(0,-dr/dt)/max(r,r0)` over moving, non-anchor tracks; None (unmeasured) with no mover. `audio.ild_db` is reported per hop | **`level_rise` was not added**: `build` already is the rate of rise of level. ILD stays a diagnostic. No DRR (a master has none) |
| 3.3 predictive drive | elicitor `predictive_drive`, preset switch `saddle` / `inverted_u` / `off` (default `saddle`) on `U = uncertainty`, `S = surprise`; `DA_con.surprise` weight set to 0.0, `DA_con.predictive_drive` 0.5, `uncertainty -> DA_ant` kept | Default shape is a choice (Cheung's form was read at abstract level only). Timbral novelty was **not** moved into `chem_model` |
| 3.4 entrainment | `entrain.py`: 96 damped Hopf resonators 0.5-8 Hz on the edge, exact exponential step, **harmonic-sum tempo**, `lock = 1 - median/max`, `pulse_loss`. Elicitor `groove_lock` (END 0.5) beside `pulse` | `alpha = -0.2`, `amp_floor = 0.04`. Not a GrFNN (no coupling, alpha not critical) |
| 3.5 contrastive valence | elicitor `relief` (PSNS 0.6, DA_con 0.4): leaky `setup` of tension/roughness/uncertainty, its fall at each arrival over the fall a full release gives; `features['valence_t']` (mode minus clash, 8 s window) is returned and persisted | `valence_t` is reported, not yet read by a flag |
| 3.6 relative diagnostics | JND-floored robust z (`_zj`) in the arousal proxy and a `build.min_span`; habituation ceiling = p95 of seeded block-shuffles held in [0.5, 0.8]; per-hit channel coherence (inside `hit_response`); bank lock per section (inside `groove_lock`); arc shape r against the median of reordered sections (inside `section_emotion`); `rca.py --emotion` with `a_emotion` | **The six flags are the same six**: a new flag would have broken the pinned set. The 0.8 limit stays as the cap, so no previously flagged trace is now excused |

### Measured on the implementation (this session)

| Control | Result |
|---|---|
| Same 80 ms click at -45, -35, -25, -15 dBFS | edge peak 0.956 / 0.977 / 0.986 / 0.991 (ratio 1.04); raw `dE` 16.3 -> 83.4 (5.1x) |
| Slow 0.4 dB and 6 dB ripples on a drone | edge max 0.0022 and 0.0043 (not onsets) |
| Click edges (unit) 120 BPM, then 150 BPM at 40 s, stop at 80 s | tempo 1.97 Hz then 2.49 Hz (followed within 3 s of the step); lock 0.87-0.89 (the old `max/sum` read 0.06-0.11); amplitude under the floor and `pulse_loss` from 87.0 s (7 s after the last click); flat pad: no tempo, lock 0 |
| Tone bursts through the ear model, 90 / 120 / 150 BPM | tempo 1.52 / 1.97 / 2.49 Hz, lock 0.81-0.89; 120 BPM plus white noise at 0.02 FS: 1.97 Hz, lock 0.68 |
| Weak clicks on a loud steady tone (the `test_emotion_trace` master) | amplitude 0.039, just under the floor: no pulse reported. A small relative change is small by the Weber form; it is not tuned away |
| Flat drone, 0.43 dB range | `build` mean **0.06** (was 0.35), share above 0.5 under 2 % (was 36 %) |
| Time reversal, repeat depletion | unchanged (pools are asymmetric; second arrival 0.556 of the first) |
| A set-up released at the hit vs one never released vs no set-up | relief > 0.1 only for the first |
| Reordered sections | arc shape r falls below the ordered piece; `section_emotion` names "no better than the median" |
| Cost on a 60 s master | ear pass 3.3 s (the same pass as before), chem layer 0.6 s |

Test status: `tests/` as a whole: 2576 passed, 48 skipped, **15 failed**. The same 15 fail on the untouched branch (checked by stashing the changes): every one needs a SoundFont and this container has none (`RuntimeError: No SoundFont found`).

### Still open (said, not hidden)

Cheung 2019 coefficients and N, Canzoneri's distances, Nozaradan's frequencies and Neuhoff's abstract are unread (hosts blocked), so `predictive_drive`'s shape,
`looming`'s `r0` and the pulse range are `[start]`. No DEAM or listening check exists; nothing here is promoted to a row (plan section 4.1), nothing can FAIL, and nothing was auditioned.
`valence_t` and `ild_db` are persisted but no flag reads them yet. The bank was checked on synthetic click and tone-burst material, not on a rendered piece (no master is in this checkout).
