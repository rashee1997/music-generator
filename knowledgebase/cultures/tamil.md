---
id: tamil
title: Tamil folk, gaana and Carnatic
domain: culture
status: unverified
sources: []
used_by: [AGENTS.md]
updated: 2026-12-14
---

> **Not verified.** These values are a starting point from practice, not a measurement.
> Cite a source before presenting one as established, and say "starting value" when a piece uses one.

# Tamil folk, gaana and Carnatic

## 1. Core Psychoacoustics: How the "Tamil Ear" Listens vs. The "Western Ear"

Before coding specific genres, an algorithm must understand the fundamental perceptual differences between Western and Tamil musical conditioning:

| Parameter | Western Ear Perception | Tamil / South Indian Ear Perception | Algorithmic / Python Implementation |
| :--- | :--- | :--- | :--- |
| **Pitch (Notes)** | **Discrete Steps:** A note is a static frequency ($f_0$) on a 12-TET grid. | **Continuous Curves (*Gamakas*):** A note exists in the *movement* between frequencies. Static notes sound "dead" or "toy-like." | Never trigger static frequencies on leads. Always apply pitch-envelopes (glides, oscillations, micro-bends) using spline interpolation. |
| **Harmony vs. Drone** | **Vertical (Chords):** Emotion comes from chord progressions (I–V–vi–IV). | **Horizontal (Raga against *Sruti*):** Emotion comes from how scale degrees rub against a constant root/fifth drone ($Sa - Pa$). | Keep a subtle, continuous harmonic drone ($f_0$ and $1.5 \times f_0$) at `-24dB` or anchor basslines heavily to the root and 5th rather than complex jazz voice-leading. |
| **Rhythm (Time)** | **Divisive & Metronomic:** 4/4 or 3/4 grid with backbeat accents (2 and 4). | **Additive & Cyclical (*Tala / Nadai*):** Grouped in pulses of 3 (*Tisra*), 4 (*Chatusra*), 5 (*Khanda*), or 7 (*Misra*), resolving on *Sam* (Beat 1). | Build rhythm generators using additive pulse arrays (e.g., `[3, 3, 2]` or `[3, 3, 3, 3]`) with heavy accent weights on index `0` and syncopated *Karvai* (rests/holds). |
| **Timbre Preference** | **Warm & Smooth:** Rounded sine/triangle leads, clean pianos, controlled mid-range. | **Nasal, Formant-Rich & Transient-Heavy:** High odd-harmonics (1kHz–3.5kHz) that mimic the human voice crying, celebrating, or calling out in an open street. | Use sawtooth/pulse waves passed through multi-peak Bandpass Formant Filters (`800Hz`, `1.8kHz`, `3.2kHz`) and asymmetric wave-shaping. |

## 2. Complete Taxonomy of Tamil Genres (Feel, Physics & DSP Rules)

### 2.1 Dappankoothu (Kuthu) & Gaana (Chennai Street Folk)
* **Cultural Origin:** Ancient Tamil *Parai* drum traditions + North Chennai working-class street poetry (*Gaana*), funerals (*oppari* celebration), and temple festivals (*Thiruvizha*).
* **How the Ear Listens:** The ear ignores delicate chord changes and locks onto **sub-bass chest impact (60–100Hz)** and **ear-splitting skin-slap transients (2.5kHz–5kHz)**. It listens for the "gallop."
* **Emotional Feel:** Primal, defiant, ecstatic, raw, communal, anti-elitist, kinetic (forces involuntary shoulder/foot movement).
* **Rhythmic DNA:**
  * **6/8 *Tisra Nadai* (135–160 BPM):** `1 - & - a - 2 - & - a` (`Dhum - ka - ta | Dhum - ka - ta`).
  * **Syncopated Kuthu Clave:** Accent on Beat `1`, the `and-of-2` (or subdivision 4 in a 6-grid), and a rapid roll on subdivision `5–6`.
