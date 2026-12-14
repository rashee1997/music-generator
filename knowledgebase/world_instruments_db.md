---
id: world_instruments_db
title: World musical instruments - how each makes sound and how the instrument engine models it
domain: sound-design
status: partly-sourced
sources: [fletcher_rossing_physics_of_musical_instruments, rossing_percussion_update_2004, raman_indian_musical_drums_1934, sethares_tuning_timbre_spectrum_scale_2005, smith_physical_audio_signal_processing]
used_by: [scripts/helpers/validate_world_instruments.py, scripts/instrument_synth.py, references/workflow/music-direction.md, AGENTS.md]
updated: 2026-12-14
---

> **Partly sourced; not verified by listening.** Generated from `knowledgebase/world_instruments_db.json` by
> `python scripts/helpers/validate_world_instruments.py --write-md`; edit the JSON, not this file. Mode ratios of bars, membranes and tubes are the
> textbook laws; every other number (t60, contact time, body mode, detune) is a **starting value taken from the mechanism, not a measurement of one
> instrument**. Hornbostel-Sachs codes are at group or class precision.

# World musical instruments

A custom (modelled) instrument is the **primary** source for these instruments: `synth:<id>` through `scripts/instrument_synth.py`, heard through the
simulated microphone array (`performance.mic_array`). A GM program or an SFZ patch is the fallback. `--scaffold <id>` writes the preset.

## 1. Summary

**91 instruments.**

| Feasibility | Count |
|---|---|
| `native_instrument_2` | 58 |
| `waveguide_required` | 33 |
| `closed_loop_future` | 0 |

| Hornbostel-Sachs | Count |
|---|---|
| Idiophone | 15 |
| Membranophone | 11 |
| Chordophone | 46 |
| Aerophone | 19 |
| Electrophone | 0 |

| Region | Count |
|---|---|
| South Asia | 17 |
| Middle East & Central Asia | 11 |
| East Asia | 13 |
| Southeast Asia | 10 |
| Sub-Saharan Africa | 9 |
| Europe & Celtic | 18 |
| Americas & Andes | 10 |
| Oceania | 3 |

## 2. Engine capability matrix

| Mechanism | Exciter (`sound_model.py`) | Resonator | Shipped example |
|---|---|---|---|
| Struck bar (wood or metal) | impact, tau 0.4-0.6 ms | modal, law bar (1 : 2.757 : 5.404 : 8.933) or tuned wooden ratios; closed tube voice (tube_closed, odd 1:3) | marimba.json |
| Struck bell, gong, bowl | impact | modal, free ratios (bell/hum partials), long t60 | bell.json, singing_bowl.json |
| Stretched membrane (struck) | impact | modal, law membrane (Bessel 1, 1.594, 2.136, 2.296, 2.653, 2.918) plus a body voice | timpani.json |
| Loaded membrane (tabla, mridangam) | impact | modal, harmonic ratios 1:2:3:4:5 (Raman 1934) | generated recipes (drum_tuned) |
| Helmholtz cavity (pot, goblet, handpan gu) | burst, pink | modal, ratios [1, 1.72] near the cavity frequency | handpan.json |
| Plucked or struck string course | impact, tau 0.5-2.4 ms (tau_at_hz: follows the period at the top) | waveguide (strings, detune, strike_ratio, stiffness, pitch_droop) + a body modal voice | santoor.json |
| Buzzing bridge (jawari, sawari, a coin on the wire) | impact | waveguide with contact, contact_offset (a unilateral contact that shortens the loop; Siddiq 2012) | sitar.json, tanpura.json, shamisen.json |
| Bowed string | periodic (Helmholtz sawtooth) with bow noise | modal law string + formant body | violin.json |
| Air-jet flute (edge, fipple, panpipe) | periodic + noise_mix (jet) | modal tube law (open: all harmonics; closed-end: odd) + breath noise | flute.json |
| Single reed | periodic, reed noise | modal tube_closed (odd harmonics) + bell formants | clarinet.json |
| Lip-reed brass | periodic, brightness law | modal string law + bell formants | trumpet.json |
| Double reed, bagpipe chanter | blow (mouth or bag pressure) | reed_bore, conical or cylindrical (McIntyre, Schumacher and Woodhouse 1983; STK) + bell formants | shehnai.json, duduk.json |
| Rattling bridge (hurdy-gurdy trompette) | periodic | modal string + contact (a unilateral barrier) + formant body | hurdy_gurdy.json |
| Moving tension or body (talking drum, gourd, vocal tract) | impact or periodic | modal with pitch_droop_cents; formant with move (points or an LFO) | talking_drum.json, berimbau.json, didgeridoo.json |
| Free reed | periodic (approximation: no reed-air coupling) | modal + formants | harmonium (generated recipe) |
| Cantilever tine (mbira, kalimba) | impact | modal, ratios 1 : 6.267 : 17.55 + a rattle burst | generated recipes (lamellophone) |

## 3. Instrument directory


### South Asia

