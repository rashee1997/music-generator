# Spatial core

`scripts/rust_engine/spatial_core` is the spatial-audio DSP that the native engine (`musicgen_dsp_rs`, the pyo3
extension) and the browser preview (`wasm_preview`) share. It is plain Rust with no dependencies, so the same
source builds into both, and a render and its preview run the same arithmetic.

The ideas come from published spatial-audio research, the same papers the SPARTA plugins and the Spatial Audio
Framework cite. The code is this project's own. No SPARTA or SAF source, table or measured data set is copied
or linked, and nothing here is C or C++.

## Modules

| Module | What it does | Source of the method |
|---|---|---|
| `fft` | Radix-2 complex FFT and a real FFT built from a half-length complex one (f32). | Textbook Cooley-Tukey; real-input packing. |
| `sh` | Real SH rows (ACN, N3D, no Condon-Shortley phase, the engine's basis), rotation matrices for any order, max-rE weights. | Ivanic and Ruedenberg, J. Phys. Chem. 100 (1996) and the 1998 correction; Zotter and Frank, *Ambisonics* (2019). |
| `conv` | Uniformly partitioned overlap-save convolution from many inputs to many outputs; no allocation per block. | Standard frequency-domain delay-line convolution. |
| `decor` | Seeded cascade of second-order all-passes per channel, with a transient ducker that keeps attacks dry. | Kendall (1995); Schlecht and Habets (2017). |
| `ambidyn` | Multiband dynamics for a whole sound field: LR4 bands on every channel, gain from the omni channel, applied to all channels; gain-reduction trace. | Giannoulis, Massberg and Reiss, JAES 60 (2012). |
| `dvf` | Near-field distance-variation filter from the rigid-sphere head model, and its first-order shelf fit per ear. | Duda and Martens, JASA 104 (1998); Romblom and Cook, AES 125 (2008). |
| `hrtf` | Direct-path HRTF rendering: VBAP-weighted interpolation of time-aligned HRIRs, block crossfade, per-ear fractional delay. | Pulkki, JAES 45 (1997); Wenzel and Foster (1993). |
| `analysis` | Steered-response power map and intensity direction of arrival with diffuseness, per STFT frame and band. | Pulkki, JAES 55 (2007) for the DirAC estimators. |
| `biquad` | RBJ sections (low/high/all-pass) and a first-order shelf, f64 state. | Bristow-Johnson, *Audio EQ Cookbook*. |
| `graph` | The routing graph as a 128-sample block runtime: buses with level, mute, out and pre/post sends, effects (RBJ EQ, compressor, gate, delay, 8-line FDN reverb, width, tilt), any of them keyed by a part or a bus; depth-first run order, loops refused; no allocation per block. The browser preview runs it (`preview_dsp.wasm` ABI 10). | `scripts/render_plan.py` and `scripts/fx_engine` (the laws it follows); Jot and Chaigne, AES 90 (1991) for the FDN. |

## Python API

The extension exports these functions (all checked in `tests/test_spatial_core.py`). Signals are
`(samples, channels)` float32; SH channels are ACN with N3D weights.

| Function | Returns |
|---|---|
| `sh_rotation(order, yaw, pitch, roll)` | `((N+1)^2, (N+1)^2)` rotation, equal to `spatial_hrtf.sph.sh_rotation_matrix(..., 'real')` (radians). |
| `max_re_weights(order)` | `(order + 1,)` max-rE taper. |
| `partitioned_convolve(signal, filters, block)` | `(n, outs)` for `filters` `(outs, ins, taps)`. |
| `decorrelate(signal, sr, seed, sections=8, f_lo=200, f_hi=12000, amount=1, duck_ratio=4, ...)` | `(n, channels)`. |
| `ambi_dynamics(field, sr, crossovers, bands, trace_hop)` | processed field and gain reduction `(frames, bands)` in dB; `bands` rows are (threshold dB, ratio, knee dB, attack s, release s, makeup dB). |
| `dvf_shelf(distance_m, theta_deg, head_radius_m=0.0875, reference_m=None)` | `(dc_db, hf_db, fc_hz)` for one ear; `theta` is the angle from that ear's axis. |
| `dvf_magnitude_db(distance_m, theta_deg, freqs_hz, head_radius_m=0.0875, reference_m=None)` | the exact DVF at each frequency, relative to a source at `reference_m` (infinity when `None`; 0 dB at and beyond it). The engine's reference is `immersive.nfc.max_m`; against its own table the two agree to 0.03 dB. |
| `dvf_filter(signal, sr, distance_m, theta_left_deg, theta_right_deg, hop, reference_m=None)` | `(n, 2)` near-field shelving from per-hop tracks. |
| `hrtf_render(signal, hrir, delays, dirs, tri, inv, track, hop)` | `(n, 2)`; `hrir` `(Q, 2, L)` time-aligned, `delays` `(Q, 2)` samples, hull `tri` `(T, 3)` and inverse vertex matrices `inv` `(T, 3, 3)` from `scipy.spatial.ConvexHull`. Adds a fixed 2-sample latency to both ears. |
| `field_power_map(field, sr, grid, edges_hz, win, hop)` | `maps (frames, bands, Q)` and `doa (frames, bands, 4)` = (azimuth rad, elevation rad, diffuseness, energy), SH convention (azimuth counter-clockwise from the front). |

## Where the engine uses it

Python reaches the extension only through `scripts/spatial_hrtf/_rust_ops.py`: each wrapper returns `None` when the
kernel is not built (or `MUSICGEN_NO_RUST=1`), and the caller then runs the same arithmetic in numpy or numba.
`tests/test_spatial_python.py` runs every feature both ways and compares them.

| Engine feature | Kernel | Python module | Preset key (all off by default) |
|---|---|---|---|
| Rotation of an AmbiX master | `sh_rotation` | `spatial_engine/rotate.py` | `immersive.rotation` |
| Cascade decorrelation of speaker feeds | `decorrelate` | `spatial_engine/decorrelate.py` | layout `decorrelation.method: "cascade"` |
| Multiband dynamics on the whole field | `ambi_dynamics` | `spatial_engine/field_dynamics.py` | `immersive.field_dynamics` |
| Coherence-matched headphone decoder | (numpy) | `spatial_hrtf/binaural.covariance_constraint` | `immersive.hrtf.covariance_constraint` |
| Two-band speaker decoder | (numpy) | `spatial_engine/hoa.py` | `immersive.decoder_bands` |
| Direct-path HRTF objects | `hrtf_render` | `spatial_hrtf/direct.py` | part `spatial.render: "direct"` |
| Sound-field map and placed-versus-heard check | `field_power_map` | `scripts/spatial_map.py`, served to the page by `POST .../spatial/map` | (a tool, not a render setting) |

The browser preview links the same crate (`wasm_preview` depends on `spatial_core` by path). On headphones,
`wasm_preview/src/binaural.rs` builds each part's order-3 SH row with `sh::real_row`, turns the summed field with
`sh::rotation`, and decodes it with `conv::PartitionedConv` using the filters `binaural.magls` makes for the piece
(served by `POST /api/project/<p>/spatial/headphone-filters`). So the preview and the render share both the
arithmetic and the decoder. A new rotation glides from the old matrix to the new one across one block, so a head
tracker (the page's Head menu, or `scripts/osc_head_bridge.py`) turns the field without zipper steps.

A render made before these keys existed comes out the same, because every one of them is off until a preset turns
it on, and the MagLS cache tag only changes when the coherence constraint is on.

## Conventions

- Directions are unit vectors `(x front, y left, z up)` inside the crate. The engine's mixer azimuth is
  clockwise (`+90` = right), so the Python side negates azimuth when it builds SH rows, as `binaural.gains`
  already does.
- `sh::euler` is `Rz(yaw) Ry(pitch) Rx(roll)` with the signs of `spatial_hrtf.utils.rotation_euler`, so a field
  rotated in the browser and one rotated by `spatial_engine/rotate.py` agree.
- Every setting (thresholds, seeds, grids, filters, head radius) comes from the caller. The crate decides
  nothing about how a mix should sound.

## Building and testing

```
cargo test --release --manifest-path scripts/rust_engine/spatial_core/Cargo.toml
cargo build --release --target wasm32-unknown-unknown --manifest-path scripts/rust_engine/spatial_core/Cargo.toml
python scripts/setup_skill.py          # rebuilds musicgen_dsp_rs with the new bindings
python -m pytest tests/test_spatial_core.py
```