* **Signature Timbres & Python Synthesis:**
  1. **Parai / Tappu (Frame Drum):** High-pitched calfskin hit with a bamboo stick (*Chindu*) and bass hand slap (*Adi*).
     * *DSP:* Combine a `280Hz` resonant membrane mode with a `3ms` white-noise burst filtered at `3.2kHz` for the stick crack.
  2. **Thavil (Barrel Drum):** Booming bass hand + metallic-sounding capped fingers (*Koodu*) on the treble side.
     * *DSP:* Sub-kick pitch-drop (`160Hz -> 62Hz` over `70ms`) + FM metallic transient (`fc=420Hz, fm=1120Hz`).
  3. **Urumi Melam (Friction/Hourglass Drum):** The signature weeping/howling pitch-sweep.
     * *DSP:* Sawtooth + filtered noise at `130Hz`, swept via sine-curve envelope `130Hz -> 290Hz -> 140Hz` over `450ms–600ms`.
  4. **Nadaswaram (Double-Reed Horn):** Piercing, nasal, celebratory horn.
     * *DSP:* Pulse wave (`duty=0.3`) + Formant filters at `950Hz` and `2400Hz` + `6.5Hz` pitch vibrato + `40ms` upward pitch-scoop on attack.

### 2.2 Carnatic Classical & Semi-Classical (*Ragam-Tanam-Pallavi*)
* **Cultural Origin:** Temple and royal court traditions of Tamil Nadu (*Thevaram*, Trinity of Carnatic Music).
* **How the Ear Listens:** Hyper-focused on **microtonal inflection (*Sruti*)** and **mathematical rhythmic resolution (*Korvai / Mora*)**. A single flat note breaks the illusion.
* **Emotional Feel:** Devotional (*Bhakti*), intellectually exhilarating, meditative, regal, deeply nostalgic.
* **Melodic DNA (Key Melakarta Scales in Semitones from Root `[0]`):**
  * **Mayamalavagowla** (Morning / Mystic / Folk crossover): `[0, 1, 4, 5, 7, 8, 11]` *(Double Harmonic Major)*
  * **Kalyani** (Auspicious / Grand / Euphoric): `[0, 2, 4, 6, 7, 9, 11]` *(Lydian)*
  * **Kharaharapriya** (Soulful / Grounded / Cinematic): `[0, 2, 3, 5, 7, 9, 10]` *(Dorian)*
  * **Shankarabharanam** (Bright / Heroic): `[0, 2, 4, 5, 7, 9, 11]` *(Major)*
  * **Charukesi** (Bittersweet / Romantic yearning): `[0, 2, 4, 5, 7, 8, 10]` *(Mixolydian b6)*
  * **Simhendramadhyamam** (Intense / Dramatic / Arabic-adjacent): `[0, 2, 3, 6, 7, 8, 11]` *(Hungarian Minor)*
* **Signature Timbres & Python Synthesis:**
  1. **Saraswati Veena:** Plucked string with heavy curved-fret deflection (*Kampita*) and brass-bridge buzz (*Jivari*).
     * *DSP:* Karplus-Strong string model + non-linear all-pass filter (simulating bridge grazing) + slow 3Hz pitch oscillation of $\pm 100$ cents.
  2. **Mridangam:** Tuned double-headed drum with a black iron-paste spot (*Soru/Karanai*) that produces harmonic overtones ($1 : 2 : 3 : 4$ instead of Bessel function disharmonics).
     * *DSP:* Sum of harmonic sine partials (`f0`, `2*f0`, `3*f0`) with independent exponential decay times (`Nam` = strong `2*f0`, `Chapu` = strong `3*f0`).

### 2.3 Gramiya Isai (Rural Village Folk / Oyilattam / Karagattam)
* **Cultural Origin:** Agrarian harvest songs, rain prayers, village deity (*Kula Deivam*) worship in Madurai, Theni, and Kongu regions.
* **How the Ear Listens:** Listens for **breath, wood, and open-air space**. It rejects overly compressed, synthetic EDM highs in favor of earthy mid-range warmth (`300Hz–1.5kHz`).
* **Emotional Feel:** Innocent, nostalgic, maternal, earthy, bittersweet, connected to soil and rain.
* **Rhythmic & Melodic DNA:**
  * Pentatonic scales: **Mohanam** `[0, 2, 4, 7, 9]` (Major Pentatonic) or **Suddha Saveri** `[0, 2, 5, 7, 9]` or **Madhyamavati** `[0, 2, 5, 7, 10]`.
  * Call-and-response phrasing between a solo voice/flute and a group chorus.