- **Bansuri** (`bansuri`; Aerophone 421; MIDI 55-93; sustained): Breathy, warm, hollow, with a pronounced airy edge tone. `synth:bansuri`, `native_instrument_2` (approximation), family `blown_reed`, mechanics `wind`. Missing: Uses the shipped flute model as an approximation: this instrument's own body, bore or ornaments are not modelled. The recipe covers MIDI 60-93 of the instrument's 55-93.
- **Harmonium** (`harmonium`; Aerophone 412; MIDI 48-84; sustained): Buzzy, reedy, warm: free reeds blown by a bellows. `synth:harmonium`, `native_instrument_2` (approximation), family `blown_reed`, mechanics `keys`. Missing: Uses the shipped clarinet model as an approximation: this instrument's own body, bore or ornaments are not modelled. The recipe covers MIDI 50-84 of the instrument's 48-84.
- **Nadaswaram** (`nadaswaram`; Aerophone 422; MIDI 52-84; sustained): Very loud, bright, brassy double reed for outdoor ritual and temple ceremony. `synth:nadaswaram`, `native_instrument_2`, family `blown_reed`, mechanics `wind`. Missing: The reed is a valve coupled to the bore (McIntyre, Schumacher and Woodhouse 1983) in the digital waveguide form of Smith (1986) and Cook and Scavone's Synthesis ToolKit; a conical bore (Scavone 1997: all harmonics), so the bore sets the pitch and the reed sustains it. Reed stiffness, bore loss and breath pressure are starting values that hold the first register at every velocity, not measurements of one reed.
- **Shehnai** (`shehnai`; Aerophone 422; MIDI 58-91; sustained): Nasal, penetrating, bright with strong odd and even harmonics. `synth:shehnai`, `native_instrument_2`, family `blown_reed`, mechanics `wind`. Missing: The reed is a valve coupled to the bore (McIntyre, Schumacher and Woodhouse 1983) in the digital waveguide form of Smith (1986) and Cook and Scavone's Synthesis ToolKit; a conical bore (Scavone 1997: all harmonics), so the bore sets the pitch and the reed sustains it. Reed stiffness, bore loss and breath pressure are starting values that hold the first register at every velocity, not measurements of one reed.
- **Esraj** (`esraj`; Chordophone 321; MIDI 50-88; T60 1-3 s): Sweet, singing, gentler than a sarangi: a fretted board under a bow. `synth:esraj`, `native_instrument_2` (approximation), family `bowed`, mechanics `bowed`. Missing: Uses the shipped violin model as an approximation: this instrument's own body, bore or ornaments are not modelled.
- **Santoor (Kashmiri / Indian)** (`kashmiri_santoor`; Chordophone 314.122; MIDI 50-86; T60 2.2-5.5 s): Bright, shimmering, bell-like metallic attack with long undamped sustain and woody trapezoidal box warmth. `synth:santoor`, `waveguide_required`, family `plucked`, mechanics `plucked`.
- **Rudra Veena** (`rudra_veena`; Chordophone 311.222; MIDI 28-72; T60 3-8 s): Very low, long sustained and breathy: two large gourd resonators under a bamboo tube. `synth:rudra_veena`, `waveguide_required`, family `plucked`, mechanics `plucked`.
- **Sarangi** (`sarangi`; Chordophone 321; MIDI 50-88; T60 1-3 s): Nasal, vocal, with a rich sympathetic halo: the most voice-like Indian string. `synth:sarangi`, `native_instrument_2` (approximation), family `bowed`, mechanics `bowed`. Missing: Uses the shipped violin model as an approximation: this instrument's own body, bore or ornaments are not modelled.
- **Veena (Saraswati)** (`saraswati_veena`; Chordophone 321; MIDI 40-84; T60 1.8-4.5 s): Warm, vocal, singing sustain with the glide ornaments of Carnatic music. `synth:saraswati_veena`, `waveguide_required`, family `plucked`, mechanics `plucked`.
- **Sarod** (`sarod`; Chordophone 321; MIDI 38-84; T60 1.6-5 s): Deep, metallic, sustained: a fretless steel board and a goatskin-covered resonator. `synth:sarod`, `waveguide_required`, family `plucked`, mechanics `plucked`.
- **Sitar** (`sitar`; Chordophone 321.321; MIDI 40-84; T60 2-6 s): Buzzing, singing, bright sustain from the grazing jawari bridge; shimmering sympathetic strings. `synth:sitar`, `waveguide_required`, family `plucked`, mechanics `plucked`. Missing: The jawari is a unilateral bridge contact in the string loop: while the string presses into the curved bridge it is a shorter string, so every period is a little different and energy moves into the upper partials (the displacement-dependent length of Siddiq 2012). Contact depth and threshold are starting values, not a measured bridge.
- **Tanpura** (`tanpura`; Chordophone 321; MIDI 36-67; T60 6-12 s): A continuous, shimmering harmonic cloud: the jivari thread makes the upper partials swell and fade. `synth:tanpura`, `waveguide_required`, family `plucked`, mechanics `plucked`. Missing: The jivari thread sets where the string grazes the bridge: modelled as a unilateral contact that shortens the loop while the string presses into the bridge, moving energy into the upper partials as the note rings (Siddiq 2012). Contact depth and threshold are starting values, not a measured bridge.
- **Ghatam** (`ghatam`; Idiophone 11; MIDI 36-60; T60 0.2-0.9 s): Earthy, metallic-clay ring with a Helmholtz boom from the mouth. `synth:ghatam`, `native_instrument_2`, family `struck_membrane`, mechanics `drum`. Missing: The recipe borrows a membrane-based timpani voice; a clay shell plus Helmholtz resonance is the right model.
- **Kanjira** (`kanjira`; Membranophone 21; MIDI 55-79; T60 0.1-0.4 s): A high, sharp frame-drum crack with a tiny jingle splash. `synth:kanjira`, `native_instrument_2`, family `struck_membrane`, mechanics `drum`. Missing: The recipe covers MIDI 55-62 of the instrument's 55-79.
- **Mridangam** (`mridangam`; Membranophone 21; MIDI 40-64; T60 0.2-1 s): A tuned right head with a ringing tone and a bass left head; a Carnatic percussion mainstay. `synth:mridangam`, `native_instrument_2`, family `struck_membrane`, mechanics `drum`. Missing: Measured stroke ratios in the literature differ from the harmonic idealisation (dheem : chappu 0.534, nam : chappu 1.5); the recipe keeps the idealised harmonic head.
- **Pakhawaj** (`pakhawaj`; Membranophone 21; MIDI 33-60; T60 0.3-1.4 s): Deep, resonant, with a strong bass head: the dhrupad drum. `synth:pakhawaj`, `native_instrument_2`, family `struck_membrane`, mechanics `drum`.
- **Tabla (dayan and bayan)** (`tabla`; Membranophone 21; MIDI 43-67; T60 0.15-0.8 s): Dayan: pitched, almost harmonic ring. Bayan: deep, with a pitch slide from the heel of the hand. `synth:tabla`, `native_instrument_2`, family `struck_membrane`, mechanics `drum`. Missing: The loaded syahi head makes the first overtones near harmonic (Raman 1934); a free membrane is inharmonic.

