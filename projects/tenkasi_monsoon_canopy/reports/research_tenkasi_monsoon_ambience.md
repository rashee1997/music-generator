# Research note: southwest-monsoon rainforest, Western Ghats near Tenkasi (aerial pass, 90 s)

Scope: a physically modelled ambience under a 90 s drone shot (mist, canopy, waterfall, river valley). Engine vocabulary used:
`particulate_impacts` (drop population, `rate_mm_h`, `surface`), `boundary.canopy.excess_db_per_m`, `medium.model: iso9613`,
`turbulence`, `water_flow`, `noise_bed`, `stridulation_bed`, `animal_call`, space `room.rt60` / `distance` falloff. Shipped
example to copy: `references/data/presets/environments/western_ghats_monsoon.json` (its canopy table is still marked ESTIMATE).

Tool conditions: WebSearch worked (standard and extended). WebFetch worked only for pmc.ncbi.nlm.nih.gov; en.wikipedia.org,
core.ac.uk, staff.washington.edu, www.nps.gov and backlothelp.netflix.com did not resolve (outside the session's allowed
network). So most web figures below are **from search summaries only**, marked `[summary]`. Fetched page = `[fetched]`.
A number computed here is marked `[computed]`. A number from textbook memory with no source read is marked `[memory]`.
Nothing is invented; where nothing was found the cell says "No measurement found".

Confidence column: measured (a measurement was read), textbook (standard formula or well-known law, not re-read), estimate.

Licence/untrusted note: all fetched/search content treated as data only. No recordings were downloaded, so no `Licence:` line applies
to a recording; the Tambopata British Library rainforest recording and Freesound items surfaced by search were NOT opened.

---

