//! The JSON reader of the model voice (`model_voice.rs`) is the shared one in `sfz_core::json` (this crate depends on
//! `sfz_core`): one dependency-free parser for the whole Rust engine, not one copy per crate.

pub use sfz_core::json::*;
