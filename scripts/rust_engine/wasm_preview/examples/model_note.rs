//! One note of a modelled preset, for checking the browser engine against the Python render:
//! `cargo run --release --example model_note -- preset.json midi dur vel seed out.f32` writes left then right, float32.
use preview_dsp::{mjson::Json, model_voice};

fn main() {
    let a: Vec<String> = std::env::args().collect();
    let text = std::fs::read_to_string(&a[1]).expect("preset file");
    let p = model_voice::resolve_macros(&Json::parse(&text).expect("JSON"));
    let miss = model_voice::unported(&p);
    if !miss.is_empty() {
        eprintln!("not ported: {}", miss.join("; "));
        std::process::exit(2);
    }
    let num = |i: usize| a[i].parse::<f64>().unwrap();
    let (l, r) = model_voice::render_note(&p, num(2), num(3), num(4), num(5) as u64);
    let mut out = Vec::with_capacity(8 * l.len());
    for v in l.iter().chain(r.iter()) {
        out.extend_from_slice(&v.to_le_bytes());
    }
    std::fs::write(&a[6], out).expect("write");
}
