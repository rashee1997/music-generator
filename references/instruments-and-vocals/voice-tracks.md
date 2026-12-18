---
title: Voice tracks
summary: Recorded voice parts for voiceover, podcast, ads, dialogue and sung takes - voice presets, repair plugins, ducking, lanes, loudness targets and the voice gate rows.
tags: [voice, voiceover, podcast, ad, dialogue, narration, recorded vocal, ducking, denoise, loudness, lane]
load_when:
  - a piece has a recorded voice, voiceover, podcast, ad read or dialogue
  - choosing a voice preset or a loudness target for speech
  - ducking music under a voice
  - a dropped audio file lands in the wrong lane, or a voice.* gate row fails
---

# Voice tracks: voiceover, podcast, ads, dialogue and recorded vocals

A recorded voice is a part whose instrument is `voice:<recording>`: the same recording an `audio:` part plays, run
through a **voice preset** (repair, tone, loudness, ducking) and measured by the **voice gate rows** in words, so an agent
that cannot hear can still edit a podcast, an ad or a sung take and know whether it is right.

| Piece | Where |
|---|---|
| Voice presets (9) | `references/data/presets/voice/*.json`, schema `references/schemas/voice_preset.schema.json` |
| Repair and tone plugins | `plugins/voice_denoise`, `voice_eq`, `voice_de_breath`, `voice_de_plosive`, `voice_de_click`, `voice_de_reverb`; the analyzer `voice_check` |
| Engine | `scripts/voice_engine/` (detect, ops, measure, duck, preset, render, mixing, classify) |
| Script or lyric sheet | `direction/script.json` (`templates/script.json`, schema `references/schemas/voice_script.schema.json`), `scripts/voice_script.py`, the sheet `direction/script_sheet.md` |
| Gate rows | `scripts/quality/voice_gate.py` (legacy import: `scripts/voice_gate.py`): `voice.*`, and `plan.voice` in `scripts/plan_gate.py` |
| Mixer | Browser > Voice presets (drag onto a recorded part, or **Use**), the drop dialog's **Lane**, the clip editor's **Lane** |

## How the work is split (Python, Rust, WebAssembly)

- **Python decides and measures**: the preset, the order of the chain, the loudness target, the gate rows and their
  sentences, the script, alignment, placing and silence removal.
- **Rust does the heavy per-frame DSP** in the `musicgen_dsp_rs` extension (`scripts/rust_engine/src/voice.rs`):
  the spectral-subtraction gain of `voice_denoise` and the late-reverb gain of `voice_de_reverb`, rows in parallel;
  the duck's envelope follower reuses `follow_rows_f64`. Each has a NumPy twin that runs when the extension is not
  built, and the two agree (`cargo test --lib voice`).
- **WebAssembly plays the duck in the browser**: the render writes `out/voice_duck.json` (the duck curve at 50 Hz and
  the music stems it applies to); the mixer sends it to `preview_dsp.wasm` (ABI 8), which scales each ducked stem by
  the curve, interpolated per sample, so the preview ducks like the render.

## Lanes: how a dropped file becomes a voice

- A **voice preset** dragged from the Browser carries its kind in the drag data (`{"kind": "voice", "name": ...}`), so
  the timeline only accepts it on a recorded part, and the part becomes a voice part.
- A **dropped audio file** is classified (`voice_engine/classify.py`) from what it sounds like (speech activity,
  syllable-rate modulation at 2-8 Hz, voicing and pitch steadiness, spectral flatness, length), its file name and tags
  (`vo`, `vox`, `vocal`, `dialogue`, `podcast`, `sfx`, `amb`, ...) and a sidecar `<file>.json` with a `lane` when there
  is one. Each lane gets a score; the confidence is the winner's share.
- Under 60 % confidence the mixer asks **Voice, Music, SFX or Ambience?** with its guess first, instead of guessing.
- The person can always move a recording to another lane in the clip editor; the choice is saved on the part
  (`lane`, `lane_by: "person"`) and kept over any later guess.
- Empty lanes stay hidden: the SFX lane shows once it holds a hit, and voice and ambience parts appear only once added.

## The presets and where their numbers come from

