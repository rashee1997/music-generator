# Research: South Asian and Middle Eastern instruments, acoustics for `world_instruments_db.json`

Date: 2026-12-02. Scope: sitar, sarod, saraswati veena, rudra veena, sarangi, esraj, tanpura, bansuri, shehnai, nadaswaram, tabla, mridangam, ghatam, pakhawaj, kanjira, harmonium, santoor, oud, qanun, kemenche, ney, duduk, setar, tar, daf, darbuka, morin khuur, dombra.

## Method and honest limits (read first)

- WebFetch could not reach any host (arxiv.org, en.wikipedia.org, newt.phys.unsw.edu.au all returned DNS failures: the session network does not allow them). Only WebSearch result summaries were available. Therefore **no paper was opened in full**. Every number below is a figure stated in a search-result summary of the page named in the Source column; each URL is one that the search actually returned. Confidence "textbook" or "measured" therefore means "the cited source says so", not "I verified the table".
- Where a figure comes from a university course wiki (UBC PHYS341 student pages) it is labelled `estimate (course wiki)`, because it is not peer reviewed.
- Hornbostel-Sachs codes are only listed as confirmed when a search result showed the code. Codes I know from memory but could not confirm are marked `unconfirmed`.
- For most instruments **No measurement found** for T60, contact time and strike position. These DB values stay "starting value".
- Fletcher and Rossing (1998), Rossing's "Acoustics of Drums" (Physics Today 45(3), 1992) and Rossing's "Science of Percussion Instruments" (2000) appeared as citations in results; I did not read their tables, so none of their numbers are used.

Source keys used below:

- [UBC-Tabla] Course:Phys341 2020/Tabla, https://wiki.ubc.ca/Course:Phys341_2020/Tabla
- [UBC-Oud] Course:Phys341 2020/Oud, https://wiki.ubc.ca/Course:Phys341_2020/Oud
- [UBC-Sarangi] How the Sympathetic Strings of the Sarangi Help Mimic the Human Voice (PHYS341 2016W T2), https://wiki.ubc.ca/Course:PHYS341/Archive/2016wTerm2/HowtheSympatheticStringsoftheSarangiHelpMimictheHumanVoice
- [PercNotes] Percussive Notes 29(3), Feb 1991, pp. 59-61 (tabla article), https://chandrakantha.com/?p=16053
- [R&S54] Ramakrishna and Sondhi 1954, "Vibrations of Indian musical drums regarded as composite membranes", https://repository.ias.ac.in/39763
- [Ram57] Ramakrishna 1957, "Modes of vibration of the Indian drum dugga or left-hand thabala", https://repository.ias.ac.in/39762
- [Eigen] "The eigenspectra of Indian musical drums", https://arxiv.org/pdf/0809.1320 (seen only in search summary)
- [Patranabis] "Harmonic and Timbre Analysis of Tabla Strokes", https://arxiv.org/pdf/1510.04880 (search summary only)
- [MridReview] Sivaraman, Ramasami, Naresh, "Musical Excellence of Mridangam: an introductory review", https://arxiv.org/pdf/2307.09425
- [Dugu] Maugeais and Dalmont 2024, duduk, Acta Acustica, https://acta-acustica.edpsciences.org/10.1051/aacus/2024037
- [DAFx16] van Walstijn, Bridges, Mehes 2016, "A Real-Time Synthesis Oriented Tanpura Model", https://pureadmin.qub.ac.uk/ws/files/94023894/25_DAFx_16_paper_08_PN.pdf
- [ISMA14] van Walstijn and Chatziioannou 2014 (tanpura string/bridge contact), https://pureadmin.qub.ac.uk/ws/files/10528686/isma14a.pdf
- [ISMIR22] ISMIR 2022 late-breaking paper, recorded vs virtual sitar, https://archives.ismir.net/ismir2022/latebreaking/000022.pdf
- [HS-Wiki-Chord] List of chordophones by Hornbostel-Sachs number, https://en.wikipedia.com/wiki/List_of_chordophones_by_Hornbostel%E2%80%93Sachs_number
- [HS-Wiki-Sitar] https://Www.Wikipedia.org/wiki/Sitar
- [HS-Wiki-Rudra] https://en.wikipedia.org/wiki/Rudra_veena
- [HS-Wiki-Setar] https://en.Wikipedia.com/wiki/Setar
- [NMM-Veena] National Music Museum, saraswati veena object record, https://emuseum.nmmusd.org/objects/5837/saraswati-veena
- [UNSW-DR] Double reed acoustics, J. Wolfe, https://newt.phys.unsw.edu.au/jw/double-reed-acoustics.html

