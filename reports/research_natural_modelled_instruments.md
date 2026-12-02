# Research: what makes a modelled instrument sound recorded, and how multi-microphone capture differs

Scope: judge the SIMULATED microphone array (`scripts/instrument_engine/mic_array.py`, `performance.json` `mic_array`), the
two-channel `stereo_room` (`scripts/mix_engine/placement.py`), the string-course waveguide
(`scripts/sound_model.py: waveguide_course`) and `references/data/presets/strike/strike_response.json` against the literature.
Nothing was rendered, tested or edited except this file.

## 0. Limits of this research (read first)

- **Every page fetch failed.** `users.aalto.fi`, `www.dpamicrophones.com`, `research.chalmers.se`, `www.soundonsound.com` and
  `www.arxiv.org` did not resolve in this session (outside the allowed network domains). No paper or article was opened in full.
  Every literature value below comes from the **WebSearch result summaries** of the URL named in the row. Treat each as
  secondary. To fix this, the session's network settings would need to allow those hosts; then re-run section 1 against the
  Pätynen and Lokki PDF and the DPA proximity article.
- Numbers marked **derived** were computed here from a standard acoustic formula (script run in the scratchpad: Bessel piston,
  pressure-gradient microphone, Sabine critical distance). The formulas are textbook (Kinsler et al., Eargle, Kuttruff) but those
  books were not opened this session. They are `Confidence: medium` at best.
- Where a search found nothing, the row says **No measurement found**.
- Hearing was not tested. No claim below is about taste.

## 1. Instrument radiation directivity

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Measured data set exists: 14 orchestral instruments + soprano, played in an orchestral setting, 22 microphones, octave and 1/3-octave bands | the tabulated data is what could replace our rule; it was not read | Pätynen & Lokki, "Directivities of Symphony Orchestra Instruments", Acta Acustica united with Acustica 96(1):138-167, 2010, DOI 10.3813/AAA.918265. https://users.aalto.fi/~ktlokki/Publs/patynen_aaua_2010.pdf (search summary only; fetch failed). Group page: https://research.cs.aalto.fi/acoustics/virtual-acoustics/research/acoustic-measurement-and-analysis/77-directivity-of-instruments.html | high that it exists, none on values |
| Directivities "differ considerably, particularly for brass" | qualitative | same, via search summary | medium |
| Violin: pattern varies rapidly with direction and frequency above ~1 kHz | "from one semitone to the next" above ~2 kHz | Weinreich, "Directional tone color", JASA 101, 1997. https://knutsacoustics.com/files/weinreich,-g.-directional-tone-color-jasa-1997.pdf (search summary) | medium |
| Violin level in one direction relative to another above ~1 kHz | spans about +25 dB to -25 dB between directions; the variation "tends to abate above about 4 kHz" | ASA 131st meeting press summary of Weinreich's talk, https://acoustics.org/pressroom/httpdocs/131st/lay12.html (search summary). The summary is not a single front/back figure | medium-low |
| Trumpet: uniform at low frequency, narrows at about 1 kHz and above; Meyer reports secondary lobes from about 2 kHz whose number grows with frequency | qualitative, no dB | DAGA 2021 paper https://pub.dega-akustik.de/DAGA_2021/data/articles/000303.pdf (search summary); Bellows et al. (BYU) found the trumpet highly directional to nearly 4 kHz, https://physics.byu.edu/docs/publication/12065 | medium |
| Muted trumpet: directivity changes mainly above 1 kHz | qualitative | Avila et al., cited in the same DAGA result | low-medium |
| Tone-specific vs averaged directivity changes room parameters (C80, LF80, EDT) and listeners hear it; loudness is perceived most, then reverberance, then clarity | no dB figures retrieved | Otondo & Rindel, "The influence of the directivity of musical instruments in a room", Acta Acustica 90(6):1178-1184, 2004. https://orbit.dtu.dk/en/publications/the-influence-of-the-directivity-of-musical-instruments-in-a-room/ (search summary) | medium |
| In reverberant conditions listeners can tell tone-dependent from averaged directivity (oboe, violin, trumpet) | qualitative | follow-up study named in the same search; title not retrieved | low |
| Mean dB drop of the highs at stated angles, per instrument | **No measurement found** in any retrieved summary | Meyer, *Acoustics and the Performance of Music* (Springer) holds the tables; book not opened | n/a |
| Flute directivity | **No measurement found** | | n/a |
| Baseline physics, a circular radiator of radius a: -6 dB at k a sin(theta) = 2.215, so f(-6 dB) = 121 / (a sin theta) Hz (c = 343 m/s); small-angle fall = -1.086 (k a sin theta)^2 dB | e.g. a = 0.06 m (trumpet bell scale): 4.0 kHz at 30 deg, 2.0 kHz at 90 deg; a = 0.10 m: 2.4 kHz at 30 deg, 1.2 kHz at 90 deg; a = 0.20 m: 1.2 kHz at 30 deg | **derived** from the Rayleigh piston, 2 J1(x)/x | medium for the shape, low for the radii (a body is not a baffled piston) |

