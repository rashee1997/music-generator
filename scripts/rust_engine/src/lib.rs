//! musicgen_dsp_rs — Rust kernels for the spatial/mixing DSP hot paths.
//!
//! Stage 2: pure kernels behind the Python shim (`spatial_hrtf/_rust_ops.py`).
//! Everything musical stays in Python: presets, gates, RNG, filter design,
//! magls, mastering. No kernel here decides anything.

use pyo3::prelude::*;

pub mod dynamics;
pub mod ear;
pub mod fast;
pub mod grid;
pub mod hoa;
pub mod humanize;
pub mod iir;
pub mod loudness;
pub mod mix_fx;
pub mod ola;
pub mod stats;
pub mod stream;
pub mod stretch;
pub mod waveguide;
pub mod voice;
pub mod vocal;
pub mod sfz;
pub mod sfz_track;
pub mod spatial;
pub mod modal;
pub mod room;
pub mod svf;
pub mod swell;
pub mod procedural;
pub mod coupled;
pub mod fxk;
pub mod qa;
pub mod mixcheck;
pub mod modulators;
#[cfg(feature = "clap")]
pub mod clap_host;

pub const VERSION: &str = "0.1.0";

/// Crate version string reported to Python.
pub fn version() -> &'static str {
    VERSION
}

#[pyfunction(name = "version")]
fn version_py() -> &'static str {
    VERSION
}

