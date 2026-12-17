---
title: Physical room engine
summary: Opt-in physical rooms (any shape, built materials, ray tracing, coupled and surreal spaces, outdoor paths) and how the Room designer and live preview use them.
tags: [room, reverb, acoustics, materials, raytrace, surreal, coupled, outdoor, room-designer]
load_when:
  - a space uses engine physical, a non-box shape, physics or coupled rooms
  - editing room acoustics, materials or the Room designer
---
# The physical room engine (`scripts/room_engine`)

A space opts in by writing `"engine": "physical"` in `reflections.geometry` (or any `shape` other than `box`, a
`physics` block, or `coupled` rooms). Everything else keeps the legacy shoebox (Eyring decay, noise tail), byte for
byte. `spatial_hrtf/room.py` stays the one entry point: `taps`, `image_tracks`, `eyring_rt60`, `late_ir`,
`late_cfg`, `volume_surface` and `mixing_time_ms` hand a physical geometry to the engine, so the stereo bus
(`mix_engine.dsp_utils.make_ir`), the binaural route and the HOA bus all hear the same room.

| Layer | Module | What it does | Rust |
|---|---|---|---|
| Materials | `materials.py` | Absorption from construction: Miki porous layer (flow resistivity, thickness, air gap), limp panel over a cavity, Maa perforate, rigid, or a legacy table name. Angle-dependent alpha(theta) for a locally reacting surface, Paris random-incidence average, octave bands averaged over 13 points (a panel's resonance is never missed). Scattering from the relief depth (Kirchhoff roughness) or stated. Library: `references/data/room_engine/physical_materials.json` | - |
| Geometry | `geometry.py` | Convex rooms: box, dome, cylinder, vault/tunnel, wedge, hexagonal, octagonal, ellipsoid, any convex polyhedron. A material per face (`floor`, `ceiling`, `left`, `right`, `front`, `back`, `walls`, `default`, `faces`), `absorbers` laid on a face as an area share | - |
| Image sources | `ism.py` | Borish image sources up to `max_order` total bounces with a visibility backtrace; each bounce absorbed at its own incidence angle; scattering removes the diffuse share | `room_ism_f64` |
| Ray tracer | `tracer.py` | Stochastic rays with diffuse rain (scattered share sent straight to the listener as a Lambert source; specular hits count only their specular share). Energy per band (63 Hz-16 kHz octaves), per ms and per direction (14 directions). Walks again when the room decays slower than Eyring guessed | `room_raytrace_f64` |
| Late field | `late.py` | Band noise shaped by the traced envelope (smoothed, extrapolated along its own T30 slope). Coupled volumes (two diffuse fields through an aperture, optional delay = a portal). Surreal layers below | - |
| Outdoors | `outdoor.py` | Delany-Bazley ground with the spherical-wave coefficient (ground dip), refraction from temperature/wind gradients (shadow zone, downwind gain), turbulence (coherence loss, slow fluctuation), ISO 9613-1 air, distant reflectors with Fresnel-zone size limit. `outdoor.apply(x, sr, cfg)` | - |

## `physics` block (all optional, in `reflections.geometry`)

| Key | Effect |
|---|---|
| `c_m_s`, `temp_c`, `rh` | speed of sound and the air for the delays, decay and air absorption |
| `reflection_gain` | multiplies every reflectance; > 1 is a wall that gives energy back (capped at 0.9995 per bounce) |
| `dispersion` | c in band b is c (f_b/1 kHz)^k: highs travel faster and die sooner (k > 0); the tail chirps |
| `decay_shape` | `natural`, `bloom` (`bloom_s`), `reverse`, `gate` (`gate_s`), `freeze` (`freeze_s`) |
| `drift_hz_per_s` | the tail is frequency-shifted further the later it is (single sideband) |
| `inner_scale` | the tail is traced in a room this many times larger in every dimension (bigger inside than outside) |
| `rays`, `max_time_s`, `bin_ms`, `receiver_m`, `seed`, `max_tail_s` | tracer controls |

`coupled: [{geometry, aperture_m2, delay_ms, listener_in}]` joins another room through an opening (Kuttruff,
Room Acoustics, 5.8): a nave and its chapel, a hall and its stage house; `delay_ms` makes it a portal.

## Shipped physical spaces

`treated_live_room`, `stone_dome`, `barrel_vault_tunnel`, `nave_and_chapel` (real), `bigger_inside`,
`liquid_glass_hall`, `portal_chamber`, `singing_cavern` (surreal). Each declares `room.rt60` as its traced mid-band
T30 so the declared and simulated rooms agree (`project_gate.space_acoustics_warnings`).

## Measured (scripts/helpers/bench_room_engine.py)

- Tracer: uniform fully diffuse box within 12 % of Eyring (alpha 0.1-0.5); Rust and numpy agree within Monte Carlo
  noise. A room with all its absorption on the floor decays 1.3-3x slower than Eyring says, which is the known
  failure of the diffuse-field formulas the tracer exists to fix.
- Speed (dome, 20 000 rays): numpy 12-13 s, Rust 0.9 s; image sources to order 3 on a 16-segment dome: Python 3.1 s,
  Rust 0.12 s.

## In the mixer: the Room designer and the live preview

The Room designer (mixer-ui `roomdesigner.js` + `roomrack.js`, API `mixer-ui/api/rooms_physical.py`) builds a physical
room as rack modules in the instrument designer's style: Shape (every shape here with its dimension knobs, or a free
convex hull of points), Surfaces (a material per label or per face, picked from the built library or the legacy
table, or built in the material lab from its layers with its absorption curve redrawn as a knob turns), Absorbers
(laid on a chosen face), Listener and source, Physics (air, speed of sound, wall gain, inner scale, dispersion, drift,
decay shape), Coupled rooms (aperture, portal delay, which room the listener is in), Engine (rays while designing,
image order, taps) and Outdoors (ground, distance, heights, wind, temperature gradient, turbulence: a response and a
sound; a path is carried by an ambience scene's `propagation.outdoor`, not by a space). The room is drawn in 3-D with
every face coloured by its 1 kHz absorption; clicking a face edits it alone. Charts: traced decay per band against
Eyring and the declared `room.rt60`, the tracer's per-band EDC with the mix IR's, the early echogram with the image
taps, the late-field directions. A shoebox on the legacy engine keeps its plan and section and moves to the physical
engine with one click (its legacy materials then trace longer than Eyring: the page says so and offers the traced
value).

The live preview convolves the room send with the space's own `make_ir` (`POST room/impulse`, unit energy, as the
render's stereo bus), swapped in for the synthetic stand-in once it arrives (one room; a space with scenes keeps a
synthetic IR per scene). The WASM engine (ABI 4) hands its summed room send to that convolver as a second worklet
output (`set_room_external`), so WASM and Web Audio parts sit in one room; `?wasmroom=fdn` keeps the engine's FDN.
After pulling, rerun `python scripts/setup_skill.py` (the worklet refuses an ABI 3 build).

