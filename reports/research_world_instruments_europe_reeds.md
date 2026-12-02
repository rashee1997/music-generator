# Research: European string, reed and bell instruments, and the reed/string physics roadmap

Scope: `knowledgebase/world_instruments_db.json` (starting values) checked against real measurements, plus the nonlinear
reed and string physics the engine cannot yet model. Date: 2026-12-02.

## 0. Method and honest limits (read first)

- Search: WebSearch only. **WebFetch failed on every host tried** (en.wikipedia.org, www.phys.unsw.edu.au,
  www.speech.kth.se, ccrma.stanford.edu, core.ac.uk, www.ioa.org.uk: all `getaddrinfo ENOTFOUND`, outside the session's
  allowed network). So **no page was opened**. Every number below comes from the search tool's result summary of the
  page named in the Source column. URLs are the ones the search returned, not pages I read in full. Where a number is
  second-hand (a lecture page, a Wikipedia table quoting a book) the Confidence column says so.
- Confidence words: `measured` = a published measurement on a named instrument or study; `textbook` = stated as general
  knowledge by a textbook or lecture, no single measurement; `estimate` = my arithmetic or a practitioner/forum figure;
  `none` = **No measurement found**.
- Per rule 16 of AGENTS.md, nothing here should be copied into a KB file as fact without the Confidence word beside it.
- Formulas marked "(textbook, not re-verified this session)" come from my memory of the cited works, not from a page I saw.

## 1. Scope A: instruments

### 1.1 Classical and steel-string guitar

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Coupled air/top-plate peaks in one measured guitar | ~100 Hz and ~230 Hz (coupling splits the single resonance) | Richardson/Taylor "Resonance studies of the guitar", Inst. of Acoustics: https://www.ioa.org.uk/system/files/publications/BE%20RICHARDSON%20CA%20TAYLOR%20RESONANCE%20STUDIES%20OF%20THE%20GUITAR.pdf (via search summary) | measured (one guitar) |
| A0 (Helmholtz-type), T1 (top plate), T2 of a modelled guitar | A0 98 Hz, T1 200 Hz, T2 240 Hz; rigid-body Helmholtz calc 137 Hz | DAGA 2021 paper https://pub.dega-akustik.de/DAGA_2021/data/articles/000093.pdf | measured/modelled (one guitar) |
| Lowered-Helmholtz model | first resonance 87 Hz, second 196 Hz; second top-plate mode "usually 240-300 Hz" | Christensen and Vistisen 1980, quoted in the same DAGA paper | modelled |
| Air modes of a reference guitar | 129 Hz (Helmholtz), 395 Hz, 580 Hz | Cuzzucoli and Garrone, quoted in the search summary of the IOA/DAGA results | measured (one guitar) |
| Contact/pluck time | "0.5-2 ms" is the DB's own starting value; **No measurement found** for guitar finger or nail contact time | n/a | none |
| Decay: higher partials die faster than lower ones (internal damping) | qualitative; no per-string T60 found | Illinois PHYS406 slides https://timan.cs.illinois.edu/pdfjs_csintro//static/slides/PHYS406/Waves_2/PHYS406---Waves_2---slide22.pdf | textbook |
| Per-string T60 / Q of nylon strings | **No measurement found** | n/a | none |
| Steel-string body A0 | **No measurement found** specific to steel-string; the ~100 Hz figures above are not labelled classical vs steel in the summaries | n/a | none |

### 1.2 Concert harp and Celtic harp

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Harp vs guitar plucked decay | Cardiff study fitted exponential decay per partial on both; many similarities; the harp spectrum has a clear high-frequency cut-off the guitar lacks | Richardson, Bryant, Rolph, Weston "Plucked string sound analysis and perception" https://www.ioa.org.uk/system/files/proceedings/be_richardson_sah_bryant_j_rolph_w_weston_plucked_string_sound_analysis_and_perception.pdf | measured (qualitative in summary) |
| Soundboard/soundbox | measured as input admittance, no mode Hz in the summary | Bell and Firth, IOA, https://www.ioa.org.uk/system/files/publications/AJ%20BELL%20I%20FIRTH%20VIBRATIONS%20OF%20THE%20CONCERT%20HARP%20SOUNDBOARD%20AND%20SOUNDBOX.pdf | measured (values not seen) |
| Concert harp T60 / Q per string | **No measurement found** | n/a | none |
| DB body mode 90 Hz (concert) and 196 Hz (Celtic) | **No measurement found** for either | n/a | none |

