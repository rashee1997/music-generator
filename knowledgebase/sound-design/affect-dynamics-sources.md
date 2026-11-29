---
id: affect-dynamics-sources
title: Time constants, beat oscillators, near-field and novelty - what was read, and what was not
domain: sound-design
status: partly-sourced
sources: [https://pmc.ncbi.nlm.nih.gov/articles/PMC4562283, https://pmc.ncbi.nlm.nih.gov/articles/PMC6867811, https://pmc.ncbi.nlm.nih.gov/articles/PMC2904901/, https://pmc.ncbi.nlm.nih.gov/articles/PMC2892750, https://pmc.ncbi.nlm.nih.gov/articles/PMC4658578, https://www.audiolabs-erlangen.de/resources/MIR/FMP/C4/C4S4_NoveltySegmentation.html, https://pmc.ncbi.nlm.nih.gov/articles/PMC6623069, https://pmc.ncbi.nlm.nih.gov/articles/PMC3460958]
used_by: [docs/EMOTION-4-STAGE-AUDIT.md, docs/EMOTION-MODEL-AUDIT.md, scripts/chem_model/entrain.py, scripts/chem_model/space.py, knowledgebase/sound-design/valence-arousal.md, scripts/helpers/arc_report.py]
updated: 2026-11-29
---

> **Not verified** in full. Each line carries its evidence: `read in source` = the text was downloaded and read at the cited
> URL on 2026-11-29; `abstract only` = seen in a search result snippet, the page itself was not read (the page refused an
> automated client, or the host is not allowed here); `starting value` = a modelling choice of this skill.
> Nothing below is a measurement of music-evoked arousal.

# What the literature check established

The audit in `docs/EMOTION-MODEL-AUDIT.md` (section 2.1) listed eight citations as `[lit-memory]`. This file records what the
re-read found. Where it contradicts the audit, the audit's line is corrected here and in the audit.

## 1. Skin-conductance response timing (Benedek & Kaernbach; Alexander et al. 2005 as cited there)

| Fact | Evidence |
|---|---|
| An SCR is characterised by latency (stimulus onset to SCR onset), rise time (onset to peak) and half-recovery time (peak to 50 % recovery of the amplitude) | read in source, PMC2904901 |
| SCRs arising 1-3 s to 1-5 s after stimulus onset, above 0.01-0.05 uS, are conventionally counted as elicited by the stimulus | read in source, PMC2904901 |
| A Bateman (biexponential) impulse response with tau1 = 0.75 s and tau2 = 2 s "was found to represent an adequate IRF" for deconvolving skin conductance; the same values are attributed to Alexander et al. (2005), "worked well for all data they analyzed" | read in source, PMC2892750 and PMC2904901 |
| The Bateman function has a steep onset and a slow recovery; tau1 sets the onset steepness, tau2 the recovery | read in source, PMC2904901 |
| SCR rise and recovery times vary between and within individuals | abstract only (search snippet of PMC2892750) |

Consequence for the model: the skin's own impulse response is a rise of about 0.75 s and a decay of about 2 s. The audit's
`tau_decay` of 4-12 s is **not** supported by it. It is longer than the skin response because it stands for the slower
build-up and clearance of a felt state, which no paper read here measures. Keep 4-12 s as `starting value`, never as
`electrodermal`. The 0.75 s attack is consistent with the audit's 0.3-1.5 s range.

The 2012 book (Boucsein, *Electrodermal Activity*, 2nd ed.) was not read; the numbers above come from the two methods papers that
cite earlier work by the same author.

## 2. Continuous-rating lag (Schubert 2004, *Music Perception* 21(4), 561-585)

| Fact | Evidence |
|---|---|
| 67 listeners rated four Romantic pieces continuously; loudness, tempo, melodic contour, texture and spectral centroid were coded as predictors; models explained 33-73 % of the variance of the rated emotion | abstract only |
| Responses followed the causal musical event by about 1-3 s; sudden loudness changes gave shorter lags (near zero to about 1 s) | abstract only (a secondary summary; one later review gives 0-3 s across the four stimuli) |

The lag is a property of a rating task, not of the autonomic state. It is a reason to allow a 1-3 s delay when aligning a
measured arousal trace with the sheet's declared hits, not a time constant for the integrator.

## 3. Gradient-frequency Hopf oscillator networks (Large, Herrera & Velasco 2015; Large & Kolen 1994; Nozaradan et al. 2011)

| Fact | Evidence |
|---|---|
| The canonical network is `tau_i dz_i/dt = z_i (alpha + i 2 pi + beta1 \|z_i\|^2 + eps beta2 \|z_i\|^4 + ...) + sum_j c_ij P(eps, z_j) A(eps, conj z_i) + b_i s(t)`, the natural frequency is `f_i = 1 / tau_i`, and `s(t)` is the external stimulus | read in source, PMC4658578 (equation 2; the equation is an image in the page, reproduced from its text rendering) |
| `alpha = 0` is the critical point: above it the oscillator oscillates spontaneously, below it the oscillation is damped, through an Andronov-Hopf bifurcation. The beta terms are nonlinear damping (they saturate the amplitude) | read in source, PMC4658578 |
| Sensory oscillators are tuned near a Hopf bifurcation; motor oscillators near a double limit cycle bifurcation | read in source, PMC4658578 |
| Pulse lies in roughly 0.5-4 Hz (citing London 2004); slower beat frequencies that group pulses lie below 2 Hz, and subdivisions lie in 4-8 Hz | read in source, PMC4658578 |
| The oscillators are tuned to log-spaced frequencies (Large, Almonte & Velasco 2010 introduced the network) | abstract only |
| Large & Kolen 1994, *Connection Science* 6(2-3), 177-208: nonlinearly coupled oscillators phase- and frequency-lock to components of rhythmic patterns | abstract only (a 1993 conference abstract by the same authors); the article was not read |
| Nozaradan, Peretz, Missal & Mouraux 2011, *J. Neurosci.* 31(28), 10234-10240: listeners imagined a binary or ternary meter on a beat; EEG showed steady-state evoked potentials at the beat frequency and at the imagined meter frequency | abstract only; the PMC page returned a bot challenge and was not retried |

Consequence for the model: the audit's bank (log-spaced 0.5-8 Hz, `-|z|^2` damping, `alpha` below 0, input is a stimulus
envelope) matches the published structure. The paper's coupling terms `c_ij` and the exact `alpha`, `beta`, `eps` values used in
its simulations were **not** found in the text read, so they are `starting value`. The text does not say which signal drives the
oscillators in the repo's terms (onset envelope vs rectified waveform); that choice is this skill's.