* **Signature Timbres:**
  * **Pullanguzhal (Bamboo Flute):** Breathy, warm, rich in 2nd-harmonic overblowing and slow finger slides.
  * **Udukkai & Pambai:** Talking-drum pitch bends + twin cylindrical drums (one brass, one wood).
  * **Salangai (Ankle Bells):** Clustered metallic jingles (`6kHz–12kHz`) slightly staggered by `5–15ms` per bell.

### 2.4 Tamil melodrama / pathos
* **Cultural origin:** the form the 1970s-1990s Tamil film song settled into.
* **How the Ear Listens:** Tracks **two independent melodies simultaneously** (e.g., a solo violin/flute playing a Carnatic Raga counter-melody against a Western counterpoint-style string quartet bassline).
* **Emotional Feel:** Heartbreak, longing (*Pirivu*), monsoon rain nostalgia, cinematic grandeur.
* **Algorithmic Rules:**
  * **Counterpoint fill:** During every rest in the main melody (`bar 2, beats 3–4`), trigger a fast 16th-note string/flute arpeggio run that bridges into the next chord.
  * **Bassline:** Melodic electric bass playing syncopated octave leaps (`Root -> 5th -> Octave`) rather than static roots.

### 2.5 Oppari (Ritual Lament / Dark Kuthu)
* **Cultural Origin:** Traditional funeral elegies sung by wailing performers, later transformed into cathartic dance tracks (in the modern film-song style).
* **How the Ear Listens:** Sensitive to **falling pitch contours**, microtonal flat 3rds/6ths, and raw vocal-like tremors.
* **Emotional Feel:** Tragic yet liberating, dark, hypnotic, goosebump-inducing.
* **DSP Implementation:**
  * Use **Shubhapantuvarali** `[0, 1, 3, 6, 7, 8, 11]` (Todi / Gypsy Minor).
  * Apply a **downward pitch-droop** (`-40 cents`) at the end of every phrase along with amplitude tremolo (`8Hz`) to simulate crying/sobbing breath.

## 3. Fusion with Western and global styles

When fusing Tamil genres with Western/Global styles in code, **Rule #1** is: *Keep the micro-timing and melodic ornamentation Tamil, while letting the harmonic bed or frequency spectrum adopt the Western genre.*