---

## Sitar

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| H-S code | 321.321 (composite chordophone, necked bowl lute, sounded with plectrum) | [HS-Wiki-Sitar] | textbook (encyclopedia) |
| Strings | 7 main strings: 1 melody (baj tar) plus others; 2-3 chikari drones; 11-13 sympathetic (tarab) | https://ragajunglism.org/ragas/instruments/sitar/ and search summary of Wikipedia | textbook |
| Chikari tuning | Sources disagree: Sa of mandar and tar saptak, or Ma; seventh sometimes Pa. Sa itself is not standardized (C4 used only as an illustration) | https://ragajunglism.org/tunings/menu/jacks-chikari/ and https://groups.google.com/g/rec.music.indian.classical/c/I-XTW4Ddnj8 | textbook (low) |
| Nonlinear mechanism | Wide, curved flat jawari bridge: string grazes the bridge, producing a one-sided inelastic constraint; Raman (1921) noted the Young-Helmholtz rule (missing harmonics at the pluck node) does not hold for the sitar | Burridge, Kappraff, Morshedi, "The sitar string, a vibrating string with a one-sided inelastic constraint", SIAM J. Appl. Math 42(6), 1982 (citation only seen); Raman 1921 via https://pureadmin.qub.ac.uk/ws/files/10528686/isma14a.pdf | textbook |
| Sympathetic string decay | Real sitar sympathetic strings (thin steel) ring longer than in a recorded-vs-virtual comparison; their pitch is fixed while played strings change | [ISMIR22] | estimate (qualitative) |
| T60 | No measurement found | | |
| Contact time / pluck position | No measurement found | | |
| Body mode | No measurement found (DB 164.8 Hz is a recipe value) | | |

## Sarod

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| H-S code | Not confirmed by any result. Wikipedia places it among necked lutes with the sitar; code unconfirmed | | |
| Sympathetic strings | Some taraf strings sit on small flat jawari bridges like the sitar's | https://ragajunglism.org/ragas/instruments/sitar/ (search summary) | textbook (low) |
| T60, body modes, plectrum contact | No measurement found | | |

## Saraswati veena

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Strings / frets | 7 strings (4 melody, 3 rhythm/drone), 24 frets | [NMM-Veena] | measured (one museum object, c. 1900-1920) |
| Melody string sounding length | 704 mm; fretboard length 570 mm; bridge height 34 mm (one museum example). A dealer listing gives about 800 mm (31.5 in) scale, so the two disagree: figure varies by maker | [NMM-Veena], https://www.thomann.co.uk/thomann_nataraj_saraswati_veena.htm | measured (one object) / estimate |
| Main-string bridge | Wide parabolic jawari bridge (same family as sitar and rudra veena) | https://ragajunglism.org/ragas/instruments/sitar/ (search summary) | textbook (low) |
| Sa reference Hz, T60, body mode | No measurement found | | |
| H-S code | Not confirmed | | |

## Rudra veena

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| H-S code | **311.222** (stick zither with several resonator gourds) is the Wikipedia infobox value; the text also calls it a stick or tube zither | [HS-Wiki-Rudra] | textbook (encyclopedia) |
| Resonators | Two gourds (tumba) | search summary of [HS-Wiki-Rudra] | textbook |
| T60, body mode (DB 90 Hz), pluck contact | No measurement found | | |

