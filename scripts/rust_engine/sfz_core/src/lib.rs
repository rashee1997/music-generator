//! sfz_core — the SFZ sampler of `scripts/sfz_py.py`, in Rust.
//!
//! `parse` reads a `.sfz` file (headers, inheritance, `#include`, `#define`, `default_path`) into typed regions,
//! `wav` decodes PCM/float WAV with its `smpl` loop, `voice` renders one region for one note, `render` plays a
//! whole track, and `blend` phase-aligns crossfaded layers. The pyo3 module (`musicgen_dsp_rs.sfz_render_track`)
//! and the browser preview (`wasm_preview`) both call it.

pub mod blend;
pub mod player;
pub mod dsp;
pub mod json;
pub mod parse;
pub mod render;
pub mod spec;
pub mod voice;
pub mod wav;