### 3.1 Arabic-Tamil Kuthu (*The "Halamithi" / Middle-East Street Fusion*)
* **Why It Works:** Arabic **Maqam Hijaz** `[0, 1, 4, 5, 7, 8, 10]` and Tamil **Mayamalavagowla / Vakulabharanam** `[0, 1, 4, 5, 7, 8, 10/11]` share the exact same augmented-second interval (`1 -> 4` semitones, e.g., $Eb \rightarrow F\#$).
* **The Fusion Formula:**
  * **Intro:** Arabic **Oud / Qanun** plucked string + **Darbuka** (*Malfuf* `3 + 3 + 2` rhythm) + handclaps.
  * **Drop:** Transition from 4/4 Arabic *Malfuf* into **6/8 Tamil Dappankoothu** (*Parai + Thavil + Urumi*) while keeping an **Arabic Ney (breathy flute) or Mizmar** trading phrases with a **Tamil Nadaswaram**.
  * **Psychoacoustic Glue:** Layer Arabic **Riq (tambourine)** over Tamil **Salangai (ankle bells)** in the `8kHz–12kHz` band.

### 3.2 Neo-classical / Baroque + Carnatic
* **Why It Works:** Both Baroque music and Carnatic music are **contrapuntal and linear** rather than block-chordal.
* **The Fusion Formula:**
  * **Melody:** Pure Carnatic Raga (e.g., *Kalyani* or *Keeravani* `[0, 2, 3, 5, 7, 8, 11]`) with full *Gamaka* pitch-bends on Flute or Solo Violin.
  * **Harmony:** Western string section playing staccato 8th-note Triad inversions (`i - iv - V7 - i`) with a walking cello bassline.
  * **Critical Rule:** Never bend the Western chord strings—keep the chords 100% 12-TET quantized so the microtonal bends of the Tamil lead rub against the rigid grid for maximum emotional tension.

### 3.3 Trap / hip-hop / drill + Chennai gaana
* **Why It Works:** UK Drill's **sliding 808s** and **triplet hi-hat flows** map directly onto the **Urumi drum pitch-slide** and **6/8 Gaana *Tisra* cadence**.
* **The Fusion Formula:**
  * **Low End (20Hz–120Hz):** Western distorted 808 sub-bass with **100ms portamento glides** mimicking the *Urumi Melam*.
  * **Mid-Range Percussion (200Hz–4kHz):** Replace the Trap snare on beat 3 with a **tight, high-tuned Parai slap** and syncopated **Thavil** ghost notes.
  * **Hi-Hats:** Replace standard 16th-note trap hi-hats with **6/8 triplet Salangai (bell) rolls**.

### 3.4 EDM / mass kuthu / synthwave
* **Why It Works:** Modern Tamil "Mass" cinema themes rely on **stadium-sized EDM drops** fused with **traditional folk hooks**.
* **The Fusion Formula:**
  * **Lead Synth:** Layer a **SuperSaw / Brass synth** in octaves directly on top of a **Nadaswaram** sample/synth, both following the exact same pitch-bend automation curve.
  * **Rhythm:** Four-on-the-floor EDM kick (`128 BPM` or `140 BPM`) locked underneath a **double-time 6/8 Kuthu percussion loop** (creating a `4:3` polyrhythm).
  * **Pre-Drop Fakeout:** Cut all bass for 1 bar (`bar 8`), play a solo **Urumi sweep + Street Whistle**, then drop the sub-bass + brass hook on Beat 1.

### 3.5 Jazz / R&B / Lo-Fi + Carnatic (*Pradeep Kumar / Sean Roldan / Karthik Style*)
* **Why It Works:** Carnatic Ragas like **Kharaharapriya** (Dorian) and **Harikambhoji** (Mixolydian) naturally contain the `b3`, `b7`, and `9th` extensions used in Neo-Soul and Jazz.
* **The Fusion Formula:**
  * **Chords:** Fender Rhodes electric piano playing **Min9, Maj7#11, and Sus13** voicings with a gentle tremolo.
  * **Drums:** Laid-back boom-bap kick/snare (snare delayed by `+12ms` for drunken Dilla swing) layered with a soft **Kanjira** (South Indian lizard-skin frame drum with a pitch-drop when pressed).

## 4. Pure-Python Algorithmic Parameter Cheat Sheet

Use these exact mathematical constants and functions in your Python synthesis scripts (`NumPy` / `SciPy`) to dial in authentic Tamil feel:

### 4.1 Scale lookup (semitone offsets from the MIDI root)

A raga is not only these notes: its way up and way down, the notes its phrases rest on and how each note is ornamented
are what make it sound like itself. `references/data/presets/ragas/` holds that for each raga below, and
`scripts/raga.py check` reads a tune against it. Those files need a Carnatic musician's check before a piece leans on
them as authentic.

| Key | Semitones | Use |
|---|---|---|
| `mayamalavagowla_kuthu` | `[0, 1, 4, 5, 7, 8, 11]` | Kuthu, temple, mystic |
| `vakulabharanam_arabic` | `[0, 1, 4, 5, 7, 8, 10]` | Arabic Hijaz and Tamil fusion |
| `simhendramadhyamam` | `[0, 2, 3, 6, 7, 8, 11]` | Mass hero, dark Arabic |
| `shubhapantuvarali` | `[0, 1, 3, 6, 7, 8, 11]` | Oppari, pathos |
| `keeravani_cinematic` | `[0, 2, 3, 5, 7, 8, 11]` | Melodramatic minor |
| `kharaharapriya_soul` | `[0, 2, 3, 5, 7, 9, 10]` | Gaana, folk-soul, Dorian |
| `mohanam_gramiya` | `[0, 2, 4, 7, 9]` | Village folk, flute, uplifting |
| `kalyani_grand` | `[0, 2, 4, 6, 7, 9, 11]` | Euphoric, wedding, festival |

### 4.2 Gamaka pitch curves

> **Needs a Carnatic musician's check.** These are starting values, not checked by a musician. Which notes take which
> ornament depends on the raga: Sa and Pa are held plain, and the raga files in `references/data/presets/ragas/` list
> the rest (`scripts/raga.py ornament` applies them).

Wrap lead notes in one of three articulation envelopes instead of holding a constant frequency:

1. **Attack scoop (a slide into the note from below):** start at `f_target * 2^(-45/1200)` (-45 cents) and reach `f_target` at `t = 0.045 s` with `1 - exp(-t / 0.015)`. (Eduppu is a different thing: the point in the tala cycle where a composition's line starts, on the beat or after it.)
2. **Kampita (a shake on the note):** on the notes the raga ornaments (never Sa or Pa), move between the note and the next note of the raga above it at `5.5-7.0 Hz`.
3. **Oppari release droop:** over the final `60 ms` of a held note, drop pitch exponentially by `-35 cents`.

For a singer these are note keys: `orn: "tamil_scoop"`, `orn: {"name": "kampita", "cents": <distance to the next raga note>}` and `orn: "sob_droop"` (`references/data/vocal-engine-data/ornaments.json`). Measured Carnatic kampita (Viraraghavan et al. 2017) is slower than 5.5-7 Hz: transients of 100-200 ms with holds of at least 70 ms on each note, about 3 Hz; the vocal row follows the measurement, the instrument vibrato above keeps 6 Hz.

### 4.2b Singing Tamil words

A sung Tamil line uses the engine's Tamil sounds in each note's `syl` (one syllable per note, case-sensitive): `T D N L` for
ட ண ள and the other retroflex sounds, `Zh` for ழ, `U` for the short final u, lower-case `t d n l r` for the dental and
alveolar ones. "tamizh" is two notes, `ta` and `miZh`, or three, `ta`, `mi`, `ZhU`, when it is sung with the u ending.
Tamil stops are unaspirated: the `T`/`D` rows have short voice-onset times. Pick a habit with the note's or track's
`style`: `tamil_folk`, `tamil_oppari`, `tamil_film` or `carnatic_vocal` (vocal-engine.md §5).

### 4.3 Kuthu 12-step (6/8 tisra) grid

Velocity per subdivision, twelve subdivisions a bar (two groups of six), with the micro-shift in milliseconds:

| Row | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `thavil_bass` | 1.0 | 0.0 | 0.0 | 0.75 | 0.0 | 0.0 | 0.85 | 0.0 | 0.4 | 0.0 | 0.0 | 0.0 |
| `parai_slap` | 0.0 | 0.0 | 0.8 | 0.0 | 0.9 | 0.4 | 0.0 | 0.0 | 0.85 | 0.0 | 0.95 | 0.7 |
| `salangai` | 0.9 | 0.4 | 0.6 | 0.8 | 0.4 | 0.6 | 0.9 | 0.4 | 0.6 | 0.8 | 0.5 | 0.7 |
| `micro_shift` (ms) | 0 | +4 | -3 | 0 | +5 | -2 | 0 | +4 | -3 | 0 | +3 | -4 |

Subdivisions 1 and 4 sit `+4 ms` late and subdivision 2 `-3 ms` early: the forward-leaning street groove.

### 4.4 Street ambience ("Thiruvizha")

- Carve a `-4 dB` dip at `1.2 kHz - 2.5 kHz` in every chord and pad so the nadaswaram, ney and parai stick own `2 kHz - 4 kHz`.
- Street bed: pink noise at `-32 dB` through a slowly wandering `400 Hz - 1200 Hz` bandpass, with randomised impulse accents (claps, feet, distant chatter) so the bed never loops.