## Sarangi

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Sympathetic string count | 35 (Sahapedia) to 37 total sympathetics (Wikipedia), with 3 playing gut strings | https://sahapedia.org/sites/default/files/2019-03/The%20Sarangi%20Family.pdf ; https://en.wikipedia.org/wiki/Sympathetic_string | textbook |
| Spectrum envelope | Most energy 200 to 4000 Hz, peak near 315 Hz (compared with male voice 100-1800 Hz, peak 315 Hz) | [UBC-Sarangi] | estimate (course wiki) |
| Sympathetic tuning | Solo: right-hand tarabs follow the raga scale from the keynote; accompaniment: chromatic | [UBC-Sarangi] | estimate (course wiki) |
| Effect of taraf | Modulation between harmonics, slow decay, sustained quality; HAL paper "Bowed strings and sympathy, from violins to indian sarangis" compares sarangis with and without taraf | [UBC-Sarangi], https://hal.archives-ouvertes.fr/hal-00810608 | estimate / textbook |
| H-S code | DB has class 321; bowed necked lute suffix unconfirmed | | |
| T60 | No measurement found | | |

## Esraj

No measurement found for any parameter (T60, body modes, H-S code). Sympathetic string count in DB (12-15) is not confirmed by any result.

## Tanpura

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Nonlinear mechanism | Jivari: string passes over a flat bridge with a thread placed between string and bridge; contact is a distributed one-sided impact that produces the band of overtones that fall in frequency as the string decays. A 1D model fails to reproduce the strong dependence on thread placement; 2D model adds string polarisation coupling and bridge friction | [ISMA14], [DAFx16], Bridges and van Walstijn, ViennaTalk 2015, https://viennatalk2015.mdw.ac.at/proceedings/ViennaTalk2015_submission_72.pdf | measured/modelled (papers) |
| Model parameters used | Sound examples use a C3 string; thread position given as fraction of string (xe = L/2, we = L in the example) | https://sandormehes.github.io/dafx16.html (search summary) | textbook |
| T60 | No measurement found (DB 6-12 s is an unverified starting value; the cited DAFx paper has a damping section but its numbers were not visible to me) | [DAFx16] | |
| Tuning Pa-Sa-Sa-Sa(low) | Not confirmed by any result | | |
| Pluck contact, body mode | No measurement found | | |

## Bansuri

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Acoustic model | Open-ended air column, edge-tone jet; effective length set by open holes; low fundamental needs longer tube | https://acoustics.org/tag/flute/ and related ASA bansuri item (DOI 10.1121/10.0038290, not opened) | textbook (low) |
| Holes | 6 or 7 finger holes, spaced fairly evenly (general statement) | search summary of https://acoustics.org/tag/air-flow/ | estimate |
| Range | About three octaves, octave chosen by blow angle and beam width | search summary of same | estimate |
| Hole positions, per-note Hz, spectrum | No measurement found | | |
| H-S code | DB 421 (edge-blown flute); consistent with "flutes = edge-blown aerophones" but a full code was not shown | | |

## Shehnai

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Reed | Wikipedia says shehnai uses a quadruple reed; the nadaswaram uses a double reed (Wikipedia statement seen via search summary; check) | https://en.wikipedia.org/wiki/Nadaswaram | textbook (encyclopedia, low) |
| General double-reed behaviour | Reed closing contributes high harmonics, so fundamental is often weaker than higher harmonics, especially in low range; conical double reeds are strongly nonlinear | [UNSW-DR] | textbook |
| Pitch/spectrum measurement | No measurement found | | |
| H-S code | DB 422; not confirmed (I recall 422.112 but unconfirmed) | | |

## Nadaswaram

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Bore | Conical with a flaring wooden bell that acts as an impedance transformer | Britannica https://www.britannica.com/art/nagaswaram ; IJRASET paper by Sivasankar Subramanian Kombu, https://www.ijraset.com/fileserve.php?FID=33267 | textbook |
| Model | Linear resonator (bore) coupled to a nonlinear reed generator; spectral analysis of a nadaswaram ("Paari") exists in that paper, values not visible | IJRASET paper above | measured (not read) |
| Conical bore harmonics | Conical bore shows no clear odd/even preference, roughly, for the first few harmonics (shawm measurement) | Campbell and Parks, Proc. IOA, https://www.ioa.org.uk/system/files/publications/DM%20CAMPBELL%20R%20PARKS%20SOME%20ACOUSTICAL%20CHARACTERISTICS%20OF%20RENAISSANCE%20REED%20INSTRUMENTS.pdf | measured (shawm, analogue) |
| Fundamentals, bell resonance Hz | No measurement found | | |