/// Rust kernels for musicgen (PyO3 extension module).
#[pymodule]
fn musicgen_dsp_rs(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(version_py, m)?)?;
    m.add_function(wrap_pyfunction!(ola::ola_add, m)?)?;
    m.add_function(wrap_pyfunction!(ola::ola_wsum, m)?)?;
    m.add_function(wrap_pyfunction!(ola::lagrange4, m)?)?;
    m.add_function(wrap_pyfunction!(ola::lagrange4_pos_f64, m)?)?;
    m.add_function(wrap_pyfunction!(iir::lr4_sos, m)?)?;
    m.add_function(wrap_pyfunction!(iir::allpass_1, m)?)?;
    m.add_function(wrap_pyfunction!(iir::allpass_cascade, m)?)?;
    m.add_function(wrap_pyfunction!(iir::bass_head_split, m)?)?;
    m.add_function(wrap_pyfunction!(iir::micro_itd_f64, m)?)?;
    m.add_function(wrap_pyfunction!(iir::phaser_allpass_f64, m)?)?;
    m.add_function(wrap_pyfunction!(iir::biquad_sweep_f64, m)?)?;
    m.add_function(wrap_pyfunction!(hoa::encode_block, m)?)?;
    m.add_function(wrap_pyfunction!(hoa::encode_moving_block, m)?)?;
    m.add_function(wrap_pyfunction!(hoa::encode_many_block, m)?)?;
    m.add_function(wrap_pyfunction!(hoa::tap_multiply, m)?)?;
    m.add_function(wrap_pyfunction!(hoa::binaural_block, m)?)?;
    m.add_function(wrap_pyfunction!(hoa::layout_add_f64, m)?)?;
    m.add_function(wrap_pyfunction!(stream::tap_convolve_chunk, m)?)?;
    m.add_function(wrap_pyfunction!(stream::stereo_convolve, m)?)?;
    m.add_function(wrap_pyfunction!(stream::late_encode_chunk, m)?)?;
    m.add_function(wrap_pyfunction!(stream::stft_place_f64, m)?)?;
    m.add_function(wrap_pyfunction!(stream::stft_gain_f64, m)?)?;
    m.add_function(wrap_pyfunction!(mix_fx::rbj_biquad_chain_f32, m)?)?;
    m.add_function(wrap_pyfunction!(mix_fx::stem_chain_f32, m)?)?;
    m.add_function(wrap_pyfunction!(mix_fx::reverb_bus_f32, m)?)?;
    m.add_function(wrap_pyfunction!(stats::window_energy, m)?)?;
    m.add_function(wrap_pyfunction!(stats::absolute_peak, m)?)?;
    m.add_function(wrap_pyfunction!(stats::envelope, m)?)?;
    m.add_function(wrap_pyfunction!(stats::telemetry_frames, m)?)?;
    m.add_function(wrap_pyfunction!(humanize::fractal_shape_f64, m)?)?;
    m.add_function(wrap_pyfunction!(humanize::smooth_conv_f64, m)?)?;
    m.add_function(wrap_pyfunction!(waveguide::kl_waveguide, m)?)?;
    m.add_function(wrap_pyfunction!(waveguide::wg_string_f64, m)?)?;
    m.add_function(wrap_pyfunction!(fast::encode_moving_many_block, m)?)?;
    m.add_function(wrap_pyfunction!(fast::late_tails_chunk, m)?)?;
    m.add_function(wrap_pyfunction!(fast::fir_centered_f32, m)?)?;
    m.add_function(wrap_pyfunction!(fast::bs1770_windows, m)?)?;
    m.add_function(wrap_pyfunction!(loudness::loudness_blocks, m)?)?;
    m.add_function(wrap_pyfunction!(fast::sh_real_n3d, m)?)?;
    m.add_function(wrap_pyfunction!(sfz::sfz_voice_f32, m)?)?;
    m.add_function(wrap_pyfunction!(sfz_track::sfz_render_track, m)?)?;
    m.add_function(wrap_pyfunction!(sfz_track::sfz_clear_cache, m)?)?;
    m.add_function(wrap_pyfunction!(modal::resonator_sum_f64, m)?)?;
    m.add_function(wrap_pyfunction!(modal::boxcar_same_f64, m)?)?;
    m.add_function(wrap_pyfunction!(room::room_raytrace_f64, m)?)?;
    m.add_function(wrap_pyfunction!(room::room_ism_f64, m)?)?;
    m.add_function(wrap_pyfunction!(svf::svf_mod_f64, m)?)?;
    m.add_function(wrap_pyfunction!(stretch::time_stretch_f32, m)?)?;
    m.add_function(wrap_pyfunction!(stretch::spectral_split_f32, m)?)?;
    m.add_function(wrap_pyfunction!(grid::grid_eval_f64, m)?)?;
    m.add_function(wrap_pyfunction!(swell::phase_align_blend_f32, m)?)?;
    m.add_function(wrap_pyfunction!(swell::spectral_bloom_f64, m)?)?;
    m.add_function(wrap_pyfunction!(ear::ear_cascade_f64, m)?)?;
    m.add_function(wrap_pyfunction!(ear::ear_hair_cell_f64, m)?)?;
    m.add_function(wrap_pyfunction!(qa::band_mean_square_f64, m)?)?;
    m.add_function(wrap_pyfunction!(qa::filtfilt_mean_square_f64, m)?)?;
    m.add_function(wrap_pyfunction!(dynamics::follow_rows_f64, m)?)?;
    m.add_function(wrap_pyfunction!(mixcheck::block_peak_f32, m)?)?;
    m.add_function(wrap_pyfunction!(mixcheck::block_peak_f64, m)?)?;
    m.add_function(wrap_pyfunction!(mixcheck::interp_centres_f64, m)?)?;
    m.add_function(wrap_pyfunction!(mixcheck::masked_attacks_f64, m)?)?;
    m.add_function(wrap_pyfunction!(mixcheck::stem_sum_residual_f64, m)?)?;
    m.add_function(wrap_pyfunction!(modulators::eval_envelope_follower_f64, m)?)?;
    m.add_function(wrap_pyfunction!(modulators::multiband_split_f32, m)?)?;
    m.add_function(wrap_pyfunction!(voice::voice_subtract_gain_f64, m)?)?;
    m.add_function(wrap_pyfunction!(voice::voice_late_gain_f64, m)?)?;
    m.add_function(wrap_pyfunction!(vocal::glottal_pulse_f64, m)?)?;
    procedural::register(m)?;
    coupled::register(m)?;
    fxk::register(m)?;
    spatial::register(m)?;
    m.add_class::<stream::BinauralStream>()?;
    m.add_class::<stream::GainedBinauralStream>()?;
    #[cfg(feature = "clap")]
    {
        m.add_function(wrap_pyfunction!(clap_host::clap_describe, m)?)?;
        m.add_function(wrap_pyfunction!(clap_host::clap_render, m)?)?;
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn version_is_nonempty() {
        assert!(!version().is_empty());
    }

    #[test]
    fn version_matches_cargo() {
        assert_eq!(version(), env!("CARGO_PKG_VERSION"));
    }
}