### Middle East & Central Asia

- **Duduk** (`duduk`; Aerophone 422; MIDI 48-79; sustained): Warm, mournful, buzzing and breathy: a wide double reed in a cylindrical bore. `synth:duduk`, `native_instrument_2`, family `blown_reed`, mechanics `wind`. Missing: The reed is a valve coupled to the bore (McIntyre, Schumacher and Woodhouse 1983) in the digital waveguide form of Smith (1986) and Cook and Scavone's Synthesis ToolKit; a cylindrical bore (odd harmonics strongest), so the bore sets the pitch and the reed sustains it. Reed stiffness, bore loss and breath pressure are starting values that hold the first register at every velocity, not measurements of one reed.
- **Ney** (`ney`; Aerophone 421; MIDI 55-91; sustained): Breathy, ethereal, with a low breath noise and rich harmonics. `synth:ney`, `native_instrument_2` (approximation), family `blown_reed`, mechanics `wind`. Missing: Uses the shipped flute model as an approximation: this instrument's own body, bore or ornaments are not modelled. The recipe covers MIDI 60-91 of the instrument's 55-91.
- **Dombra** (`dombra`; Chordophone 321.321; MIDI 45-79; T60 0.4-1.2 s): Dry, rhythmic, folk-like: a pear-shaped body with two nylon or gut strings. `synth:dombra`, `waveguide_required`, family `plucked`, mechanics `plucked`.
- **Kemenche** (`kemenche`; Chordophone 321; MIDI 52-88; T60 1-2.5 s): Nasal, singing, lightly rough: a skin-faced spike fiddle held upright. `synth:kemenche`, `native_instrument_2` (approximation), family `bowed`, mechanics `bowed`. Missing: Uses the shipped violin model as an approximation: this instrument's own body, bore or ornaments are not modelled.
- **Morin Khuur** (`morin_khuur`; Chordophone 321; MIDI 45-88; T60 1-2.5 s): Reedy and haunting, with a rough, rosiny bite; played alongside throat singing. `synth:morin_khuur`, `native_instrument_2` (approximation), family `bowed`, mechanics `bowed`. Missing: Uses the shipped violin model as an approximation: this instrument's own body, bore or ornaments are not modelled.
- **Oud** (`oud`; Chordophone 321; MIDI 40-79; T60 0.8-2.2 s): Warm, round, with a quick decaying pluck; fretless, so every maqam is available. `synth:oud`, `waveguide_required`, family `plucked`, mechanics `plucked`.
- **Qanun** (`qanun`; Chordophone 314; MIDI 45-88; T60 1.5-4 s): Bright, silvery plucks with a zither shimmer and quarter-tone retuning. `synth:qanun`, `waveguide_required`, family `plucked`, mechanics `plucked`.
- **Setar** (`setar`; Chordophone 321.321; MIDI 45-84; T60 0.8-2 s): Quiet, intimate, silvery: a small body and strings plucked with the nail. `synth:setar`, `waveguide_required`, family `plucked`, mechanics `plucked`.
- **Tar (Persian)** (`tar`; Chordophone 321; MIDI 40-84; T60 0.7-1.8 s): Dry, bright, quick: a skin-covered waisted body. `synth:tar`, `waveguide_required`, family `plucked`, mechanics `plucked`.
- **Daf** (`daf`; Membranophone 21; MIDI 40-64; T60 0.2-1 s): Deep dum, dry tak and a continuous metallic ring from the rings. `synth:daf`, `native_instrument_2`, family `struck_membrane`, mechanics `drum`. Missing: The recipe covers MIDI 40-62 of the instrument's 40-64.
- **Darbuka (Doumbek)** (`darbuka`; Membranophone 21; MIDI 40-72; T60 0.1-0.5 s): Deep doum from the head, sharp tak from the rim, a goblet's Helmholtz boom. `synth:darbuka`, `native_instrument_2`, family `struck_membrane`, mechanics `drum`. Missing: The recipe covers MIDI 40-62 of the instrument's 40-72.