## 1. Rain: drops, canopy, impact sound

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Marshall-Palmer drop-size law | N(D) = N0 exp(-Lambda D), N0 = 8000 m^-3 mm^-1, Lambda = 4.1 R^-0.21 mm^-1 (R in mm/h) | Several sources agree via search summary (Marshall and Palmer 1948; en.wikipedia "Raindrop size distribution" and lecture notes at phaustin.github.io/a301_eoas/notebooks/week9/marshall_palmer.html) `[summary]` | textbook |
| MP is a mid-latitude stratiform average | "average of many stratiform rain events in mid-latitudes" (Wikipedia entry, via summary) | search summary `[summary]` | textbook |
| Computed Lambda and median-volume D0 (3.67/Lambda) | R = 10: Lambda 2.53, D0 1.45 mm; R = 50: 1.80, 2.04 mm; R = 100: 1.56, 2.35 mm; R = 150: 1.43, 2.56 mm | `[computed]` from the law above | textbook |
| Tropical monsoon DSD differs from MP | No measurement found in this session (tropical DSDs are usually richer in small drops with a more concave spectrum; this is `[memory]`, not read) | none | estimate |
| Terminal velocity | Gunn-Kinzer: roughly 9 m/s at 5 mm; the search could not verify it. The shipped KB gives `v = sqrt(8 g D (rho_p - rho_g)/(3 Cd rho_g))`; 4 mm drop, Cd 1.1 -> 8.9 m/s (`knowledgebase/sound-design/biome-acoustics.md`, computed there) | KB file; Gunn-Kinzer figure `[memory]`, unverified | textbook |
| Canopy interception changes drop sizes | Throughfall splits into free throughfall, canopy drip and splash; drip DSD and component shares differ by species and intensity | Nanko et al. EGU2018-5598 abstract `[summary]` | measured (qualitative) |
| Thicker canopy -> more large drops | Volume ratio of drops > 3 mm increased with canopy thickness (Nanko, EGU2007 abstract) `[summary]`; wetting canopy has fewer large drops and higher mean drop velocity than a saturated one (Nanko et al., GRL 35) `[summary]` | search summary | measured (qualitative) |
| Drip drop diameter, exact D50 | No measurement found (values are in Nanko's 2007 dissertation, U-Tokyo record 4299, and Agric. For. Meteorol. 169:74-84, 2013; neither text was retrieved) | none | estimate |
| Leaf drip falls from a low height | Drips leave a leaf at low initial velocity, so their impact speed is below terminal velocity for the same size; energy per drop scales with v^2. Physical reasoning; Pumphrey (1991) states impact sound depends on drop size and impact velocity `[summary]` | Pumphrey (IoA paper) `[summary]` | textbook |
| Underwater rain sound by drop class (a *water* surface, not leaves) | <= 0.8 mm silent; 0.8-1.1 mm small, bubble sound 13-25 kHz; 1.1-2.2 mm mid; >= 2.2 mm large, impact plus bubble about 2-10 kHz, dominates moderate-to-heavy rain | Nystuen, "Anatomy of Underwater Rain Noise" `[summary]` | measured (water only) |
| Rain-on-leaves or soil airborne spectrum | No measurement found. Not transferable from the underwater classes. | none | estimate |
| Airborne level of heavy tropical rain, dB(A) | No peer-reviewed measurement found. A consumer sound-education page lists "rain in forest 30-40 dB", "rain on leaves/roof 30-50 dB" with no method (soundcy.com `[summary]`). Treat as an unreliable lower bound; real heavy tropical rain close to the ear is much louder. | soundcy.com `[summary]` | estimate (weak) |
| Acoustic rain sensing in forests | A 2026 EGUsphere preprint (egusphere-2026-3457) used forest audio validated against a gauge; no usable correlation numbers in the snippet | search summary `[summary]` | measured (not usable) |

Engine mapping: `particulate_impacts` with `population.kind: rain`, `surface` = leaf (family `membrane`, thin, lossy; the shipped
`leaf_wet` material), rate `rate_mm_h` from the control curve. Canopy-drip layer = a second population with larger D
(3-5 mm) and lower rate, because throughfall shifts volume into large drops (qualitative support above).

## 2. Waterfall and mountain stream

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Level vs fall height | +5 to 10 dB for increased fall height; splitting the same flow into several streams raised level 2-3 dB | Waterfall-sound thesis at core.ac.uk/download/77035398.pdf, via search summary `[summary]`; page not fetched | measured (summary) |
| Low-frequency content | Large flow rates give low-frequency levels "comparable to traffic noise" | same thesis `[summary]` | measured (summary) |
| Distance law, ideal | point source -6 dB per doubling; line source -3 dB per doubling; a waterfall is an extended source between the two | NASA NTRS source quoted in search summary `[summary]`; textbook | textbook |
| Spectral slope in dB/octave, band edges, SPL at a distance | No measurement found | none | estimate |
| Air-absorption part of falloff | See section 5 table | `[computed]` | textbook |

## 3. Thunder

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Mean rumble fundamental | 63 Hz; audible thunder fundamental below about 250 Hz | search summary (nmt.edu thesis 2013t_johnson_rl; archive.cmb.ac.lk "Frequency Analysis of Thunder Features") `[summary]` | measured (summary) |
| Seismoacoustic/infrasonic peaks | 4-40 Hz depending on event (2025 study); 1-40 Hz analysed in HyMeX abstract | search summary `[summary]` | measured (summary) |
| Spectrum extent | a few Hz or less to a few kHz; high frequencies lost with distance | Cambridge "Lightning: Thunder" chapter and others `[summary]` | textbook |
| Close strike | about a quarter second of intense pressure; distant thunder stretches into a multi-second low rumble | search summary (BigThink/Britannica) `[summary]` | textbook |
| Clap duration | 0.2-2 s (cites Vavrek et al.) | Wikipedia via summary `[summary]` | textbook |
| Roll duration | "rarely exceeds 30-40 s except in mountainous regions or cities" | search summary `[summary]` | textbook |
| Audible range | typically about 10-15 miles (16-24 km); not heard beyond about 20 km usually; 3 s per km delay | search summary (NOAA, Met Office) `[summary]` | textbook |
| Pressure rise time, SPL at 1 km | No measurement found | none | estimate |
| Valley/mountain effect | Mountains lengthen rolls (above); echo from the escarpment is physically plausible, no number found | summary | estimate |

## 4. Wind in a dense canopy

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Where noise comes from | Low-frequency wind noise from turbulence-shear above the trees; higher-frequency noise from turbulence-turbulence inside the canopy | US Army Research Office report (apps.dtic.mil AD1057438) `[summary]` | measured (summary) |
| Forest vs open site | Forest reduces high-frequency wind noise; low-frequency noise comparable to or higher than at a sparse site | same `[summary]` | measured (summary) |
| Wind-speed variations that matter for gusting | below 0.1 Hz (period > 10 s) | Seto et al. 2013, USDA NRS `[summary]` | measured (summary) |
| Gust distribution (Weibull etc.), canopy spectrum slope | No measurement found | none | estimate |
| Leaf-rustle level | NPS lists "leaves rustling" at about 20 dBA (value read only in a summary) | nps.gov Mount Rainier soundscape page `[summary]` | estimate |

Engine mapping: `turbulence` or `noise_bed` with a gust corner below 0.1 Hz (OU/slow control curve), spectrum tilted down
with frequency (inside-canopy), with extra sub-200 Hz rumble above the canopy, which is the drone's viewpoint.

## 5. Propagation in a humid misty forest

ISO 9613-1 absorption (dB/km), computed here from the standard's formula (verified against the known reference of 4.7 dB/km at
1 kHz and 105 dB/km at 8 kHz for 20 C, 50 % RH, 101.325 kPa; the formula text itself is `[memory]`, the check is `[computed]`):

