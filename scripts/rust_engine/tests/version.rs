//! Stage 0 integration test: the crate version is stable and non-empty.

use musicgen_dsp_rs::version;

#[test]
fn version_reported() {
    assert_eq!(version(), env!("CARGO_PKG_VERSION"));
    assert!(version().starts_with("0."));
}
