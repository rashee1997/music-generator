//! `spatial_core`: the spatial-audio DSP that the native engine and the browser preview share.
//!
//! Every module is plain Rust with no dependencies and no allocation on the per-block path, so it builds both
//! into `musicgen_dsp_rs` (the pyo3 extension) and into `wasm_preview` (the AudioWorklet engine). The
//! algorithms follow the published literature named in each module; the code is this project's own.
//!
//! | module     | what it does |
//! |------------|--------------|
//! | `fft`      | radix-2 complex FFT and a real FFT built on it (f32) |
//! | `sh`       | real spherical harmonics (ACN, N3D) and their rotation matrices |
//! | `conv`     | uniformly partitioned overlap-save convolution, many inputs to many outputs |
//! | `decor`    | seeded all-pass decorrelator with a transient ducker |
//! | `ambidyn`  | multiband dynamics for a whole sound field, detected on its omni channel |
//! | `dvf`      | near-field distance-variation filter from the rigid-sphere head model |
//! | `hrtf`     | direct-path HRTF rendering with triangle interpolation and fractional delay |
//! | `analysis` | steered-response power maps and intensity direction of arrival |
//!
//! Nothing here chooses a sound: every threshold, filter set, grid and seed comes from the caller.

#![allow(clippy::needless_range_loop)] // DSP loops index several buffers in step; iterators would hide that

pub mod ambidyn;
pub mod analysis;
pub mod biquad;
pub mod conv;
pub mod decor;
pub mod dvf;
pub mod fft;
pub mod graph;
pub mod hrtf;
pub mod sh;