### East Asia

- **Dizi** (`dizi`; Aerophone 421; MIDI 60-96; sustained): Bright, buzzy, penetrating: a membrane over a hole adds a sparkling edge. `synth:dizi`, `native_instrument_2` (approximation), family `blown_reed`, mechanics `wind`. Missing: Uses the shipped flute model as an approximation: this instrument's own body, bore or ornaments are not modelled. The membrane lowers and reduces the tube resonance peaks and adds a Duffing-type nonlinearity (Luan, Wang, Scavone and Li, arXiv 2409.04853); the recipe is a plain flute.
- **Shakuhachi** (`shakuhachi`; Aerophone 421; MIDI 55-91; sustained): Breathy, dark, with rich noise and pitch bends: an end-blown bamboo tube with an open notch. `synth:shakuhachi`, `native_instrument_2` (approximation), family `blown_reed`, mechanics `wind`. Missing: Uses the shipped flute model as an approximation: this instrument's own body, bore or ornaments are not modelled. The recipe covers MIDI 60-91 of the instrument's 55-91.
- **Suona** (`suona`; Aerophone 422; MIDI 55-88; sustained): Piercing, bright, vocal and loud, used in festivals and processions. `synth:suona`, `native_instrument_2`, family `blown_reed`, mechanics `wind`. Missing: The reed is a valve coupled to the bore (McIntyre, Schumacher and Woodhouse 1983) in the digital waveguide form of Smith (1986) and Cook and Scavone's Synthesis ToolKit; a conical bore (Scavone 1997: all harmonics), so the bore sets the pitch and the reed sustains it. Reed stiffness, bore loss and breath pressure are starting values that hold the first register at every velocity, not measurements of one reed.
- **Biwa** (`biwa`; Chordophone 321; MIDI 43-79; T60 0.6-1.6 s): Dry, struck, with deep resonance: a big plectrum hits the string and the body. `synth:biwa`, `waveguide_required`, family `plucked`, mechanics `plucked`. Missing: The sawari is a unilateral-constraint contact (Taguti 2008) that strengthens and prolongs partials from about the 6th to the 20th (Taguti and Tohnai 2001); not in the linear loop.
- **Erhu** (`erhu`; Chordophone 321; MIDI 55-91; T60 1-2.5 s): Plaintive and vocal, between a violin and a human voice. `synth:erhu`, `native_instrument_2` (approximation), family `bowed`, mechanics `bowed`. Missing: Uses the shipped violin model as an approximation: this instrument's own body, bore or ornaments are not modelled. The recipe covers MIDI 55-88 of the instrument's 55-91.
- **Gayageum** (`gayageum`; Chordophone 314; MIDI 40-91; T60 1.5-3.5 s): Warm, flowing, with a wide vibrato created by pressing the string. `synth:gayageum`, `waveguide_required`, family `plucked`, mechanics `plucked`.
- **Guqin** (`guqin`; Chordophone 31; MIDI 36-79; T60 2-5 s): Very quiet, deep, resonant, with slides and the sound of fingers on silk strings. `synth:guqin`, `waveguide_required`, family `plucked`, mechanics `plucked`.
- **Guzheng** (`guzheng`; Chordophone 314; MIDI 38-86; T60 1.5-4 s): Flowing, liquid, silvery: a long board with movable bridges and sweeping glissandi. `synth:guzheng`, `waveguide_required`, family `plucked`, mechanics `plucked`.
- **Haegeum** (`haegeum`; Chordophone 321; MIDI 55-91; T60 0.8-2 s): Thin, nasal, reedy, with a unique rough edge. `synth:haegeum`, `native_instrument_2` (approximation), family `bowed`, mechanics `bowed`. Missing: Uses the shipped violin model as an approximation: this instrument's own body, bore or ornaments are not modelled. The recipe covers MIDI 55-88 of the instrument's 55-91.
- **Koto** (`koto`; Chordophone 314; MIDI 43-91; T60 1.2-3 s): Elegant, crisp, resonant: plucked with three finger picks over movable bridges. `synth:koto`, `waveguide_required`, family `plucked`, mechanics `plucked`.
- **Pipa** (`pipa`; Chordophone 321; MIDI 45-91; T60 0.8-2 s): Bright, percussive, with fast rolls: a crisp bright pluck and a rapid fingernail tremolo. `synth:pipa`, `waveguide_required`, family `plucked`, mechanics `plucked`.
- **Shamisen** (`shamisen`; Chordophone 321; MIDI 48-84; T60 0.4-1.2 s): Sharp, percussive, with a buzzing resonance from the sawari: struck and snapped, not plucked softly. `synth:shamisen`, `waveguide_required`, family `plucked`, mechanics `plucked`. Missing: The sawari is a unilateral contact against the neck (Taguti 2008) that strengthens partials from about the 6th to the 20th (Taguti and Tohnai 2001): modelled as a contact that shortens the string loop while the string presses into it. Contact depth and threshold are starting values, not a measured bridge.
- **Taiko** (`taiko`; Membranophone 21; MIDI 31-55; T60 0.8-2.5 s): Huge, deep, with a strong attack and a long body: bass drum of the festival. `synth:taiko`, `native_instrument_2`, family `struck_membrane`, mechanics `drum`.

