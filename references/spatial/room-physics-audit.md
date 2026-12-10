---
title: Room physics audit
summary: What the room chain models, the measured gaps between it and a real room, and the order to close them.
tags: [room, physics, reverb, rt60, scattering, modal, bass, audit, auralization]
load_when:
  - a piece's room sounds like a reverb on the source instead of a place
  - the bass is dry while the mids are wet, or the low end of the room is missing
  - a space preset declares a room the engine does not actually simulate
  - deciding what to enhance next in the room chain
---

# Room physics audit

The room is the largest thing in a mix that nobody writes a note for. This audit reads the five layers that make a
piece's space, measures each one against acoustic practice, and ranks what to fix. It is the sibling of
`spatial-quality-audit.md`: same method, different subject — numbers first, a verdict second, and nothing here is a
listening impression.

All figures below were measured on this machine with the shipped presets at 44.1 kHz.

## 1. The five layers

| Layer | Code | What it decides |
|---|---|---|
| Space preset | `presets/spaces/<name>.json` | `room` (rt60, pre-delay, hf decay, early level), `reflections` (four fixed taps, or `geometry` + `late`), `distance` |
| Shared reverb bus | `mix_engine/dsp_utils.make_ir`, `reverb_bus`, `mix_engine/bus.py` | one synthetic stereo IR from `room`, convolved with every stem's send; the room of the stereo master |
| Binaural route | `spatial_hrtf/binaural.reflections`, `.late` | image-source early taps through the head filters, and a directional late field; the room of the binaural and HOA masters |
| Measured room | `mix_engine/measured_ir.py` | a recorded IR replaces the synthetic tail, on the same bus |
| Air | `airabs.py` (ISO 9613-1) | absorption per path length, on every tap and on the distance law |

## 2. What is already right

Worth stating, because these are the parts not to touch:

- **Image-source early reflections** (`room.taps`, Allen & Berkley 1979) from a shoebox with six surfaces, real path
  delays, per-surface octave absorption as `sqrt(1-a)` per bounce, and 1/r with the direct path — the geometry is
  physics, not a tap table.
- **The absorption filter is applied centred** (`room.apply_absorption`). Applied causally it added 64 samples —
  1.45 ms — to every reflection, which is exactly the window where a reflection combs audibly against the direct
  sound. The module says so and the read-out is correct.
- **Eyring, not Sabine**, with the ISO 9613-1 air term, and the **mixing time** `20 V/S + 12 ms` (Lindau, Kosanke &
  Weinzierl, JAES 2012) for the `"auto"` late pre-delay. Both are the right models for the job.
- **The late field is directional**: several decorrelated tails from spread directions, per-band RT60, a rise over
  one mean free path. A single tail in both ears is the classic in-head failure and the engine does not make it.
- **The synthetic IR honours its declaration.** Measured T20 of the delivered IR against `room.rt60`: hall 2.16 s
  vs 2.3 declared, cathedral 5.09 vs 5.2, studio 0.52 vs 0.55, cave 6.54 vs 6.5; per octave the bass rings longest
  (hall 63 Hz 2.7 s, 8 kHz 1.38 s). The band table is doing what it says.
- **A measured IR is treated as a recording**: direct sound removed, tail cut 3 dB above the measured noise floor,
  unit energy, `source` and `licence` required before the file is used.

## 3. Measured gaps

Each row is a measurement and its consequence. `R` numbers are referred to in §4 and §5.

### R1 — Only one shipped space is a room

`concert_hall_3d` is the only one of the fourteen shipped spaces with `geometry` and with a `late` block. The other
thirteen carry `room` (four numbers) and the four fixed reflection taps. So the physical path — path lengths,
materials, Eyring, mixing time — is exercised by one preset out of fourteen, and every stock space is a reverb
setting. A piece that copies `hall` gets no room physics at all.

### R2 — A space can declare one room and simulate another, and nothing compares them

`concert_hall_3d` declares `room.rt60 = 2.1 s`. Eyring on its own geometry and materials (`room.eyring_rt60`) gives
**9.59 s at 1 kHz**, 11.84 s at 125 Hz, 13.49 s at 250 Hz. A factor of 4.6.