## 4. Peripersonal space and looming bias (Canzoneri et al. 2012; Neuhoff 2001)

| Fact | Evidence |
|---|---|
| Canzoneri, Magosso & Serino 2012, *PLoS ONE* 7(9): e44306: a moving sound speeded tactile reaction time on the hand only when it was perceived at a limited distance, and the effect was stronger for approaching than receding sounds; the critical distance was used to estimate the boundary of peripersonal space | abstract only; the PMC page returned a bot challenge and was not retried. No distance in centimetres was read, so the audit's "about 1 m" is **unverified** |
| Neuhoff 2001, *Ecological Psychology* 13(2), 87-110: looming sounds are perceived as changing more than equivalent receding sounds and as arriving sooner (an adaptive bias) | abstract only, through later papers that cite it; the original was not read. A recent study is reported to challenge the adaptive-bias account in favour of a speed prior |

Consequence: the direction (approach matters more than recession, and distance matters) is supported at abstract level. No
threshold distance may be written into a preset as `[lit]` until the 2012 paper's own figure is read.

## 5. Audio novelty (Foote, ICME 2000, pp. 452-455)

| Fact | Evidence |
|---|---|
| The method slides a small checkerboard-like kernel along the main diagonal of a self-similarity matrix; the correlation is a novelty function that peaks where the kernel meets a transition between two contrasting blocks | read in source (a teaching notebook that follows Foote), audiolabs-erlangen.de |
| Pipeline: audio features, a self-similarity matrix, the novelty function from the kernel, peak picking | read in source, same page |
| The kernel can be tapered with a radially symmetric Gaussian `phi(s, t) = exp(-eps^2 (s^2 + t^2))` multiplied point by point with the box kernel, to avoid edge effects | read in source, same page |
| A small kernel finds novelty on a short time scale; a larger kernel gives less time resolution and finds longer events | abstract only (a description of the original experiments) |

The original conference paper was not read; the page above attributes the approach to it and gives the citation.

## 6. Screams and the 30-150 Hz roughness window (Arnal et al. 2015)