### 1.3 Violin, cello, contrabass

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Violin A0 (air) | ~275 Hz needs ~2 L of air for the f-hole size; tap-test A0 285 Hz; another UNSW study peaks in air at 270 Hz and 490 Hz | UNSW pages https://newt.phys.unsw.edu.au/music/people/mclennan_recipe.html , https://www.phys.unsw.edu.au/music/people/The-Violin2.pdf | measured |
| Violin body modes | B1- 424 Hz, A1 485 Hz, B1+ 560 Hz (one tap test) | same UNSW pages | measured (one instrument) |
| Violin T1 | 450 Hz not confirmed; the nearest measured mode is B1- ~420 Hz (identification with T1 is not stated in the summary) | same | estimate |
| Bridge hill | broad response peak near 2.5 kHz, from a bridge in-plane resonance combined with body response | Woodhouse, bridge hill paper (Scribd copy https://www.scribd.com/document/401545334/Bridgehill-pdf; UNSW page above) | measured |
| Cello main plate resonance and wolf | main plate resonance 173 Hz on one cello; wolf in the 160-180 Hz range, at the same frequency as the main body resonance | Firth, "The wolf in the cello" https://www.ioa.org.uk/system/files/publications/I%20FIRTH%20THE%20WOLF%20IN%20THE%20CELLO.pdf | measured (one cello) |
| Cello wolf pitch | generally between E and F sharp | Britannica https://www.britannica.com/topic/wolf-tone | textbook |
| Double bass wolf pitch | around G sharp | same Britannica page | textbook |
| Double bass A0 | "range around 100 Hz", from a patent description, not a modal study | https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/6610915 | estimate (low) |
| Cello A0, bass T60s | **No measurement found** | n/a | none |

### 1.4 Hurdy-gurdy (trompette buzz)

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Trompette model | the drumming bridge is a mass-spring system coupled to the bowed string (shared with the tromba marina) | Budapest Forum Acusticum 2005 paper 306 https://dael.euracoustics.org/confs/acoustics2008/data/fa2005-budapest/paper/306-0.pdf (summary only; results not seen) | measured/modelled (not seen) |
| Behaviour | at steady wheel speed the string pressure holds the bridge still; when the wheel accelerates, one bridge foot lifts and buzzes; the tirant (peg) sets lateral pressure, i.e. buzz sensitivity | descriptive: https://handwiki.org/wiki/Engineering:Hurdy-gurdy | textbook |
| Buzz bridge mass, spring, threshold wheel speed | **No measurement found** | n/a | none |

### 1.5 Great Highland pipes, uilleann pipes

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Highland chanter low A, modern | 470-480 Hz (older: 441 Hz in an 1885 chanter, mean 459 Hz in the mid-1950s) | Macpherson pipe-scale page https://publish.uwo.ca/~emacphe3/pipes/acoustics/pipescale.html and the Great Highland bagpipe article (St Andrews dissonance paper https://research-portal.st-andrews.ac.uk/en/publications/the-great-highland-bagpipe-scale-and-sensory-dissonance/) | measured |
| Drone tuning | two tenors an octave below chanter low A, bass two octaves below. At 480 Hz this gives ~240 Hz and ~120 Hz (my arithmetic) | same, arithmetic | textbook + estimate |
| Reed count | one double chanter reed, two single tenor reeds, one single bass reed | same | textbook |
| Drone reed material | no significant effect on global drone sound quality, cane vs plastic | HAL https://hal.archives-ouvertes.fr/hal-01341956 | measured (listening test) |
| Chanter acoustics reference | Firth and Sillitto 1978, "Acoustics of the Highland Bagpipe Chanter and Reed", Acustica 40 | listed in Macpherson's bibliography https://publish.uwo.ca/~emacphe3/pipes/acoustics/bagbiblio.html (not read) | citation only |
| Uilleann chanter | conical double reed, up to four keys; drones open cylindrical, regulators closed pipes; whole set tuned to the chanter | https://core.ac.uk/download/52992923.pdf and general reference | textbook |
| Uilleann reed behaviour | laser Doppler study found existing models inadequate for double-reed motion; humidity changes reed response | Tufts thesis https://mma.pages.tufts.edu/musiceng/research/uilleann_pipes/uilleann_reed.pdf | measured |
| Uilleann D drone Hz | **No measurement found** (the 293 Hz figure is not in any source seen) | n/a | none |

### 1.6 Tin whistle, bodhran, nyckelharpa

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Tin whistle | "Some acoustic characteristics of the tin whistle", Davies, Pinho, English, 2006 (Southampton record https://eprints.soton.ac.uk/28581) exists; its numbers were not seen. Second register is the octave overblown (second harmonic) | UNSW flute/woodwind pages https://www.phys.unsw.edu.au/jw/reprints/Wolfe_AT2018.pdf | textbook |
| Bodhran modes | frame drum partials are non-harmonic, pitch indeterminate; no enclosure so no air resonance. **No measurement found** of bodhran mode Hz or damping | Illinois REU report https://courses.physics.illinois.edu/phys406/sp2017/NSF_REU_Reports/2010_reu/Gregoire_Tronel/Gregoire_Tronel_Final_Report.pdf ; Rochester slides https://www.pas.rochester.edu/~sybenzvi/courses/phy103/2016f/phy103_drums.pdf | textbook |
| Nyckelharpa sympathetic strings | practitioner lists say sympathetic strings tuned from G or G# upward; stop length 400 mm; strings pass beside or through holes in the bridge (Smithsonian). **No acoustic measurement found** | https://nyckelharpa.me.uk/strings/ ; https://si.edu/object/nyckelharpa:nmah_605640 | estimate |

### 1.7 Accordion and concertina

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Musette detune | on a two-8' accordion the sharper rank is "usually no more than 25 cents" above; beating gives the tremolo | https://en.wikipedia.org/wiki/Accordion_reed_ranks_and_switches (search summary) | textbook |
| Typical three-reed musette | one on pitch, one ~5 cents sharp, one ~15 cents sharp | forum post https://groups.google.com/g/rec.music.makers.squeezebox/c/_doTFpuUhek | estimate |
| "Wet" vs "dry" | larger offsets and faster beats are wet (Parisian musette); closer tunings are dry | same forum thread | textbook |
| Measured detune tables | Acta Acustica 2024 https://acta-acustica.edpsciences.org/10.1051/aacus/2024020 and Acoustics 2023 https://dael.euracoustics.org/confs/fa2023/data/articles/000326.pdf study beating consonance of celeste/accordion ranks; values not seen | n/a | none (not read) |
| Free-reed frequency vs blowing pressure | at very low pressure a small region of rising frequency; Fletcher's reed oscillator model reproduces the measured pressure dependence | Cottingham, Reed, Busha, Berlin paper https://www.cs.bu.edu/fac/snyder/TablatureWeb/BERLIN2.PDF ; Fletcher, Acustica 43, 63-72 (1979) | measured |
| Concertina specific data | **No measurement found** | n/a | none |

### 1.8 Harpsichord

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Whole plucking action (key to release) | 12 +/- 2 ms normal tempo, 7.9 +/- 0.6 ms fast; first note after rest ~26 ms; earlier literature 80 ms and 25 ms | Chadefaux, Le Carrou, Le Conte, Castellengo, https://www.lam.jussieu.fr/Membres/Castellengo/publications/2013a_Le%20Carrou-SMAC_p.155-160.pdf | measured |
| Plectrum contact time proper | **No measurement found** (the DB 0.6 ms is not contradicted or supported; the 8-26 ms is the whole action) | n/a | none |
| Plectrum material | traditionally quill, now usually Delrin | same | measured |
| Plectrum behaviour | plectrum pushes the string, then is pushed back before release; string snub on key release damps quickly | https://cris.unibo.it/retrieve/369030a5-c29f-48c4-8cd0-6e9b441da66d/full_paper_636_20240430213941625.pdf ; patent https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/4418601 | measured/descriptive |
| Clavichord tangent (not harpsichord) | tangent at rest after ~20 ms; bounce 15-20 ms after contact | Thwaites et al. 1981 https://www.phys.unsw.edu.au/music/people/publications/Thwaitesetal1981.pdf | measured (other instrument) |
| Unison detune cents, body mode 90 Hz | **No measurement found** | n/a | none |
| Loss-filter method | a harpsichord-specific modification of the loss filter for flexible partial decay exists | Välimäki et al. 2004 harpsichord paper, https://www.ee.columbia.edu/~dpwe/e6820/papers/ValPK04-harpsi.pdf (title and authors beyond the filename not confirmed) | citation only |

### 1.9 Piano

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| B, bass tones | typically 1e-4 to 1e-3 | Rauhala, Lehtonen, Välimäki, "Fast automatic inharmonicity estimation algorithm", JASA Express Letters 121(5) EL184-189 (2007), DOI 10.1121/1.2719043; copy https://www.academia.edu/22085383/Fast_automatic_inharmonicity_estimation_algorithm | measured |
| B, whole keyboard | ~1e-5 to 1e-2 | Rigaud and David (cited in the same search result set) | measured |
| Largest B | 0.024 at the highest note (upright) | Fletcher 1964 JASA (second-hand via search summary; table not seen) | measured, second-hand |
| Hammer contact time | ~4 ms in bass falling to under 1 ms at top treble; falls as dynamic rises; ~10 % of the fundamental period in the bass; driven mainly by hammer mass | Askenfelt, KTH lecture https://www.speech.kth.se/music/5_lectures/askenflt/stricont.html | measured (lecture, no single paper named) |
| Bass note (C2) contact in ms | **No measurement found** | n/a | none |
| Partial formula | f_n = n f0 sqrt(1 + B n^2) | textbook (Fletcher, Blackham, Stratton, JASA 34(6), 1962, cited in search results) | textbook |
| Doublet/triplet coupling | bridge motion makes the coupled decay rate about three times faster than a single string alone | Baxandall, Brown, Gough IOA https://www.ioa.org.uk/system/files/publications/AR%20BAXANDALL%20IS%20BROWN%20CE%20GOUGH%20VIBRATIONS%20OF%20PIANO%20STRINGS%20AND%20COUPLING%20TO%20THE%20SOUNDBOARD.pdf | measured (summary) |
| Chaigne and Askenfelt | JASA 95, 1112-1118 and 1631-1640 (1994), finite-difference hammer-string model | https://web.phys.ntnu.no/~stovneng/TFY4160_2007/oving8/numerical_simulations_of_pianostrings_I.pdf | citation |

### 1.10 Church bells and carillon

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Ideal partial ratios relative to prime | hum 0.5, prime 1.0, tierce 1.2, quint 1.5, nominal 2.0 | Fletcher and Rossing, *Physics of Musical Instruments* (2008 p. 682, as quoted at https://en.wikipedia.org/wiki/Strike_tone) | textbook, second-hand |
| "Actual bell" ratios | tierce ~1.183, quint ~1.506 | same Wikipedia table (not re-checked) | measured (as quoted) |
| Strike note | about an octave below the nominal; nominal, superquint, octave nominal are roughly 2:3:4, which gives the virtual pitch | https://hibberts.co.uk/?p=665 | textbook |
| Mistuning | old-style bells have hum and prime mistuned; for very large bells hum and prime are so low they may be ignored | https://hibberts.co.uk/?p=456 and https://www.hibberts.co.uk/virtual-pitch-and-stretch-tuning/ | textbook |
| Normal modes of church bells | Charnley, Perrin, de Pont, IOA https://www.ioa.org.uk/system/files/publications/T%20CHARNLEY%20R%20PERRIN%20J%20DE%20PONT%20NORMAL%20MODES%20OF%20CHURCH%20BELLS.pdf | measured (values not seen) |
| T60 4-12 s | **No measurement found** | n/a | none |

### 1.11 Haegeum and other fiddles

No search was spent here; the DB entry reuses `synth:violin`. **No measurement found.**

## 2. Scope B: algorithms to implement next, ranked

Costs are my estimates from the model structure (multiply-adds per output sample, per voice); none was taken from a paper.
"Unlocks" means the DB `closed_loop_future` or `waveguide_required` entries it would move to native.

### Rank 1. Bowed string: friction-curve junction on a two-delay waveguide
- Unlocks: violin, cello, contrabass (real stick-slip, bow pressure/position response), hurdy-gurdy wheel, nyckelharpa, haegeum.
- Algorithm: two delay lines (string halves) meeting at the bow, a memoryless friction function of relative velocity, solved each sample; the
  bow-string junction is a lookup table or segmented polynomial. Smith, "Physical Modeling Using Digital Waveguides", Computer Music Journal
  16(4), 74-91 (1992), https://ccrma.stanford.edu:443/~jos/pmudw/pmudw.pdf ; theory: McIntyre, Schumacher, Woodhouse, "On the oscillations of
  musical instruments", JASA 74(5), 1325-1345 (1983), reprint listed at https://www.damtp.cam.ac.uk/user/mem2/papers/MUS-ACOUST/ .
- Parameters: bow velocity, bow force, bow position beta, friction curve (static/dynamic coefficients, slope), string impedance, a termination
  loss filter, a body (commuted or modal) filter.
- Control law to keep the bow inside the playable wedge: Schelleng, "The bowed string and the player", JASA 53, 26 (1973). Summaries say the
  maximum bow force falls with slope -1 and the minimum with slope -2 on log-log (force vs position) axes, so the playable region is a wedge
  (https://caml.music.mcgill.ca/~gary/618/week11/node3.html). Closed forms F_max ~ 2 Z0 vB / ((mu_s - mu_d) beta) and
  F_min ~ Z0^2 vB / (2 R (mu_s - mu_d) beta^2) (textbook, not re-verified this session).
- Cost: ~ one KS-size loop plus a table lookup and a small implicit-equation iteration per sample: tens of operations per sample per voice. Low.
- Caution: "Real-time" quality depends on the reflection-function / friction-curve detail (McIntyre and Woodhouse note finite traverse time of
  the curve sections the idealisation treats as instantaneous, https://www.ioa.org.uk/system/files/publications/ME%20MCINTYRE%20J%20WOODHOUSE%20MODELLING%20THE%20BOWED%20STRING.pdf).

### Rank 2. Single-reed waveguide with a reed table (bag-pressure drones, accordion-like reeds)
- Unlocks: Highland and uilleann drones (single, cylindrical, constant bag pressure), clarinet colour, a start for the chanter.
- Algorithm: bore as a bidirectional delay line with lumped loss; reed as a nonlinear scattering junction, a table of reflection vs pressure
  difference (Smith 1992, same paper; https://ccrma.stanford.edu/~jos/jnmr/Single_Reed_Instruments.html). A sampled-physical-variable
  version without wave variables: Guillemain, Kergomard, Voinier, "Real-time synthesis of clarinet-like instruments using digital impedance
  models", JASA 118(1), 483-494 (2005), https://hal.archives-ouvertes.fr/hal-00009254 .
- Parameters: mouth or bag pressure, reed stiffness/opening, reed channel width, bore length and loss, bell/tone-hole filter.
- Cost: one delay loop plus a lookup, like Rank 1. Low.
- Note: for pipes the mouth pressure is the bag pressure, a slow control curve, not a per-note envelope. The bag model in the Sorbonne
  gaita/xeremies study (https://hal.sorbonne-universite.fr/hal-01613185/document) is volume, pressure and gas mass; it is another pipe, not Highland.

### Rank 3. Plucked and struck string with dispersion and fitted loop filter (guitar, harp, harpsichord, piano bass)
- Unlocks: honest piano B, harpsichord unison detune and snub, guitar/harp pluck and decay without ad hoc t60.
- Algorithm: digital waveguide with a loop filter fitted to measured partial decay, plus an allpass chain for inharmonicity, and commuted
  excitation for the body. Välimäki, Huopaniemi, Karjalainen, Jánosy, "Physical modeling of plucked string instruments with application to
  real-time sound synthesis", JAES 44(5), 331-353 (1996) (metadata at https://aes2.org/publications/elibrary-page/?id=7902; full text not seen);
  loss filter: Bank and Välimäki, "Robust loss filter design for digital waveguide synthesis of string tones", IEEE Signal Processing
  Letters 10(1), 18-20 (2003), https://air.unimi.it/retrieve/dfa8b99e-d2be-748b-e053-3a05fe0a3a96/bank_jasp03.pdf ; origin: Karplus and
  Strong, CMJ 7(2), 43-55 (1983). B estimation: Rauhala, Lehtonen, Välimäki 2007 (table 1.9).
- Parameters: f0, pluck/strike position, loop-filter gain and slope fitted per partial T60, dispersion allpass coefficient from B, body filter.
- Cost: a delay line, a one- or two-pole loop filter, and an allpass chain of a few sections per voice. Low to moderate; an order-1 loop filter
  is the cheapest, higher orders buy decay-time accuracy.
- Piano-specific option (rank 7 below): modal synthesis, Bank, Zambon, Fontana, IEEE TASLP 18(4), 809-821 (2010), DOI 10.1109/TASL.2010.2040524.

### Rank 4. Sympathetic string coupling
- Unlocks: nyckelharpa (12 sympathetic strings per DB, practitioner-verified only), harp, hurdy-gurdy drones, piano doublet/triplet decay.
- Algorithm: strings share a common bridge point; one string's bridge velocity drives the others through a bridge admittance (digital
  waveguides in parallel with a shared termination). Karjalainen, Välimäki, Jánosy, "Towards high-quality sound synthesis of the guitar
  and string instruments", ICMC 1993 (Tokyo), 56-63; the later model with sympathetic couplings is attributed to Karjalainen et al. 1998
  (title not confirmed in my searches; do not cite it by title).
- Parameters: bridge admittance (real part sets the coupling), per-string detune, which strings are free to ring.
- Cost: N strings, each the Rank 3 loop, plus an N-input sum into the bridge junction: O(N) extra adds per sample. Low to moderate.
- Measurement to start from: coupled piano strings decay about three times faster than a single string (Baxandall et al., table 1.9).

### Rank 5. Double reed (oboe, duduk, shehnai) pressure-flow model
- Unlocks: shehnai, duduk, chanter reeds. **There is no settled "simplest" published algorithm.**
- Findings: a spring-reed with Bernoulli flow (the clarinet reed table) is the baseline, and measurements of oboe/bassoon/clarinet quasi-static
  behaviour "rely on similar working principles" (Almeida, Vergez, Caussé, https://arxiv.org/abs/physics/0607011). But the double-reed
  characteristic is shifted left of the clarinet's, not right as Hirschberg's 1995 flow-resistance model predicts (Carral, Vergez, Nederveen, via
  https://hal.archives-ouvertes.fr/hal-01106469 ), and flow measurements deviate systematically from the simple model.
- Recommendation: reuse the Rank 2 reed table with a double-reed parameter set and an explicit reed-channel pressure correction; write
  "approximation" in the DB. A full study is Almeida's thesis, "The Physics of Double-reed Wind Instruments and its Application to Sound
  Synthesis" (2006); I only saw a Scribd draft copy, so check the Paris VI record before citing.
- Cost: as Rank 2, plus a reed-channel correction (one extra nonlinear map). Low.

### Rank 6. Free reed (accordion, concertina, harmonium)
- Unlocks: real tone and pressure-dependent pitch; reed pairs for musette beating (also achievable now by two detuned voices, see 3.5).
- Algorithm: one-mass reed oscillator plus a quasi-static flow through the slot; minimal model: Millot and Baumann, "A proposal for a minimal
  model of free reeds", arXiv 2401.01606, built on Fletcher's blown-open/blown-closed conventions; applied to the Indian harmonium in DAFx23
  paper 47 (https://www.dafx.de/paper-archive/2023/DAFx23_paper_47.pdf). Linear admittance version: Fletcher, Acustica 43, 63-72 (1979).
  Earliest temporal model: St. Hilaire, Wilson, Beavers, J. Fluid Mech. 1973.
- Parameters: reed mass/stiffness/damping, slot geometry, blowing pressure. Cost: a second-order ODE plus a flow law, per reed. Low per reed.
- Caveat: Western free reeds usually have no pipe resonator (Cottingham, Physics Today 2011), so the DB's `tube_closed` resonator on the
  accordion recipe is a different physics than the instrument.

### Rank 7. Modal piano (Bank, Zambon, Fontana 2010)
- Highest realism for piano (transverse and longitudinal string motion in modes, FFT convolution for the soundboard), but also highest cost
  and most data. Do after Ranks 3-4.

### Not ranked
Bell: modal synthesis with measured partial ratios already works (hum, prime, tierce, quint, nominal; see 1.10). Nonlinear tension
modulation: a Tolonen et al. simplification is mentioned at https://ccrma.stanford.edu/~jos/jnmr/Recent_Developments_Strings.html (not read).

## 3. Decisions taken from this research

### 3.1 Recommended corrections to `knowledgebase/world_instruments_db.json`

| id | field | current | recommended | source |
|---|---|---|---|---|
| guitar_classical | acoustics_and_sound.dominant_body_modes_hz | [164.8] (equals the open E3 string pitch, not a body mode) | [98, 200, 240] (A0, T1, T2); mark status "one measured guitar" | DAGA 2021 (1.1) |
| guitar_classical | engine recipe, voice "body" modal f1 and ratios | f1 164.8, ratios [1.0, 2.2, 6.3] | f1 ~100, ratios [1.0, 2.0, 2.4]; revisit after listening | DAGA 2021; Christensen and Vistisen 1980 |
| guitar_steel | same two fields | same | same values, status "estimate: no steel-string measurement found" | as above |
| harp_concert | dominant_body_modes_hz | [90.0] | keep, add `body_modes_status: "estimate, no measurement found"` | n/a |
| harp_celtic | dominant_body_modes_hz | [196.0] | keep, add `body_modes_status: "estimate, no measurement found"` | n/a |
| harpsichord | dominant_body_modes_hz | [90.0] | keep, add status "no measurement found" | n/a |
| harpsichord | excitation_physics (0.6 ms contact) | "starting value 0.6 ms" | keep as starting value; add note that the measured whole plucking action is 8-12 ms (not contact) | Chadefaux et al. 2013 |
| piano_grand | acoustics_and_sound | no hammer contact time | add `hammer_contact_ms`: "about 4 ms bass to under 1 ms top treble, shorter at higher dynamic" | Askenfelt KTH lecture |
| piano_grand | recipe strings ratios | [1.0, 2.002, 3.005, 4.008, 5.013, 6.018, 7.025, 8.032] | derive from f_n = n sqrt(1+B n^2); the listed ladder is not one B (it implies B ~5e-4 at n=2 but ~1.3e-4 at n=8). For B=4e-4 (the bass register note): [1.0, 2.0016, 3.0054, 4.0128, 5.0249, 6.043, 7.0683, 8.1017] | Rauhala 2007 range 1e-4..1e-3; formula textbook |
| church_bells | recipe ratios [0.5, 1.0, 1.19, 1.5, 2.0, 2.51, 3.01, 4.0] | as shown | keep; note actual tierce ~1.183 and quint ~1.506 for a real tuned bell, and that the sixth to eighth ratios (2.51, 3.01, 4.0) are not confirmed by any source seen here | Fletcher and Rossing via Wikipedia |
| church_bells | typical_t60_s [4, 12] | as shown | mark "No measurement found" | n/a |
| violin_family | recipe formants | [[290,300,1.0],[900,2500,0.55],[3000,2200,0.95]] | move the 3000 Hz entry to ~2500 (bridge hill); add low modes near 285 (A0) and ~424 / ~560 (B1-, B1+); keep gains as starting values | UNSW pages; Woodhouse bridge hill |
| violin_family | acoustics_and_sound.dominant_body_modes_hz | null | [285, 424, 485, 560] one instrument tap test | UNSW |
| cello_family | acoustics_and_sound | no wolf data | add wolf region E to F sharp, main plate 173 Hz on one cello (Firth) | Firth; Britannica |
| contrabass | acoustics_and_sound | no wolf data | add wolf around G sharp; A0 "around 100 Hz", confidence low (patent text) | Britannica; patent 6610915 |
| bagpipe_highland | musical_profile.midi_range | [55, 79] | sounding chanter range is about MIDI 68-82 at a 470-480 Hz low A (my arithmetic from the nine-note scale; low A 480 Hz = MIDI 70.4); give drones separate ranges, tenor ~MIDI 46, bass ~MIDI 34 | Macpherson; St Andrews paper |
| bagpipe_highland | acoustics_and_sound | no pitch standard | add "modern chanters tune low A to 470-480 Hz; drones octave and two octaves below" | Macpherson |
| hurdy_gurdy | engine_synthesis_blueprint.missing_physics_notes | not specific | add "trompette is a mass-spring drumming bridge coupled to the bowed string; buzz triggers on wheel acceleration; needs Rank 1" | Budapest FA 2005 paper 306 |
| accordion, concertina | recipe | single `synth:clarinet` reed voice, `tube_closed` resonator | note musette detune: sharp rank <= 25 cents (typical 0, +5, +15 cents); layer 2-3 reed voices detuned for beating; free reeds have no pipe resonator, so `tube_closed` is an approximation | Wikipedia reed-ranks page; forum thread |
| nyckelharpa | sources | none specific | add status "no acoustic measurement found; sympathetic string tuning from practitioner lists" | nyckelharpa.me.uk |
| bodhran | acoustics_and_sound | t60 [0.15, 0.6] | mark "No measurement found"; add "no air-cavity resonance (frame drum)" | Rochester slides |
| all of the above | sources | cite Fletcher and Rossing 2nd ed. (1998) and "repository note, status unverified" | replace the unverified repository note with the specific sources above where a value changed | this report |

### 3.2 Not changed because nothing was found

Per-string T60 for guitar, harp, harpsichord; bodhran modes; tin whistle numbers; concertina; haegeum; uilleann D drone Hz; double bass A0
(measured); church bell T60; harpsichord body mode and unison detune.

### 3.3 DSP roadmap order

1. Bowed-string friction waveguide with Schelleng force/position control (violin family, hurdy-gurdy, nyckelharpa, haegeum).
2. Single-reed waveguide with a reed table, bag-pressure control curve (Highland/uilleann drones).
3. Plucked/struck waveguide with fitted loop filter and an inharmonicity allpass (guitar, harp, harpsichord, piano bass).
4. Sympathetic coupling through a shared bridge (nyckelharpa, harp, drones, piano unisons).
5. Double-reed parameter set and reed-channel correction on the Rank 2 engine (shehnai, duduk, chanter); label it an approximation.
6. Free-reed oscillator (accordion, concertina, harmonium) using the Millot and Baumann minimal model.
7. Modal piano (Bank, Zambon, Fontana 2010) last.

### 3.4 Limits to state in any report

- No page was opened; numbers are from search summaries (section 0). Fletcher and Rossing figures are second-hand.
- Nothing here was auditioned. The recommended recipe changes (guitar body ratios, violin formants) are untested and should go through the
  normal gate and `listen.py`.
- The Almeida thesis, the 1998 Karjalainen et al. sympathetic-coupling article, and the harpsichord loss-filter paper were not identified
  by full title, so they are cited only as far as stated above.
- Formulas marked textbook (Schelleng closed forms, f_n = n f0 sqrt(1+Bn^2)) were not re-checked against a page this session.