## Tabla

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Mode structure | Raman: dayan spectrum of five near-harmonic modes (fundamental plus four overtones); later analysis also sees four further overtones. Eigenvalues of a composite-membrane model agree with Raman's measured values within about 10% | [R&S54], [Eigen], [Patranabis] (via search summaries) | measured / textbook |
| Dayan example stroke (tin/tun) | Fundamental about 300 Hz with other peaks near 550 Hz and 810 Hz. Ratios 1.83 and 2.7, **not** 2:3 | [UBC-Tabla] | estimate (course wiki, one drum) |
| Bayan ghe/ge | Pitch about 100 Hz, other peaks about 290 Hz and 450 Hz (ratios 2.9 and 4.5) | [UBC-Tabla] | estimate (course wiki) |
| Muted "Na" | Essentially no fundamental; pronounced third harmonic at 783 Hz. Fundamental is normally about one whole step above the pitch the drum is tuned to | [PercNotes] | textbook (one article) |
| Bayan | Very few overtones; eccentric loading means the boundary problem is not separable, only perturbation methods | [Ram57], [UBC-Tabla] | textbook |
| Nonlinear mechanism | Syahi (central loaded paste) gives near-harmonic modes (composite membrane) | [R&S54] | textbook |
| T60 | No measurement found | | |
| H-S code | Sources conflict: Wikipedia lists 211.12; Grinnell/MIMO entry lists 211.11. DB group-level "21" is safe | https://www.Wikipedia.org/wiki/Tabla ; https://omeka-s.grinnell.edu/s/MusicalInstruments/item/929 | textbook (conflict) |

