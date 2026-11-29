---
id: affect-dynamics-sources
title: Time constants, beat oscillators, near-field and novelty - what was read, and what was not
domain: sound-design
status: partly-sourced
sources: [https://pmc.ncbi.nlm.nih.gov/articles/PMC2904901/, https://pmc.ncbi.nlm.nih.gov/articles/PMC2892750, https://pmc.ncbi.nlm.nih.gov/articles/PMC4658578, https://www.audiolabs-erlangen.de/resources/MIR/FMP/C4/C4S4_NoveltySegmentation.html, https://pmc.ncbi.nlm.nih.gov/articles/PMC6623069, https://pmc.ncbi.nlm.nih.gov/articles/PMC3460958]
used_by: [docs/EMOTION-MODEL-AUDIT.md, knowledgebase/sound-design/valence-arousal.md, scripts/helpers/arc_report.py]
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

# What this changes in the repo

* `docs/EMOTION-MODEL-AUDIT.md` section 2.1: the SCR row now says the response kernel is 0.75 s / 2 s and that 4-12 s is not an
  electrodermal value.
* The kernel size of a novelty measure over 15-30 s windows (`L`) is a `starting value`; the sources give the shape, not a size.
* Do not describe `emotion` rows as "vestibular", "frisson" or "peripersonal" until the sources behind each have been read in full.