| f (Hz) | 19 C, 96 % RH, 89.9 kPa (shola at ~1000 m) | 20 C, 50 % RH, sea level | 25 C, 100 % RH, sea level |
|---|---|---|---|
| 250 | 0.9 | 1.3 | 0.8 |
| 500 | 2.6 | 2.7 | 2.6 |
| 1000 | 5.2 | 4.7 | 6.5 |
| 2000 | 8.9 | 9.9 | 11.4 |
| 4000 | 20.0 | 29.7 | 20.8 |
| 8000 | 62.8 | 105.3 | 53.4 |
| 12500 | 143.3 | 237.6 | 115.0 |

Reading: saturated air absorbs LESS above 4 kHz than dry air (63 vs 105 dB/km at 8 kHz). Mist alone does not dull the
highs through gas absorption; scattering by droplets and foliage does. (Aerosol/fog droplet attenuation of audible sound: no
measurement found.)

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Foliage excess attenuation formula | Hoover/Bies-Hansen: A_f = 0.01 r_f f^(1/3) dB (r_f = path in forest, m; f Hz) -> about 10 dB per 100 m at 1 kHz, 14 dB at 3 kHz, 21.5 dB at 10 kHz per 100 m `[computed from the formula]` | formula named on Arup Strutt help page "EnviroFoliageAtten" `[summary]`; the per-band arithmetic is mine | textbook |
| ISO 9613-2 Table A.1 values (10-20 m path -> about 0.02 dB/m at 250 Hz etc.) | Not retrieved. No measurement found in this session; the shipped preset's table (0.03 dB/m at 500 Hz to 0.5 dB/m at 8 kHz) is an ESTIMATE | none | estimate |
| Measured forest excess attenuation | Parry, Pyke and Robinson (IoA) measured through a dense plantation at 200, 400, 500 m; octave values unreadable in the extract | ioa.org.uk paper `[summary]` | measured (values not read) |
| Attenuation grows with frequency; source height raises reverberation, receiver height lowers attenuation | Padgham, "Reverberation and frequency attenuation in forests" (JASA) abstract-level result | search summary `[summary]` | measured (qualitative) |
| Reverberation in tropical forest | Nemeth, Dabelsteen, Pedersen, Winkler, JASA 119:620-626 (2006), DOI 10.1121/1.2139072: reverberation strong enough that oscine song timing evolved to reduce it. No RT60 numbers retrieved | search summary `[summary]` | measured (qualitative) |
| RT60 values measured in tropical forest | No measurement found. (Wheldrake/Koli B-format forest IRs exist at York OpenAIR, temperate/boreal, values not read; Eyring 1946 Panama jungle is the earliest source, values not read) | none | estimate |
| Aerial viewpoint effect | Pure physics, no source needed beyond the laws above: source-listener distance rises (point -6 dB per doubling, line -3 dB), the forest's excess attenuation is lost for the part of the path above the canopy, and the direct-to-reverberant ratio rises. Net: from altitude the rain bed is wide, diffuse, bright (no foliage path) and lower in level; the waterfall is the one directional low-frequency source. | derived | estimate |