The cause is physical and worth naming: a 1400-seat hall is mostly absorber, and the geometry has no audience. With
empty plaster and wood (`a ≈ 0.05` at 1 kHz) 14 212 m³ of box is a 10-second space. The preset is right and the
geometry is incomplete — but the engine accepts both, and `space_problems` checks neither. If the preset had written
`"rt60_s": "auto"` for the late field it would have played a 9.6-second tail while the shared bus played the 2.1 s
one: two rooms in one piece, from one file.

### R3 — The shared bus does not read the geometry

`make_ir` builds from `rt60 / pre_delay_ms / hf_decay / early_level` and the band table in `mix_defaults`. It never
looks at `reflections.geometry`: no materials, no Eyring, no mixing time, no image sources. The stereo master's room
therefore cannot be the room the binaural route simulates.

### R4 — The room's low end is deleted by one fixed filter

`space.return.highpass_hz = 150` in `mix_defaults` — one number for all fourteen rooms. Measured spectral balance of
the hall's reverb return, relative to 300–1000 Hz:

| Band | Level |
|---|---|
| 40–80 Hz | −19.5 dB |
| 80–150 Hz | −14.0 dB |
| 150–300 Hz | −8.3 dB |
| 300–1000 Hz | 0 dB |

That protects the bass, which is why it is there, but it is wrong in both directions:

- A hall's reverberant field is *not* 20 dB shy in the bass. Below the Schroeder frequency the room is the dominant
  sound, so the delivered bass is dry while the mids are wet — the classic "thin hall", a room added on top of the
  mix rather than a place the mix is in.
- For a small room the modal region is *above* 150 Hz. The Schroeder frequency `2000 sqrt(T/V)` of an 8×6×3 m room at
  0.55 s is **124 Hz**; a 10×7×3.2 m room at 1.2 s is **146 Hz**. So the one band where a studio or chamber has its
  actual room sound is the band the filter removes, and what remains is a smooth noise tail — no modes, i.e. no room
  on the bass at all.

### R5 — The late field's level is a fader, not a distance

In `concert_hall_3d`, the tail under a source at 2 m sits **12.7 dB below** its direct plus early reflections. That
implies a critical distance near 7 m; the room's own numbers (V = 14 212 m³, T = 2.1 s, `0.057 sqrt(V/T)`) put it at
**4.7 m**, and at the Eyring value it would be 2.2 m. `late.level_db` (−17 dB) is not derived from the geometry, so
changing the box, the materials or the RT60 leaves the direct-to-reverberant ratio exactly where the number was
typed. `mix_defaults.space.drr` exists (`enabled: false`) as the manual escape hatch, which is the tell: the physics
value is missing, not the control.

### R6 — Scattering is documented but does not exist

`room.py`'s module docstring says *"`scattering` in the preset is recorded and used by the late field's direction
spread"*. No shape preset has the key, and no code reads it. Every image is a perfect specular mirror, so a room
with parallel plaster walls produces a flutter echo the engine cannot soften, and the early field never decays the
way a real one does — the late field is a statistical *replacement* bolted on at a fixed level, not the diffused part
of the reflections.

This is the gap the current literature is most specific about. Perceptually evaluated work from 2025 splits every
reflection into a specular and a scattered part by the surface's scattering coefficient and couples the scattered part
into the diffuse model, and it improves agreement with dummy-head recordings including flutter echo (Acta Acustica,
2025, "Computationally-efficient rendering of diffuse reflections for geometrical acoustics based room simulation").
The room-averaged scattering coefficient is what sets the speed of the specular to diffuse transition in a hybrid
image-source / diffusion-equation model (Applied Acoustics, 2024, hybrid IMS / diffusion-equation / discontinuous
Galerkin); a 2025 method extracts that coefficient per mean free path from IR coherence, landing EDT, T, degree of
scattering and diffuseness (Applied Acoustics, 2025, average scattering coefficient extraction).

### R7 — Small rooms get a cathedral's tail