### Southeast Asia

- **Khaen** (`khaen`; Aerophone 412; MIDI 55-88; sustained): Bright, buzzy, harmonium-like with breathy, rhythmic stabs. `synth:khaen`, `native_instrument_2` (approximation), family `blown_reed`, mechanics `keys`. Missing: Uses the shipped clarinet model as an approximation: this instrument's own body, bore or ornaments are not modelled. The reeds synchronise to the pipes rather than beat when slightly mistuned; the recipe is a clarinet-style reed.
- **Dan Bau (monochord)** (`dan_bau`; Chordophone 31; MIDI 43-84; T60 1-3 s): Ethereal, singing, with sweeping glissandi from bending the rod. `synth:dan_bau`, `waveguide_required`, family `plucked`, mechanics `plucked`.
- **Dan Tranh** (`dan_tranh`; Chordophone 314; MIDI 48-88; T60 1.2-3 s): Delicate, bright, flowing: a Vietnamese cousin of the guzheng. `synth:dan_tranh`, `waveguide_required`, family `plucked`, mechanics `plucked`.
- **Khim (hammered dulcimer)** (`khim`; Chordophone 314.122; MIDI 50-84; T60 1.5-4 s): Bright, bell-like and light, much like a santoor. `synth:khim`, `waveguide_required`, family `plucked`, mechanics `plucked`.
- **Angklung** (`angklung`; Idiophone 11; MIDI 60-91; T60 0.5-1.5 s): Soft, round, a hollow bamboo ring with a tremolo shimmer. `synth:angklung`, `native_instrument_2`, family `struck_pitched`, mechanics `keys`. Missing: The recipe covers MIDI 60-88 of the instrument's 60-91.
- **Bonang (gamelan)** (`bonang`; Idiophone 111; MIDI 57-84; T60 1.5-4 s): Bell-like, rich, a bright gong shimmer in a two-row set of kettles. `synth:bonang`, `native_instrument_2`, family `struck_pitched`, mechanics `keys`.
- **Gender (gamelan)** (`gender`; Idiophone 111; MIDI 48-79; T60 2-5 s): Soft, shimmering, bell-like with a long sustain from the tuned tubes under each bar. `synth:gender`, `native_instrument_2`, family `struck_pitched`, mechanics `keys`.
- **Gong Ageng (gamelan)** (`gong_ageng`; Idiophone 111; MIDI 28-45; T60 5-12 s): Very deep, with a long, swelling, slowly decaying body. `synth:gong_ageng`, `native_instrument_2`, family `struck_pitched`, mechanics `keys`.
- **Ranat Ek** (`ranat_ek`; Idiophone 111; MIDI 55-88; T60 0.3-1 s): Bright, wooden, fast, with a quick decay from a boat-shaped box. `synth:ranat_ek`, `native_instrument_2`, family `struck_pitched`, mechanics `keys`.
- **Saron (gamelan)** (`saron`; Idiophone 111; MIDI 60-79; T60 1-2.5 s): Bright, clear bronze ring with a short sustained tone, damped by hand for a staccato balungan. `synth:saron`, `native_instrument_2`, family `struck_pitched`, mechanics `keys`.

### Sub-Saharan Africa