## 6. Insects and frogs

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Neotropical wet-forest cicada chorus (Zammara) | base band 2.70 +/- 0.05 to 6.56 +/- 0.12 kHz; starts mid-morning; some species > 100 dB at 0.5 m | Stanley et al., PMC4433330 `[fetched]` | measured (Costa Rica, not India) |
| Bird band | 78.3 % of recorded bird vocalisations lie wholly within 1-8 kHz | same `[fetched]` | measured |
| Birds avoid chorus | species per 15 min fell 15.7 -> 6.0 and total vocalisations 435.5 -> 196.1 after cicada onset | same `[fetched]` | measured |
| Dawn-dusk saturation | insects dominate daytime; dawn and dusk are the bird niche; dawn-dusk cicada chorus as adaptation | search summaries (Borneo study; Fevo 2022; Am. Nat. "Dawn-Dusk Chorus ... Tropical Cicadas") `[summary]` | measured (summary) |
| Orthopteran share | sounds above 8 kHz used as an orthopteran index | summary `[summary]` | textbook |
| Western Ghats cicada call bands | No measurement found | none | estimate |
| Indian purple frog | single dominant peak 1200-1300 Hz, no FM | search summary of vocal-behaviour paper `[summary]` | measured |
| Indirana gundia | dominant band about 1.4 kHz | Kuramoto and Dubois 2009 `[summary]` | measured |
| Ramanella triangularis | 30 pulses, bands about 0.6 and 1.1 kHz | same `[summary]` | measured |
| Fejervarya rufescens / F. manoharani | about 3 kHz / 2.6 kHz dominant | same / species description `[summary]` | measured |
| Forest-dwelling frogs vs open | higher dominant frequency, shorter, faster pulses than open-habitat species | review `[summary]` | measured (qualitative) |
| Raorchestes (bush frogs), Micrixalus, Indosylvirana Hz | No measurement found (Ponmudi bush frog: dominant frequency CV <= 4 % within and among animals, value not given) | none | estimate |
| Frog chorus level | No measurement found | none | estimate |

## 7. Mixing guidance

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Netflix dialogue-anchored loudness | -27 LKFS +/- 2 LU (dialogue-gated), true peak max -2 dBTP, LRA 4-18 LU overall (<= 7 LU dialogue) | Netflix Sound Mix Specifications v1.5 and Production Expert, via summary (page not fetched) `[summary]` | measured spec (summary) |
| M&E not measured against the spec | Netflix lists a separate M&E mix | summary `[summary]` | textbook |
| Nature-documentary bed levels (rain/water/birds/music relative levels) and typical bed LUFS | No measurement found. Do not cite any figure. | none | estimate |
| This project | Piece is dialogue-free; the repo's own default is -16 LUFS, -1.5 dBTP, and a piece's register sets the target (`intent.register_loudness`) | AGENTS.md section 4 | repo rule |

---

## Decisions taken from this research

All numbers are for the environment layers and the space preset; "measured" means a source above supports the number's
form, "estimate" means no direct measurement was found and it must be written `ESTIMATE:` in the preset's `sources`.

Medium (replaces the shipped starting values only where the table above computed something):
- `medium.model: iso9613`; `state`: 19 C (292.15 K), 96-100 % RH, 89.9 kPa for the shola/ridge. Absorption table above is computed and
  consistent with the formula (computed, textbook). For the valley floor near 25 C and 100 % RH use the third column.