`room.late_ir` shapes one noise sequence per band with an exponential envelope. That is the right model above the
Schroeder frequency and the wrong one below it, where a room is a set of standing waves at fixed frequencies whose
amplitudes depend on where the source and the listener are. At 124–146 Hz (R4) that is most of the low end of a
studio or chamber. The 2024 result is direct: noise-shaped tails are spectrally wrong at low frequencies in small
rooms and the low band should be resynthesised from estimated modes (DAGA 2024, Schneiderwind & Treybig, "Late
Reverberation Synthesis in Small Rooms Considering Modal Properties"). Both of the engine's room routes use the noise
model, at every room size.

### R8 — A measured room is trusted, never measured

`measured_ir.load` does no measurement: `direct_cut_ms`, the noise floor and unit energy, all correct as *preparation*,
and then the file is used. The preset's `rt60` is documented as "keep it equal to the measured value" — a promise the
author makes by hand. `measured_ir.t30` exists and works (a synthetic 1.8 s decay measures 1.81 s), and **nothing
calls it**. So a room whose IR decays in 3 s can declare 1.2 s, and every reader of `rt60` — the late geometry, the
LFE QA, the rows — believes the declaration.

### R9 — The stereo and binaural masters are two different rooms

For the same space preset the two routes differ in almost everything:

| | Stereo bus | Binaural route |
|---|---|---|
| Early taps | 4 fixed (ground, lateral, ceiling, rear) | up to 10 image sources |
| Tail | band-limited noise, bands 20/500/3000/9000 Hz | 8 directional tails, octave bands 125–8000 Hz |
| Tail onset | `room.pre_delay_ms` = 22 ms, build-up 12 ms | `late.pre_delay_ms`, rise 30 ms |
| Low end | high-passed at 150 Hz | full band |

A piece delivered in both formats changes room between them. That is the same class of fault as the one the binaural
master already fixes in `master.binaural` (one programme, no `mastering.width` on an ear pair): the two masters must
be the same piece in the same place.

### R10 — The room rows only run on the ambisonic bus

`quality_gate.immersive2_rows` returns early unless it was handed a BRIR, and the only code that builds one is the
`hoa_bus` path with a project-owned space. The default per-stem binaural render — the route every immersive piece
takes unless it asks otherwise — is therefore never measured for `imm.clarity` (C80) or `imm.iacc_early`. The room
that most pieces get is the room with no room row.

## 4. Order to close them

Cheapest first, and each one measurable on its own before the next.

1. **R8 — verify the measured room.** Call `measured_ir.t30` in `load()` and report it; a preset whose `rt60` is more
   than ~15 % from the measurement is a preset problem, not a render problem. No audio change.
2. **R2 — one room per preset.** In `space_problems`: if `geometry` exists, compare Eyring's broadband RT60 with
   `room.rt60`; if `late.rt60_s` is a number, require it within a tolerance of the declaration (or `"auto"`). A warning
   first, then a block once the shipped example is corrected (the hall needs an audience material — this is the real
   fix behind the 4.6×).
3. **R9/R3 — one room for both routes.** Build `make_ir` from `geometry` when a space has one: taps from
   `room.taps`, tail from `room.late_ir` at the mixing time, band gains from the materials. Then the stereo and
   binaural masters share the room, and R3 and R9 close together.
4. **R4 — a return that follows the room.** Replace the fixed 150 Hz high-pass with a per-space low band: the
   Schroeder frequency from the geometry, and a low-band gain read from the room's own low-band RT60 (the band table
   already has `base` and `hf_power`). A hall keeps its bass reverb, a studio keeps its bass clean, and the number
   stops being one constant for fourteen rooms.
5. **R10 — measure the room that most pieces get.** Build the BRIR probe from `binaural.reflections + late` when the
   per-stem route is active, so `imm.clarity` and `imm.iacc_early` run for the default binaural master too.
6. **R6 — scattering.** A per-surface `scattering` coefficient (ISO 17497-1 static, 0–1 per octave) in the materials
   library: each image splits its energy into `(1-s)` specular and `s` into the late field, with the scattered part's
   direction randomised within the surface. Gate it on `imm.iacc_early` and on the smoothness of the early-decay
   curve, both measured before and after.