- **Kora** (`kora`; Chordophone 322; MIDI 43-88; T60 0.8-2.2 s): Harp-like and glassy, with a buzz from the bridge and a gourd resonator. `synth:kora`, `waveguide_required`, family `plucked`, mechanics `plucked`.
- **Masenqo** (`masenqo`; Chordophone 321; MIDI 45-84; T60 0.8-2 s): Rough, haunting, nasal: one horsehair string and a skin-covered body. `synth:masenqo`, `native_instrument_2` (approximation), family `bowed`, mechanics `bowed`. Missing: Uses the shipped violin model as an approximation: this instrument's own body, bore or ornaments are not modelled.
- **Nyatiti** (`nyatiti`; Chordophone 32; MIDI 43-79; T60 0.5-1.5 s): Dry, buzzy, harp-like, with a metal ring. `synth:nyatiti`, `waveguide_required`, family `plucked`, mechanics `plucked`.
- **Balafon** (`balafon`; Idiophone 111; MIDI 55-88; T60 0.3-1 s): Buzzy, warm, a wooden bar with a gourd and a spider-web membrane buzz. `synth:balafon`, `native_instrument_2`, family `struck_pitched`, mechanics `keys`. Missing: The membrane (mirliton) buzz is not in the bar model. The resonator under the bar is a gourd or cavity (a Helmholtz resonator, one resonance), not a quarter-wave tube (1 : 3); the recipe's tube voice is a stand-in.
- **Kalimba** (`kalimba`; Idiophone 122; MIDI 60-91; T60 0.4-1.2 s): Sweet, tinkling and soft with a quick decay. `synth:kalimba`, `native_instrument_2`, family `struck_pitched`, mechanics `keys`. Missing: The recipe covers MIDI 60-87 of the instrument's 60-91.
- **Mbira (Shona)** (`mbira`; Idiophone 122; MIDI 48-88; T60 0.6-2 s): Metallic, glassy, with a rattling buzz from bottle caps or shells. `synth:mbira`, `native_instrument_2`, family `struck_pitched`, mechanics `keys`. Missing: The recipe covers MIDI 48-87 of the instrument's 48-88.
- **Udu** (`udu`; Idiophone 11; MIDI 36-64; T60 0.2-0.9 s): A deep, wet bass from the side hole and a clay-pot ring. `synth:udu`, `native_instrument_2`, family `struck_membrane`, mechanics `drum`. Missing: The recipe stands a timpani-style head in for the skinless pot; a Helmholtz-resonator recipe with two apertures is the right model.
- **Djembe** (`djembe`; Membranophone 21; MIDI 40-67; T60 0.1-0.5 s): Deep bass from the open head, a sharp slap, and a ringing tone. `synth:djembe`, `native_instrument_2`, family `struck_membrane`, mechanics `drum`. Missing: The recipe covers MIDI 40-62 of the instrument's 40-67.
- **Talking Drum (Tama / Dundun)** (`talking_drum`; Membranophone 21; MIDI 50-79; T60 0.15-0.6 s): Speech-like, with a pitch glide of up to an octave from squeezing the tension cords. `synth:talking_drum`, `native_instrument_2`, family `struck_membrane`, mechanics `drum`. Missing: A hard stroke stretches the head and the modes start sharp, then fall back as it rings (modes that follow a decaying pitch curve; Rossing, The Science of Percussion Instruments). The squeeze on the cords is the written glide (`gl`, `gs`). The 40-cent droop is a starting value, not a measurement. No paste loading is sourced, so the ideal membrane ratios are used.

### Europe & Celtic