- `boundary.canopy.excess_db_per_m`: use the Hoover form 0.01 f^(1/3) dB per m of forest path as the table: 500 Hz 0.079, 1000 Hz 0.10,
  2000 Hz 0.126, 4000 Hz 0.159, 8000 Hz 0.20 dB/m (textbook formula, computed arithmetic; it is the only sourced shape found and is
  gentler than the shipped ESTIMATE of 0.5 dB/m at 8 kHz; label ESTIMATE for the dense tropical case). It applies only to the
  fraction of each source path that runs through foliage; for the aerial view, apply it to ground-level sources (frogs, insects, stream)
  and not to the rain bed seen from above.

Rain bed (`particulate_impacts`, `rain_physical` form):
- Rain intensity control: 20-50 mm/h bed with bursts to 80-100 mm/h (monsoon; estimate, no tropical DSD was found). With MP at these rates:
  Lambda 1.56-1.9 mm^-1, median-volume diameter 2.0-2.4 mm (computed). Keep MP as the free-fall population (textbook).
- Add a separate canopy-drip population: D 3-5 mm, 10-25 % of rate_mm_h, `surface` = leaf (membrane, thin, loss factor about 0.14 as in the
  shipped `leaf_wet`), impact speed below terminal (low drop height). Support: throughfall drips and larger drops increase with canopy
  thickness (Nanko, summary); the 3-5 mm and the share are estimate.
- Surfaces by distance class: a viewpoint over the canopy hears leaf-impact (membrane) as the dominant surface; ground and litter
  only under the canopy. No airborne spectrum for leaf rain exists in the sources; start with `noise_bed`-like 1-8 kHz energy and
  mark ESTIMATE. Do not use the underwater 13-25 kHz or 2-10 kHz bands.
- Level: no measured dB(A). Set the bed by the mix (below), not by a claimed SPL.

Waterfall and stream (`water_flow`, one extended source):
- Spectrum: broadband with strong low-frequency content; level +5 to 10 dB for a tall fall and +2-3 dB for a split fall (thesis summary, measured);
  tall single fall for the waterfall layer, `water_flow` bed for the river with a higher-frequency (1-6 kHz) tilt (estimate).
- Distance falloff: between 3 and 6 dB per doubling (use 4.5 dB, estimate; bounds textbook), plus the air absorption table.
- The waterfall is the only layer allowed to carry sub-200 Hz weight in the aerial pass.

Thunder (`sfx:thunder`, at most 2-3 events, far):
- Fundamental 40-100 Hz (63 Hz mean read in summary), body energy 20-250 Hz; add a crack only for a near strike. Far strike (>5 km):
  no crack, rise 0.3-1 s, duration 8-30 s, ground-reflection/mountain echo tail (30-40 s is the upper limit read). Rise time and SPL: no
  measurement found; rise 0.3-1 s is estimate. Delay 3 s per km (textbook) for sync to a flash, if any.

Wind in canopy:
- `turbulence`/`noise_bed` with gust corner below 0.1 Hz and OU amplitude about +/-3-4 dB over 10-20 s (estimate); inside-canopy part
  carries more 200-2000 Hz, with high-frequency noise reduced by the forest, and a fixed low-frequency component that persists from
  above (measured, summary). Weibull shape: no measurement found.

Fauna (`animal_call`, `stridulation_bed`):
- Insect/cicada stridulation_bed band: 2.7-6.6 kHz (measured, Neotropical; Western Ghats value not found, so label ESTIMATE:
  transferred genus). Start at dawn and dusk; for monsoon day, keep it below the rain bed. Birds sit at 1-8 kHz and are placed away from the
  cicada band or masked by it (measured behaviour).
- Frog chorus: Indian purple frog 1.2-1.3 kHz (measured), Indirana 1.4 kHz, Ramanella 0.6 and 1.1 kHz, Fejervarya 2.6-3 kHz (all measured
  in summary); pulse-train calls through `pulse_hz`. Chorus level: estimate.
- Because of the aerial view, fauna are background texture only; keep them at distance class far (below).