## Writing a room as JSON

The Room designer's JSON box takes a whole space preset, and **Show an example** carries a guide for an AI. A space is the loosest kind: an unknown top-level key is ignored and an out-of-range number is not refused, so write only the keys the engine reads (`spatial_hrtf/room.py` `SPACE_KEYS`) and check the room's own report (`analyze`) for what was computed.

## Not modelled

Edge diffraction around obstacles inside a room (the occlusion path in `phys_core/propagate` covers barriers),
non-convex single volumes (model them as coupled convex volumes), wave effects below the Schroeder frequency in the
physical engine (the legacy `modal` option is box-only), per-band early-reflection delays under `dispersion` (the
taps use the mid-band speed), and a time-varying (breathing) room inside the mix bus.

## Sources

Allen & Berkley 1979; Borish, JASA 75 1984; Kuttruff, Room Acoustics (6th ed.); Heinz 1993 and Schroeder 2011
(diffuse rain); Ewert et al. 2023 (arXiv 2306.16696, specular/scattered split); Das, Abel & Canfield-Dafilou,
DAFx 2020 and arXiv 2508.06686 (coupled volumes); Miki 1990, Komatsu 2008, Maa 1998 (materials); Embleton, Piercy &
Daigle, JASA 74 1983 and Attenborough, Li & Horoshenkov, Predicting Outdoor Sound 2007 (outdoors).
