# Research note: Tenkasi / Western Ghats southwest-monsoon birds, frogs and insects

Status: PARTIAL. Written for the procedural `calls` presets of a Tenkasi monsoon soundscape.

## How this was done, and its limits (read first)

- Tools: WebSearch (standard mode) only. WebFetch could not reach any host (archive.org, yorzinskilab.org, xeno-canto.org all failed DNS in this session's network allow-list), so NO paper, Xeno-canto page or spectrogram was opened. Every "Source" below is a **search-result summary**, not a read paper.
- Search results returned catalogue pages (Xeno-canto, Macaulay Library) with recording lengths but no spectrogram measurements. The "15 kHz" shown on Xeno-canto pages is the spectrogram display ceiling, not a call property, and is NOT used.
- Nothing here was auditioned or measured by the agent. Anything marked **estimate** is a placeholder for the procedural engine, not a finding. No measured value was found for most species; the table says "No measurement found" where that is the case.
- To close the gaps, allow `xeno-canto.org`, `archive.org`, `bioone.org` and `pmc.ncbi.nlm.nih.gov` in the session network settings, or measure 3-5 Xeno-canto recordings per species with `scripts/ambience_reference.py`.
- Confidence scale: measured (a published measurement, seen only via a search summary unless stated), textbook (field-guide / common description), estimate (my placeholder, not sourced).
- Knowledge-base ids: none cited. This note did not open `knowledgebase/`; the preset author must add the KB `id`s (rule 3.2) before the pipeline will accept the presets.

---

## 1. Indian peafowl (Pavo cristatus)

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Loud "may-awe" dominant / peak frequency | No measurement found | search returned no figure | n/a |
| Loud call duration, calling rate, time of day | No measurement found | none | n/a |
| Alarm call structure | Two elements, "bu" then "girk" ("bu-girk"); loud, given by both sexes | Yorzinski et al. 2014 (yorzinskilab.org PDF, search summary only) | textbook |
| Alarm call F0 | Females higher F0 than males; F0 negatively correlated with body size. Hz values not retrieved | same, summary only | measured (direction only) |
| Males produce low-frequency components; hearing tested 4 Hz to 10 kHz | Behavioural audiogram, J Comp Physiol A 2020 (utoledo.edu PDF, summary only); thresholds not retrieved | summary only | measured (existence only) |
| Calls in rain / monsoon | No measurement found. Textbook: calling is stimulated by thunder and the onset of monsoon | not sourced in this session | estimate |
| Estimate for engine: "may-awe" | 2 elements, roughly 0.35 s + 0.5 s, F0 about 500-900 Hz rising on the second element, strong harmonics to about 3 kHz | none | estimate |
| Estimate for engine: "kok" alarm | 0.08-0.15 s single or short series, 1-2 kHz | none | estimate |

Datasets noted but not opened: PeaDetect (Mendeley Data skryf4tkff), Xeno-canto XC124017, XC316935, XC454033.

## 2. Asian koel (Eudynamys scolopaceus)

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Rising "ko-el" / kuu series: dominant kHz, rate, step intervals | No measurement found | none | n/a |
| Series pitch behaviour | Repeated call rising in pitch, ending "in frantic desperation", then restarts | Singapore birder blog (besgroup.org) and Macaulay Library descriptions, summary | textbook |
| Old song paper (spelled "Eudynamis"): morning song 15 notes, evening song 9 notes | note duration 0.5 s (morning), 0.6 s (evening); frequency rises non-linearly with note number | biostor 147787 (archive.org scan), search summary only | measured, low trust (not opened, unclear which call) |
| Same paper, evening song frequency | starts 1200-1393 Hz, ends 1243-1787 Hz (as summarised) | same | measured, low trust: summary only, and the range looks narrow for a rising series |
| Male repertoire (Australia) | "cooee", "wurroo", "whik" calls; recorded at 44.1 kHz | PMC5650150 (search summary) | measured (names only) |
| One rare single-note male call | energy up to about 20,887 Hz | besgroup.org 2015 post (summary) | measured, atypical call, do not use for the main call |
| Time of day / season | Calls from before dawn through the day in the breeding season; strongly pre-monsoon to monsoon in India | not sourced in this session | textbook |
| Estimate for engine: ko-el | two notes, "ko" about 0.25 s then "el" about 0.4 s, rising from about 0.7 kHz to 1.0 kHz | none | estimate |
| Estimate for engine: kuu series | 6-14 notes, each about 0.3-0.45 s with 0.1-0.2 s gaps, pitch rising about 0.8 kHz to 1.8 kHz (the old-paper range above is the only anchor), accelerating | none | estimate |

## 3. Common hawk-cuckoo / brain-fever bird (Hierococcyx varius)

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Call | Loud, repetitive three-note call ("brain-fever"); second note longer and higher | BirdWeather species page (search summary) | textbook |
| Calls day and after dusk / before dawn | yes, stated | BirdWeather summary | textbook |
| Dominant kHz, note durations, rate, rise per repeat | No measurement found | none | n/a |
| Estimate for engine | 3 notes of about 0.25, 0.35, 0.25 s, note 2 highest; each phrase repeated with rising pitch over a series, 3 kHz-region fundamentals likely (not verified); series up to a minute with a rest | none | estimate |

## 4. Indian cuckoo (Cuculus micropterus)

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Call | Loud, four notes ("one-more-bottle" mnemonic, the mnemonic is from your brief, not sourced) | Wikipedia Indian cuckoo (summary) | textbook |
| Dominant kHz, inter-note interval, rate | No measurement found | none | n/a |
| Estimate for engine | 4 notes, the 1st-3rd roughly equal and the last lower or longer, fundamental about 0.8-1.2 kHz, notes about 0.2-0.3 s, repeated every 2-3 s | none | estimate |

## 5. Malabar whistling thrush (Myophonus horsfieldii)

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Song pitch contour, Hz, duration | No measurement found | none | n/a |
| Recording example length | 25.6 s song recording exists on Xeno-canto (XC90619 / XC178305 family); this is the clip length, not the song length | Xeno-canto listing summary | n/a |
| Character | Rambling whistled song; described informally as a "soliloquy" | Xeno-canto 614948 title | textbook |
| Time of day | Dawn and dusk, near streams (textbook) | not sourced here | estimate |
| Estimate for engine | free whistled phrases of 0.3-1.5 s, tonal (little noise), fundamental about 1.5-3.5 kHz with glides up and down, 3-8 phrases per song, gaps 1-3 s | none | estimate |

## 6. Malabar grey hornbill (Ocyceros griseus)

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Call | Loud, carries far; Xeno-canto types "call" and "laughing" | Mongabay India article; Xeno-canto genus page | textbook |
| Example recording | 0:26, Valparai (Tamil Nadu), 06:00 | Xeno-canto (Vijay Nivash, 2016-12-13), listing | measured (metadata only) |
| Frequency, cackle rate, element lengths | No measurement found | none | n/a |
| Estimate for engine | cackle of 6-15 harsh elements, 0.1-0.2 s each, accelerating then ending in a wail, centre about 1-2.5 kHz, broadband | none | estimate |

## 7. Barbet ("kutroo"; brown-headed barbet Psilopogon zeylanicus used as the nearest searched species)

Note: the brief names white-cheeked barbet "Megalaima viridis" (now Psilopogon viridis, the south-west India endemic). The search returned only brown-headed barbet material, so it is described here as a similar call.

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Call | "kutroo ... kutroo" or "kutrook-kutrook"; brown-headed is "more mellow, sonorous, less sharp" than white-cheeked | Wikipedia (summary) | textbook |
| Seasonality | Silent in winter | Wikipedia (summary) | textbook |
| Frequency, notes per minute | No measurement found | none | n/a |
| Estimate for engine | two-syllable "ku-troo" of about 0.25 s, repeated 40-70 times per minute in long bouts, fundamental about 0.9-1.5 kHz | none | estimate |

## 8. Frogs of the monsoon

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Ponmudi bush frog (Raorchestes graminirupes) | Two pulsatile call types, grouped into call groups and bouts; dominant frequency varies little (CV <= 4 %); temporal traits 10-30 % CV; 25 males, 1000 calls. Hz and ms values not retrieved | Bee, Suyesh and Biju 2013, Herpetologica 69(1):22-35, doi 10.1655/HERPETOLOGICA-D-11-00042 (abstract via search summary) | measured (structure only) |
| Raorchestes generally | No dominant-frequency measurement found for a Western Ghats species | none | n/a |
| Asian common toad (Duttaphrynus melanostictus) | One male, 10 calls: mean dominant frequency about 1.70 kHz, call about 64 ms, about 112 pulses/s | zenodo 4488303 / plazi (summary). A Vietnam study gives about 1.29 kHz; its call duration (26.7 s) conflicts with the other, check the units | measured (summary only, single male, conflicting) |
| Purple frog (Nasikabatrachus), same region | dominant peak 1200-1300 Hz | search summary, source not identified | measured (summary only) |
| Indosylvirana | No measurement found | none | n/a |
| Estimate for bush-frog bed | tiny frogs: tonal clicks / pulsed chirps near 2.5-4.5 kHz, many individuals, random phase | none | estimate |

## 9. Cicadas and crickets

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Platypleura hirta emphasised frequency | 9.5 kHz (locality unclear, may not be Western Ghats) | search summary of an unidentified paper | measured (low trust) |
| Kudremukh National Park (Western Ghats) gryllid calls | narrow band, dominant 3-7 kHz | search summary of a paper on wgbis.ces.iisc.ac.in | measured (summary only) |
| Taxonomy warning | Pomponia linearis may not occur in the Western Ghats (Zootaxa 2021, P. pseudolinearis sp. nov.) | mapress.com summary | measured (taxonomy) |
| Pomponia / Platypleura Western Ghats call frequency | No measurement found | none | n/a |
| Estimate for insect bed | band-limited noise 3-8 kHz amplitude-modulated 20-60 Hz for cicadas, near-continuous at dusk; crickets 3-7 kHz pulse trains | cicada AM rate has no source | estimate |

---

## Decisions taken from this research

Everything is a starting value. Only two items are measured and they are weak (see tables). Do not call the output realistic and do not present these as measurements. Label the preset `sources` entries "No measurement found: ESTIMATE <reason>" (AGENTS.md 3.4) for every estimate, and fill the measurement gaps (Xeno-canto spectrograms) before treating any value as calibrated.

Contour points are [seconds, Hz]. Measured anchors are marked M, all others are estimates E.

1. koel_kuu (series). Anchors: M (low trust) the 0.5-0.6 s note length and the 1200-1787 Hz range from the old paper. Everything else E.
   - element: 0.4 s, contour [[0,1200],[0.15,1350],[0.4,1500]] (E shape; start range M-low)
   - series: 8 elements, gap 0.15 s shrinking by 6 % each (accelerating, E), each element start pitch +60 Hz (E, ends about 1.7 kHz, within the old-paper range)
   - bout: 1 series, then 4-10 s rest (E)
2. koel_ko_el. [[0,700],[0.25,760],[0.3,0],[0.45,900],[0.85,1050]] with the 0 meaning a gap (E), two elements.
3. hawk_cuckoo. 3 elements 0.25 / 0.35 / 0.25 s, element 2 highest, contour per element rising 15 %; phrase interval 0.9 s; series of 12-30 phrases with the start pitch rising slowly (E; shape textbook, numbers E).
4. indian_cuckoo. 4 elements of 0.22 s, spacing 0.3 s, fundamentals [1000,1000,1000,800] Hz (E), repeat every 2.5 s (E).
5. whistling_thrush. Tonal phrases 0.3-1.5 s, contour glides between 1.5 and 3.5 kHz, 3-8 phrases per song, gaps 1-3 s (E). Place near the stream, dawn and dusk.
6. hornbill. 8-14 broadband elements 0.12 s, spacing 0.18 s shrinking, centre 1.8 kHz (E), then one 0.5 s wail falling 2.5 to 1.2 kHz (E).
7. barbet. "ku" 0.1 s at 1.1 kHz then "troo" 0.15 s at 0.9 kHz (E), 50 bouts per minute in runs of 20-60 (E). Only in the non-winter season, which fits the monsoon (textbook).
8. peafowl_may_awe. 2 elements: 0.35 s [[0,550],[0.35,650]] then 0.55 s [[0,800],[0.55,1000]], harmonics 1-6 (E); 2-6 calls per minute near dusk and before storms (E). Alarm "kok": 0.1 s, 1.5 kHz, in runs of 3-8 (E).
9. frog bed. Bush frogs: pulsed chirps 0.1-0.4 s, 2.5-4.5 kHz, 8-20 voices, random (E, structure M from Bee et al.: call groups inside bouts, dominant frequency stable within an individual, so give each voice a fixed pitch and vary only its timing). Toad: pulse train 0.06 s, 112 pulses/s, centre 1.7 kHz (M, single male, summary only). Purple frog 1.2-1.3 kHz low voice only if the preset asks for it (M, summary).
10. insect bed. Cicada: noise 3-8 kHz (E), AM 20-60 Hz (E), a level ramp at dusk; cricket pulses at 3-7 kHz (M, summary, Kudremukh).
11. Levels, relative to the rain bed, in dB (all E): peafowl 0, hornbill -3, koel -4, hawk-cuckoo -4, whistling thrush -8, barbet -8, Indian cuckoo -6, frog bed -12, cicada/cricket bed -14. Rain at heavy intensity would mask 3-8 kHz birds, so reduce the bird calling rate by half in heavy rain (no source for rain behaviour; E).
12. Distance classes (E): near (5-15 m) whistling thrush, barbet; mid (30-80 m) koel, hawk-cuckoo, cuckoo, hornbill; far (150 m and more) peafowl "may-awe", second koel, cuckoo. Each with its own azimuth (rule 7.3). Distance cut: apply the physical air-absorption model, never a fake EQ.
13. Season note for the brief: the southwest monsoon is also the breeding peak for koel, barbets and frogs (textbook, not sourced here).

Not found at all: dominant kHz, note lengths, rates for peafowl, hawk-cuckoo, Indian cuckoo, whistling thrush, hornbill, barbet, Raorchestes, Indosylvirana and Western Ghats cicadas; and whether any of them call in rain.

## Web research

- https://xeno-canto.org (catalogue pages surfaced by search; no page or spectrogram was opened)
- https://macaulaylibrary.org (catalogue pages surfaced by search; not opened)
- Search summaries only; see "How this was done, and its limits".

## Real-world references: tenkasi_native_bird_calls

- https://xeno-canto.org (peafowl, Asian koel, common hawk-cuckoo, Malabar whistling thrush, barbet catalogue pages; not opened, host unreachable)
- No measurement found: ESTIMATE every pitch contour, note length and call rate of the five species; the only weak measured anchors are in the tables above (koel note 0.5-0.6 s and 1200-1787 Hz range from one old paper, seen as a summary).
- Licence: no recording was opened or downloaded.
