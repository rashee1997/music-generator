# Research: acoustics of African, American and Oceanic instruments in world_instruments_db.json

Scope: kora, balafon, mbira/kalimba, djembe, talking drum, udu, nyatiti, masenqo, charango, quena, zampona, marimba, steelpan, berimbau, cajon, cuatro, banjo, pedal steel, didgeridoo, nose flute, slit drum.

## Method and limits (read first)

- WebFetch could not reach any host in this session (core.ac.uk, unsw.edu.au, acoustics.org, arxiv.org, hangblog.org, lafavre.us all failed to resolve). **No full paper was opened.** Every "Source" below is a WebSearch result whose title/URL I received and whose abstract or snippet states the fact. Where a number is not stated in a snippet it is written "No measurement found".
- "computed" means I calculated it here from textbook mathematics (Bessel zeros, Euler-Bernoulli beam roots) with scipy; it is exact for the ideal model and is not a measurement of any instrument.
- "textbook" = standard theory or description in the cited page; "measured" = the cited work reports a measurement; "estimate" = no source found, value is a modelling guess.
- Hornbostel-Sachs (HS) codes: no search result confirmed any instrument's code. Codes are marked unconfirmed unless internally inconsistent in the DB (flagged).
- A general finding: the DB's instrument-specific numbers (body modes, T60, contact times) have no measurement behind them in what I could reach. They should stay labelled "starting value".

---

## 1. Mbira / kalimba (tines)

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Overtone ratios of a key | Most prominent overtones about 5x and 14x the lowest frequency | McNeil and Mitran, "Vibrational frequencies and tuning of the African mbira", J. Acoust. Soc. Am. 123(2), 2008, DOI 10.1121/1.2828063; https://core.ac.uk/download/482072956.pdf (via search result text) | measured |
| Ideal clamped-free (cantilever) mode ratios | 1 : 6.267 : 17.55 | computed (Euler-Bernoulli); the DB uses exactly this | textbook (ideal) |
| Real vs ideal | Measured overtones (5, 14) are well below the ideal 6.27, 17.55: real keys are not uniform ideal cantilevers (bridge/resonator coupling, key shape) | McNeil and Mitran 2008 (above) | measured |
| Tine model | Euler-Bernoulli model from 1200 fps video of the longest treble kalimba tine (B3, about 247 Hz); the simple model does not capture rapidly decaying harmonic content seen in the spectrogram | "Video analysis and modeling of the kalimba tine", J. Acoust. Soc. Am., DOI 10.1121/1.3654995; https://bvbvf1.bib-bvb.de/vufind/PrimoRecord/cdi_crossref_primary_10_1121_1_3654995 | measured |
| Higher partials decay fast | Upper-harmonic content decays rapidly (see above) | same | measured (qualitative) |
| Gourd/box resonator | Described as Helmholtz-type resonator/amplifier; qualitative only | UBC PHYS341 pages https://wiki.ubc.ca/Course:PHYS341/KalimbaResonator | textbook |
| T60 | No measurement found | | |
| Contact time | No measurement found | | |
| Range/tuning | No measurement found (key tuning by player; McNeil and Mitran discuss tuning) | McNeil and Mitran 2008 | measured (qualitative) |
| Nonlinear mechanism | Rattle/buzzers (bottle caps, shells): no measurement found | | |
| HS code | 122 (plucked idiophone/lamellophone) unconfirmed by search | | estimate |

