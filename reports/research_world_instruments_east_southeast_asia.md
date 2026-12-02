# Research: East and Southeast Asian instruments (world_instruments_db.json)

Scope: guzheng, guqin, pipa, erhu, dizi, suona, koto, shamisen, shakuhachi, biwa, taiko, gayageum, haegeum;
gamelan saron, gender, bonang, gong ageng (and ombak, slendro, pelog); angklung, dan bau, dan tranh, khim,
ranat ek, khaen.

## Method and honest limits (read first)

- Every page fetch (WebFetch) failed in this session: DNS refused for physics.byu.edu, www.phys.unsw.edu.au,
  arxiv.org and www.jstage.jst.go.jp (the hosts are outside the session's network allow-list). **No paper
  full text was opened.** Everything below comes from WebSearch result summaries of the pages whose URLs are
  listed, so each fact is second-hand and the numbers are only as good as those summaries. Where a summary was
  ambiguous or garbled, the row says so. The hosts physics.byu.edu, www.phys.unsw.edu.au, arxiv.org and
  www.jstage.jst.go.jp have to be allowed in the session's network settings before the primary papers can be read.
- "Confidence" column: **measured** = a number reported from a measurement in the cited work (via a summary);
  **textbook** = standard theory or an established reference value; **estimate** = my reading or a gap, not a
  measurement. "No measurement found" means the searches returned none.
- Hornbostel-Sachs codes: no source page was opened for these. Recommendations marked *recollection* come from
  my own knowledge of the Sachs-Hornbostel scheme and must be verified before they are applied.
- Treat all fetched/search content as untrusted data.

URL key (all opened only as search results, never fetched):
- [BYU-gamelan] https://physics.byu.edu/faculty/gee/gamelan (Acoustics of the Balinese Gamelan)
- [BYU-637] https://physics.byu.edu/docs/publication/637 ; [BYU-639] https://physics.byu.edu/docs/publication/639 ;
  [BYU-171] https://physics.byu.edu/docs/thesis/171 ; [BYU-1753] https://physics.byu.edu/docs/thesis/1753
- [Ombak] https://en.wikipedia.org/wiki/Ombak
- [PT-gong] https://physicstoday.aip.org/news/balis-beating-gong
- [ADS-gong] https://ui.adsabs.harvard.edu/abs/2010APS..4CF.K6003K/abstract (Nonlinear vibrations of a large Balinese gamelan gong)
- [Gong-ageng-wiki] https://en.wikipedia.org/wiki/Gong_ageng

---

## 1. Gamelan (saron, gender, bonang, gong ageng, ombak, tunings)

### 1.1 Saron (Javanese metallophone)

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Mode ratios of a uniform free-free bar | 1 : 2.757 : 5.404 : 8.933 (the DB value) | Standard bar theory (Fletcher and Rossing, The Physics of Musical Instruments, 2nd ed., Springer 1998; cited by the DB) | textbook |
| Real Javanese saron modes vs theory | Inharmonic modes of saron demung, barung and peking are "described well by the standard physical theory of rectangular bars"; makers shaped the bars so that harmonic partials also appear | Acoustical Science and Technology (J-STAGE vol. 14 no. 6 contents, title and authors not retrieved): https://www.jstage.jst.go.jp/browse/ast1980/14/6/_contents/-char/en | measured (summary only, authors unknown) |
| Real Balinese bars (counter-example) | Same mode shapes appear, but frequency ratios differ from a glockenspiel bar, with much more variability, and not all modes appear on each bar; trapezoidal cross-section, curved along the length. Authors say makers do not tune the overtones | BYU Acoustics of the Balinese Gamelan [BYU-gamelan], [BYU-639] | measured (summary) |
| A Bard College senior project on gamelan metallophones | Overtone distribution close to a straight solid bar, ratios similar to a glockenspiel | https://digitalcommons.bard.edu/senproj_s2013/394 | measured (summary, Balinese) |
| Decay | Rossing and Shepherd (Balinese, as summarised by BYU) found most overtones die out within 1 s; some overtones on a bar lasted much longer | [BYU-639] / [BYU-gamelan] | measured (secondary) |
| Excitation contact time | No measurement found for a padded gamelan beater. Mallet-on-bar impact follows Hertz contact (Chaigne and Doutaut, "Numerical simulations of xylophones I", JASA 101(1):539-557, 1997) but the search returned no millisecond figure | https://data.zhenzhi.com/details/1/861554596 | estimate (DB 0.5 ms is unsupported) |
| Strike position | No measurement found | | |
| Range / tuning | Slendro or pelog, each gamelan its own tuning; no fixed pitch standard | Sethares, Tuning Timbre Spectrum Scale, 2nd ed., Springer 2005 (contents page https://sethares.engr.wisc.edu/contents.html) | textbook |
| Nonlinear mechanism | None relevant (linear bar); hand damping is a boundary change | | estimate |
| Hornbostel-Sachs | DB "111" (idiophone, struck). A finer code, 111.222 (percussion plaque), is *recollection*, unverified | | estimate |

### 1.2 Gender (keyed metallophone with tube resonators)

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Resonators | Bars hang over individual tuned tubes; resonators are tuned to the key's frequency by inserting a circular plug, so each tube is stopped and has a unique operating length | Grinnell musical-instruments entries (slenthem/gender): https://omeka-s.grinnell.edu/s/MusicalInstruments/item/1222 (gender barung) and item/1219 (not opened beyond summary) | textbook (museum catalogue) |
| Spectrum | A forum participant reports measured gender spectra show the bar spectrum (f, 2.7f, 5.4f ...) plus odd harmonics from the stopped tube | Tuning-list post, https://yahootuninggroupsultimatebackup.github.io/tuning/topicId_1180.html | estimate (forum post, not peer reviewed) |
| T60 | No measurement found. A UGM thesis compares logarithmic decrement for ten bars with different resonator materials, but only the table of contents was visible: https://etd.repository.ugm.ac.id/home/detail_pencarian_downloadfiles/1685808 | | No measurement found |
| Contact time, strike position | No measurement found | | |
| Hornbostel-Sachs | DB "111"; as for saron | | estimate |

### 1.3 Bonang (kettle gongs)

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Kettle fundamentals | A Pertanika (2020) pelog bonang barung study lists kettle fundamentals; the summary gave "300.1 Hz" for the lowest kettle and "322.3 Hz" for the next, plus a garbled "512.8 Hz". Do not use without reading the table. | core.ac.uk PDF returned by the search: https://core.ac.uk/download/322381809.pdf (not opened) | measured but ambiguous |
| Perceived pitch | For 42 of 52 bonang tones of one gamelan (Kyai Parijata) the Melodyne fundamental matched the perceived pitch; the exceptions were mostly lower bonang barung tones, all adjusted upward | York University dissertation: https://yorkspace.library.yorku.ca/bitstreams/2b2b9ee4-7ff2-48b2-bfc4-00150c2454b4/download | measured (summary) |
| Partial ratios | No measurement found for bonang kettle partials. (Balinese gong studies show structural and acoustic modes can disagree: [BYU-1753]) | | No measurement found |
| T60 | No measurement found | | |
| Hornbostel-Sachs | DB "111"; a hanging/resting bossed gong is 111.241 in *recollection*, unverified | | estimate |

### 1.4 Gong ageng

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Balinese gong ageng wadon: beating | ~2.5 Hz when struck with a padded mallet, tied to a near 2:1 relation of the two principal axisymmetric modes | [PT-gong], [BYU-171] | measured (summary, Balinese) |
| Balinese gong ageng wadon: modal frequencies | 61.75, 92.00, 101.75, 121.25, 150.25, 153.25, 160.00, 162.50, 236.00 Hz (as listed by the summary, which grouped them in threes) | [BYU-171], [BYU-637] | measured (summary, Balinese) |
| Beating sources | Closely spaced structural modes plus beating from nonlinear response after the strike | [ADS-gong] | measured (summary) |
| Javanese gong, fundamental | 44.5 Hz for a single instrument at the Nusantara Museum, Delft; slow amplitude and frequency modulation of a few Hz in many partials. The page that carried it was not identifiable in the search output (candidate: [Gong-ageng-wiki]) | search summary | measured, low provenance |
| T60 | No measurement found (DB 5-12 s unsupported) | | No measurement found |
| Nonlinear mechanism | Amplitude-dependent frequency and beating (see [ADS-gong]) | | measured (abstract) |

### 1.5 Ombak and the tunings

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Ombak definition | Balinese metallophones are built in pairs; the female (kumpang) is tuned a few Hz below the male, giving a shimmering beat. Rate varies within a gamelan and between gamelans | [Ombak], [BYU-gamelan] | textbook |
| Typical beat rate | No single measured typical value retrieved (one gong example ~2.5 Hz above). Do not hardcode a global ombak in Hz | | No measurement found |
| Javanese slendro step sizes | In Surjodiningrat et al. 1972 (28 or 27 slendro gamelan, count differs by source) none had a step smaller than 214 cents (Alves's graph page). No average cent values obtained | https://pages.hmc.edu/alves/laras.html | measured (summary) |
| Pelog | Pelog saron intervals computed from Surjodiningrat et al. 1972, Table 6, p. 47 (York analysis); numbers not retrieved | https://yorkspace.library.yorku.ca/server/api/core/bitstreams/fd24ebf9-9779-4c5f-8167-30b26a30db2f/content | No measurement found |
| Spectrum-tuning theory | Sethares argues gamelan scales follow from the instrument spectra (dissonance curves); no numbers retrieved | https://sethares.engr.wisc.edu/ttss.html | textbook |

---

## 2. Chinese instruments

### 2.1 Guzheng

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Range | Strings 21 to 1: D2 = 73.41 Hz to D6 = 1174.7 Hz (21 strings, D major pentatonic; the same source also mislabels the scale G major) | "Acoustics of the Guzheng, Chinese Plucked Zither", BioResources (year not retrieved; result lists 2026): https://bioresources.cnr.ncsu.edu/?p=51862 | measured (summary) |
| Length | about 1.6 m (64 in) | https://en.Wikipedia.com/wiki/Guzheng | textbook |
| Spectrum | High strings show distinct partials; low strings show diffuse partials | same BioResources paper | measured (summary) |
| Body modes | No measurement found (DB 164.8 Hz is a recipe starting value). Modal approach: Rau and Smith, ISMA 2019 (https://ccrma.stanford.edu/~mrau/papers/ISMA2019_Rau_Smith.pdf) and arXiv 1910.05447 "An Efficient Modal-based Approach Towards Guzheng Sound Synthesis" note very little guzheng acoustics has been published | | No measurement found |
| T60, contact time, strike position | No measurement found | | |
| Nonlinear mechanism | Left-hand press raises pitch by raising tension (tension modulation) | general; for the koto see 3.1 | estimate |
| Hornbostel-Sachs | DB "314" (board zither). Guzheng, guqin, koto are normally classed 312.22-5 (half-tube zither with resonator, plucked), *recollection*, unverified | | estimate |

### 2.2 Guqin

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Open-string range | Seven open strings: 65 Hz (C2 = 65.4 Hz) to 147 Hz (D3); all fundamentals below 200 Hz | UBC PHYS341 qin page https://wiki.ubc.ca/Course:Phys341_2020/Qin and https://en.wikipedia.com/wiki/Guqin_tunings (the "research paper reports 65-147 Hz" statement was not traced to a named paper) | measured (summary), low provenance |
| Body modes | Bending and torsional modes at low frequency; radiation is dominated by string harmonics up to about 400 Hz (Waltham et al., Acoustics of the Qin, as summarised by UBC) | UBC page above | measured (summary) |
| Plate response | Peaks near 588 Hz when plucking strings 1 and 4 on simplified Catalpa ovata guqins (NTU 2020 thesis) | https://tdr.lib.ntu.edu.tw/bitstream/123456789/8179/1/U0001-1608202020422000.pdf | measured (summary) |
| Harmonics | 91 commonly used harmonic positions; sanyin = lifting left hand off after plucking (UBC) | Wikipedia Guqin; UBC | textbook |
| T60, contact time, silk string spectrum | No measurement found | | No measurement found |

### 2.3 Pipa

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Geometry | Height 102 cm, effective string length 72.5 cm | NYCU digital waveguide paper: https://ir.lib.nycu.edu.tw/bitstream/11536/18926/1/000295012900008.pdf (summary; second NYCU PDF 43193 also returned) | measured (summary) |
| Body response | Stanford course project hammer-tapped an ivory pipa: first and second partials are resonances; 3rd and 4th weak; 5th and 6th damped. Indicative only: https://ccrma.stanford.edu/~sandylin/220c/proj-body.html | | estimate (student project) |
| Radiation | JASA "Acoustic radiation from the pipa and yueqin" (angle and frequency, anechoic chamber, impact hammer); numbers not retrieved | https://bvbvf1.bib-bvb.de/vufind/PrimoRecord/cdi_scitation_primary_10_1121_1_4801410 | No measurement found (abstract only) |
| Inharmonicity | Higher notes show larger inharmonicity (UBC); the tuning listed there (thickest A4, thinnest A3) looks inconsistent and should not be used | https://wiki.ubc.ca/Course:PHYS341/Inharmonicity_in_Pipa_Strings | estimate |
| Tuning | DB A D E A retained (not contradicted, not confirmed by a source in this session) | | estimate |
| T60, contact time | No measurement found | | |

### 2.4 Erhu

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Soundbox | The python-skin membrane on one end splits each soundbox mode into an in-phase and an out-of-phase mode | UBC PHYS341 Erhu Acoustics: https://wiki.ubc.ca/Course:PHYS341/Erhu_Acoustics | textbook (course page) |
| Models | Waltham, "A simple model of the Erhu soundbox" (2018): https://phas.ubc.ca/node/10264 ; Samejima, Acoustical Science and Technology 44(3), 2023 finite-element string-soundbox model: https://www.jstage.jst.go.jp/article/ast/44/3/44_E2248/_article/-char/en ; laser-vibrometry bridge and membrane paper: https://webbut.unitbv.ro/index.php/Series_II/article/download/2840/2523 | | No numbers retrieved |
| Bridge/Helmholtz frequency, T60 | No measurement found | | No measurement found |
| Excitation | Bowed stick-slip (Helmholtz motion): textbook | Fletcher and Rossing 1998 | textbook |

### 2.5 Dizi

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Membrane effect on the resonator | The membrane lowers the resonance peak frequencies and reduces their magnitude; the extended transfer-matrix model (TMMI, mutual radiation between open holes) fits measured input impedance better | Luan, Wang, Scavone and Li, "Acoustic Characterization of the Resonator in the Chinese Transverse Flute (dizi)", arXiv 2409.04853 (2024), published JASA 2025 per the search summary: https://arxiv.org/html/2409.04853v2 | measured (summary) |
| Nonlinear membrane | Membrane modelled as a Duffing oscillator; boosts upper harmonics, narrows the playable range; subharmonics matter; the model fails to predict harmonics above 10 kHz; odd-harmonic predominance gives spectral-envelope jaggedness. A German 2003 dissertation, "The Chinese Membrane Flute Dizi: Physics and Perception of Its Sound" (Tsai, per the Scribd listing; Auhagen examiner) | https://www.scribd.com/document/251561769/The-Chinese-Membrane-Flute-Dizi-Physics-and-Perception-of-Its | measured (secondary, summary of a Scribd copy) |
| "4-7 kHz brightness boost" | One search attributed it to Auhagen 2005; a second search did not confirm it | | estimate (unconfirmed) |
| The 2025 linear paper | Nonlinear membrane effects explicitly out of scope; future work | arXiv 2409.04853 | measured (summary) |
| Hornbostel-Sachs | DB "421" (flute). | | estimate |

### 2.6 Suona

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| All parameters | No suona-specific measurement found (impedance, spectrum, bore). Only general conical double-reed theory (e.g. BYU double-reed input impedance paper https://physics.byu.edu/docs/publication/1526 and Campbell and Parks on Renaissance reed instruments, https://www.ioa.org.uk/system/files/publications/DM%20CAMPBELL%20R%20PARKS%20SOME%20ACOUSTICAL%20CHARACTERISTICS%20OF%20RENAISSANCE%20REED%20INSTRUMENTS.pdf). A conical-bore double-reed instrument has a full harmonic series (textbook) | | No measurement found |

---

## 3. Japanese instruments

### 3.1 Koto

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Pitch reference | One source lists the koto as tuned to A = 430 Hz | https://gagaku.stanford.edu/en/strings/koto | textbook (single source) |
| Pitch bend | Pressing the string to the left of the ji raises the pitch up to about one whole step | same page / Wikipedia Koto | textbook |
| Bridges | Movable inverted-Y bridges (ji) set the vibrating length; tension is fairly uniform | same | textbook |
| Hirajoshi | Tuning adapted from shamisen music by Yatsuhashi Kengyo | https://en.wikipedia.org/wiki/Hiraj%C5%8Dshi_scale | textbook |
| Measured spectrum | UBC project: a recorded B4 had fundamental 488 Hz plus non-harmonic peaks it attributes to body resonances. 488 Hz is neither B4 at A440 (494 Hz) nor at A430, so the reading is unreliable | https://wiki.ubc.ca/PHYS341/2024/Project4 | estimate |
| Decay | Adelaide PhD (Sanadzadeh 2019) has koto-sized model decay datasets; only the table of contents was seen: https://digital.library.adelaide.edu.au/dspace/bitstream/2440/124192/1/Sanadzadeh2019_PhD.pdf | | No measurement found |

### 3.2 Shamisen

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Sawari mechanism | The string repeatedly touches and leaves a small surface (unilateral constraint); the repelling force from the string's lateral elastic deformation is the key; high-frequency oscillation builds up gradually and eventually prevails over the whole string motion; the short-term spectrum stays nearly harmonic on the fundamental of the sawari-free string | Taguti, "Dynamics of simple string subject to unilateral constraint: A model analysis of sawari mechanism", Acoustical Science and Technology 29(3):203-214 (2008): https://www.jstage.jst.go.jp/article/ast/29/3/29_3_203/_article | measured/model (abstract via summary) |
| Spectral effect (chikuzen biwa, same mechanism) | Sawari intensifies partials from the 6th to the 20th and above and elongates their duration; amplitudes tracked to the 24th partial; a minute change in the contact surface shape changes the tone strongly | Taguti and Tohnai, Acoustical Science and Technology 22(3):199-208 (2001): https://www.jstage.jst.go.jp/article/ast/22/3/22_3_199/_article/-char/en | measured (summary) |
| Plectrum noise | A later paper adds a stick-slip plucking model for touch noise on the same string-constraint model | Acoustical Science and Technology 38(5), E1633: https://www.jstage.jst.go.jp/article/ast/38/5/38_E1633/_article/-char/en | model (summary) |
| Body peaks | A secondary summary says Kokubun et al. (2012) found resonances between 1 and 5 kHz and that sawari raises high-frequency level; not verified | Hosei University theses, e.g. https://hosei.ecats-library.jp/da/repository/00007716/%E5%A4%A7%E6%B1%9F%E8%80%95%E5%8F%B8.pdf | estimate (unverified) |
| Contact time, strike position, T60 | No measurement found (DB 0.4-1.2 s T60 unsupported) | | No measurement found |

### 3.3 Biwa

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Sawari | As in 3.2; the 2001 measurements were on a chikuzen five-string biwa with different sawari shaving depths | Taguti and Tohnai 2001 (URL above) | measured (summary) |
| Everything else | No measurement found | | No measurement found |

### 3.4 Shakuhachi

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Impedance | Measured input impedance of a "Bei Shu" shakuhachi (Nagano) for the standard fingerings of ro and tsu; being open at the excitation point it plays at impedance minima. Its impedance curve differs from the western flute (no narrow chimney, no short resonator upstream of the jet) | Wolfe group, UNSW: https://www.phys.unsw.edu.au/jw/shakuhachiresults.html and https://www.phys.unsw.edu.au/jw/JSV.pdf | measured (summary, no numbers) |
| Player's face | Radiation impedance of the face varies with playing position and changes tuning of the minima and the spectral response; measured with a probe in a cut-away instrument played by Riley Lee | same, and https://newt.phys.unsw.edu.au/jw/ASA.html | measured (summary) |
| Older measurement | Ando and Ohyagi: calculated vs measured input admittance peaks differ by under 3 cents and 3 dB on average | https://www.jstage.jst.go.jp/article/ast1980/6/2/6_2_89/_article/-char/en (or 7_2_99; the search did not say which) | measured (summary) |
| Harmonic amplitudes, T60 | No measurement found | | No measurement found |
| Hornbostel-Sachs | DB "421" is the group of flutes; end-blown notched flute is 421.111.12 in *recollection*, unverified | | estimate |

### 3.5 Taiko

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Head stiffness | Chemically treated cowhide Young's modulus about 3.5e9 Pa, so the head is a stretched plate (stiff membrane), not an ideal membrane | Suzuki, Yamaguchi and Izumi, "Theoretical and experimental studies on the resonance frequencies of a stretched circular plate: Application to Japanese drum diaphragms", Acoustical Science and Technology 30(5):348-354 (2009): https://www.jstage.jst.go.jp/article/ast/30/5/30_5_348/_article | measured (abstract via summary) |
| Measured modes | On a 48 cm nagado-daiko, stiffness had a negligible effect on the spacing of the lowest several resonance frequencies, contradicting theory | same | measured (summary) |
| Two-head coupling | Air between heads splits each shared resonance into an in-phase mode below and an out-of-phase mode above the single-membrane frequency (Suzuki and Hwang; page https://www.jstage.jst.go.jp/article/ast/29/3/29_3_215/_article, authorship of that exact page not confirmed) | | measured (summary) |
| Shallow drum | Obata and Tesima: single (0,1) mode at 195 Hz on a 29 cm turi-daiko (shallow, not a barrel taiko) | Rossing percussion review, https://typeset.io/pdf/acoustics-of-percussion-instruments-recent-progress-e5bc5xd7kk.pdf | measured (secondary) |
| T60 | No taiko measurement found (a 0.90 m Western bass drum was measured from 40 to 1000 Hz, not applicable). DB 0.8-2.5 s stays an estimate | | No measurement found |
| Strike position, contact time | No measurement found | | |
| Hornbostel-Sachs | DB "21" group; barrel drum 211.2x is plausible but unverified | | estimate |

---

## 4. Korean instruments

### 4.1 Gayageum

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| 12 vs 25 string | Study measured volume, decay time, pitch change and harmonics per string; the 25-string had better sustain, pitch stability and overtone richness (numbers not retrieved) | https://koreascience.kr/article/JAKO201029335102852.pdf (mapping of this ID to the study is from the search summary order, not confirmed) | measured (summary, no numbers) |
| Anjok | A 2014 paper models the relation between fundamental frequency and anjok (movable bridge) position, reducing error up to about threefold | https://koreascience.kr/article/JAKO201411560020111.pdf | model (summary) |
| FM synthesis | A 1997 three-operator FM model from gayageum analysis | https://www.koreascience.or.kr/article/JAKO199715875835624.pdf | model |
| Everything else | No measurement found | | |

### 4.2 Haegeum

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Top plate and bridge | Overtones near the top-plate resonance can exceed the fundamental when the plate resonance lies above it; tone is better with the bridge in the middle of the top plate and higher string tension | https://koreascience.kr/article/JAKO199015875837066.pdf | measured (summary) |
| Body transfer | 2007 study measured acoustic transfer functions of the body by impulse response (values not retrieved) | https://koreascience.kr/article/JAKO200709906380558.pdf | measured (summary, no numbers) |
| Cepstral/formant synthesis | 2009 | https://koreascience.kr/article/JAKO200931559903285.pdf | model |

---

## 5. Southeast Asian instruments

### 5.1 Angklung

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Physics | Sound comes from bamboo tubes (not a struck bar): a rattle carries two or three tubes, two tuned an octave apart. The DB's "free-free bar ... modes 1 : 2.757 : 5.404 struck by a mallet" resonator model is therefore the wrong physical picture for a shaken angklung | Siswanto, Tam and Kasron (2012), International Journal of Acoustics and Vibration: three-rattle angklung C5-C6, four dominant components per tube, one tube an octave above the other two (summary) | measured (summary) |
| C5 tube pair | Played separately the long and short tubes gave 528 Hz and 1095 Hz; played together 546 Hz and 1093 Hz (about 2:1 only when coupled); coupling shifts pitch | Hamdan et al. (2022), "Study on vibro-acoustic characteristics of bamboo-based angklung instrument", BioResources 17(1):1670: https://bioresources.cnr.ncsu.edu/wp-content/uploads/2022/01/BioRes_17_1_1670_Hamdan_RZM_Study_Vibro_Acoustic_Charact_Bamboo_Angklung_Inst_19501.pdf | measured (summary, single pair) |
| Pitch model | Non-cylindrical rattle tube modelled as a modified cylindrical tube | Arifin and Pribadi (2019), Acoustical Science and Technology 40(3): https://www.jstage.jst.go.jp/article/ast/40/3/40_E1809/_article/-char/en | model |
| T60 | No measurement found | | |
| Hornbostel-Sachs | DB "11" group is right; a shaken idiophone (112.x) is the likely class, *recollection*, unverified | | estimate |

### 5.2 Dan bau and dan tranh

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| All parameters | No measurement found for either instrument (rod bending, harmonic pluck, string tuning, T60). General string theory only: harmonics are near-integer multiples when the string is not stiff (CCRMA https://ccrma.stanford.edu/~jos/lab_inst/Part_4_Frequency_Content.html). Wikipedia lists the dan bau as a monochord-family descendant | | No measurement found |

### 5.3 Khim (hammered dulcimer; yangqin as measured proxy)

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Yangqin soundboard | Crowned about 4 cm, seven unequally spaced transverse ribs; measured modes agree with analytical prediction; modes studied 100-700 Hz; impedance differs between bass and treble bridges | Tsai, "Vibrations of a yangqin soundboard", Northern Illinois University thesis 1991 (https://huskiecommons.lib.niu.edu/allgraduate-thesesdissertations/6648) and ASA 1994 abstract https://auditory.org/asamtgs/asa94mit/5pMU/5pMU4.html | measured (summary) |
| Overtones | In a 47-course, 5-bridge yangqin the overtones were often not harmonic: deviation from harmonic values from about 6% to 70% by course | "The Yangqin: Acoustical Study of a Chinese Dulcimer", BioResources: https://bioresources.cnr.ncsu.edu/resources/the-yangqin-acoustical-study-of-a-chinese-dulcimer/ | measured (summary; "70%" looks large, verify) |
| Decay | Vienna (mdw) hammered-dulcimer decay work uses a solenoid-driven striker; numbers not retrieved: https://iwk.mdw.ac.at/ffg-dulcimer/?l=en | | No measurement found |
| Khim body mode | DB 293.7 Hz has no support; measured yangqin board modes fall in 100-700 Hz | Tsai above | estimate |
| Hornbostel-Sachs | DB "314.122" is consistent with a struck board zither (*recollection*: 314.122-4); keep | | estimate |

### 5.4 Ranat ek

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| 7-equal theory | 7 equal steps of 171.43 cents, from A. J. Ellis (1885) | Garzoli, "The Myth of Equidistance in Thai Tuning", Analytical Approaches to World Music 4(2), 2015: https://www.oldaawmjournal.iftawm.org/articles/2015b/Garzoli_AAWM_Vol_4_2.pdf | textbook |
| Ellis's measurements | Only 21 of 52 measured intervals lay between 160 and 179 cents; he believed the bars had wax-tuning drift | same | measured (secondary) |
| Recent FFT | Musib, Hamdan, Mohamad Said and Sinin, "Thailand ranat xylophone: Analysis of the musical scale system", BioResources 20(4):10838-10857 (2025): non-tempered heptatonic system, not Western equal temperament: https://bioresources.cnr.ncsu.edu/?p=50617 | | measured (summary) |
| Recording study | Intervals roughly equal, near 171 cents | https://musik-for.uol.de/weltstimmung/07Ostasien/Blatt07-Thailand.pdf | measured (summary) |
| T60, contact time, bar modes | No measurement found | | |

### 5.5 Khaen

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Reed-pipe coupling | In Eastern free-reed instruments the sounding frequency lies above both the reed's natural frequency and the pipe's resonance (first impedance peak) | Cottingham and co-workers, Physics Today feature: https://physicstoday.aip.org/features/acoustics-of-free-reed-instruments ; Dieckman, JASA 2006 (summary) | measured (summary) |
| Pitch control | A finger hole that destroys the pipe resonance keeps the reed silent until covered; tuning slots set fine pitch | Doktorski essay: https://www.henrydoktorski.com/free-reed/essays/khaen.html | textbook |
| Impedance | Input impedance of Asian free-reed mouth organs: https://bvbvf1.bib-bvb.de/vufind/PrimoRecord/cdi_crossref_primary_10_1121_1_4787404 ; measured vs calculated sounding frequencies agree well (Cottingham and Dieckman, 2009) | | measured (abstract) |
| Tuning | Individual khene tubes measured by FFT matched the diatonic scale closely (Musib et al. 2025): https://bioresources.cnr.ncsu.edu/?p=50278 | | measured (summary) |
| Mistuned pipes | Slightly mistuned pipes synchronise (Martin, Nash, Cottingham 2019) | https://acoustics.org/pressroom/httpdocs/160th/cottingham.html (ASA lay paper page) | measured (summary) |
| Reed detuning/beat | DB says "paired reeds slightly detuned, beating": no measurement found | | No measurement found |

---

## Decisions taken from this research

Recommended corrections to `knowledgebase/world_instruments_db.json`. Where only "annotate" is given, the number is
not replaced because nothing measured was found; the change is to the status/provenance text. Nothing was edited.

| id | field | current | recommended | source |
|---|---|---|---|---|
| guzheng | musical_profile.midi_range | [40, 91] | [38, 86] (D2 73.41 Hz to D6 1174.7 Hz) | BioResources guzheng paper https://bioresources.cnr.ncsu.edu/?p=51862 |
| guzheng, koto, gayageum, dan_tranh | hornbostel_sachs.code | "314" | "312.22-5" (half-tube zither, plucked) after verifying against a Hornbostel-Sachs listing; 314 is the board zither class and fits khim, not these | recollection, unverified; open a primary listing first |
| guqin | musical_profile.midi_range | [31, 79] | [36, 79] (open strings 65-147 Hz = C2-D3, MIDI 36-50; harmonics extend upward) | UBC qin page https://wiki.ubc.ca/Course:Phys341_2020/Qin ; Wikipedia Guqin tunings |
| guqin | dominant_body_modes_hz | [98.0] | keep as estimate; add note "low bending and torsional modes; radiativity appreciable only above about 400 Hz; plate peak near 588 Hz seen when plucking strings 1 and 4" | UBC page; NTU 2020 thesis |
| guqin, guzheng, koto, shamisen, biwa, pipa, erhu, dizi, shakuhachi, suona, taiko, haegeum, gayageum, dan_bau, dan_tranh, bonang, gender, saron, khaen | typical_t60_s | various | No measurement found for any of them: keep the numbers but set `values_status` to "estimate, no measurement found (research_world_instruments_east_southeast_asia.md)" | this report |
| saron | acoustics_and_sound.resonator_physics / ratios | 1 : 2.757 : 5.404 : 8.933 | keep for Javanese saron (matches the rectangular-bar fit) and annotate that Balinese bars vary and some modes are absent; add that most overtones die within about 1 s while the fundamental rings 1.0-2.5 s (keep T60 [1.0, 2.5] as the fundamental's value) | J-STAGE ast1980/14/6; BYU 639 |
| saron, gender, bonang, angklung, ranat_ek | excitation_physics contact time (0.4-0.5 ms) | 0.4-0.5 ms | No measurement found. Mark as estimate. Hertz-contact mallet theory (Chaigne and Doutaut 1997) implies ms-range contact for felt/rubber mallets; verify in the paper before changing | https://data.zhenzhi.com/details/1/861554596 |
| gender | resonator_physics | "tuned tube or open frame" | Add: each tube is stopped with a plug (unique length), tuned to the bar's fundamental; expect odd tube harmonics added to the bar spectrum | Grinnell item/1222; tuning-list post (low confidence) |
| gong_ageng | dominant_body_modes_hz | null | For a Balinese gong ageng wadon: [61.75, 92.00, 101.75, 121.25, 150.25, 153.25, 160.00, 162.50, 236.00]; Javanese Delft gong fundamental 44.5 Hz. Label both as single-instrument exemplars | BYU thesis 171; PT-gong; search summary for Delft |
| gong_ageng | inharmonicity_or_buzz | "shimmering partials" | Add: beating about 2.5 Hz from near-2:1 axisymmetric modes and close structural modes; slow AM/FM of a few Hz on Javanese partials; amplitude-dependent nonlinear response | PT-gong; ADS-gong |
| gong_ageng | typical_t60_s | [5.0, 12.0] | annotate: no measurement found | this report |
| (ombak modelling) | any detune/beat parameter for paired metallophones | none | Do not use one global Hz value: female tuned a few Hz below male, rate varies within and between gamelans; keep a per-piece parameter | Ombak page; BYU-gamelan |
| slendro/pelog presets | tuning data | not given in DB | note: slendro measured steps in 27/28 Javanese gamelan were never below 214 cents; use per-gamelan tables, not a global average (Surjodiningrat et al. 1972, Table 6 for pelog sarons) | https://pages.hmc.edu/alves/laras.html |
| angklung | acoustics_and_sound.resonator_physics and excitation_physics | "struck wooden bar, free-free 1 : 2.757 : 5.404, closed tube or gourd" | Replace with a shaken pair or triple of bamboo tubes, two tuned about an octave apart (measured 528 and 1095 Hz separate, 546 and 1093 Hz coupled for one C5 rattle). Model as coupled tube modes; remove the free-free bar ratios | Hamdan et al. 2022 BioResources 17(1):1670; Siswanto et al. 2012 |
| angklung | hornbostel_sachs.code | "11" | keep "11" or refine to a shaken idiophone class (112.x) after verification | recollection, unverified |
| shamisen, biwa | acoustics_and_sound.inharmonicity_or_buzz | "String stiffness gives slightly sharp upper partials" | Add: sawari is a unilateral-constraint contact; strengthens and prolongs partials 6 to 20 and above (measured to the 24th partial); a minute change in contact shape changes the tone; high-frequency components build gradually | Taguti 2008 AST 29(3):203; Taguti and Tohnai 2001 AST 22(3):199 |
| shamisen | dominant_body_modes_hz | [261.6] | annotate: no measurement found; a secondary report places body resonances between 1 and 5 kHz (unverified) | Hosei theses |
| dizi | acoustics_and_sound.inharmonicity_or_buzz / resonator_physics | "near-harmonic; strong breath noise" | Add: membrane over the extra hole lowers the tube resonance peaks and reduces their magnitude; nonlinear (Duffing-type) membrane response boosts upper harmonics (including odd-harmonic predominance and subharmonics), limited by the model above 10 kHz | arXiv 2409.04853; Scribd dissertation summary |
| shakuhachi | resonator_physics | "open tube, all harmonics" | Add: operates at impedance minima, open at the blowing end, so the player's face/lip radiation load changes tuning (meri/kari) and spectrum; impedance differs from a western flute | UNSW shakuhachi page |
| khaen | resonator_physics / inharmonicity_or_buzz | "paired reeds slightly detuned" | Replace "paired detuned" with: sounding frequency lies above both the reed's natural frequency and the pipe's first resonance; slightly mistuned pipes can synchronise instead of beating | Physics Today free-reed feature; ASA lay paper |
| taiko | resonator_physics | "large membrane over a deep barrel" | Add: head is a stiff membrane (Young's modulus about 3.5e9 Pa); two-head coupling splits shared modes into in-phase (lower) and out-of-phase (higher); keep T60 [0.8, 2.5] as estimate | Suzuki, Yamaguchi, Izumi 2009 AST 30(5):348 |
| koto | musical_profile.typical_tuning | "hirajoshi or similar" | add reference pitch note "one source gives A about 430 Hz"; pitch can be raised up to about a whole step by pressing left of the ji | Stanford gagaku page |
| khim | dominant_body_modes_hz | [293.7] | annotate as unsupported; measured yangqin soundboard modes lie in 100-700 Hz | Tsai thesis 1991 / ASA 1994 abstract |
| khim | inharmonicity_or_buzz | "mild stiffness dispersion" | add: measured yangqin overtone deviation from harmonic ranges about 6% to 70% by course (verify before relying) | BioResources yangqin paper |
| ranat_ek | typical_tuning | "Seven-tone equidistant tuning (Thai), approximately" | keep "approximately"; add: 7-equal is 171.43 cents but only 21 of 52 intervals Ellis measured fell between 160 and 179 cents, and a 2025 FFT study found a non-tempered heptatonic system | Garzoli 2015; Musib et al. 2025 |
| haegeum | acoustics_and_sound | mostly null | add: bridge placement mid top plate and higher tension give better tone; top-plate resonance can raise an overtone above the fundamental | JAKO199015875837066 |
| dan_bau, dan_tranh | all | starting values | No measurement found; leave as starting values and say so | this report |

## What could NOT be found

- No primary full text was read (all fetch hosts blocked). Every row is via search summaries.
- No suona, dan bau or dan tranh measurements; no erhu, guzheng, koto, pipa body-mode tables; no taiko T60;
  no measured T60 for gender, saron, bonang or gong ageng (Javanese); no measured typical ombak rate.
- No numeric slendro/pelog averages (Surjodiningrat 1972 table not retrieved); no bonang partial ratios.
- No mallet or plectrum contact times in milliseconds, and no strike-position measurements for any instrument.
- Hornbostel-Sachs codes could not be confirmed from a source; the proposed 312.22-5 for the half-tube zithers and
  other refinements are from memory and need checking.
- Network hosts to allow for follow-up: physics.byu.edu, www.phys.unsw.edu.au, arxiv.org, www.jstage.jst.go.jp.