| Preset | Use | Target | Duck |
|---|---|---|---|
| `podcast_host` | speech | -16 LUFS +-1, -1 dBTP (Apple Podcasts) | 12 LU |
| `radio_ad` | speech | -16 LUFS +-1, -1 dBTP (streaming and podcast ads) | 10 LU |
| `trailer_narrator` | speech | -24 LKFS +-1, -2 dBTP (ATSC A/85) | 10 LU |
| `audiobook` | speech | -20 +-2, -3 dB peak, noise floor -60 dB (ACX) | off |
| `dialogue` | speech | -24 LKFS +-2, -2 dBTP (ATSC A/85) | 12 LU |
| `lead_vocal` | sung | -18 LUFS stem level (starting value) | off |
| `backing_vocal` | sung | about 6 LU under the lead (starting value) | off |
| `telephone` | speech | 300-3400 Hz band (ITU-T G.712), -18 LUFS | 10 LU |
| `megaphone` | speech | narrow band and drive, -18 LUFS (starting value) | 10 LU |

Every preset lists its `sources`; a number with no published source says "starting value".

## The gate rows

FAIL: `voice.loudness`, `voice.true_peak`, `voice.clipping`, `voice.noise_floor`, `voice.music_difference` (speech at
least 7 LU over the music), `voice.script`, `plan.voice`. WARN (starting values or a judgement): `voice.sibilance`,
`voice.plosives`, `voice.breath`, `voice.clicks`, `voice.rate`, `voice.intelligibility`. INFO: `voice.report`, the
whole voice in sentences. The `voice_check` analyzer gives the same report in the mixer.

## The script, the plan and the licence

- The plan step asks whether the piece has a recorded voice (`plan.voice`: none, spoken words, sung lyrics, spoken
  and sung, recorded vocals). A voice part in a piece planned with none fails `plan.voice`.
- The words are agreed before they are placed: `voice_script.py new`, then `approve --words "<the person's words>"`.
  `align` estimates where each line sits in a take (from its pauses; not speech recognition), `place` makes one clip
  per line, `tighten` removes long silences. A changed word after the yes holds the render until it is approved again.
- Each voice names its `release` (own voice, signed release, synthetic voice and its terms, public domain recording,
  licensed recording). `license.output` warns for a voice part with no release on file.

## Sources

- Apple Podcasts, audio requirements: about -16 LKFS +-1 dB, true peak at most -1 dBFS. https://podcasters.apple.com/support/893-audio-requirements
- ACX audio submission requirements: -23 to -18 dB RMS, peaks at most -3 dB, noise floor -60 dB RMS or lower. https://www.acx.com/help/acx-audio-submission-requirements/201456300
- AES TD1004 (loudness for streaming and network audio) and AES TD1008 (loudness for podcasts and streaming, -16 to -20 LUFS, -1 dBTP). https://www.aes.org/technical/documentDownloads.cfm?docID=731
- EBU R 128, loudness normalisation, -23 LUFS. https://tech.ebu.ch/publications/r128
- ATSC A/85, loudness for broadcast television, -24 LKFS. https://www.atsc.org/atsc-documents/a85-techniques-for-establishing-and-maintaining-audio-loudness-for-digital-television/
- ITU-R BS.1770, the loudness and true-peak measurement. https://www.itu.int/rec/R-REC-BS.1770
- Torcoli et al., AES e-Library 20711 (2020), background ducking to increase speech intelligibility: speech at least 7 LU over the music, typically 16-23 LU in broadcast. https://www.aes.org/e-lib/browse.cfm?elib=20711
- ANSI S3.5-1997, the Speech Intelligibility Index (band audibility weighted by importance).
- ITU-T G.712, the telephone channel's 300-3400 Hz band. https://www.itu.int/rec/T-REC-G.712
- Boll (1979), suppression of acoustic noise in speech using spectral subtraction, IEEE Trans. ASSP 27(2).
- Martin (2001), noise power spectral density estimation based on optimal smoothing and minimum statistics, IEEE Trans. Speech and Audio Processing 9(5).
- Lebart, Boucher and Denbigh (2001), a new method based on spectral subtraction for speech dereverberation, Acta Acustica 87.
- Ruinskiy and Lavner (2007), an effective algorithm for automatic detection and exact demarcation of breath sounds in speech and song signals, IEEE Trans. ASLP 15(3).
- arXiv 1602.07767, breath and plosive detection in speech recordings.
- Greenberg (1999), speaking in shorthand: syllable rates around 4-5 per second in conversational speech, the 2-8 Hz modulation the classifier listens for.
- Sound On Sound, de-essing (sibilance at roughly 4-10 kHz). https://www.soundonsound.com/techniques/de-essing
- iZotope RX, De-plosive and Mouth De-click: what each repair listens for. https://www.izotope.com/en/learn/
- National Center for Voice and Speech and virtualspeech.com: conversation about 150 words a minute, audiobooks and podcasts 150-160. https://ncvs.org/