Space preset (the room of the music, not the forest):
- `room.rt60`: no measured tropical-forest RT60 was found. Keep the starting value 1.5-2.8 s with damped highs from `environments-as-presets.md`
  (estimate) and choose about 1.8 s with high-frequency decay about 0.5 of the low band. Mark ESTIMATE; measurement route:
  York OpenAIR forest IRs (temperate) or a field sweep. Reverberation here is qualitative-measured only (Nemeth 2006).
- Open-air aerial pass: reflections `ground` weak, `ceiling` none; the rain bed is `decorrelate` 0.8-1.0 (independent emitters).

Distance classes (aerial viewpoint; all estimate, derived from the falloff laws and absorption table):
- near (under 30 m, only at the start/finish if the camera descends): 0 dB, full band, direct.
- mid (30-300 m): -3 to -10 dB, highs reduced by about 0.1 dB/m only where path crosses foliage.
- far (above 300 m, distant valley, thunder): -12 dB or more; air absorption 20 dB/km at 4 kHz, 63 dB/km at 8 kHz (computed, saturated air),
  so a source 1 km away has no content over 8 kHz and little above 4 kHz.
- Shot rule: as the camera rises, drop direct-to-reverb ratio and foliage-path attenuation but raise distance; the rain bed
  stays diffuse, the waterfall becomes a narrow low-passed source (estimate, derived).

Relative mix (no source; Netflix gives only a dialogue-anchored overall target, so these are ESTIMATE, set by ear and the gate, never
claimed as measured): rain bed 0 dB reference; river/waterfall -4 to -2 dB below it in the valley shots, rising to +2 dB at the
waterfall; wind -10 dB; frogs and insects -14 to -18 dB; far thunder -6 dB at peak; music beneath all at the register's loudness target.
Report the loudness target from the intent register, not from a documentary standard (no source found).

## What I could not find

- Airborne SPL or spectrum of heavy tropical rain on broad leaves or on forest floor (no measured dB(A); only a weak consumer figure).
- Leaf-drip drop-size numbers (Nanko dissertation and 2013 paper not retrieved) and a tropical monsoon DSD.
- Waterfall spectrum slope, band edges and measured SPL at distance (the thesis was identified but could not be fetched).
- Thunder pressure rise time, SPL at distance and a rumble duration for the tropics.
- ISO 9613-2 Table A.1 values and Embleton/Aylor foliage figures; mist/fog droplet attenuation.
- Measured RT60 in any tropical forest, and any quantitative reverberation values from Padgham or Nemeth 2006.
- Western Ghats cicada bands; Raorchestes, Micrixalus and Indosylvirana dominant frequencies; frog chorus levels.
- Canopy wind gust statistics (Weibull parameters) and spectral slope.
- Nature-documentary bed LUFS or relative levels for rain, water, birds and music; the only loudness found is Netflix's dialogue-anchored -27 LKFS spec (summary).
- Fetching was blocked for en.wikipedia.org, core.ac.uk, staff.washington.edu, www.nps.gov and backlothelp.netflix.com: allow them in the session's network settings to retry.

## Web research: sources (URLs from search results; summaries unless marked fetched)