## Mridangam

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Mode structure | First nine normal modes give five very nearly harmonic tones; higher overtones noticeably anharmonic. First few modes of the tonal head tuned approximately harmonic | [MridReview] (Raman and coworkers cited); https://arxiv.org/pdf/2307.09425 summaries | textbook |
| Stroke frequency ratios | dheem : chappu about 0.534; nam : chappu about 1.5 | [MridReview] | measured |
| FE study | First 3 modes axial; first non-axial mode at 896 Hz (one finite-element paper, https://dialnet.unirioja.es/descarga/articulo/8359921.pdf, summary only, which drum unknown) | | estimate |
| Syahi thickness | Thinner loading seems to give better tone (qualitative; no numbers) | search summary of a conference article on mridangam construction | estimate |
| T60 | No measurement found (the review mentions a first-order decay rate constant for dheem, value not visible) | | |
| H-S code | A list gives 211.212 for madhalam/maddale (grouped with mridangam); DB group "21" retained; the 211.222 I was asked about is not confirmed | https://Www.wikipedia.org/wiki/List_of_musical_instruments | textbook (low) |

## Ghatam

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Construction | Clay baked with brass or copper filings and a little iron filings; pitch depends on pot size; pitch can be altered slightly by plasticine or water | https://en.wikipedia.org/wiki/Ghatam | textbook (encyclopedia) |
| Sound mechanism | Two resonances: the shell rings when struck, and the cavity gives a much lower Helmholtz resonance. **There is no membrane head** | https://chandrakantha.com/music-and-dance/instrumental-music/indian-instruments/ghatam | textbook |
| Clay pot analogue | Resonance frequencies of acoustic clay pots 237 to 444 Hz (different vessels, not ghatams) | search summary, https://paginas.fe.up.pt/%7Ecarvalho/icsv9.pdf (unverified match) | estimate |
| Helmholtz scaling | Frequency falls with volume | https://arxiv.org/pdf/1806.08857.pdf (banjo pot, analogue) | textbook |
| Ghatam T60, mode Hz | No measurement found | | |

## Pakhawaj

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Bass head | Fresh wheat-flour dough paste applied for each performance (not permanent like tabla) | https://en.wikipedia.org/wiki/Pakhavaj (search summary) | textbook |
| Treble head | Paste of boiled rice, manganese dust or iron filings with tamarind juice; thickness variation gives at least two tones a semitone apart depending on strike position; fine tuning by gajra ring | https://www.wikipedia.com/wiki/Pakhwaj (search summary) | textbook |
| Mode Hz, T60 | No measurement found (Raman 1935 "The Indian Musical Drums" is the primary source; not retrieved) | | |

## Kanjira

H-S: a list shows 211.311 (frame drum) for kanjira and daf (https://Www.wikipedia.org/wiki/List_of_musical_instruments, search summary, textbook-low). Lizard-skin head, jingle details, mode Hz and T60: **No measurement found**.

## Harmonium

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Mechanism | Free reed: tongue swings through slot, chops air stream, rich overtones near integer ratios; no pipe resonator in Western types | Cottingham, Physics Today, https://physicstoday.aip.org/features/acoustics-of-free-reed-instruments | textbook |
| Pressure dependence | Frequency falls as blowing pressure rises (small rise at very low pressure); sounding frequency is somewhat below the tongue's natural frequency. Basis for pitch bending | same; https://wiki.ubc.ca/Course:PHYS341/Archive/2016wTerm2/HarmoniumPitchBending | textbook / estimate |
| Reed layout | One reed per key, separate chamber per reed | UBC page above | estimate |
| Tuning standard (e.g. A=440 or other), partial amplitudes, H-S suffix | No measurement found (I recall 412.132 but unconfirmed) | | |

## Santoor

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Strings | Classic: 25 bridges x 4 strings (about 100). Shivkumar Sharma's concert instrument: 29 bridges x 3 strings, with guitar strings in the bass, 84 total. Another account: 31 bridges, over 90 strings | https://www.wikiwand.com/en/Santoor and https://en.wikipedia.org/wiki/Santoor | textbook (sources disagree) |
| Range | About 2.5 to 3 octaves, or about 33 semitones | https://ragajunglism.org/ragas/instruments/santoor/ (summary) | textbook |
| Mallets | Light mezrab held between index and middle fingers; struck close to or away from bridges, giving different tones; palm damping | search summary of https://en.wikipedia.org/wiki/Santoor | textbook |
| Strike position fraction (DB 1/8), contact time (DB 1.5-3.5 ms), T60, body modes (DB 182/405/1140/2680 Hz) | No measurement found | | |
| H-S | DB 314.122; not confirmed by any result | | |

## Oud

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Body modes | Primary air mode about 150 Hz; primary wood mode about 220 Hz; radiation dominated by these two; found by damping strings and striking the bridge | [UBC-Oud] | estimate (course wiki) |
| Decay | Higher harmonics decay faster than lower, so timbre shifts over time | [UBC-Oud] | estimate |
| Strings | Gut or nylon: internal damping dominates (general statement, not oud-confirmed) | search summary of string acoustics sources | estimate |
| H-S | 321.321 (necked bowl lute) is the class for lutes of this type per the Wikipedia list; oud code not shown | [HS-Wiki-Chord] | textbook (low) |
| T60 s, pluck contact, strike fraction | No measurement found | | |

## Qanun

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Construction | Skin/membrane patch beside the top plate under the bridge; strings grouped in threes | Turkish kanun FEM/modal study, https://dergipark.org.tr/tr/download/article-file/1354985 (frequency values not visible) | textbook (low) |
| Body mode (DB 220 Hz), T60, plectrum contact | No measurement found | | |
| H-S | DB 314; I was told 314.122 for the santur; qanun unconfirmed | | |

## Kemenche (kamancheh)

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| H-S | The kamancheh is listed as 321.321 in the Wikipedia list; this conflicts with bowed lute convention (321.322, from memory, unconfirmed) | [HS-Wiki-Chord] | textbook (low, flagged) |
| Body modes, T60, tuning | No measurement found. Related: erhu vs violin high-speed camera study of bridge motion, https://acoustics.org/comparing-the-chinese-erhu-and-the-european-violin-using-high-speed-camera-measurements-florian-pfeifle/ (method only) | | |

## Ney

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Construction | Hollow cane/reed, 5-6 finger holes plus one thumb hole; pitch varies by region | https://Wikipedia.com/wiki/Ney | textbook |
| Turkish mansur length | 780 mm (one table) or 806 mm (Erguner/Folkways notes); dügah tone about A (440 Hz diapason) in one source; another source says mansur gives rast (concert G) with all holes covered. Sources conflict | https://folkways-media.si.edu/docs/folkways/artwork/UNES08204.pdf ; https://www2.umbc.edu/eol/tmq/tamer/tuning.html | textbook (conflict) |
| Blowing | Turkish ney: sources disagree whether rim-blown oblique or end-blown notched; Fischer and Bader 2017 JASA simulated the flow | https://www.kulturwissenschaften.uni-hamburg.de/sm/personen/fischer/publikationen/2017fischer-jasa.html | textbook (conflict) |
| Spectrum, T60 | No measurement found | | |

## Duduk

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Bore | **Cylindrical** bore, 10 holes, range one octave and a fourth; typical A duduk | [Dugu] | measured (paper) |
| Reed | Typical A-duduk reed 10.5 cm long, one of the largest of any reed instrument; each reed needs intonation compensation | [Dugu] | measured |
| Spectrum | Fundamental clearly dominant; second harmonic small for low notes (cylindrical resonator), larger for high notes | [Dugu] | measured |
| Model | Clarinet-type model with a **low reed resonance frequency** reproduces the main features | [Dugu] | measured |
| Instrument sizes | piccolo in F (26 cm) to bass in A (64 cm) in the paper; vendors give 27 to 55 cm; reed gap about 1.5 mm (vendor) | https://www.danmoi.com/the-duduk-an-introduction | textbook / estimate |
| Reed clamp | Allows about a quarter tone of pitch adjustment (vendor) | danmoi.com above | estimate |
| T60 | Not applicable (sustained) | | |

## Setar

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| H-S | 321.321 per the Wikipedia infobox and list | [HS-Wiki-Setar] | textbook |
| Tuning | Has evolved to resemble the tar in tuning and playing | https://centerforworldmusic.org/2023/08/the-persian-tar/ | textbook |
| T60, body mode, nail contact | No measurement found | | |

## Tar

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| H-S | Wikipedia lists only "Plucked", no H-S number; Britannica: long-necked lute descended from the tanbur | https://en.wikipedia.com/wiki/Taar ; https://www.britannica.com/print/article/583250 | textbook |
| Body modes, T60, mezrab contact | No measurement found | | |

## Daf

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| H-S | 211.311 (frame drum) per the list | https://Www.wikipedia.org/wiki/List_of_musical_instruments | textbook (low) |
| Membrane physics | Ideal membrane modes are not harmonic; (1,1) and (2,1) radiate poorly and ring longer, (0,1) radiates more and dies faster | https://www.acs.psu.edu/drussell/demos/membranecircle/circle.html | textbook |
| Related measurement | Banjo-drum head and air-cavity resonances 100 to 2000 Hz (analogue) | https://arxiv.org/pdf/1806.08857.pdf | measured (analogue) |
| Daf T60, ring behaviour | No measurement found | | |

## Darbuka

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Cavity | Neck and cavity form a Helmholtz resonator, giving the bass tone; very low frequency in small doumbek-type drums | search summary of https://wiki.ubc.ca/Djembe and https://physicstoday.aip.org/features/acoustics-of-drums (Rossing) | textbook |
| Head modes | Not harmonic; Rossing snare example: paired (0,1) modes 168-227 Hz (not darbuka) | https://aip.brightspotcdn.com/PTO.v45.i3.40_1.online.pdf | textbook (analogue) |
| Darbuka-specific Hz, T60 | No measurement found | | |
| H-S | Closest found: dabakan goblet drum 211.261.2; darbuka code unconfirmed | | |

## Morin khuur

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Tuning | One museum instrument: g to c' (perfect fifth); solo use often a semitone up or down | https://horniman.ac.uk/object/2001.309.1 | measured (one object) |
| Body | Trapezoidal box of six poplar pieces, two f-holes; modern wooden-top standard from the 1960s; older versions may have had a skin table | https://en.wikipedia.org/wiki/Morin_khuur ; https://omeka-s.grinnell.edu/s/MusicalInstruments/item/1836 | textbook |
| Spectrum | Good strings show about 7-8 harmonics in spectrograms | https://www.geidai.ac.jp/labs/koizumi/english/gcato/html-text/322.html | estimate |
| T60, body modes | No measurement found | | |

## Dombra

H-S 321.321-6 (fretted long-necked round-body lute, plectrum) per the Wikipedia list ([HS-Wiki-Chord]). Tuning (DB: fourth or fifth apart), T60 and body modes: **No measurement found**.

## Esraj, Sarod, Kanjira, Tar, Kemenche summary

Nothing measured was found for any of them beyond the entries above.

---

## Decisions taken from this research

All source references are keys defined above. Edits are to `knowledgebase/world_instruments_db.json`, entries in `instruments[]`.

1. **ghatam** `acoustics_and_sound.resonator_physics` and `excitation_physics`: current text copies the darbuka template ("circular membrane (Bessel-zero mode ratios ...) over a Helmholtz cavity", "hand strikes the skin at the centre or rim"). Recommend: "Fired clay pot with no membrane: the shell rings when struck (idiophone) and the cavity gives a much lower Helmholtz resonance" and `inharmonicity_or_buzz` rewritten accordingly. Source: https://chandrakantha.com/music-and-dance/instrumental-music/indian-instruments/ghatam ; https://en.wikipedia.org/wiki/Ghatam. Keep `typical_t60_s` marked starting value.
2. **duduk** `resonator_physics`/`inharmonicity_or_buzz`: current "conical or cylindrical bore with flaring bell" and "rich in even and odd harmonics". Recommend: "Cylindrical bore with a very large double reed of low resonance frequency; fundamental dominant, second harmonic weak for low notes" and note a range of an octave and a fourth. Source: [Dugu]. Also check `typical_tuning` "7 finger holes": the paper counts 10 holes.
3. **sarangi** `typical_tuning` "15 or so sympathetic strings": sources say 35 to 37 sympathetics plus 3 playing strings. Recommend "35-37 sympathetic strings (sources differ), 3 playing gut strings". Source: Sahapedia Sarangi Family pdf; Wikipedia Sympathetic string. Also add `dominant_body_modes_hz` as a spectral envelope peak 315 Hz (energy 200-4000 Hz), flagged `estimate (course wiki)` [UBC-Sarangi].
4. **oud** `dominant_body_modes_hz` [164.8]: recommend [150, 220] (air mode, wood mode), `body_modes_status` "course-wiki estimate, not peer reviewed". Source: [UBC-Oud]. Keep T60 [0.8, 2.2] as starting value.
5. **tabla** `resonator_physics`/`inharmonicity_or_buzz`: current "modes near 1:2:3:4:5" is Raman's idealisation. Recommend wording "five near-harmonic modes (Raman); a measured tin stroke on one drum shows peaks near 300, 550, 810 Hz (ratios 1.83, 2.7)"; add `dominant_body_modes_hz` for dayan [300, 550, 810] and bayan [100, 290, 450] marked `estimate (course wiki)`. Also note perceived pitch of a stroke is about a whole step above the tuned pitch and "Na" lacks a fundamental (third harmonic 783 Hz). Sources: [UBC-Tabla], [PercNotes], [R&S54].
6. **tabla/mridangam/pakhawaj** `hornbostel_sachs`: group "21" is safe; do not upgrade to 211.322.1 or 211.222 (unconfirmed). If a class code is added, sources conflict (tabla 211.11 vs 211.12; madhalam 211.212).
7. **mridangam** add `stroke_ratios`: dheem/chappu 0.534, nam/chappu 1.5 (measured). Source: [MridReview].
8. **rudra_veena** `hornbostel_sachs.code` "314": recommend "311.222", precision class, subcategory "Stick zither with gourd resonators". Source: [HS-Wiki-Rudra]. (Infobox only; text also calls it a tube zither.)
9. **sitar** `hornbostel_sachs.code` "321": may be refined to 321.321 (necked bowl lute, plectrum); source [HS-Wiki-Sitar]. Add note: wide curved jawari bridge, Raman 1921 (Young-Helmholtz rule invalid); sympathetic strings fixed pitch with long decay [ISMIR22]. `typical_tuning` "11-13 sympathetic" is supported.
10. **setar** code "321": may be refined to 321.321 [HS-Wiki-Setar]. **dombra**: 321.321-6 [HS-Wiki-Chord]. **kemenche**: do NOT take the list's 321.321; keep 321 until a source for the bowed suffix is opened.
11. **saraswati_veena** add `physical`: 7 strings (4 melody + 3 drone), 24 frets, melody string sounding length 704 mm in one museum object (makers vary to about 800 mm). Source: [NMM-Veena].
12. **kashmiri_santoor** `midi_range` [50, 86] spans 36 semitones; sources give about 33 semitones (2.5-3 octaves). Consider [50, 83]. `typical_tuning` "3-4 unison strings": supported (4 classic, 3 modern). Source: https://ragajunglism.org/ragas/instruments/santoor/ and https://www.wikiwand.com/en/Santoor. Body modes 182/405/1140/2680 Hz remain unmeasured.
13. **tanpura** `nonlinear mechanism`: add "jivari: distributed one-sided impact of string on bridge and thread; overtone band falls in frequency as string decays; thread position strongly affects timbre". Sources: [ISMA14], [DAFx16], Bridges and van Walstijn 2015. `typical_t60_s` [6, 12] stays "starting value" (no measurement found).
14. **morin_khuur** add `typical_tuning` reference: one museum instrument g-c' (perfect fifth), solo use +/- a semitone. Source: https://horniman.ac.uk/object/2001.309.1.
15. **nadaswaram/shehnai** `inharmonicity_or_buzz`: add "fundamental can be weaker than upper harmonics in the low range; conical bore, no clear odd/even preference". Sources: [UNSW-DR], Campbell and Parks (IOA). Shehnai reed may be quadruple per Wikipedia: verify before editing.
16. **ney** `typical_tuning`: keep; note that mansur length (780 or 806 mm) and sounding pitch are source-dependent (A or G), and that "end-blown notched" for the Turkish ney conflicts with sources calling it rim-blown oblique. Sources: Folkways UNES08204 pdf; umbc tuning page.

## What could NOT be found (No measurement found)

T60 and decay of all plucked/bowed instruments (sitar, sarod, veena, rudra veena, tanpura, oud, qanun, setar, tar, dombra, santoor, kemenche, morin khuur, sarangi, esraj); every plectrum or mallet contact time and strike-position fraction; body-mode frequencies for everything except oud (150/220 Hz) and tabla (one example); membrane T60 for tabla, mridangam, pakhawaj, kanjira, daf, darbuka; ghatam, darbuka, kanjira and daf mode frequencies; bansuri hole positions and C# fundamental in Hz; shehnai and nadaswaram fundamentals and reed pitch; harmonium reed pitch standard; H-S codes for sarod, esraj, veena, sarangi, bansuri, shehnai, nadaswaram, harmonium, ney, duduk, qanun, darbuka (none confirmed).

Primary sources to open when network allows arxiv.org, en.wikipedia.org and newt.phys.unsw.edu.au: arXiv 1510.04880 (tabla strokes), arXiv 2307.09425 (mridangam), arXiv 0809.1320 (eigenspectra), DAFx-16 tanpura paper (damping section), Burridge et al. 1982 (sitar string), Rossing "Science of Percussion Instruments" (2000), Raman 1935 "The Indian Musical Drums", and Maugeais and Dalmont 2024 (duduk reed numbers).