- **Accordion** (`accordion`; Aerophone 412; MIDI 43-91; sustained): Warm, reedy, breathy, with a gentle tremolo from the paired reeds. `synth:accordion`, `native_instrument_2` (approximation), family `blown_reed`, mechanics `keys`. Missing: Uses the shipped clarinet model as an approximation: this instrument's own body, bore or ornaments are not modelled. The recipe covers MIDI 50-89 of the instrument's 43-91. Musette registers add reeds detuned about 0 to +25 cents; layer two or three detuned reed voices.
- **Great Highland Bagpipe** (`bagpipe_highland`; Aerophone 422; MIDI 68-82; sustained): Loud, nasal and bright, with continuous drones and sharp ornamented grace notes. `synth:bagpipe_highland`, `native_instrument_2`, family `blown_reed`, mechanics `wind`. Missing: The reed is a valve coupled to the bore (McIntyre, Schumacher and Woodhouse 1983) in the digital waveguide form of Smith (1986) and Cook and Scavone's Synthesis ToolKit; a conical bore (Scavone 1997: all harmonics), so the bore sets the pitch and the reed sustains it. Reed stiffness, bore loss and breath pressure are starting values that hold the first register at every velocity, not measurements of one reed. This is the chanter: the drones are a separate part (a held note an octave or two under the key). The bag keeps the pressure constant, so velocity changes the level only.
- **Concertina** (`concertina`; Aerophone 412; MIDI 55-91; sustained): Sweet, reedy, a small and bright accordion cousin. `synth:concertina`, `native_instrument_2` (approximation), family `blown_reed`, mechanics `keys`. Missing: Uses the shipped clarinet model as an approximation: this instrument's own body, bore or ornaments are not modelled. The recipe covers MIDI 55-89 of the instrument's 55-91.
- **Tin Whistle** (`tin_whistle`; Aerophone 421; MIDI 62-96; sustained): Bright, pure, a little breathy, with a strong second octave. `synth:tin_whistle`, `native_instrument_2` (approximation), family `blown_reed`, mechanics `wind`. Missing: Uses the shipped flute model as an approximation: this instrument's own body, bore or ornaments are not modelled.
- **Uilleann Pipes** (`uilleann_pipes`; Aerophone 422; MIDI 50-84; sustained): Sweet and reedy, with a delicate chanter, soft drones and chords from the regulators. `synth:uilleann_pipes`, `native_instrument_2`, family `blown_reed`, mechanics `wind`. Missing: The reed is a valve coupled to the bore (McIntyre, Schumacher and Woodhouse 1983) in the digital waveguide form of Smith (1986) and Cook and Scavone's Synthesis ToolKit; a conical bore (Scavone 1997: all harmonics), so the bore sets the pitch and the reed sustains it. Reed stiffness, bore loss and breath pressure are starting values that hold the first register at every velocity, not measurements of one reed. This is the chanter: the drones are a separate part (a held note an octave or two under the key). The bag keeps the pressure constant, so velocity changes the level only.
- **Cello** (`cello_family`; Chordophone 321; MIDI 36-88; T60 0.6-1.8 s): Warm, dark, singing bowed string. `synth:cello_family`, `native_instrument_2` (approximation), family `bowed`, mechanics `bowed`. Missing: Uses the shipped violin model as an approximation: this instrument's own body, bore or ornaments are not modelled.
- **Contrabass** (`contrabass`; Chordophone 321; MIDI 28-67; T60 0.8-2 s): Deep, woody, a quick growl with a soft sustained arco tone. `synth:contrabass`, `native_instrument_2` (approximation), family `bowed`, mechanics `bowed`. Missing: Uses the shipped violin model as an approximation: this instrument's own body, bore or ornaments are not modelled.
- **Classical (Nylon) Guitar** (`guitar_classical`; Chordophone 321; MIDI 40-83; T60 0.6-2 s): Warm, round, quick-decaying nylon pluck with a wooden box body. `synth:guitar_classical`, `waveguide_required`, family `plucked`, mechanics `plucked`.
- **Steel-String Acoustic Guitar** (`guitar_steel`; Chordophone 321; MIDI 40-83; T60 0.8-2.6 s): Bright, shimmering steel attack with a longer, richer ring. `synth:guitar_steel`, `waveguide_required`, family `plucked`, mechanics `plucked`.
- **Celtic Harp** (`harp_celtic`; Chordophone 322; MIDI 43-96; T60 1-4 s): Sweet, soft, lightly metallic: gut or nylon strings on a small body. `synth:harp_celtic`, `waveguide_required`, family `plucked`, mechanics `plucked`.
- **Concert Harp** (`harp_concert`; Chordophone 322; MIDI 24-103; T60 2-8 s): Rich, resonant, with a bright pluck and a long ring. `synth:harp_concert`, `waveguide_required`, family `plucked`, mechanics `plucked`.
- **Harpsichord** (`harpsichord`; Chordophone 314; MIDI 29-89; T60 0.5-2 s): Bright, quickly decaying, metallic pluck with a shimmering sustain. `synth:harpsichord`, `waveguide_required`, family `plucked`, mechanics `keys`.
- **Hurdy-Gurdy** (`hurdy_gurdy`; Chordophone 321; MIDI 48-88; T60 1-3 s): Reedy, buzzy, drone-rich: a rosined wheel bows the strings continuously. `synth:hurdy_gurdy`, `native_instrument_2`, family `bowed`, mechanics `bowed`. Missing: The trompette is a drone string whose loose bridge (the chien) hammers the soundboard: modelled as a unilateral barrier on that string in the drone register (MIDI 55-67), so write the trompette as its own part there; the melody strings above stay clean. The chien's rhythmic strokes from the wheel (the coup de poignet) are not modelled: write them as notes. Barrier height and bounce are starting values.
- **Nyckelharpa** (`nyckelharpa`; Chordophone 321; MIDI 48-88; T60 1-3 s): Warm, wooden, with a drone-like shimmer from sympathetic strings. `synth:nyckelharpa`, `native_instrument_2` (approximation), family `bowed`, mechanics `bowed`. Missing: Uses the shipped violin model as an approximation: this instrument's own body, bore or ornaments are not modelled.
- **Grand Piano** (`piano_grand`; Chordophone 314; MIDI 21-108; T60 1-15 s): Rich, wide-range, hammer-struck with bright attack and long decay. `synth:piano_grand`, `native_instrument_2` (approximation), family `keys`, mechanics `keys`. Missing: Uses the shipped piano model as an approximation: this instrument's own body, bore or ornaments are not modelled.
- **Violin** (`violin_family`; Chordophone 321; MIDI 55-100; T60 0.5-1.5 s): Bright, singing, richly harmonic bowed string. `synth:violin_family`, `native_instrument_2` (approximation), family `bowed`, mechanics `bowed`. Missing: Uses the shipped violin model as an approximation: this instrument's own body, bore or ornaments are not modelled. The recipe covers MIDI 55-88 of the instrument's 55-100.
- **Church Bells (Carillon)** (`church_bells`; Idiophone 111; MIDI 48-96; T60 4-12 s): Deep, rich, strongly inharmonic partials with a prominent hum tone below the nominal. `synth:church_bells`, `native_instrument_2`, family `struck_pitched`, mechanics `keys`. Missing: A real bell's tierce is about 1.183 and its quint about 1.506 of the prime; the shipped bell recipe uses its own partials.
- **Bodhran** (`bodhran`; Membranophone 21; MIDI 40-60; T60 0.15-0.6 s): Deep, warm, with a woody tone and a variable pitch from hand damping. `synth:bodhran`, `native_instrument_2`, family `struck_membrane`, mechanics `drum`.

### Americas & Andes