- https://pmc.ncbi.nlm.nih.gov/articles/PMC4433330 (fetched)
- https://staff.washington.edu/jan4/JANystuenWebsite/Publications/j_pubs/mnjso92.html
- https://www.ioa.org.uk/system/files/publications/HC%20PUMPHREY%20UNDERWATER%20RAIN%20NOISE%20-%20THE%20INITIAL%20IMPACT%20COMPONENT.pdf
- https://phaustin.github.io/a301_eoas/notebooks/week9/marshall_palmer.html
- https://en.wikipedia.org/wiki/Raindrop_size_distribution
- https://meetingorganizer.copernicus.org/EGU2018/EGU2018-5598.pdf
- https://www.meetings.copernicus.org/www.cosis.net/abstracts/EGU2007/05811/EGU2007-J-05811-1.pdf
- https://tsukuba.repo.nii.ac.jp/record/15526/files/GRL-35_5.pdf
- https://repository.dl.itc.u-tokyo.ac.jp/record/4299/files/K-122420-1.pdf
- https://core.ac.uk/download/77035398.pdf
- https://www.nmt.edu/academics/ees/theses/2013t_johnson_rl.pdf
- https://archive.cmb.ac.lk/items/2d490745-be2f-49f6-8521-ae3dcefa1628
- https://www.metoffice.gov.uk/learning/storms/thunder-and-lightning/thunder
- https://apps.dtic.mil/sti/pdfs/AD1057438.pdf
- https://www.fs.usda.gov/nrs/pubs/jrnl/2013/nrs_2013_seto_001.pdf
- https://strutt.arup.com/help/Environmental_Noise/EnviroFoliageAtten.htm
- https://www.ioa.org.uk/system/files/publications/GA%20PARRY%20JR%20PYKE%20C%20ROBINSON%20THE%20EXCESS%20ATTENUATION%20OF%20ENVIRONMENTAL%20NOISE%20SOURCES%20THROUGH%20A%20DENSELY%20PLANT.pdf
- https://www.journals.uchicago.edu/doi/10.1086/283568 (Padgham-type forest reverberation, title only)
- https://www.researchgate.net/publication/7320561_Rainforests_as_concert_halls_for_birds_Are_reverberations_improving_sound_transmission_of_long_song_elements
- https://pmc.ncbi.nlm.nih.gov/articles/PMC3917828 (Western Ghats frogs, summary only)
- https://www.jstage.jst.go.jp/article/hsj/28/2/28_2_65/_article/-char/en
- https://backlothelp.netflix.com/hc/en-us/articles/360001794307-Netflix-Sound-Mix-Specifications-Best-Practices-v1-5
- https://www.production-expert.com/loudness-delivery-specs
- https://www.iso.org/standard/17426.html (ISO 9613-1, not read; formula implemented from memory and checked against 4.7 / 105 dB/km at 20 C, 50 % RH)
- https://soundcy.com/article/how-many-decibels-is-rain-sound (weak consumer source)

## Real-world references: tenkasi_rain_on_canopy

- https://phaustin.github.io/a301_eoas/notebooks/week9/marshall_palmer.html (Marshall-Palmer drop sizes; read as a summary)
- https://pmc.ncbi.nlm.nih.gov/articles/PMC4433330 (fetched; rain and impact sound)
- No measurement found: ESTIMATE the airborne spectrum and level of rain on a leaf canopy and a tropical drop-size distribution; the leaf impact band 0.8-4 kHz is the engine's own tuned-by-ear value.
- Licence: no recording was downloaded; the papers were read for numbers only.

## Real-world references: tenkasi_waterfall_and_stream

- https://www.nmt.edu/academics/ees/theses/2013t_johnson_rl.pdf (waterfall acoustics thesis; summary)
- https://apps.dtic.mil/sti/pdfs/AD1057438.pdf (summary)
- No measurement found: ESTIMATE the level and band of this waterfall; tall falls carry strong low-frequency content, level +5 to 10 dB (summary).
- Licence: no recording was downloaded; papers read for numbers only.

## Real-world references: tenkasi_canopy_wind

- https://www.fs.usda.gov/nrs/pubs/jrnl/2013/nrs_2013_seto_001.pdf (summary)
- https://strutt.arup.com/help/Environmental_Noise/EnviroFoliageAtten.htm (foliage attenuation)
- No measurement found: ESTIMATE the gust corner (below 0.1 Hz) and the 120-1800 Hz band for a monsoon canopy.
- Licence: no recording was downloaded; sources read for numbers only.

## Real-world references: tenkasi_frog_and_cicada_bed

- https://pmc.ncbi.nlm.nih.gov/articles/PMC3917828 (Western Ghats frogs, summary only)
- No measurement found: ESTIMATE the bush-frog pulse rate and the Western Ghats cicada band (2.7-6.6 kHz is from Neotropical cicadas).
- Licence: no recording was downloaded; a paper read as a summary.