| Fact | Evidence |
|---|---|
| *Current Biology* 25(15):2051-2056, doi:10.1016/j.cub.2015.06.043. Screams "cluster ... between ~30-150 Hz modulation rates", a window the paper calls roughness and finds little used by speech | read in source (PMC4562283, full text on 2026-11-29) |
| fMRI, 16 participants, sparse sampling, unpleasantness rated 1-5: unpleasant sounds raised responses in bilateral anterior amygdala and primary auditory cortex; "the amygdala - but not auditory cortex - is specifically sensitive to temporal modulations in the roughness range"; cluster-corrected P < 0.05; **no effect size in the text read** | read in source |
| Behaviour: roughness of screams vs fear rating r = 0.65, P = 1e-8 (11 participants); roughness vs reaction time r = -0.35, P = 0.005; fear ratings 20 participants (screams vs neutral P = 4e-9); 100 Hz-AM synthetic screams were localised as efficiently as natural ones (P = 0.789; n = 21) | read in source |
| The number of scream stimuli is in the supplement | not read |

Consequence: `ear_model`'s 30-150 Hz modulation band is the paper's window, and the paper supports band sensitivity of the amygdala. It says nothing about level, so the saturation of the hair cell in the model is not contradicted or supported by it.

## 7. Uncertainty, surprise and pleasure (Gold et al. 2019; Cheung et al. 2019)

| Fact | Evidence |
|---|---|
| Gold, Pearce, Mas-Herrero, Dagher & Zatorre, *J. Neurosci.* 39(47):9397-9409 (PMC6867811): IDyOM on monophonic melodies; Study 1 analysed 43 participants, 55 stimuli, 1906 trials; Study 2 27 participants, 12 stimuli. "Significant quadratic effects of IC and entropy on liking that outperformed linear effects" (IC linear beta -0.21, quadratic -0.09, p < 0.001; entropy linear -0.09 p = 0.009, quadratic -0.06 p = 0.003). The IC x entropy interaction: F(1.71, 70.21) = 3.17, partial eta^2 = 0.07, **p = 0.06**, "suggested". No fMRI | first part read in source; the statistics after about 40 k characters came through a model summary of the page |
| Cheung, Harrison, Meyer, Pearce, Haynes & Koelsch, *Curr. Biol.* 29(23):4084-4092, doi:10.1016/j.cub.2019.09.067: pleasure highest for low uncertainty with high surprise, or high uncertainty with low surprise; amygdala, hippocampus and auditory cortex reflect the interaction, the nucleus accumbens only uncertainty; about 80,000 Billboard chords | abstract only, through search summaries; the coefficients, N and statistics were **not read** (PubMed was not reachable) |

Consequence: a purely linear weight on surprise contradicts both papers (each variable is an inverted U in Gold; the interaction is the finding in Cheung). The repo's `predictive_drive` carries both shapes behind a switch (`saddle`, `inverted_u`) because Cheung's functional form is not known here. Both used a corpus-trained expectation model; `expectation.py` has none.

## 8. What the searches did not return (2026-11-29)

Canzoneri et al. 2012: no distance in cm (the abstract says a limited distance and approaching > receding). Neuhoff 2001: only papers that cite it (looming sounds judged closer and arriving sooner; one later study challenges the adaptive-bias account for a speed prior). Nozaradan et al. 2011: the abstract states SS-EPs at the beat frequency and an added response at the imagined meter frequency; no frequency was read (a "2.4 Hz" recalled from memory is unverified). Schubert 2004: 67 listeners, four Romantic pieces, five features, 33-73 % of variance, loudness dominant for arousal, valence predicted worse; the lag value itself was not found. Boucsein 2012: not read.

# What this changes in the repo

* `docs/EMOTION-MODEL-AUDIT.md` section 2.1: the SCR row now says the response kernel is 0.75 s / 2 s and that 4-12 s is not an
  electrodermal value.
* The kernel size of a novelty measure over 15-30 s windows (`L`) is a `starting value`; the sources give the shape, not a size.
* `chem_model/entrain.py` (a damped Hopf bank, `alpha < 0`, no coupling) uses the structure of section 3, not the paper's network; `predictive_drive` and `looming` use sections 7 and 4 as direction only.
* Do not describe `emotion` rows as "vestibular", "frisson" or "peripersonal" until the sources behind each have been read in full.