- **Quena** (`quena`; Aerophone 421; MIDI 62-96; sustained): Breathy, hollow, haunting, the voice of the high Andes. `synth:quena`, `native_instrument_2` (approximation), family `blown_reed`, mechanics `wind`. Missing: Uses the shipped flute model as an approximation: this instrument's own body, bore or ornaments are not modelled.
- **Zampona (Panpipes)** (`zampona`; Aerophone 421; MIDI 57-91; sustained): Breathy, hollow, with a strong fundamental and odd harmonics from closed-end tubes. `synth:zampona`, `native_instrument_2` (approximation), family `blown_reed`, mechanics `wind`. Missing: Uses the shipped flute model as an approximation: this instrument's own body, bore or ornaments are not modelled. The recipe covers MIDI 60-91 of the instrument's 57-91. Measured spectra show odd harmonics plus strong even content from the jet offset (Fletcher); the recipe is a flute model.
- **Banjo (5-string)** (`banjo_5string`; Chordophone 321; MIDI 50-88; T60 0.3-1 s): Bright, twangy, with a metallic ring and a drum-head resonance. `synth:banjo_5string`, `waveguide_required`, family `plucked`, mechanics `plucked`.
- **Berimbau** (`berimbau`; Chordophone 311; MIDI 50-79; T60 0.8-2.5 s): Twangy, with a pitch change by pressing a coin and an open or closed wah from the gourd. `synth:berimbau`, `waveguide_required`, family `plucked`, mechanics `plucked`. Missing: The coin pressed on the wire is a light unilateral contact in the string loop; the gourd opened and closed against the player's belly is a resonance whose centre moves over the note (a "wah"). The gourd curve and the contact are starting values, not a measurement; a written glide still bends the pitch.
- **Charango** (`charango`; Chordophone 321; MIDI 57-91; T60 0.4-1.2 s): Bright, jangly, high-pitched: five double courses on a small body. `synth:charango`, `waveguide_required`, family `plucked`, mechanics `plucked`.
- **Cuatro (Venezuelan)** (`cuatro`; Chordophone 321; MIDI 52-88; T60 0.4-1.2 s): Bright, tight, with a dry percussive strum. `synth:cuatro`, `waveguide_required`, family `plucked`, mechanics `plucked`.
- **Pedal Steel Guitar** (`pedal_steel`; Chordophone 321; MIDI 40-84; T60 2-6 s): Singing, sliding, crying, with pedal bends and smooth sustain. `synth:pedal_steel`, `waveguide_required`, family `plucked`, mechanics `plucked`. Missing: Pedal pitch bends are a written glide the engine drops on a model; the pickup and amp are not modelled.
- **Marimba (Latin American)** (`marimba_latin`; Idiophone 111; MIDI 45-96; T60 0.5-2 s): Warm, round, with a long, even decay and a tuned tube resonator under each bar. `synth:marimba_latin`, `native_instrument_2`, family `struck_pitched`, mechanics `keys`. Missing: The recipe covers MIDI 45-88 of the instrument's 45-96.
- **Steelpan (Steel Drum)** (`steelpan`; Idiophone 111; MIDI 50-91; T60 1-3 s): Bell-like, bright, with an octave-and-twelfth partial structure in each tuned note-field. `synth:steelpan`, `native_instrument_2`, family `struck_pitched`, mechanics `keys`. Missing: Nonlinear coupling between the note-field modes is not modelled; modes are fixed. Quadratic coupling between the note-field modes (Monteil, Thomas and Touze; Hampton) shifts energy between partials during the note; modes here are fixed.
- **Cajon** (`cajon`; Membranophone 21; MIDI 40-64; T60 0.1-0.4 s): Deep bass in the centre, a sharp snare-like slap at the top edge. `synth:cajon`, `native_instrument_2`, family `struck_membrane`, mechanics `drum`. Missing: The recipe covers MIDI 40-62 of the instrument's 40-64. A plywood front plate over a box cavity is a plate, not a stretched membrane; the Hornbostel-Sachs membranophone class is under review.

### Oceania

- **Didgeridoo** (`didgeridoo`; Aerophone 423; MIDI 30-55; sustained): A deep, buzzing drone with a changing timbre from the tongue and a vocal overlay. `synth:didgeridoo`, `native_instrument_2`, family `blown_brass`, mechanics `wind`. Missing: The tongue and throat move the formants while the lips buzz: a formant stage whose centres swing over the note. The lip-bore coupling itself is still a periodic source, not a self-sustained lip model. Swing rate and depth are starting values.
- **Nose Flute (Vivo)** (`nose_flute_vivo`; Aerophone 421; MIDI 60-91; sustained): Soft, airy, with a delicate breathy tone and very little attack. `synth:nose_flute_vivo`, `native_instrument_2` (approximation), family `blown_reed`, mechanics `wind`. Missing: Uses the shipped flute model as an approximation: this instrument's own body, bore or ornaments are not modelled.
- **Slit Drum (Lali / Garamut)** (`slit_drum`; Idiophone 11; MIDI 36-64; T60 0.4-2 s): Deep, boomy, woody: two tongues of different thickness give two pitches. `synth:slit_drum`, `native_instrument_2`, family `struck_pitched`, mechanics `drum`. Missing: A log drum's tongues are pitched bars over a Helmholtz cavity. The resonator under the bar is a gourd or cavity (a Helmholtz resonator, one resonance), not a quarter-wave tube (1 : 3); the recipe's tube voice is a stand-in.
## 4. Prioritised DSP roadmap

Ranked by how many catalogued instruments each missing primitive would unlock (counted from `missing_primitive` in the JSON).

| Rank | Primitive | Unlocks | Instruments |
|---|---|---|---|
| - | none: the bridge contact, the reed-and-bore oscillator and the moving body are all in the engine (`phys_core/coupled.py`) | 0 | - |

Approximated today (not in the count above): free reeds ride a periodic source, bowed strings the `violin` model, and flutes the `flute` model;
each entry says so in `missing_physics_notes`. A bowed string with a real stick-slip loop (Helmholtz motion with bow force and speed), a free reed
coupled to its air, and a sympathetic-string coupling between courses are the next primitives, but are not counted until an entry depends on them.