### Critique of the shipped rule

`fc = directivity_hz / (1 + off_axis_rolloff * |sin az|)`, 2nd-order low-pass, defaults 12 kHz and 1.5.

| Mic | az | fc | Loss at 2 / 4 / 8 kHz (computed, 2nd-order Butterworth stand-in for `dsp.slope_filter`) |
|---|---|---|---|
| close | -12 | 9.1 kHz | 0.0 / -0.1 / -1.8 dB |
| stage | 28 | 7.0 kHz | 0.0 / -0.4 / -4.5 dB |
| room | -50 | 5.6 kHz | -0.1 / -0.9 / -7.9 dB |

- The literature puts the change at **1-4 kHz** (narrowing from about 1 kHz, lobing from about 2 kHz, abating above about 4 kHz). The
  rule does almost nothing in that range and acts at 5-12 kHz, where the lobing has already averaged out. It is the wrong band.
- It is a smooth, note-independent filter. Measured violin and trumpet patterns are lobed and change per note (Weinreich: from
  semitone to semitone above about 2 kHz). The tone-dependent colour is the thing a recording has and a fixed low-pass cannot give.
  Otondo and Rindel found this difference audible in a room.
- `az` is used for three jobs (pan, directivity angle, delay geometry) and has no elevation. A violinist's top plate points up and a
  bell points forward: one azimuth is not an instrument's axis.
- Not a defect: a far mic really is darker, mostly from air absorption (already in, ISO 9613) and from the lobing average.

## 2. Proximity effect

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Omni capsules: no proximity effect | 0 dB | search summaries of Wikipedia "Proximity effect (audio)" https://en.wikipedia.org/wiki/Proximity_effect_(audio) and Neumann https://www.neumann.com/en-be/knowledge-base/neumann-im-homestudio/homestudio-academy/what-is-the-proximity-effect | high |
| Cardioid has about half the effect of a figure-8 (pressure and gradient parts equal) | factor 1/2 in the gradient term | DPA Mic University, https://www.dpamicrophones.com/mic-university/source-dependent-proximity-effect-in-microphones (search summary) | high |
| Figure-8, point source, 5 cm, 100 Hz | more than +20 dB | same DPA page (search summary) | medium-high; my formula gives +20.8 dB, consistent |
| Typical real boost | "up to 16 dB, usually below 100 Hz" | Wikipedia (flagged "citation needed" there) | low |
| Cardioid on-axis point source: boost = 10 log10(1 + 1/(4 (k r)^2)); 3 dB corner at f = 27.3 / r Hz | see table below | **derived** (gradient capsule, spherical wave) | medium |
| Figure-8: 10 log10(1 + 1/(k r)^2) | 0.35 m: +5.4 dB at 100 Hz, +12.1 dB at 40 Hz | **derived** | medium |

Cardioid boost in dB (derived), by distance and frequency:

| r (m) | 40 Hz | 60 Hz | 100 Hz | 150 Hz | 250 Hz | 500 Hz | 3 dB corner |
|---|---|---|---|---|---|---|---|
| 0.05 | 22.7 | 19.2 | 14.9 | 11.5 | 7.6 | 3.4 | 546 Hz |
| 0.10 | 16.8 | 13.4 | 9.3 | 6.3 | 3.4 | 1.1 | 273 Hz |
| 0.20 | 11.0 | 7.9 | 4.6 | 2.6 | 1.1 | 0.3 | 136 Hz |
| 0.35 | 6.8 | 4.3 | 2.1 | 1.0 | 0.4 | 0.1 | 78 Hz |
| 0.60 | 3.6 | 2.0 | 0.8 | 0.4 | 0.1 | 0.0 | 46 Hz |
| 1.00 | 1.7 | 0.8 | 0.3 | 0.1 | 0.1 | 0.0 | 27 Hz |
| 1.80 | 0.6 | 0.3 | 0.1 | 0.0 | 0.0 | 0.0 | 15 Hz |

Caveats: the point-source model fails for a source as large as a cello (body about 0.5 m) at 0.35 m; real near-field boost is lower
and instrument-dependent (Sound on Sound notes real sources fall off more slowly than 6 dB per doubling and that the effect depends
on the source; https://www.soundonsound.com/techniques/proximity-effect, search summary). **No measurement found** of proximity boost
for a bowed or blown instrument.

### Critique

- `proximity_db` is a flat shelf, 2.5 dB at <= 150 Hz (one-pole, so -3 dB at 150 Hz) for the close mic at 0.35 m. For a cardioid at that
  distance the derived curve is +6.8 / +4.3 / +2.1 / +1.0 dB at 40 / 60 / 100 / 150 Hz and its corner is **78 Hz, not 150 Hz**. The
  shelf is about 1.5 dB too loud at 100-250 Hz and 2-4 dB too weak at 40-60 Hz. The right shape is a 6 dB/oct rise below ~27 / r Hz.
- The block has no capsule type. With an omni close mic (a common choice for solo strings, see section 3) the value should be 0.
- The gate `r < ref * 1.5` is arbitrary but harmless (the effect is under 0.2 dB beyond 1 m above 100 Hz).

## 3. Multi-microphone setups

| Setup | Geometry / level | Source | Confidence |
|---|---|---|---|
| Close mic on solo bowed strings | about 30-60 cm (1-2 ft); closer gets "boxy and shrill" and more bow noise | Reverb.com guide https://reverb.com/news/how-to-mic-violin-viola-and-cello-at-home-or-in-the-studio ; a Sound on Sound cello session used about 2 ft (https://www.soundonsound.com/sound-advice/q-how-should-mike-violin) (search summaries) | low-medium (practitioner) |
| Spaced omni stereo pair on a solo instrument | about 30 cm spacing, preferred by one engineer; omni or ribbon over cardioid for solo violin | same Reverb.com summary | low |
| Room / far mic distance for a solo instrument | **No measurement found**; "placed by ear, depends on the room" | | n/a |
| ORTF | two cardioids, 110 deg between them, 17 cm apart (SOS) / about 7 in (Indiana U.) | https://www.soundonsound.com/techniques/stereo-microphone-techniques-explained-part-2 ; https://cmtext.indiana.edu/studio/chapter2_mics5.php (search summaries) | medium |
| Decca tree | 3 omnis; back-pair spacing seen from 0.6 to 1.2 m, centre mic forward | https://en.wikipedia.org/wiki/Decca_tree (search summary) | medium |
| Outer omnis blended with ORTF | usually 8-10 dB below the ORTF pair | Sound on Sound, via search summary of the stereo techniques series | low-medium |
| Spot mics in a spaced setup | mixed at lower level because they add timing differences | same | low-medium |
| Spaced arrays and mono sum | comb filtering; "the greater the number of combined microphones, the worse the effect"; tree is milder because its spacing is small; cannot be removed entirely | Sound on Sound spaced-array pages, Tape Op https://tapeop.com/interviews/46/microphones-decca-tree-technique (search summaries) | medium |
| Comb arithmetic: two copies, delay tau = dr / 343, amplitude ratio g: first notch at 1/(2 tau), notch spacing 1/tau, peak +20 log10(1+g), notch 20 log10(1-g) | see below | **derived** | high (pure signal arithmetic) |

Comb ripple of the shipped array when summed (derived from its numbers: close 0.35 m at 0 dB, stage 1.8 m +7 dB trim, room 4.5 m
+12 dB trim, `align: false`): stage mic arrives 4.2 ms after close at -7.2 dB, giving notches at 118, 355, ... Hz and a ripple of
+3.1 / -5.0 dB; room mic arrives 12.1 ms after close at -10.2 dB, notch spacing 83 Hz, ripple +2.3 / -3.2 dB. The room mic's comb
is inaudible as colour (dense, shallow), but the stage-versus-close comb sits in the low-mid range where it thins the body of the
note.

### Critique

- Summing unaligned near and mid mics is what engineers avoid: they delay the close/spot mic to the main pair so the direct sounds
  align (the spot is a reinforcement, not a second arrival). The code only offers one global `align` switch (all or none), so a
  user chooses between a comb on the close/stage pair and losing the room mic's natural lateness.
- The pan stage (`_balance`) is a coincident amplitude pan on a stereo sum of a mono-ised input. That keeps the sum mono-safe but
  means no mic carries an inter-channel time or level cue of its own: the array has no stereo pair at all, only three panned point
  captures. A real ORTF/spaced pair gives decorrelated left/right; here the L/R decorrelation comes only from the early-reflection
  generator.

## 4. Why sample and model synthesis sounds robotic

| Factor | Finding | Source | Confidence |
|---|---|---|---|
| Identical repeats ("machine gun") | audible when the same sample repeats; practitioners use 4-8 variants per layer, never the same twice in a row, and an odd count (5, 7) so the cycle does not align with bars; a fixed cycle is "not much better than" no round robin | Future Music via PressReader https://www.pressreader.com/australia/future-music-9629/20160114/283841507414196 ; MusicRadar https://musicradar.com/tuition/tech/how-to-avoid-the-machine-gun-effect-using-round-robin-sampling-632302 ; KVR threads (search summaries) | low (practitioner, no listening test) |
| Excess variation | string libraries can be "too obvious in timing and timbre" | KVR https://www.kvraudio.com/forum/viewtopic.php?p=5360528 | low |
| Minimum variation listeners notice | **No measurement found** (no listening test on round robin or velocity jitter was retrieved) | | n/a |
| Inharmonicity audibility | thresholds measured at several f0; up to 50 partials matter for low piano bass tones (Rocchesso and Scalcon 1999); a high-order allpass is needed in a waveguide to make it | Järveläinen, Välimäki, Karjalainen; https://core.ac.uk/download/357253971.pdf (search summary) | medium |
| Longitudinal components in fortissimo piano tones tested in formal listening | exist; findings not retrieved | Bank & Lehtonen, 2010, listed on https://www.aalto.fi/en/department-of-signal-processing-and-acoustics/perception-of-musical-instrument-sounds | low |
| Sympathetic string vibration | modelled; **listening test not yet done** by the authors (planned) | Tan, Kohlrausch, Hornikx preprint (title not retrieved, found via the same search) | low |
| Pitch rise on hard strike (tension modulation) | the law the repo uses | Bank & Sujbert, JASA 117(4), 2005; Legge & Fletcher, JASA 76(1), 1984 (cited in `strike_response.json`; not re-checked here) | medium |
| Melody-lead asynchrony in solo piano | melody note often precedes other voices by 20-50 ms | a piano-performance paper listed in the JND search (title not retrieved) | low |
| Asynchrony detection | harder for complex piano tones than for steady tones; **no single threshold in ms retrieved** | Perception of string quartet synchronization, https://pmc.ncbi.nlm.nih.gov/articles/PMC4196478 (search summary) | low-medium |
| Velocity: 32 steps suffice for piano | a quantisation guideline, not a perceptual threshold | piano-learning paper from the same search | low |
| Physics of the string course (strike-position comb, per-string detune and drift, mallet roll, velocity-dependent brightness and pitch droop) | present in `waveguide_course` and matches what the literature says a physical model needs | repo code read; Bank/Välimäki/Smith papers recalled from memory, **not opened** | medium |

What `waveguide_course` already does well: strike position comb, unison detune with random drift per string, staggered mallet
roll, velocity-dependent brightness, droop and a little more inharmonicity at high velocity. Each note is a fresh draw from `rng`, so
no two hits are identical (a model has no round-robin limit of N samples).

What it does **not** have, ranked by how much a recording has it (all absence-of-feature statements are from reading the code, not
from a listening test):

1. Per-note, per-direction spectral lobing (section 1).
2. A noise floor and mechanical noise: bow, breath, key, pedal, finger, string-return clunk, release noise. No retrieved source gave
   level numbers (**No measurement found**).
3. A release tail with its own timbre: a damper or finger stopping the string is not a pure fade.
4. Sympathetic resonance among open strings or a soundboard. The only retrieved research says the perceptual test is pending, so it
   is a physical-correctness feature, not a proven audibility win.
5. Two-stage decay and beating from coupled polarisations (known piano physics, Weinreich 1977, JASA 62; recalled, not opened).
6. Correlated, not independent, per-note variation: a real player's level and timing drift slowly (1/f), already in `humanize_engine`
   for the note stream, but not applied to the model's own per-note timbre parameters.

## 5. Early reflections, DRR and critical distance

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Critical distance (distance at which direct = reverberant energy) | D_c = 0.057 sqrt(Q V / RT60) (V in m3, RT60 in s, Q = directivity factor) | Wikipedia "Critical distance" https://en.wikipedia.org/wiki/Critical_distance ; Arup Strutt help http://strutt.arup.com/help/Electroacoustics/DCritical.htm (search summaries). One site wrote it with floor area instead of volume; the volume form is the standard one | high |
| Direct falls 6 dB per doubling of distance, the reverberant level is roughly constant in the room, so DRR(r) = 20 log10(D_c / r) dB | at D_c = 0.9 m (V 100 m3, RT60 0.4 s, Q 1): +8.2 dB at 0.35 m, -6.0 dB at 1.8 m, -14.0 dB at 4.5 m; at D_c = 5.7 m (V 20 000 m3, RT60 2 s): +24.2, +10.0, +2.1 dB | **derived** from the two rows above | medium (diffuse-field assumption; a source with directivity Q raises D_c) |
| Early/late split | the early/late boundary for music is taken as 80 ms (C80) | Barron-based table via https://www.ioa.org.uk/system/files/proceedings/m_barron_objective_assessment_of_concert_hall_acoustics.pdf (search summary) | medium |
| Recommended concert-hall clarity | -2 <= C80 <= +2 dB (mid-frequency); lateral energy fraction 0.1 <= LF <= 0.35 | same Barron-based table | medium |
| Early lateral reflections widen apparent source width; late lateral energy gives envelopment | qualitative | same | medium |
| First-reflection delay (20-80 ms window) and dB below direct | **No measurement found** in retrieved results | | n/a |
| Small-studio RT60 / first-reflection numbers | **No measurement found** | | n/a |

### Critique of the shipped room levels

`room_db` is "early reflections level re the close mic's direct sound", and `gain_db` multiplies both direct and room. For the
default array that puts the reflections at close -30, stage -16 + 7 = -9, room -11 + 12 = +1 dB re the close mic's direct sound. A
physical reverberant field is the same absolute level at every mic position (it does not depend on where the mic stands), so before
the trims all three `room_db` values should be equal. They differ by 14 and 19 dB, which makes the far mics progressively wetter than
the direct-to-reverberant law allows. Equivalent DRR before trim in the code (direct falls 1/r from 0.35 m): stage +1.8 dB, room mic
-11.2 dB. For a 20 000 m3 hall the law gives about +10 dB at 1.8 m and +2 dB at 4.5 m for the whole reverb (early reflections are
only part of it), so the code is roughly 8 dB (stage) and 13 dB (room mic) too wet for a hall, and about right at 4.5 m but 8 dB too
dry at 1.8 m for a 100 m3 studio. The honest reading: the defaults fit one small-room case, not the `space: hall` they name. The
preset notes say the values are starting values; this is where they should be replaced by a formula from the space preset.

### Critique of `stereo_room` (placement.py)

- `micro_itd` is well founded: the far channel is delayed by up to `itd_max_ms` (at most 0.24 ms in the docstring) and only below
  `itd_crossover_hz`, which avoids comb above the duplex-theory crossover. The 0.24 ms ceiling is below the roughly 0.66 ms head
  maximum, consistent with a deliberately speaker-safe cue. No change recommended (confidence medium; the 0.66 ms head figure is from
  memory, not opened).
- The reflection gain `10^(level_db/20) * clip(dist/ref_d, 0.5, 2)^distance_exp` caps the room-to-direct change at 6 dB (exp 1) or
  12 dB (exp 2) however far the source is, while the DRR law gives 6 dB per doubling and keeps going. Fine for a mix aid. The
  reflections are the same dry mono source delayed on both channels: no 1/r, no air loss, no directivity. For a wide array the
  decorrelation between left and right early reflections matters for width (Barron table: early lateral energy sets apparent source
  width), so check that `synthesize_early_reflections` returns different left and right taps (not read here).

## Decisions taken from this research

All are recommendations; nothing was changed. Ordered by expected audible impact (my judgement, not measured).

### A. mic_array defaults

1. **Per-mic time alignment of the close mic to the main mic.** Add a per-mic `align_to` (or `delay_ms`) so the close mic is delayed to
   the stage mic's arrival, and leave the room mic late. Source: spot mics are delayed to the main pair in practice and a spaced
   array's comb is the known mono hazard (Sound on Sound spaced-array pages, Tape Op); the ripple arithmetic is derived above
   (+3.1 / -5.0 dB at 118 Hz-spaced notches). Expected effect: the close and stage mics stop thinning the 100-1000 Hz body; mono fold
   of an unaligned array gets cleaner. Confidence: medium.
2. **Replace the proximity shelf by the gradient law with a capsule key.** `capsule: omni|cardioid|figure8`, boost
   `10 log10(1 + 1/(c_p (k r)^2))` with `c_p` = 4 (cardioid), 1 (figure-8), none for omni; corner 27.3 / r Hz. For the close mic at 0.35 m
   that is +2.1 dB at 100 Hz, +1.0 dB at 150, +4.3 at 60, +6.8 at 40, against the current flat 2.5 dB at <= 150. Source: DPA (half of
   figure-8, >20 dB at 5 cm/100 Hz) plus the derived formula. Expected effect: a tighter low end, no 100-250 Hz bulge, a real choice of
   an omni close mic. Confidence: medium.
3. **Move the directivity rule into 1-4 kHz and make it note-dependent.** Replace the 5-12 kHz low-pass by (a) a mean off-axis
   loss that is zero below 1 kHz and follows `-1.086 (k a sin(theta))^2` dB clipped at a floor (start -12 dB, a starting value, not a
   measurement), with a family radius `a` (starting values 0.06 m for a bell, 0.10 m for a violin-sized body, 0.20 m for a cello-sized
   body), and (b) a fixed-per-(pitch, mic) random lobing curve of a few dB standard deviation (start 6 dB, starting value, bounded by
   the +/-25 dB extremes in Weinreich) between 1.5 and 4 kHz, tapering above 4 kHz. Source: Weinreich 1997 and the ASA summary; DAGA 2021
   (trumpet); Pätynen and Lokki (table of values to replace both starting numbers; read it first); Otondo and Rindel (tone-specific
   directivity audible in a room). Expected effect: far and side mics change timbre per note instead of just sounding duller, which
   removes the "same colour, quieter" tell. Confidence: medium for the band, low for the numbers.
4. **Derive `room_db` from the space.** One reverb level for all mics, `20 log10(reference_m / D_c)` plus an early-reflection share
   (start 1/3, a starting value), where `D_c = 0.057 sqrt(Q V / RT60)` from the space preset's volume and RT60. Then let `gain_db` act as
   a fader on the direct sound only, or keep it but note that the reverb level moves with it. Hall (D_c about 5.7 m): about -24 dB at
   0.35 m; small studio (D_c about 0.9 m): about -8 dB. Expected effect: far mics stop being 8-13 dB wetter than the DRR law, so the room
   changes character with the space instead of with the mic list. Confidence: medium.
5. **Default distances.** Close 0.35 m is inside the 30-60 cm practitioner range (keep). A stage mic at 1.8 m and a room mic at 4.5 m
   are plausible; no source gave solo-instrument room-mic distances, so keep them and make them a function of D_c (stage near
   D_c / 3, room near D_c) rather than a constant, as the DRR formula implies. Expected effect: a "room" mic that is actually in the
   reverberant field in a hall and not in a studio. Confidence: low.
6. **Leave the 1/r direct law and ISO 9613 air absorption as they are.** Both are physics, not starting values.
7. Validation ranges: `proximity_db` cap 9 stays enough for a cardioid at >= 0.2 m above 60 Hz (7.9 dB) but not for 5 cm (19 dB at
   60 Hz); only widen it if closer mics are wanted.

### B. placement `stereo_room`

1. Keep `micro_itd` as is.
2. Check that the left and right early-reflection taps are decorrelated (different delays per side) before raising `level_db`; early
   lateral energy drives apparent source width (Barron table). If they are identical, give the two sides different tap times.
3. Consider adding the DRR law for the reflection gain beyond `clip(.., 0.5, 2)` only if a part sits much farther than the reference
   (the current cap is a safe, deliberate limit; no source argues against it).

### C. Naturalness features worth adding next (ranked)

1. Per-note, per-mic spectral lobing (item A3). Source: Weinreich; Otondo and Rindel. Audible: timbre shifts note to note on a far mic.
2. A close-mic noise layer per family (bow rosin noise, breath, key and pedal noise, finger noise) at a level taken from a
   measurement of one recording, because no level was found in the literature. Source: recordist practice (Reverb.com: close
   mic picks up "a disproportionate amount of mechanical bow noise"). Audible: the "dead silent between notes" tell goes away.
3. A release tail with its own timbre (damper thump, finger lift, breath-out) as a short layer of the same model, since
   the model has no key-off sample (`AGENTS.md` rule, performance features). Audible: notes end like a player ending them.
4. Non-cyclic variation: keep every note a fresh `rng` draw; never a fixed round of N variants (practitioner sources: a predictable
   cycle is not much better than none). Already true for `waveguide_course`; keep it for any future take system.
5. Slowly drifting (1/f) per-note timbre parameters (strike position, detune, brightness) shared across a phrase, so variation is
   correlated like a player's, not white. Source: the repo's own `humanize_engine` approach; a retrieved listening test on this: **No
   measurement found**.
6. Sympathetic resonance and two-stage decay: physically right, perceptually unproven in the retrieved sources (authors' test
   pending). Lowest priority until measured.

## Open items (need network access to confirm)

- Read the Pätynen and Lokki tables and replace the starting numbers in A3 with the measured band-wise off-axis levels per instrument.
- Read the DPA article for a measured cardioid curve and compare it with the derived table.
- Find a listening test on round-robin repetition and velocity-timbre variation; none was found.
- Find first-reflection delay and level for a small studio and a hall (Beranek, Barron); none was retrieved.