## 2. Balafon (gourd resonators, mirliton)

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Resonator type | Gourd hangs under each bar; a hole in each gourd is covered by a membrane (spider egg-sac silk, now cigarette paper or plastic film) that buzzes when the bar is struck | Wikipedia Balafon and Gyil, via search (https://www.Wikipedia.org/wiki/Gyil); ASA Proceedings 2014 (par.nsf.gov purl/10092983) calls them tuned Helmholtz-style gourd resonators | textbook |
| Resonator tuning | For the related mbila: resonator is tuned to the key by gourd size, mouth diameter (wasp wax) and height of key above resonator | https://www.Wikipedia.org/wiki/Mbila (search result) | textbook |
| Mexican marimbas use mirliton buzzers like African ancestors | | Kvistad paper found at https://physics.byu.edu/docs/publication/639 (search result) | textbook |
| Bar partial ratios (balafon/gyil specifically) | No measurement found. Another bar-instrument study reports large variability in the number and ratios of overtones | https://par.nsf.gov/servlets/purl/10092983 | measured (other instrument) |
| Ideal free-free bar ratios | 1 : 2.757 : 5.404 | computed | textbook (ideal) |
| T60, contact time, range | No measurement found | | |
| Mirliton nonlinearity | Membrane buzz is a nonlinear, amplitude-dependent element; no measurement found | | |
| HS code | 111 unconfirmed | | estimate |

## 3. Marimba (and bar model shared by balafon/xylophone)

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Concert marimba tuning | First overtone at 4x, second at 10x the fundamental (1 : 4 : 10) | Yamaha guide https://www.yamaha.com/en/musical_instrument_guide/marimba/mechanism/mechanism003.html | textbook |
| Measured 2nd/1st mode ratio | About 4.0 for most bars of five-octave concert marimbas | Yoo, Rossing and Lakin, SMAC 2003 (via search result text; paper not opened) | measured |
| Undercut | Undercutting lowers the first mode and raises the second to about 4x | same | measured |
| Bar decay | "No two bars have the same decay rate" is a forum quote; No measurement found of T60 | forum (not reliable) | estimate |
| Contact | Mallet contact modelled with Hertz law; parameters derived from experiments on real xylophones/mallets, but values not stated in snippets: No measurement found | Chaigne and Doutaut, JASA 101(1):539-557, 1997 | measured (not read) |
| Resonator tube | Quarter-wave tube under each bar tuned to the bar fundamental (textbook); second tube resonance at 3x is why DB uses tube ratios [1, 3.0] | Fletcher and Rossing, Physics of Musical Instruments (not opened); hyperphysics https://hyperphysics.gsu.edu/hbase/Music/xylo.html (search result) | textbook |
| Ratio 3.92 / 9.24 / 16.27 in DB | No source found; 3.92 is near measured 4.0 but 9.24 differs from the 1:4:10 target | | estimate |

## 4. Steelpan

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Mode tuning | C4 note: mode 2 tuned to 2x, mode 3 to 3x the fundamental | Rossing and Hansen modal analysis, ASA lay summary https://acoustics.org/pressroom/httpdocs/139th/rossing.htm | measured |
| Third mode choice | Third mode tuned a twelfth (3x) for mellower tone or double octave (4x) for brighter tone | Rossing, Hampton, Hansen, Physics Today 49(3), 1996 https://aip.brightspotcdn.com/PTO.v49.i3.24_1.online.pdf | textbook |
| Fourth mode | Nearly two octaves up (about 4x) | ASA 141st summary https://acoustics.org/pressroom/httpdocs/141st/rossing2.html | measured |
| Linear mode set per note | 1 : 2 : 2 : 4 : 4 sequence (double second pan) | Monteil, Thomas, Touze, "Identification of mode couplings in nonlinear vibrations of the steelpan", https://hal.archives-ouvertes.fr/hal-01084240 | measured |
| Nonlinear mechanism | Quadratic (geometric) mode coupling transfers energy between modes (second harmonic, internote coupling), amplitude dependent; double-groove design couples less at high amplitude | Monteil et al. above; Hampton note-coupling study via search result; Hansen and Rossing 2005 (https://www.hangblog.org/pdf/hansen_rossing_the-caribbean-steelpan-and-some-offsprings.pdf) | measured |
| Untuned extra modes at 4.78x, 6.31x (DB) | No measurement found | | estimate |
| "gu_cavity" 98 Hz, T60 | No measurement found | | |
| Note decay, strike contact time | No measurement found | | |
| HS code | 111 (DB) unconfirmed | | estimate |

## 5. Djembe

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Bass tone | About 70-80 Hz, attributed to Helmholtz resonance of the shell; range 65-80 Hz | UBC wiki https://wiki.ubc.ca/Djembe; djembe paper listed in search (https://arxiv.org/pdf/1806.08857.pdf is a banjo-drum paper, do not cite for djembe) | textbook |
| Slap | Spectrum emphasises the (1,1) membrane mode; Helmholtz and higher modes suppressed | Wikipedia spectrum file (https://en.wikipedia.com/wiki/File:Djembe_tonpalo_Spectrum.jpg) | measured |
| Ideal circular membrane ratios | 1, 1.593, 2.136, 2.295, 2.653, 2.917 | computed (Bessel zeros) | textbook (ideal) |
| DB ratios [1,1.5,1.98,2.44,2.9] | not the ideal membrane set; no source | | estimate |
| Tone/slap pitch rises with skin tension | | https://wiki.ubc.ca/Djembe | textbook |
| T60, contact time | No measurement found | | |
| DB cavity mode "kettle" f1 = 90 Hz | Measured bass is 65-80 Hz, so 90 Hz is high | UBC wiki | textbook |
| A personal repo estimated 165 Hz and itself called it too high | rejected | tonykoop.github.io (unreliable) | n/a |

## 6. Talking drum (dundun)

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Pitch behaviour | Gliding pitch contours matched to three Yoruba tone levels (Low, Mid, High) | "When Music Speaks: An Acoustic Study of the Speech Surrogacy of the Nigerian Dundun Talking Drum", Frontiers in Communication, 2021, https://www.frontiersin.org/articles/10.3389/fcomm.2021.652690/text | measured |
| Speech-like drumming | Louder, lower in pitch and slower than musical playing | same | measured |
| Glide range in Hz/semitones | No measurement found | | |
| Near-harmonic partials [1..5] via syahi paste (DB) | Raman paste loading is documented for tabla/mridangam; the dundun head carries no paste, so no source supports near-harmonic partials here | no source | estimate (likely wrong) |
| T60, contact | No measurement found | | |

## 7. Udu

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Physical model | Helmholtz resonator with two apertures, two-particle mechanical analogue | arXiv 2204.11610v2, https://arxiv.org/abs/2204.11610v2 | measured/model |
| Udu Utar | Equivalent-circuit model and vibrometry | Brian Anderson (BYU), https://physics.byu.edu/docs/publication/1551 | measured |
| Hand effect | Hand over a hole lowers tone, rapid removal gives higher tone; pitch bend via modulation of effective hole diameter | DAGA 2021, https://pub.dega-akustik.de/DAGA_2021/data/articles/000569.pdf (clay moringa, hole 39 mm, neck 73 mm) | measured |
| Pitch-bend magnitudes | No measurement found | | |
| DB mechanism | DB models a membrane (head ratios 1, 1.5, ...) and copies djembe text. A udu is a clay pot with no skin, so this does not match the cited physics | | estimate (wrong) |

## 8. Kora, nyatiti, masenqo, cuatro (plucked/bowed bodies)

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Kora construction | 21 strings, notched free-standing double bridge, calabash resonator covered with goat hide | https://www.wikipedia.com/wiki/Kora_harp, Met Museum https://www.metmuseum.org/toah/works-of-art/1975.59 | textbook |
| Kora tuning | Usually tuned to F; Silaba scale F-G-A-B-C-D-E; four heptatonic tunings | Wikipedia, Reverb article https://reverb.com/news/dawda-jobarteh-explains-the-kora | textbook |
| Kora body mode (DB 196 Hz), T60 | No measurement found | | |
| Humidity changes tuning (natural materials) | | search snippet from UBC wiki https://wiki.ubc.ca/Kora | textbook |
| Nyatiti | No measurement found (body mode 196 Hz, T60, range) | | |
| Masenqo | No measurement found (single-string bowed lozenge fiddle) | | |
| Cuatro (329.6 Hz body mode) | No measurement found | | |

All four DB entries share the same generic body modal block [1, 2.2, 6.3]; no source.

## 9. Charango

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Tuning | G C E A E, five courses, re-entrant, third course tuned in octaves | https://ragajunglism.org/tunings/menu/charango/, https://en.wikipedia.org/wiki/Reentrant_tuning | textbook |
| Body | Traditionally armadillo shell, now often wood | https://larkinthemorning.com/blogs/articles/charango-andean-armadillo-lute | textbook |
| Body mode 400 Hz, T60 | No measurement found | | |

## 10. Quena, zampona/siku, nose flute

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Panpipe jet excitation | Jet offset gives substantial even-harmonic excitation; higher notes have even-harmonic amplitudes approaching the odd ones, though a stopped pipe alone favours odd harmonics | Fletcher, "Stopped-pipe wind instruments: Acoustics of the panpipes", https://researchportalplus.anu.edu.au/en/publications/stopped-pipe-wind-instruments-acoustics-of-the-panpipes/ | measured |
| Closed tube spectrum | Odd harmonics only (ideal) | https://phys.libretexts.org/Bookshelves/Waves_and_Acoustics/Laboratory_Manual_-_The_Science_of_Sound_(Fiore)/05%3A_Resonant_Pipes/5.01%3A_Section_1- | textbook |
| End correction | About 0.6 r unflanged, 0.82 r flanged; one course gives a closed-pipe formula with 0.4 x diameter | search snippets, same libretexts and UIUC student paper | textbook |
| Quena | No measurement found | | |
| Nose flute | Oba et al. 2015 (Trans. JSME, DOI 10.1299/transjsme.14-00593, https://www.jstage.jst.go.jp/article/transjsme/advpub/0/advpub_14-00593/_article/-char/ja): calculated natural frequencies agree with measured sound; players probably use only the first mode; the container volume affects frequency. 'ohe hano ihu: about 11.5 inch bamboo tube, one end closed by a node (Grinnell, https://omeka-s.grinnell.edu/s/MusicalInstruments/item/1545) | measured / textbook |
| Nose flute range | "2.5 octaves" is on Wikipedia uncited | unverified | estimate |
| Quena/nose flute T60 | DB lists none; correct, an excited tube has no T60 | | |

## 11. Berimbau

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Gourd model | Two limits: whole air column as a pipe, or air at the opening as a Helmholtz resonator; the gourd has no neck | Rui Vilao, Univ. Coimbra, https://baes.uc.pt/bitstream/10316/43145/1/Rui_Vilao.pdf | measured/model |
| Coin | Pressed coin shortens the string, raising pitch by about one semitone to one tone | Vilao (above) | measured |
| Open/close gourd | Wah-wah effect depends on opening size | https://en.wikipedia.org/wiki/Berimbau | textbook |
| AJP measurements | "Berimbau: A simple instrument for teaching basic concepts in the physics and psychoacoustics of music", Am. J. Phys., DOI 10.1119/1.4894750 (soundcard measurements, string inharmonicity, gourd role); values not seen | search result | measured (not read) |
| Excitation | DB text says plucked by finger/plectrum, but DB subcategory says struck (HS 311 musical bow is struck with a stick); the two disagree | DB internal | n/a |
| Body mode 293.7 Hz, T60 | No measurement found | | |

## 12. Cajon

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Mechanism | Neckless Helmholtz resonator (cavity air spring, hole air mass); frequency depends on volume and hole size | UBC PHYS341 2018 https://wiki.ubc.ca/Course:PHYS341/2018/project/cajon | textbook |
| Measured resonances | "Acoustic and structural resonance characteristics of the cajon", JASA/POMA, DOI 10.1121/1.4934104; values not seen | https://bvbvf1.bib-bvb.de/vufind/PrimoRecord/cdi_crossref_primary_10_1121_1_4934104 | measured (not read) |
| Bass vs slap | Bass is low-end content; above about 400 Hz the "low" tone dominates | UBC wiki | textbook |
| Front plate | Thin plywood plate, not a membrane; DB membrane ratios [1,1.5,1.98,...] do not apply | | estimate |
| HS | DB gives 21 (membranophone) though the struck surface is a plywood plate; plate suggests idiophone (11x). Unconfirmed in the sources | | estimate |
| T60, contact | No measurement found | | |

## 13. Banjo

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Head | Lowest head mode depends on tension, pot geometry, bridge weight, break angle; head density of modes rises with frequency | Politzer, "head taps", https://www.its.caltech.edu/~politzer/head-taps/head-taps.pdf; Pickers' Guide https://www.its.caltech.edu/~politzer/pickers-guide/pickers_guide.pdf | measured |
| Coupling | Back adds air-membrane mode coupling, shifting head resonances | Moore et al., JASA 2008, https://www.csc.kth.se/utbildning/kth/kurser/DT2212/Banjo%20Moore%20et%20al%20JASA.pdf | measured |
| Bridge | At least one main resonance, bridge moving rigidly | Politzer spring-force paper, search result | measured |
| Head resonance frequency (Hz) | No numeric value in snippets: No measurement found | | |
| Body mode 293.7 Hz, T60 | No measurement found | | |

## 14. Pedal steel

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Decay/T60 | No measurement found (air damping theory matches low strings, not high ones, for electric guitar strings, UIUC slide) | https://timan.cs.illinois.edu/pdfjs_csintro//static/slides/PHYS406/Waves_2/PHYS406---Waves_2---slide21.pdf | textbook |
| Body mode 164.8 Hz | An electric solid-body instrument has no acoustic body; a "body" modal at 164.8 Hz has no source | | estimate |
| HS | DB says "table zither" but codes 321 (lute). Table/board zithers sit in 314 of the HS scheme; unconfirmed in sources | | estimate |

## 15. Didgeridoo

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Bore | About 1.5 m long, lip-blown, drone 55-80 Hz | Tarnopolsky et al. and Fletcher et al., JASA 2006, https://www.phys.unsw.edu.au/jw/reprints/Tarnopolskyetal.pdf and https://www.phys.unsw.edu.au/jw/reprints/Fletcheretal.pdf | measured |
| Bore resonances | Stretched, quasi-harmonic (not harmonic) series; pitch usually set by lowest bore resonance (impedance maximum) | Wolfe and Smith review https://www.phys.unsw.edu.au/jw/reprints/didjeridu_review.pdf | measured |
| Vocal tract | Formants (spectrum envelope maxima) correspond to vocal-tract impedance minima; tongue near hard palate gives several tract impedance maxima in 1-3 kHz; open glottis weakens resonances | Tarnopolsky et al., Nature 2005 (Part I experiment), ANU https://researchportalplus.anu.edu.au/en/publications/vocal-tract-resonances-and-the-sound-of-the-australian-didjeridu-/ | measured |
| Theory | Near 70 Hz the impedance is almost purely resistive | Part II Theory, https://researchportalplus.anu.edu.au/en/publications/vocal-tract-resonances-and-the-sound-of-the-australian-didjeridu--3/ | measured |
| Good instruments | Have weak bore resonances in the formant region so tract peaks dominate | Wolfe and Smith review | measured |
| Exact resonance Hz, T60 | Numbers not seen: No measurement found | | |
| DB MIDI range [30,55] | 55-80 Hz drone is MIDI about 33-39; DB range is plausible and wider | computed | estimate |
| DB "brass brightness law", "near-harmonic" | Bore is not harmonic (stretched); timbre set by tract formants, not just loudness | Wolfe papers above | measured |

## 16. Slit drum (log drum)

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Pitch basis | Struck Helmholtz resonator: pitch from cavity volume modified by slit area and lip thickness | Jeremy Montagu, https://www.jeremymontagu.co.uk/SlitDrums.pdf | textbook |
| Nigerian slit log gong | Two mechanical resonances plus a Helmholtz acoustic resonance; beating from interference of the mechanical and acoustic frequencies | APS March Meeting 2006 abstract https://archive.aps.org/mar/2006/b42/2 | measured |
| Tongue modes | Clamped-clamped and free-free bars share ratios 1 : 2.757 : 5.404 | computed | textbook (ideal) |
| T60, contact, tongue Hz | No measurement found | | |
| DB tube ratio [1,3.0] | Quarter-wave tube is not the slit-drum mechanism; the cavity is a Helmholtz resonator; no 3x partial is expected | Montagu | textbook |

---

## Decisions taken from this research

Each is a recommendation for `knowledgebase/world_instruments_db.json` (not applied; file read-only for this task). Field paths are under `instruments[id=...]`.

1. **mbira / kalimba**, `engine_synthesis_blueprint.instrument_2_recipe.voices[tine].resonators[0].ratios`: current [1.0, 6.267, 17.55]; recommended [1.0, 5.0, 14.0] (measured prominent overtones); keep 6.267/17.55 only as the ideal-beam alternative. Source: McNeil and Mitran, JASA 123(2), 2008.
2. **mbira / kalimba**, `acoustics_and_sound.values_status`: add the note "overtone ratios 5 and 14 from McNeil and Mitran 2008; T60 and contact time unmeasured".
3. **marimba_latin**, `voices[bar].resonators[0].ratios`: current [1.0, 3.92, 9.24, 16.27]; recommended [1.0, 4.0, 10.0] (drop 16.27, unsourced). Source: Yamaha guide (1:4:10), Yoo, Rossing and Lakin 2003 (2nd/1st about 4.0).
4. **balafon**, `voices[tube].resonators[0].ratios`: current [1.0, 3.0]; recommended [1.0] (gourd is a Helmholtz resonator tuned to the bar fundamental, not a quarter-wave tube). Source: ASA Proceedings 2014 (par.nsf.gov/servlets/purl/10092983), Wikipedia Gyil. Also state that the mirliton membrane is a nonlinear buzz stage.
5. **balafon**, `voices[bar].resonators[0].ratios`: current [1, 3.92, 9.24, 16.27]; recommended keep as estimate, set `body_modes_status` to "no balafon measurement found; marimba 1:4:10 used". Source: none for balafon.
6. **steelpan**, `voices[note_field].resonators[0].ratios`: current [1, 2, 3, 4.78, 6.31]; recommended [1.0, 2.0, 3.0, 4.0] (mode 3 selectable 3 or 4, per Rossing/Hansen tuning); drop 4.78 and 6.31 (no source). Source: Rossing and Hansen ASA 7-6, 141st ASA summary, Physics Today 49(3) 1996.
7. **steelpan**, `inharmonicity_or_buzz` text: replace "two untuned modes" with "quadratic nonlinear mode coupling (energy to 2f, adjacent notes), amplitude dependent". Source: Monteil, Thomas, Touze (HAL hal-01084240).
8. **djembe**, `voices[kettle].resonators[0].f1`: current 90.0; recommended 72.0 (centre of 65-80 Hz measured bass). Source: UBC wiki Djembe, djembe paper summary. Keep T60 as starting value.
9. **djembe** (and **cajon**), `voices[head].ratios`: current [1, 1.5, 1.98, 2.44, 2.9]; recommended [1.0, 1.593, 2.136, 2.295, 2.653] for an ideal membrane (computed), with slap weighted to the (1,1) mode. Source: computed Bessel zeros; Wikipedia djembe spectrum.
10. **cajon**, `voices[head]`: front plate is a plywood plate: set ratios as an estimate and add a Helmholtz voice (port cavity); `hornbostel_sachs.category`/`code`: review "21 Membranophone" (plate suggests idiophone). Source: UBC PHYS341 2018 cajon page; JASA cajon resonances (DOI 10.1121/1.4934104, values not read).
11. **udu**, `voices[head]` and `excitation_physics`: current membrane ratios and djembe-copied text; recommended replace with a Helmholtz two-aperture resonator model (modes from hole/neck geometry, hand shifts f), and rewrite `excitation_physics` as "hand strikes the pot shoulder or slaps a hole". Source: arXiv 2204.11610v2; Anderson BYU; DAGA 2021 (000569).
12. **talking_drum**, `voices[head].resonators[0].ratios`: current [1,2,3,4,5] (syahi near-harmonic); recommended mark as estimate and use membrane ratios [1.0, 1.593, 2.136, 2.295] unless a loading source is found; keep the pitch-glide feature (three tone levels). Source: Frontiers in Communication 2021 dundun study; no paste-loading source found.
13. **berimbau**, `excitation_physics`: current "finger, nail or plectrum plucks"; recommended "stick (vareta) strikes the string" to match the DB's own HS subcategory; add coin = +1 semitone to +1 tone (Vilao) and a gourd open/closed Helmholtz modulation. Source: Vilao (baes.uc.pt PDF); Wikipedia Berimbau.
14. **slit_drum**, `voices[tube].resonators[0].ratios`: current [1, 3.0]; recommended [1.0] as a Helmholtz cavity with `f1` from cavity volume/slit area; keep bar ratios [1, 2.757, 5.404] (ideal clamped bar, computed). Source: Montagu SlitDrums.pdf; APS 2006 abstract.
15. **zampona**, `inharmonicity_or_buzz`: current "Odd-harmonic spectrum"; recommended "Odd harmonics from the closed tube, with substantial even-harmonic content from jet offset, rising on higher notes". Source: Fletcher, Stopped-pipe wind instruments, ANU portal.
16. **didgeridoo**, `inharmonicity_or_buzz`: current "Near-harmonic, brightness rising with loudness"; recommended "Bore resonances are a stretched quasi-harmonic series; spectral envelope formants set by vocal-tract impedance minima (tongue near palate gives tract impedance maxima in 1-3 kHz)". `musical_profile.midi_range`: keep [30,55]; drone 55-80 Hz is stated. Source: Tarnopolsky et al. and Fletcher et al., JASA 2006; Wolfe and Smith review.
17. **banjo_5string**, `excitation_physics`/`inharmonicity_or_buzz`: add "head membrane coupled to back air modes; lowest head mode depends on tension, pot geometry and bridge mass". Source: Moore et al. JASA 2008; Politzer head-taps.
18. **pedal_steel**, `hornbostel_sachs.code`: current "321"; recommended review to 314-group (table zither) per DB's own subcategory text; `dominant_body_modes_hz` [164.8]: mark as no source (solid-body electric). Source: none found; DB internal inconsistency.
19. **charango**, `musical_profile.typical_tuning`: confirm "G C E A E, five courses, third course in octaves". Source: ragajunglism.org/tunings/menu/charango; Wikipedia Reentrant tuning.
20. **kora**, `typical_tuning`: add "Silaba F-G-A-B-C-D-E; usually tuned to F". Source: Wikipedia Kora, Reverb article. Body mode 196 Hz and T60 stay "starting value".
21. **nose_flute_vivo**, `acoustics_and_sound`: add "players likely use only the first mode; resonator volume shifts frequency". Source: Oba et al., Trans. JSME 2015 (DOI 10.1299/transjsme.14-00593). Do not use the uncited "2.5 octaves".
22. **All entries**: for fields whose value has no source (T60 ranges, contact times, generic body block [1, 2.2, 6.3], T60 0.2, 293.7/329.6/196/164.8/400 Hz body modes), keep `values_status` as "starting value" and do not cite a measurement.

## Not found

- No full text of any paper was read (fetch blocked); numerical tables in Rossing/Hansen, Tarnopolsky/Fletcher, McNeil and Mitran, Vilao, Chaigne and Doutaut and the cajon JASA paper are unread.
- No measured T60 for any instrument here; no measured mallet/finger contact times; no talking-drum pitch range in Hz; no measured balafon bar ratios; no measured kora, nyatiti, masenqo, cuatro, quena or pedal steel body modes; no udu bend magnitudes; no confirmed HS code for any instrument.