7. **R7 — modes below the Schroeder frequency.** For the shoebox: eigenfrequencies `f = c/2 sqrt((nx/W)² + (ny/D)² +
   (nz/H)²)` with per-surface absorption as the damping, summed at the listener's position, replacing the noise tail
   below `f_s`. This is the one that changes how bass sounds in a room and it is the largest single piece of work
   here; it needs the geometry, which R2 makes mandatory for a project-owned space.
8. **R5 — the late level from the room, not from a fader.** Once R2 and R3 give a trustworthy geometry, derive
   `late.level_db` from the critical distance of the room at the source's own distance, and keep the number as an
   offset.

Also, in passing: `reflections.reverb_decay_s` is written in the preset template and read by nothing. Either it is
the late field's RT60 (then it should be the key R2 checks) or it should be removed from the template.

## 4b. What shipped

| Item | Now |
|---|---|
| R1 | `hall`, `large_hall`, `cathedral`, `chamber` and the example `concert_hall_3d` carry a geometry with absorbers; the other shipped spaces stay abstract on purpose (a plate, an open desert and a rain canopy are not rooms), and `project_gate.space_acoustics_warnings` says so when a project's own space is not self-consistent |
| R2 | `room.eyring_rt60` + `absorbers`; the five geometry spaces agree with their declared decay within 1 % (the example hall was 2.1 s declared against 9.59 s from its box — 750 m² of audience fixes it). `space_acoustics_warnings` flags a disagreement over 30 %, a numeric `late.rt60_s` that differs from `room.rt60` by 20 %, and the dead `reverb_decay_s` key |
| R3/R9 | `make_ir` builds a geometry space from its box: image taps through the materials, Eyring per band, the tail at the mixing time. The stereo bus and the binaural route now describe one room |
| R4 | `room.return_band`: a geometry room sets its own high-pass at 0.6 of its Schroeder frequency (20–32 Hz for the shipped halls) and `room.reverb_low_db` / `space.return.low_gain_db` set the low band (−3 dB default) instead of deleting it at 150 Hz |
| R5 | `late.level_db: "auto"` is `−20 log10(r_c)`, the critical distance of the room's own volume and Eyring decay, with `offset_db` as the hand control. `scattered_energy` gives the late field the share the image taps gave up |
| R6 | `materials.scattering` (ISO 17497-1 static, per surface): every image keeps `1 − s` of its energy and the rest arrives as diffuse sound, so a hard plaster room no longer keeps its flutter echo |
| R7 | **not shipped.** Modal resynthesis below the Schroeder frequency is the one item still open: it needs the mode sum at the listener's position and a reference to measure against, and the jitter it would add to every bass note has to be judged by ear. The audit's measured Schroeder frequencies (24 Hz for the hall, 124–146 Hz for a small room) are what a future pass starts from |
| R8 | `measured_ir.verify` measures the processed IR and reports `t30_s` / `declared_s` / `agrees`; a disagreement over 15 % warns at mix time |
| R10 | `mix.room_rt60` measures the room the piece got (the same IR the bus convolves with) on every render, geometry or measured |

## 5. What this audit did not do

- **Nothing was heard.** `listen.py` was not run; every number above is a measurement, not a listening result.
- **No full render.** The measurements exercise `make_ir`, `room.taps`, `room.eyring_rt60`, `room.mixing_time_ms`,
  `binaural.reflections` and `binaural.late` directly on an impulse, not a mixed piece.
- **The geometry path was measured on the one preset that has geometry.** R1 is the reason: with thirteen spaces
  carrying no box, there is no second room to check the model against.
- **The measured-IR path was tested with a synthetic decay file, not a real recording.** No IR ships with the skill
  and none is in this repository, so the licence, resampling and truncation paths are as tested in
  `tests/test_spatial_quality.py`, not against a real hall.
- **R7 is sized, not prototyped.** No mode summation was written; the recommendation rests on the published result
  and on the computed Schroeder frequencies in R4.
