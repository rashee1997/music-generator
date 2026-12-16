//! The modelled instruments (`instrument/2`) rendered in the browser, one note at a time, for live play (ABI 13 + `model_*`).
//!
//! A port of the Python engine's note path, so a key in the designer or the piano roll sounds like the render:
//!   instrument_engine/render.py   render_note_v2, _voice_audio, _ramps, _gate, _stereo
//!   instrument_engine/excite.py   build_exciter (velocity laws, tau_at_hz), the vibrato (pitch and level, with its drift)
//!   instrument_engine/resonate.py build_stage, build_chain, ring_s
//!   instrument_engine/shaping.py  zone_gain, the DAHDSR amp and filter envelopes, the SVF, LFOs and the mod matrix, macros
//!   sound_model.py                excitation (impact, burst, noise, periodic, friction, blow), modal_bank, waveguide_course,
//!                                 reed_bore, formant (fixed and moving), bandpass (scipy's Butterworth), contact
//!   phys_core/coupled.py          contact_string, reed_bore, sweep_modes, sweep_formant, barrier
//!
//! What differs from a Python render: the random numbers (a different generator, the same distributions), so a noise
//! layer or a strike spread is the same kind of sound and not the same samples; coloured noise is shaped over a power-of-two
//! length. What is not ported (the preset is refused with a reason, and the page falls back to the engine's render):
//! `modal/1` and `spectral/1` presets, a voice `control` block, `body` and `bubble` stages, and a note's articulation
//! (staccato, pizzicato ...), glide, damping, takes and the mic array, which a single key press never carries.

use crate::mjson::Json;
use std::f64::consts::PI;

pub const SR: f64 = 44100.0;
const MAX_RING_S: f64 = 8.0;
const LOOP_GAIN_MAX: f64 = 0.99995;
const SOFT_ROLLOFF_SPAN: f64 = 2.0; // families.json dsp.soft_rolloff_span

// ------------------------------------------------------------------------------------------------ random numbers
pub struct Rng {
    s: u64,
    spare: Option<f64>,
}

impl Rng {
    pub fn new(parts: &[u64]) -> Self {
        let mut s = 0x9E37_79B9_7F4A_7C15u64;
        for &p in parts {
            s = splitmix(s ^ p.wrapping_mul(0xBF58_476D_1CE4_E5B9));
        }
        Rng { s, spare: None }
    }
    fn next_u64(&mut self) -> u64 {
        self.s = self.s.wrapping_add(0x9E37_79B9_7F4A_7C15);
        splitmix(self.s)
    }
    pub fn uniform(&mut self) -> f64 {
        (self.next_u64() >> 11) as f64 * (1.0 / (1u64 << 53) as f64)
    }
    pub fn range(&mut self, lo: f64, hi: f64) -> f64 {
        lo + (hi - lo) * self.uniform()
    }
    pub fn normal(&mut self) -> f64 {
        if let Some(z) = self.spare.take() {
            return z;
        }
        let u1 = self.uniform().max(1e-300);
        let u2 = self.uniform();
        let r = (-2.0 * u1.ln()).sqrt();
        self.spare = Some(r * (2.0 * PI * u2).sin());
        r * (2.0 * PI * u2).cos()
    }
    fn normals(&mut self, n: usize) -> Vec<f64> {
        (0..n).map(|_| self.normal()).collect()
    }
}

fn splitmix(mut z: u64) -> u64 {
    z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
    z ^ (z >> 31)
}

// ------------------------------------------------------------------------------------------------ complex numbers, FFT
#[derive(Clone, Copy, Debug)]
struct C {
    re: f64,
    im: f64,
}
impl C {
    fn new(re: f64, im: f64) -> C {
        C { re, im }
    }
    fn add(self, o: C) -> C {
        C::new(self.re + o.re, self.im + o.im)
    }
    fn sub(self, o: C) -> C {
        C::new(self.re - o.re, self.im - o.im)
    }
    fn mul(self, o: C) -> C {
        C::new(self.re * o.re - self.im * o.im, self.re * o.im + self.im * o.re)
    }
    fn scale(self, k: f64) -> C {
        C::new(self.re * k, self.im * k)
    }
    fn div(self, o: C) -> C {
        let d = o.re * o.re + o.im * o.im;
        C::new((self.re * o.re + self.im * o.im) / d, (self.im * o.re - self.re * o.im) / d)
    }
    fn abs(self) -> f64 {
        self.re.hypot(self.im)
    }
    fn arg(self) -> f64 {
        self.im.atan2(self.re)
    }
    fn sqrt(self) -> C {
        let r = self.abs().sqrt();
        let th = self.arg() * 0.5;
        C::new(r * th.cos(), r * th.sin())
    }
    fn expj(w: f64) -> C {
        C::new(w.cos(), w.sin())
    }
}

fn fft(a: &mut [C], inverse: bool) {
    let n = a.len();
    let mut j = 0;
    for i in 1..n {
        let mut bit = n >> 1;
        while j & bit != 0 {
            j ^= bit;
            bit >>= 1;
        }
        j |= bit;
        if i < j {
            a.swap(i, j);
        }
    }
    let mut len = 2;
    while len <= n {
        let ang = 2.0 * PI / len as f64 * if inverse { 1.0 } else { -1.0 };
        let wl = C::expj(ang);
        for s in (0..n).step_by(len) {
            let mut w = C::new(1.0, 0.0);
            for k in 0..len / 2 {
                let u = a[s + k];
                let v = a[s + k + len / 2].mul(w);
                a[s + k] = u.add(v);
                a[s + k + len / 2] = u.sub(v);
                w = w.mul(wl);
            }
        }
        len <<= 1;
    }
    if inverse {
        let k = 1.0 / n as f64;
        for x in a.iter_mut() {
            *x = x.scale(k);
        }
    }
}

/// Unit-variance noise of length `m` (a power of two) whose power falls as f^`slope` (slope 0 white, -1 pink, -2 brown).
fn shaped_noise(rng: &mut Rng, m: usize, power_slope: f64) -> Vec<f64> {
    let mut a: Vec<C> = (0..m).map(|_| C::new(rng.normal(), 0.0)).collect();
    fft(&mut a, false);
    let amp_exp = power_slope / 2.0;
    for k in 0..m {
        let kk = if k <= m / 2 { k } else { m - k };
        let f = (kk.max(1)) as f64 / m as f64;
        let g = f.powf(amp_exp);
        a[k] = a[k].scale(g);
    }
    fft(&mut a, true);
    let y: Vec<f64> = a.iter().map(|c| c.re).collect();
    let sd = std(&y);
    y.iter().map(|v| v / (sd + 1e-12)).collect()
}

fn std(y: &[f64]) -> f64 {
    if y.is_empty() {
        return 0.0;
    }
    let m = y.iter().sum::<f64>() / y.len() as f64;
    (y.iter().map(|v| (v - m) * (v - m)).sum::<f64>() / y.len() as f64).sqrt()
}

fn peak(y: &[f64]) -> f64 {
    y.iter().fold(0.0f64, |a, v| a.max(v.abs()))
}

fn colored_noise(rng: &mut Rng, n: usize, color: &str) -> Vec<f64> {
    if color == "white" || n < 16 {
        return rng.normals(n);
    }
    let m = n.next_power_of_two();
    let mut y = shaped_noise(rng, m, if color == "pink" { -1.0 } else { -2.0 });
    y.truncate(n);
    let sd = std(&y);
    y.iter().map(|v| v / (sd + 1e-12)).collect()
}

fn interp(x: f64, xp: &[f64], fp: &[f64]) -> f64 {
    if xp.is_empty() {
        return 0.0;
    }
    if x <= xp[0] {
        return fp[0];
    }
    if x >= xp[xp.len() - 1] {
        return fp[fp.len() - 1];
    }
    let mut lo = 0;
    let mut hi = xp.len() - 1;
    while hi - lo > 1 {
        let mid = (lo + hi) / 2;
        if xp[mid] <= x {
            lo = mid
        } else {
            hi = mid
        }
    }
    let w = (x - xp[lo]) / (xp[hi] - xp[lo]).max(1e-300);
    fp[lo] + w * (fp[hi] - fp[lo])
}

/// [[x, y], ...] sorted, as two arrays.
fn points(j: &Json) -> (Vec<f64>, Vec<f64>) {
    let mut pts: Vec<(f64, f64)> = j
        .as_arr()
        .iter()
        .filter_map(|p| {
            let a = p.as_arr();
            if a.len() >= 2 { Some((a[0].as_f64()?, a[1].as_f64()?)) } else { None }
        })
        .collect();
    pts.sort_by(|a, b| a.0.partial_cmp(&b.0).unwrap_or(core::cmp::Ordering::Equal));
    (pts.iter().map(|p| p.0).collect(), pts.iter().map(|p| p.1).collect())
}

// ------------------------------------------------------------------------------------------------ filters
/// lfilter(b, a, x) for a two-pole section with a[0] = 1.
fn biquad(x: &[f64], b: [f64; 3], a: [f64; 2], y: &mut [f64], gain: f64) {
    let (mut x1, mut x2, mut y1, mut y2) = (0.0, 0.0, 0.0, 0.0);
    for i in 0..x.len() {
        let v = b[0] * x[i] + b[1] * x1 + b[2] * x2 - a[0] * y1 - a[1] * y2;
        x2 = x1;
        x1 = x[i];
        y2 = y1;
        y1 = v;
        y[i] += gain * v;
    }
}

/// scipy.signal.butter(order, [lo, hi], 'band', fs=sr) run as sosfilt (phys_core.resonate.bandpass): the same poles, zeros
/// and gain, so the same response.
fn bandpass(x: &[f64], lo: f64, hi: f64, order: usize) -> Vec<f64> {
    let lo = lo.max(20.0);
    let hi = hi.min(SR / 2.0 - 100.0);
    if hi <= lo {
        return x.to_vec();
    }
    let n = order.max(1);
    let fs = 2.0;
    let w1 = 2.0 * fs * (PI * (2.0 * lo / SR) / fs).tan();
    let w2 = 2.0 * fs * (PI * (2.0 * hi / SR) / fs).tan();
    let bw = w2 - w1;
    let wo = (w1 * w2).sqrt();
    let mut poles = Vec::new();
    let mut m = -(n as i64) + 1;
    while m < n as i64 {
        let p = C::expj(PI * m as f64 / (2.0 * n as f64)).scale(-1.0);
        let plp = p.scale(bw / 2.0);
        let disc = plp.mul(plp).sub(C::new(wo * wo, 0.0)).sqrt();
        poles.push(plp.add(disc));
        poles.push(plp.sub(disc));
        m += 2;
    }
    let mut k = bw.powi(n as i32);
    let fs2 = 2.0 * fs;
    // bilinear: zeros at s = 0 go to z = 1 (n of them), the rest to z = -1 (n)
    let mut num = C::new(fs2.powi(n as i32), 0.0);
    let mut den = C::new(1.0, 0.0);
    let mut zp: Vec<C> = Vec::new();
    for p in &poles {
        den = den.mul(C::new(fs2, 0.0).sub(*p));
        zp.push(C::new(fs2, 0.0).add(*p).div(C::new(fs2, 0.0).sub(*p)));
    }
    k *= num.div(den).re;
    num = C::new(1.0, 0.0);
    let _ = num;
    // pair each pole with its conjugate: one biquad per pair, zeros (1 - z^-2)
    let mut used = vec![false; zp.len()];
    let mut y = x.to_vec();
    let mut first = true;
    for i in 0..zp.len() {
        if used[i] {
            continue;
        }
        used[i] = true;
        let mut jbest = None;
        let mut dbest = f64::MAX;
        for j in 0..zp.len() {
            if !used[j] {
                let d = (zp[j].re - zp[i].re).abs() + (zp[j].im + zp[i].im).abs();
                if d < dbest {
                    dbest = d;
                    jbest = Some(j);
                }
            }
        }
        let (a1, a2) = match jbest {
            Some(j) => {
                used[j] = true;
                (-(zp[i].re + zp[j].re), zp[i].mul(zp[j]).re)
            }
            None => (-zp[i].re, 0.0),
        };
        let g = if first { k } else { 1.0 };
        first = false;
        let mut out = vec![0.0; y.len()];
        biquad(&y, [g, 0.0, -g], [a1, a2], &mut out, 1.0);
        y = out;
    }
    y
}

// ------------------------------------------------------------------------------------------------ preset reading
fn note_hz(midi: f64) -> f64 {
    440.0 * 2f64.powf((midi - 69.0) / 12.0)
}

fn s<'a>(j: &'a Json, k: &str, d: &'a str) -> &'a str {
    j.get(k).as_str().unwrap_or(d)
}

/// sound_model.EXCITE / RESONATOR defaults, then the preset's own keys (excite._defaults, resonate._defaults).
fn with_defaults(spec: &Json, table: &[(&str, Json)]) -> Json {
    let mut out = Json::Obj(vec![("kind".into(), spec.get("kind").clone())]);
    for (k, v) in table {
        out.set(k, v.clone());
    }
    if let Json::Obj(kv) = spec {
        for (k, v) in kv {
            if k != "kind" {
                out.set(k, v.clone());
            }
        }
    }
    out
}

fn n(x: f64) -> Json {
    Json::Num(x)
}
fn st(x: &str) -> Json {
    Json::Str(x.into())
}

fn excite_defaults(kind: &str) -> Vec<(&'static str, Json)> {
    match kind {
        "impact" => vec![("tau", n(0.002))],
        "noise" => vec![("color", st("white")), ("band", Json::Null), ("attack", n(0.0)), ("tau", Json::Null), ("hold", n(0.0))],
        "friction" => vec![("beta", n(-1.5)), ("speed", n(1.0)), ("speed_curve", Json::Null), ("amp_exp", n(1.0)), ("slip_hz", n(0.0)), ("slip_depth", n(0.0))],
        "periodic" => vec![("f0", n(100.0)), ("glide", Json::Null), ("jitter", n(0.0)), ("harmonics", n(12.0)), ("attack", n(0.0)), ("tau", Json::Null), ("hold", n(0.0)), ("am_hz", n(0.0)), ("am_depth", n(1.0)), ("noise_mix", n(0.0))],
        "burst" => vec![("tau", n(0.01)), ("color", st("white"))],
        "blow" => vec![("pressure", n(0.64)), ("attack", n(0.03)), ("tau", Json::Null), ("hold", n(0.0)), ("noise_mix", n(0.03)), ("vel_pressure", n(0.05))],
        _ => vec![],
    }
}

fn resonator_defaults(kind: &str) -> Vec<(&'static str, Json)> {
    match kind {
        "modal" => vec![("law", st("string")), ("f1", n(440.0)), ("n", n(8.0)), ("t60", n(0.5)), ("damp_exp", n(0.5)), ("gain_exp", n(1.0)), ("exponent", n(1.0)), ("ratios", Json::Null), ("strike_spread", n(0.0)), ("pitch_droop_cents", n(0.0)), ("droop_tau", n(0.08)), ("droop_vel_floor", n(0.0))],
        "bandpass" => vec![("band", Json::Arr(vec![n(300.0), n(3000.0)])), ("order", n(2.0))],
        "formant" => vec![("formants", Json::Null), ("move", Json::Null)],
        "waveguide" => vec![("f1", n(440.0)), ("t60", n(2.4)), ("decay_scale", n(1.0)), ("strings", n(3.0)), ("detune_cents", n(1.6)), ("detune_drift_cents", n(0.3)), ("strike_ratio", n(0.125)), ("strike_jitter", n(0.06)), ("stiffness", n(-0.16)), ("pitch_droop_cents", n(7.5)), ("droop_tau", n(0.045)), ("droop_vel_floor", n(0.55)), ("roll_min_ms", n(0.25)), ("roll_max_ms", n(0.85)), ("bright_floor", n(0.14)), ("bright_span", n(0.34)), ("bright_exp", n(1.2)), ("contact", n(0.0)), ("contact_offset", n(0.0)), ("contact_env_s", n(0.02)), ("contact_at_hz", Json::Null)],
        "reed_bore" => vec![("f1", n(440.0)), ("bore", st("conical")), ("reed_offset", n(0.7)), ("reed_slope", n(-0.3)), ("loss", n(0.9)), ("bright", n(0.35)), ("position", n(0.2)), ("tune_cents", n(0.0)), ("bright_harmonics", Json::Null)],
        "contact" => vec![("threshold", n(0.5)), ("restitution", n(0.6)), ("env_s", n(0.02)), ("mix", n(1.0))],
        _ => vec![],
    }
}

/// What this preset asks for that the browser engine does not do: empty when every key press can be rendered here.
pub fn unported(p: &Json) -> Vec<String> {
    let mut out = Vec::new();
    let eng = s(p, "engine", "");
    if eng != "instrument/2" {
        out.push(format!("engine {eng} (only instrument/2 is ported)"));
        return out;
    }
    let mut voices: Vec<&Json> = p.get("voices").as_arr().iter().collect();
    for reg in p.get("registers").as_arr() {
        if let Json::Obj(kv) = reg.get("voices") {
            voices.extend(kv.iter().map(|(_, v)| v));
        }
    }
    for v in voices {
        let name = s(v, "name", "voice");
        if v.get("control").truthy() {
            out.push(format!("{name}: a control block"));
        }
        let ek = s(v.get("excite"), "kind", "");
        if v.has("excite") && !matches!(ek, "impact" | "burst" | "noise" | "periodic" | "friction" | "blow") {
            out.push(format!("{name}: exciter {ek}"));
        }
        let stages: Vec<&Json> = if let Json::Arr(a) = v.get("resonators") { a.iter().collect() } else if v.has("resonator") { vec![v.get("resonator")] } else { vec![] };
        for rs in stages {
            let k = s(rs, "kind", "");
            if !matches!(k, "" | "none" | "modal" | "bandpass" | "formant" | "waveguide" | "reed_bore" | "contact") {
                out.push(format!("{name}: a {k} stage"));
            }
        }
        if let Json::Arr(m) = v.get("mods") {
            if m.iter().any(|x| s(x, "source", "") == "expression") {
                out.push(format!("{name}: the expression mod source"));
            }
        }
    }
    out
}

/// shaping.resolve_macros: each macro's value (0..1) sets its targets between min and max.
pub fn resolve_macros(p: &Json) -> Json {
    let ms = p.get("macros").as_arr().to_vec();
    if ms.is_empty() {
        return p.clone();
    }
    let mut out = p.clone();
    for m in &ms {
        let x = match m.get("value").as_f64() {
            Some(v) => v.clamp(0.0, 1.0),
            None => continue,
        };
        for t in m.get("targets").as_arr() {
            let (path, lo, hi) = match (t.get("path").as_str(), t.get("min").as_f64(), t.get("max").as_f64()) {
                (Some(a), Some(b), Some(c)) => (a, b, c),
                _ => continue,
            };
            let parts: Vec<&str> = path.split('.').collect();
            set_path(&mut out, &parts, n(lo + (hi - lo) * x));
        }
    }
    out
}

fn set_path(cur: &mut Json, parts: &[&str], val: Json) -> bool {
    if parts.is_empty() {
        return false;
    }
    let last = parts.len() == 1;
    match cur {
        Json::Arr(a) => {
            let len = a.len() as i64;
            let idx = if let Ok(i) = parts[0].parse::<i64>() {
                if i < -len || i >= len { return false; }
                ((i + len) % len.max(1)) as usize
            } else {
                match a.iter().position(|x| x.get("name").as_str() == Some(parts[0])) {
                    Some(i) => i,
                    None => return false,
                }
            };
            if last { a[idx] = val; true } else { set_path(&mut a[idx], &parts[1..], val) }
        }
        Json::Obj(_) => {
            if last {
                cur.set(parts[0], val);
                return true;
            }
            if !cur.has(parts[0]) {
                cur.set(parts[0], Json::Obj(vec![]));
            }
            if let Json::Obj(kv) = cur {
                for (k, v) in kv.iter_mut() {
                    if k == parts[0] {
                        return set_path(v, &parts[1..], val);
                    }
                }
            }
            false
        }
        _ => false,
    }
}

fn is_sustained(p: &Json) -> bool {
    if p.has("sustain") {
        return p.get("sustain").truthy();
    }
    p.get("voices").as_arr().iter().any(|v| s(v.get("events"), "kind", "") == "continuous")
}

fn voices_for(p: &Json, midi: f64) -> Vec<Json> {
    let mut voices: Vec<Json> = p.get("voices").as_arr().to_vec();
    for reg in p.get("registers").as_arr() {
        if !(reg.num("from", f64::MIN) <= midi && midi <= reg.num("to", f64::MAX)) {
            continue;
        }
        if let Json::Obj(kv) = reg.get("voices") {
            for (name, patch) in kv {
                for v in voices.iter_mut() {
                    if v.get("name").as_str() == Some(name.as_str()) {
                        *v = v.merged(patch);
                    }
                }
            }
        }
    }
    voices
}

fn release_s(p: &Json) -> f64 {
    let mut rel: f64 = 0.0;
    for v in p.get("voices").as_arr() {
        if let Json::Obj(_) = v.get("amp") {
            rel = rel.max(v.get("amp").num("release", 0.2));
        }
    }
    rel
}

const SHAPING_KEYS: [&str; 12] = ["keys", "key_fade", "vels", "vel_fade", "exprs", "expr_fade", "pan", "tune_cents", "amp", "filter", "lfos", "mods"];

fn shaping_active(v: &Json) -> bool {
    SHAPING_KEYS.iter().any(|k| v.has(k))
}

// ------------------------------------------------------------------------------------------------ exciter
/// excite.build_exciter: the exciter for this note, and the pitch multiplier for a periodic source with a numeric f0.
fn build_exciter(ex: &Json, vel_spec: &Json, f_note: f64, vel: f64) -> (Json, f64) {
    let v = (vel / 127.0).clamp(0.0, 1.0);
    let kind = s(ex, "kind", "").to_string();
    let mut e = with_defaults(ex, &excite_defaults(&kind));
    let mut pitch_scale = 1.0;
    if kind == "periodic" {
        let r = e.get("f0").clone();
        if r.as_str() == Some("note") || r.is_null() {
            e.set("f0", n(f_note));
        } else {
            pitch_scale = f_note / r.as_f64().unwrap_or(f_note);
        }
        if e.get("am_hz").as_str() == Some("note") {
            e.set("am_hz", n(f_note));
        }
        let b = vel_spec.num("brightness", 0.0);
        if b != 0.0 {
            let h = e.num("harmonics", 12.0);
            e.set("harmonics", n((h * (1.0 - b * (1.0 - v))).round().max(1.0)));
            let ro = e.num("rolloff", 1.0) * (1.0 + SOFT_ROLLOFF_SPAN * b * (1.0 - v));
            e.set("rolloff", n(ro));
        }
    }
    if kind == "impact" {
        if let Some(r) = e.get("tau_at_hz").as_f64() {
            if r != 0.0 {
                let t = e.num("tau", 0.002) * (r / f_note.max(1e-6)).min(1.0);
                e.set("tau", n(t));
            }
        }
        let sh = vel_spec.num("tau_shorten", 0.0);
        if sh != 0.0 {
            let t = e.num("tau", 0.002) * (1.0 - sh * v);
            e.set("tau", n(t));
        }
    }
    if kind == "blow" {
        let pr = e.num("pressure", 0.64) * (1.0 - e.num("vel_pressure", 0.35) * (1.0 - v));
        e.set("pressure", n(pr));
    }
    if kind == "friction" && e.get("slip_hz").as_str() == Some("note") {
        e.set("slip_hz", n(f_note));
    }
    (e, pitch_scale)
}

fn ou_walk(rng: &mut Rng, n: usize, step: f64, tau: f64) -> Vec<f64> {
    let a = (-step / tau.max(step)).exp();
    let sc = (1.0 - a * a).sqrt();
    let mut w = vec![0.0; n];
    for i in 0..n {
        let z = rng.normal();
        w[i] = if i == 0 { z } else { a * w[i - 1] + sc * z };
    }
    w.iter().map(|x| x.clamp(-2.5, 2.5)).collect()
}

/// excite._tracks: (t, ramp, phase, depth) on a 10 ms grid.
fn vib_tracks(vib: &Json, sec: f64, rng: &mut Rng) -> (Vec<f64>, Vec<f64>, Vec<f64>, Vec<f64>) {
    let sec = sec.max(1e-3);
    let hz = vib.num("hz", 5.5);
    let cents = vib.num("cents", 0.0);
    let delay = vib.num("delay_s", 0.0);
    let ease = vib.num("ease_s", 0.0).max(1e-3);
    let step = 0.01;
    let m = ((sec / step).ceil() as usize).max(1);
    let t: Vec<f64> = (0..m).map(|i| i as f64 * step).collect();
    let ramp: Vec<f64> = t.iter().map(|&x| ((x - delay) / ease).clamp(0.0, 1.0)).collect();
    let rj = vib.num("rate_jitter", 0.0);
    let dj = vib.num("depth_jitter", 0.0);
    let (phase, depth) = if rj != 0.0 || dj != 0.0 {
        let tau = vib.num("jitter_s", 0.6);
        let wr = ou_walk(rng, m, step, tau);
        let wd = ou_walk(rng, m, step, tau);
        let mut acc = 0.0;
        let mut ph = vec![0.0; m];
        let mut dp = vec![0.0; m];
        for i in 0..m {
            let rate = hz * (1.0 + rj * wr[i]);
            dp[i] = (cents * (1.0 + dj * wd[i])).max(0.0);
            if t[i] >= delay {
                acc += 2.0 * PI * rate * step;
            }
            ph[i] = acc;
        }
        (ph, dp)
    } else {
        (t.iter().map(|&x| 2.0 * PI * hz * (x - delay).max(0.0)).collect(), vec![cents; m])
    };
    (t, ramp, phase, depth)
}

fn vib_pitch(vib: &Json, sec: f64, n: usize, rng: &mut Rng) -> Vec<f64> {
    let (t, ramp, ph, dp) = vib_tracks(vib, sec, rng);
    let mult: Vec<f64> = (0..t.len()).map(|i| 2f64.powf(dp[i] / 1200.0 * ramp[i] * ph[i].sin())).collect();
    (0..n).map(|i| interp(i as f64 / SR, &t, &mult)).collect()
}

fn vib_gain(vib: &Json, sec: f64, n: usize, rng: &mut Rng) -> Vec<f64> {
    let am = vib.num("am_db", 0.0);
    if am == 0.0 {
        return vec![1.0; n];
    }
    let (t, ramp, ph, _) = vib_tracks(vib, sec, rng);
    let db: Vec<f64> = (0..t.len()).map(|i| am * ramp[i] * ph[i].sin()).collect();
    (0..n).map(|i| 10f64.powf(interp(i as f64 / SR, &t, &db) / 20.0)).collect()
}

fn envelope(n: usize, attack: f64, tau: Option<f64>, hold: f64) -> Vec<f64> {
    (0..n)
        .map(|i| {
            let t = i as f64 / SR;
            let mut e = 1.0;
            if attack > 0.0 {
                e *= (t / attack).clamp(0.0, 1.0);
            }
            if let Some(tau) = tau {
                if tau != 0.0 && t >= hold {
                    e *= (-(t - hold) / tau).exp();
                }
            }
            e
        })
        .collect()
}

fn opt(j: &Json) -> Option<f64> {
    j.as_f64().filter(|v| *v != 0.0)
}

fn boxcar_same(x: &[f64], k: usize) -> Vec<f64> {
    // np.convolve(x, ones(k)/k, 'same')
    let n = x.len();
    let mut pre = vec![0.0; n + 1];
    for i in 0..n {
        pre[i + 1] = pre[i] + x[i];
    }
    let off = (k - 1) / 2;
    (0..n)
        .map(|i| {
            let hi = (i + off + 1).min(n) as i64;
            let lo = (i as i64 + off as i64 + 1 - k as i64).max(0);
            (pre[hi as usize] - pre[lo as usize]) / k as f64
        })
        .collect()
}

/// sound_model.excitation for `n` samples; `pitch` per sample.
fn excitation(e: &Json, n: usize, rng: &mut Rng, pitch: &[f64]) -> Vec<f64> {
    match s(e, "kind", "") {
        "impact" => {
            let tau = e.num("tau", 0.002).max(1e-6);
            let need = ((tau * 6.0 * SR).round() as usize).max(2);
            let m = need.min(n.max(2));
            let pulse: Vec<f64> = (0..m).map(|i| {
                let t = i as f64 / SR;
                (t / tau) * (1.0 - t / tau).exp()
            }).collect();
            let sum = pulse.iter().sum::<f64>().max(1e-12);
            let mut out = vec![0.0; n.max(m)];
            for i in 0..m {
                out[i] = pulse[i] / sum;
            }
            out.truncate(n.max(1));
            out
        }
        "burst" => {
            let tau = e.num("tau", 0.01);
            let x: Vec<f64> = colored_noise(rng, n, s(e, "color", "white")).iter().enumerate().map(|(i, v)| v * (-(i as f64) / SR / tau).exp()).collect();
            let pk = peak(&x) + 1e-12;
            x.iter().map(|v| v / pk * 0.2).collect()
        }
        "noise" => {
            let mut x = colored_noise(rng, n, s(e, "color", "white"));
            let band = e.get("band").as_arr();
            if band.len() == 2 {
                x = bandpass(&x, band[0].as_f64().unwrap_or(20.0), band[1].as_f64().unwrap_or(20000.0), 2);
            }
            let env = envelope(n, e.num("attack", 0.0), opt(e.get("tau")), e.num("hold", 0.0));
            x.iter().zip(env).map(|(a, b)| a * b).collect()
        }
        "periodic" => {
            let f0 = e.num("f0", 100.0);
            let glide = e.get("glide").as_arr();
            let mut f: Vec<f64> = if glide.len() == 2 {
                let (g0, g1) = (glide[0].as_f64().unwrap_or(f0), glide[1].as_f64().unwrap_or(f0));
                (0..n).map(|i| g0 * (g1 / g0).powf(i as f64 / (n.max(2) - 1) as f64) * pitch[i]).collect()
            } else {
                (0..n).map(|i| f0 * pitch[i]).collect()
            };
            let jit = e.num("jitter", 0.0);
            if jit != 0.0 {
                let j = boxcar_same(&rng.normals(n), ((SR as usize) / 200).max(1));
                for i in 0..n {
                    f[i] *= 1.0 + jit * j[i];
                }
            }
            let fmax = f.iter().cloned().fold(1.0f64, f64::max);
            let nh = (e.num("harmonics", 12.0) as usize).min(((SR / 2.0 - 200.0) / fmax).max(1.0) as usize).max(1);
            let ro = e.num("rolloff", 1.0);
            let amps: Vec<f64> = (1..=nh).map(|h| 1.0 / (h as f64).powf(ro)).collect();
            let mut ph = 0.0;
            let mut x = vec![0.0; n];
            for i in 0..n {
                ph += 2.0 * PI * f[i] / SR;
                // sum of sin(h ph) by the Chebyshev recursion: one sin and cos a sample
                let (s1, c1) = ph.sin_cos();
                let (mut sp, mut sc) = (0.0, 1.0);
                let (mut sn, mut cn) = (s1, c1);
                let mut acc = 0.0;
                for a in &amps {
                    acc += a * sn;
                    let ns = sn * c1 + cn * s1;
                    let nc = cn * c1 - sn * s1;
                    sp = sn;
                    sc = cn;
                    sn = ns;
                    cn = nc;
                }
                let _ = (sp, sc);
                x[i] = acc;
            }
            let sd = std(&x) + 1e-12;
            for v in x.iter_mut() {
                *v /= sd;
            }
            let nm = e.num("noise_mix", 0.0);
            if nm > 0.0 {
                for v in x.iter_mut() {
                    *v = (1.0 - nm) * *v + nm * rng.normal();
                }
            }
            let am = e.num("am_hz", 0.0);
            if am > 0.0 {
                let d = e.num("am_depth", 1.0);
                for (i, v) in x.iter_mut().enumerate() {
                    let g = 0.5 * (1.0 + (2.0 * PI * am * i as f64 / SR - PI / 2.0).sin());
                    *v *= (1.0 - d) + d * g * g;
                }
            }
            let env = envelope(n, e.num("attack", 0.0), opt(e.get("tau")), e.num("hold", 0.0));
            x.iter().zip(env).map(|(a, b)| a * b).collect()
        }
        "friction" => {
            let beta = e.num("beta", -1.5);
            let l = (2 * n).max(SR as usize).next_power_of_two();
            let prof = shaped_noise(rng, l, beta);
            let (cx, cy) = points(e.get("speed_curve"));
            let sp = e.num("speed", 1.0);
            let amp_exp = e.num("amp_exp", 1.0);
            let slip_hz = e.num("slip_hz", 0.0);
            let slip_d = e.num("slip_depth", 0.0);
            let mut pos = 0.0;
            let mut x = vec![0.0; n];
            for i in 0..n {
                let t = i as f64 / SR;
                let v = (if cx.is_empty() { sp } else { interp(t, &cx, &cy) }).clamp(0.0, 8.0);
                pos += v;
                let p = pos % l as f64;
                let i0 = p.floor() as usize % l;
                let fr = p - p.floor();
                let a = prof[i0];
                let b = if i0 + 1 < l { prof[i0 + 1] } else { prof[l - 1] };
                let mut y = (a + fr * (b - a)) * v.max(0.0).powf(amp_exp);
                if slip_hz > 0.0 && slip_d > 0.0 {
                    y *= 1.0 - slip_d * ((t * slip_hz) % 1.0);
                }
                x[i] = y;
            }
            x
        }
        "blow" => {
            let pr = e.num("pressure", 0.64);
            let nm = e.num("noise_mix", 0.03);
            let turb = if nm > 0.0 { bandpass(&rng.normals(n), 200.0, 6000.0, 2) } else { vec![0.0; n] };
            let env = envelope(n, e.num("attack", 0.03), opt(e.get("tau")), e.num("hold", 0.0));
            (0..n).map(|i| pr * (1.0 + nm * turb[i]) * env[i]).collect()
        }
        _ => vec![0.0; n],
    }
}

// ------------------------------------------------------------------------------------------------ resonators
fn build_stage(stage: &Json, f_note: f64) -> Json {
    let kind = s(stage, "kind", "none").to_string();
    let mut rs = with_defaults(stage, &resonator_defaults(&kind));
    let note_or = |rs: &Json| -> f64 {
        match rs.get("f1") {
            Json::Str(x) if x == "note" => f_note,
            Json::Null => f_note,
            j => j.as_f64().unwrap_or(f_note),
        }
    };
    match kind.as_str() {
        "waveguide" => {
            let f1 = note_or(&rs);
            rs.set("f1", n(f1));
            if let Some(r) = opt(rs.get("t60_at_hz")) {
                let t = rs.num("t60", 2.4) * (r / f1.max(1e-6));
                rs.set("t60", n(t));
            }
            let t = rs.num("t60", 2.4).min(MAX_RING_S);
            rs.set("t60", n(t));
        }
        "reed_bore" => {
            let f1 = note_or(&rs);
            rs.set("f1", n(f1));
        }
        "modal" => {
            let f1 = if rs.get("f1").as_str() == Some("note") { f_note } else { rs.num("f1", 440.0) };
            rs.set("f1", n(f1));
            if let Some(r) = opt(rs.get("t60_at_hz")) {
                let t = rs.num("t60", 0.5) * (r / f1.max(1e-6));
                rs.set("t60", n(t));
            }
            let ratios = rs.get("ratios").as_arr().len();
            if ratios > 0 {
                rs.set("n", n(ratios as f64));
                if !stage.has("law") {
                    rs.set("law", st("custom"));
                }
            } else if s(&rs, "law", "custom") == "custom" {
                rs.set("law", st("string"));
            }
            if rs.num("n", 0.0) == 0.0 {
                rs.set("n", n(8.0));
            }
        }
        _ => {}
    }
    rs
}

fn build_chain(voice: &Json, f_note: f64) -> Vec<Json> {
    let stages: Vec<Json> = match voice.get("resonators") {
        Json::Arr(a) => a.clone(),
        _ => {
            let r = voice.get("resonator");
            vec![if r.truthy() { r.clone() } else { Json::Obj(vec![("kind".into(), st("none"))]) }]
        }
    };
    stages.iter().map(|x| build_stage(x, f_note)).collect()
}

fn chain_ring(chain: &[Json], voice: &Json) -> f64 {
    let mut ring: f64 = 0.0;
    for rs in chain {
        match s(rs, "kind", "") {
            "modal" => ring = ring.max(rs.num("t60", 0.3) * 1.6),
            "waveguide" => ring = ring.max(rs.num("t60", 2.4) * rs.num("decay_scale", 1.0) * 1.6),
            "reed_bore" => ring = ring.max(0.15),
            _ => {}
        }
    }
    if let Some(r) = voice.get("ring_s").as_f64() {
        ring = ring.max(r);
    }
    ring.max(0.15).min(12.0)
}

fn mode_ratios(rs: &Json) -> Vec<f64> {
    let n = rs.num("n", 8.0) as usize;
    let given: Vec<f64> = rs.get("ratios").as_arr().iter().filter_map(|x| x.as_f64()).collect();
    if !given.is_empty() {
        if given.len() >= n {
            return given[..n].to_vec();
        }
        let last = *given.last().unwrap();
        let mut r = given.clone();
        for k in 1..=(n - given.len()) {
            r.push(last * (1.0 + k as f64 * 0.5));
        }
        return r;
    }
    match s(rs, "law", "string") {
        "tube_closed" => (0..n).map(|k| (2 * k + 1) as f64).collect(),
        "bar" => {
            let first = [1.0, 2.757, 5.404, 8.933, 13.34];
            (0..n).map(|k| if k < first.len() { first[k] } else { ((2.0 * (k as f64 + 1.0) + 1.0) / 3.0).powi(2) }).collect()
        }
        "membrane" => {
            let first = [1.0, 1.594, 2.136, 2.296, 2.653, 2.918];
            (0..n).map(|k| if k < first.len() { first[k] } else { 2.918 + 0.35 * (k as f64 - 5.0) }).collect()
        }
        "power" => {
            let e = rs.num("exponent", 1.0);
            (1..=n).map(|k| (k as f64).powf(e)).collect()
        }
        _ => (1..=n).map(|k| k as f64).collect(),
    }
}

fn modal_bank(x: &[f64], rs: &Json, rng: &mut Rng, vel_norm: f64) -> Vec<f64> {
    let f1 = rs.num("f1", 440.0);
    let mut ratios = mode_ratios(rs);
    ratios.retain(|r| f1 * r < SR / 2.0 - 200.0);
    let len = x.len();
    if ratios.is_empty() {
        return vec![0.0; len];
    }
    let t60 = rs.num("t60", 0.5);
    let damp_exp = rs.num("damp_exp", 0.5);
    let gain_exp = rs.num("gain_exp", 1.0);
    let spread = rs.num("strike_spread", 0.0);
    let d: Vec<f64> = ratios.iter().map(|r| 6.907755 / (t60 * r.powf(-damp_exp)).max(0.002)).collect();
    let mut g: Vec<f64> = ratios.iter().map(|r| r.powf(-gain_exp)).collect();
    if spread > 0.0 {
        for v in g.iter_mut() {
            *v *= (rng.normal() * spread).exp();
        }
    }
    let gm = g.iter().cloned().fold(0.0, f64::max) + 1e-12;
    for v in g.iter_mut() {
        *v /= gm;
    }
    let mut y = vec![0.0; len];
    let droop = rs.num("pitch_droop_cents", 0.0);
    if droop != 0.0 {
        let floor = rs.num("droop_vel_floor", 0.0);
        let v = vel_norm.clamp(0.0, 1.0);
        let cents = droop * ((v - floor).max(0.0) / (1.0 - floor).max(1e-6)).powi(2);
        let dtau = rs.num("droop_tau", 0.08);
        let mult: Vec<f64> = (0..len).map(|i| 2f64.powf(cents * (-(i as f64) / SR / dtau).exp() / 1200.0)).collect();
        for k in 0..ratios.len() {
            let r = (-d[k] / SR).exp();
            let fk = f1 * ratios[k];
            let (mut zr, mut zi) = (0.0, 0.0);
            for i in 0..len {
                let th = (2.0 * PI * fk * mult[i] / SR).min(PI * 0.98);
                let (sn, c) = th.sin_cos();
                let nr = r * (c * zr - sn * zi) + x[i];
                let ni = r * (sn * zr + c * zi);
                zr = nr;
                zi = ni;
                y[i] += g[k] * zi;
            }
        }
        return y;
    }
    for k in 0..ratios.len() {
        let r = (-d[k] / SR).exp();
        let th = 2.0 * PI * f1 * ratios[k] / SR;
        biquad(x, [0.0, r * th.sin(), 0.0], [-2.0 * r * th.cos(), r * r], &mut y, g[k]);
    }
    y
}

fn phase_delay(num: [f64; 2], den: [f64; 2], w: f64) -> f64 {
    let z = C::expj(-w);
    let h = C::new(num[0], 0.0).add(z.scale(num[1])).div(C::new(den[0], 0.0).add(z.scale(den[1])));
    -h.arg() / w
}

fn loop_budget(f0: f64, stiffness: f64, brightness: f64, t60: f64) -> (f64, f64) {
    let w0 = 2.0 * PI * f0 / SR;
    let comp = phase_delay([brightness, 0.0], [1.0, -(1.0 - brightness)], w0) + phase_delay([stiffness, 1.0], [1.0, stiffness], w0);
    let z = C::expj(-w0);
    let lp = C::new(brightness, 0.0).div(C::new(1.0, 0.0).sub(z.scale(1.0 - brightness))).abs();
    let want = 10f64.powf(-3.0 / (t60.max(1e-3) * f0));
    (comp, (want / lp.max(1e-6)).min(LOOP_GAIN_MAX))
}

fn open_loss(f0: f64, brightness: f64, t60: f64) -> f64 {
    let want = 10f64.powf(-3.0 / (t60.max(1e-3) * f0));
    let c = (2.0 * PI * f0 / SR).cos();
    let mag = |bb: f64| {
        let a = 1.0 - bb;
        bb / (1.0 - 2.0 * a * c + a * a).max(1e-18).sqrt()
    };
    if want / mag(brightness).max(1e-6) <= LOOP_GAIN_MAX {
        return brightness;
    }
    let (mut lo, mut hi) = (brightness, 0.999);
    for _ in 0..40 {
        let mid = 0.5 * (lo + hi);
        if want / mag(mid) <= LOOP_GAIN_MAX { hi = mid } else { lo = mid }
    }
    hi
}

/// sound_model._waveguide_string_jit, and phys_core.coupled.contact_string when `contact` > 0.
#[allow(clippy::too_many_arguments)]
fn wg_string(x: &[f64], f0: f64, comp: f64, stiff: f64, bright: f64, lg: f64, droop: f64, dtau: f64, contact: f64, offset: f64, env_s: f64, n_out: usize) -> Vec<f64> {
    let mut out = vec![0.0; n_out];
    let nbuf = (SR / f0.max(1.0)) as usize + 16;
    let mut buf = vec![0.0; nbuf];
    let mut wp = 0usize;
    let ln2_1200 = 0.577_622_650_466_621_1e-3;
    let (mut thx, mut thy, mut dsx, mut dsy, mut lpy) = (0.0, 0.0, 0.0, 0.0, 0.0);
    let mut env = 1e-9;
    let rel = (-1.0 / (env_s.max(1e-4) * SR)).exp();
    let rd = |wp: usize, k: usize| (wp + nbuf * 4 - (k % nbuf)) % nbuf;
    for i in 0..n_out {
        let t = i as f64 / SR;
        let cents = if droop != 0.0 { droop * (-t / dtau).exp() } else { 0.0 };
        let f = f0 * (cents * ln2_1200).exp();
        let base = SR / f - comp;
        let mut dt = base;
        if contact > 0.0 {
            let u_prev: f64 = buf[rd(wp, (base - 0.5).max(0.0) as usize)];
            let a = u_prev.abs();
            env = if a > env { a } else { env * rel };
            let c = (u_prev / (env + 1e-12) - offset).clamp(0.0, 1.0);
            dt = base * (1.0 - contact * c);
        }
        dt = dt.max(1.6).min(nbuf as f64 - 3.0);
        let ni = (dt - 0.5) as usize;
        let d = dt - ni as f64;
        let cc = (1.0 - d) / (1.0 + d);
        let u = buf[rd(wp, ni)];
        let v = cc * u + thx - cc * thy;
        thx = u;
        thy = v;
        let w = stiff * v + dsx - stiff * dsy;
        dsx = v;
        dsy = w;
        lpy = bright * w + (1.0 - bright) * lpy;
        let sv = (if i < x.len() { x[i] } else { 0.0 }) + lg * lpy;
        buf[wp] = sv;
        wp = (wp + 1) % nbuf;
        out[i] = sv;
    }
    out
}

fn waveguide_course(x: &[f64], rs: &Json, rng: &mut Rng, vel_norm: f64) -> Vec<f64> {
    let len = x.len();
    let f1 = rs.num("f1", 440.0);
    if len == 0 || f1 <= 0.0 || f1 >= SR / 4.0 {
        return vec![0.0; len];
    }
    let v = vel_norm.clamp(0.0, 1.0);
    let ns = (rs.num("strings", 3.0) as usize).max(1);
    let bright = (rs.num("bright_floor", 0.14) + rs.num("bright_span", 0.34) * v.powf(rs.num("bright_exp", 1.2))).clamp(0.05, 0.65);
    let stiff = (rs.num("stiffness", -0.16) * (0.6 + 0.4 * v)).clamp(-0.25, 0.0);
    let floor = rs.num("droop_vel_floor", 0.55);
    let droop = rs.num("pitch_droop_cents", 7.5) * ((v - floor).max(0.0) / (1.0 - floor).max(1e-6)).powi(2);
    let t60 = rs.num("t60", 2.4) * rs.num("decay_scale", 1.0);
    let beta = (rs.num("strike_ratio", 0.125) * (1.0 + rs.num("strike_jitter", 0.06) * rng.normal())).clamp(0.02, 0.5);
    let comb = ((beta * SR / f1).round() as usize).max(1);
    let mut xc = x.to_vec();
    if comb < len {
        for i in comb..len {
            xc[i] -= x[i - comb];
        }
    }
    let offs: Vec<f64> = if ns > 1 { (0..ns).map(|k| -1.0 + 2.0 * k as f64 / (ns - 1) as f64).collect() } else { vec![0.0] };
    let (mut lo, mut hi) = (rs.num("roll_min_ms", 0.25), rs.num("roll_max_ms", 0.85));
    if lo > hi {
        core::mem::swap(&mut lo, &mut hi);
    }
    let mut start = vec![0.0];
    for _ in 1..ns {
        let g = rng.range(lo, hi) * 1e-3;
        start.push(start.last().unwrap() + g);
    }
    let span = *start.last().unwrap();
    let quarter = 0.25 / f1;
    if span > quarter {
        for s0 in start.iter_mut() {
            *s0 *= quarter / span;
        }
    }
    let contact = rs.num("contact", 0.0);
    let mut y = vec![0.0; len];
    for k in 0..ns {
        let cents = offs[k] * rs.num("detune_cents", 1.6) + rs.num("detune_drift_cents", 0.3) * rng.normal();
        let fk = f1 * 2f64.powf(cents / 1200.0);
        let bk = open_loss(fk, bright, t60);
        let (comp, lg) = loop_budget(fk, stiff, bk, t60);
        let lag = (start[k] * SR).round() as usize;
        let xk: Vec<f64> = if lag > 0 { (0..len).map(|i| if i >= lag { xc[i - lag] } else { 0.0 }).collect() } else { xc.clone() };
        let mut depth = contact;
        if depth > 0.0 {
            if let Some(at) = opt(rs.get("contact_at_hz")) {
                depth *= (at / fk).min(1.0);
            }
        }
        let got = wg_string(&xk, fk, comp, stiff, bk, lg, droop, rs.num("droop_tau", 0.045), depth, rs.num("contact_offset", 0.0), rs.num("contact_env_s", 0.02), len);
        for i in 0..len {
            y[i] += got[i];
        }
    }
    y.iter().map(|v| v / ns as f64).collect()
}

fn read_l(buf: &[f64], wp: usize, delay: f64) -> f64 {
    let nb = buf.len();
    let i = delay as usize;
    let fr = delay - i as f64;
    let a = buf[(wp + nb * 4 - i % nb) % nb];
    let b = buf[(wp + nb * 4 - (i + 1) % nb) % nb];
    a + fr * (b - a)
}

fn reed_bore(p: &[f64], rs: &Json, pitch: &[f64]) -> Vec<f64> {
    let len = p.len();
    if len == 0 {
        return vec![];
    }
    let conical = s(rs, "bore", "conical") == "conical";
    let f0 = rs.num("f1", 440.0) * 2f64.powf(rs.num("tune_cents", 0.0) / 1200.0);
    let f: Vec<f64> = (0..len).map(|i| f0 * pitch[i]).collect();
    let mut bright = rs.num("bright", 0.35);
    if let Some(k) = opt(rs.get("bright_harmonics")) {
        bright = 1.0 - (-2.0 * PI * k * f0 / SR).exp();
    }
    let lp_d = phase_delay([bright, 0.0], [1.0, -(1.0 - bright)], 2.0 * PI * f0 / SR);
    let comp = if conical { lp_d + 1.5 } else { 0.5 * lp_d + 1.5 };
    let (offset, slope, loss, position) = (rs.num("reed_offset", 0.7), rs.num("reed_slope", -0.3), rs.num("loss", 0.9), rs.num("position", 0.2));
    let fmin = f.iter().cloned().fold(1e9, f64::min);
    let nbuf = (SR / fmin.max(5.0)) as usize + 8;
    let mut b0 = vec![0.0; nbuf];
    let mut b1 = vec![0.0; nbuf];
    let (mut w0, mut w1) = (0usize, 0usize);
    let mut lp = 0.0;
    let mut out = vec![0.0; len];
    let top = nbuf as f64 - 3.0;
    for i in 0..len {
        if !conical {
            let dl = (0.5 * SR / f[i] - comp).max(2.0).min(top);
            let back = read_l(&b0, w0, dl);
            lp = bright * back + (1.0 - bright) * lp;
            let dp = -loss * lp - p[i];
            let r = (offset + slope * dp).clamp(-1.0, 1.0);
            let sv = p[i] + dp * r;
            w0 = (w0 + 1) % nbuf;
            b0[w0] = sv;
            out[i] = back;
        } else {
            let ln = (SR / f[i] - comp).max(4.0);
            let d0 = ((1.0 - position) * ln).min(top);
            let d1 = (position * ln).max(1.0).min(top);
            let o0 = read_l(&b0, w0, d0);
            let o1 = read_l(&b1, w1, d1);
            lp = bright * o0 + (1.0 - bright) * lp;
            let temp = -loss * lp;
            let last = temp - o1;
            let dp = p[i] - last;
            let r = (offset - slope * dp).clamp(-1.0, 1.0);
            w1 = (w1 + 1) % nbuf;
            b1[w1] = temp;
            w0 = (w0 + 1) % nbuf;
            b0[w0] = p[i] - dp * r - temp;
            out[i] = last;
        }
    }
    out
}

fn formant_list(rs: &Json) -> Vec<(f64, f64, f64)> {
    rs.get("formants")
        .as_arr()
        .iter()
        .filter_map(|fm| {
            let a = fm.as_arr();
            if a.len() < 2 {
                return None;
            }
            Some((a[0].as_f64()?, a[1].as_f64()?, a.get(2).and_then(|g| g.as_f64()).unwrap_or(1.0)))
        })
        .collect()
}

fn resonate(x: &[f64], rs: &Json, rng: &mut Rng, pitch: &[f64], vel_norm: f64) -> Vec<f64> {
    let len = x.len();
    match s(rs, "kind", "none") {
        "modal" => modal_bank(x, rs, rng, vel_norm),
        "waveguide" => waveguide_course(x, rs, rng, vel_norm),
        "reed_bore" => reed_bore(x, rs, pitch),
        "contact" => {
            let mix = rs.num("mix", 1.0);
            let (th, rest) = (rs.num("threshold", 0.5), rs.num("restitution", 0.6));
            let rel = (-1.0 / (rs.num("env_s", 0.02).max(1e-4) * SR)).exp();
            let mut env = 1e-9;
            x.iter()
                .map(|&xi| {
                    let a = xi.abs();
                    env = if a > env { a } else { env * rel };
                    let b = th * env;
                    let v = if xi > b { b - rest * (xi - b) } else { xi };
                    (1.0 - mix) * xi + mix * v
                })
                .collect()
        }
        "formant" if rs.get("move").truthy() => {
            let mv = rs.get("move");
            let (px, py) = points(mv.get("points"));
            let lfo_hz = mv.num("lfo_hz", 0.0);
            let lfo_c = mv.num("lfo_cents", 0.0);
            let lfo_ph = mv.num("lfo_phase", 0.0);
            let mult: Vec<f64> = (0..len)
                .map(|i| {
                    let t = i as f64 / SR;
                    let mut m = if px.is_empty() { 1.0 } else { interp(t, &px, &py) };
                    if lfo_hz != 0.0 {
                        m *= 2f64.powf(lfo_c / 1200.0 * (2.0 * PI * lfo_hz * t + lfo_ph).sin());
                    }
                    m
                })
                .collect();
            let mut y = vec![0.0; len];
            for (fc, bw, g) in formant_list(rs) {
                let r = (-PI * bw / SR).exp();
                let (mut y1, mut y2) = (0.0, 0.0);
                for i in 0..len {
                    let f = (fc * mult[i]).min(SR / 2.0 - 200.0);
                    let th = 2.0 * PI * f / SR;
                    let v = (1.0 - r) * x[i] + 2.0 * r * th.cos() * y1 - r * r * y2;
                    y2 = y1;
                    y1 = v;
                    y[i] += g * v;
                }
            }
            y
        }
        "formant" => {
            let mut y = vec![0.0; len];
            for (fc, bw, g) in formant_list(rs) {
                let r = (-PI * bw / SR).exp();
                let th = 2.0 * PI * fc.min(SR / 2.0 - 200.0) / SR;
                biquad(x, [1.0 - r, 0.0, 0.0], [-2.0 * r * th.cos(), r * r], &mut y, g);
            }
            y
        }
        "bandpass" => {
            let b = rs.get("band").as_arr();
            let lo = b.first().and_then(|v| v.as_f64()).unwrap_or(300.0);
            let hi = b.get(1).and_then(|v| v.as_f64()).unwrap_or(3000.0);
            bandpass(x, lo, hi, rs.num("order", 2.0) as usize)
        }
        _ => x.to_vec(),
    }
}

// ------------------------------------------------------------------------------------------------ one voice
fn voice_audio(voice: &Json, f_note: f64, vel: f64, sec: f64, seed: u64, index: u64) -> Vec<f64> {
    let events = s(voice.get("events"), "kind", "single");
    let vel_spec = voice.get("velocity");
    let (ex, pitch_scale) = build_exciter(voice.get("excite"), vel_spec, f_note, vel);
    let mut chain = build_chain(voice, f_note);
    let v = (vel / 127.0).clamp(0.0, 1.0);
    let brightness = vel_spec.num("brightness", 0.0);
    if brightness != 0.0 {
        for rs in chain.iter_mut() {
            if s(rs, "kind", "") == "modal" {
                let g = rs.num("gain_exp", 1.0) * (1.0 + brightness * (1.0 - v));
                rs.set("gain_exp", n(g));
            }
        }
    }
    let mut rng = Rng::new(&[seed & 0xFFFF_FFFF, index, 7, 0]);
    let len = ((sec * SR).round() as usize).max(1);
    let vib = voice.get("vibrato");
    let ek = s(&ex, "kind", "");
    let vib_seed = [seed & 0xFFFF_FFFF, index, 29, 0];
    let pitch: Vec<f64> = if matches!(ek, "periodic" | "blow") && vib.truthy() {
        vib_pitch(vib, sec, len, &mut Rng::new(&vib_seed)).iter().map(|m| m * pitch_scale).collect()
    } else {
        vec![pitch_scale; len]
    };
    let ones = vec![1.0; len];
    let bore_pitch: &[f64] = if ek == "blow" { &pitch } else { &ones };
    let mut y = excitation(&ex, len, &mut rng, &pitch);
    for rs in &chain {
        y = resonate(&y, rs, &mut rng, if s(rs, "kind", "") == "reed_bore" { bore_pitch } else { &ones }, v);
    }
    if y.is_empty() {
        return vec![0.0; len];
    }
    if events == "continuous" {
        let rms = (y.iter().map(|a| a * a).sum::<f64>() / y.len() as f64).sqrt() + 1e-12;
        for a in y.iter_mut() {
            *a = *a / rms * 0.25;
        }
    } else {
        let pk = peak(&y) + 1e-12;
        for a in y.iter_mut() {
            *a /= pk;
        }
    }
    if vib.truthy() && vib.num("am_db", 0.0) != 0.0 {
        let g = vib_gain(vib, sec, y.len(), &mut Rng::new(&vib_seed));
        for (a, b) in y.iter_mut().zip(g) {
            *a *= b;
        }
    }
    let mut gain_db = voice.num("gain_db", 0.0) + vel_spec.num("soft_gain_db", 0.0) * (1.0 - v);
    if let Some(le) = vel_spec.get("level_exp").as_f64() {
        gain_db += 20.0 * v.max(1e-4).log10() * le;
    }
    let g = 10f64.powf(gain_db / 20.0);
    y.resize(len, 0.0);
    y.iter().map(|a| a * g).collect()
}

// ------------------------------------------------------------------------------------------------ shaping (the playable layer)
fn zone_gain(v: &Json, midi: f64, vel: f64) -> f64 {
    let mut g = 1.0;
    // a key plays at full expression here (127), as the engine plays one without an expression curve; a swell that
    // crossfades expression zones while a note is held is the engine's (render.render_note_v2's `expr`)
    for (key, fk, x) in [("keys", "key_fade", midi), ("vels", "vel_fade", vel), ("exprs", "expr_fade", 127.0)] {
        let z = v.get(key).as_arr();
        if z.len() < 2 {
            continue;
        }
        let (lo, hi) = (z[0].as_f64().unwrap_or(0.0), z[1].as_f64().unwrap_or(127.0));
        let fade = v.num(fk, 0.0);
        let d = if x < lo { lo - x } else if x > hi { x - hi } else { 0.0 };
        if d <= 0.0 {
            continue;
        }
        if fade <= 0.0 || d >= fade {
            return 0.0;
        }
        g *= (0.5 * PI * d / fade).cos();
    }
    g
}

fn seg(x0: f64, x1: f64, u: f64, a: f64) -> f64 {
    let u = u.clamp(0.0, 1.0);
    if a < 1e-3 {
        return x0 + (x1 - x0) * u;
    }
    x0 + (x1 - x0) * (1.0 - (-a * u).exp()) / (1.0 - (-a).exp())
}

fn env_array(e: &Json, len: usize, gate_s: f64) -> Vec<f64> {
    let d = e.num("delay", 0.0);
    let a = e.num("attack", 0.005);
    let h = e.num("hold", 0.0);
    let dc = e.num("decay", 0.3);
    let sus = e.num("sustain", 1.0);
    let r = e.num("release", 0.2);
    let curve = e.num("curve", 0.5) * 8.0;
    let held = |t: f64| -> f64 {
        let t = t - d;
        if t < 0.0 {
            0.0
        } else if t < a {
            if a > 0.0 { seg(0.0, 1.0, t / a.max(1e-9), curve) } else { 1.0 }
        } else if t < a + h {
            1.0
        } else if t < a + h + dc {
            seg(1.0, sus, (t - a - h) / dc.max(1e-9), curve)
        } else {
            sus
        }
    };
    let lg = held(gate_s);
    (0..len)
        .map(|i| {
            let t = i as f64 / SR;
            if t >= gate_s {
                if r > 0.0 { seg(lg, 0.0, (t - gate_s) / r.max(1e-9), curve) } else { 0.0 }
            } else {
                held(t)
            }
        })
        .collect()
}

fn lfo_array(lf: &Json, len: usize, rng: &mut Rng) -> Vec<f64> {
    let shape = s(lf, "shape", "sine");
    let hz = lf.num("hz", 5.0);
    let (delay, fade) = (lf.num("delay_s", 0.0), lf.num("fade_s", 0.0));
    let ph0 = lf.get("phase").as_f64().unwrap_or_else(|| rng.uniform());
    let mut sh_vals: Vec<f64> = Vec::new();
    (0..len)
        .map(|i| {
            let t = i as f64 / SR;
            let ph = ph0 + hz * (t - delay).max(0.0);
            let fr = ph.rem_euclid(1.0);
            let w = match shape {
                "sine" => (2.0 * PI * ph).sin(),
                "triangle" => 1.0 - 4.0 * (fr - 0.5).abs(),
                "saw" => 2.0 * fr - 1.0,
                "square" => if fr < 0.5 { 1.0 } else { -1.0 },
                _ => {
                    let cyc = ph.floor() as i64 - ph0.floor() as i64;
                    while sh_vals.len() as i64 <= cyc {
                        sh_vals.push(rng.range(-1.0, 1.0));
                    }
                    sh_vals[cyc.max(0) as usize]
                }
            };
            let depth = if fade > 0.0 { ((t - delay) / fade).clamp(0.0, 1.0) } else if t >= delay { 1.0 } else { 0.0 };
            w * depth
        })
        .collect()
}

fn svf(x: &[f64], fc: &[f64], res: &[f64], ftype: &str, slope: f64) -> Vec<f64> {
    let stages = if slope as i64 == 24 { 2 } else { 1 };
    let k_base = if stages == 2 { 0.7654 } else { 1.4142 };
    let mode = match ftype { "hp" => 1, "bp" => 2, "notch" => 3, _ => 0 };
    let k_first = 1.8478;
    let mut y = x.to_vec();
    for st_i in 0..stages {
        let last = st_i == stages - 1;
        let (mut ic1, mut ic2) = (0.0, 0.0);
        for i in 0..y.len() {
            let g = (PI * fc[i].clamp(10.0, 0.49 * SR) / SR).tan();
            let r = res[i].clamp(0.0, 1.0);
            let kk = if last { k_base * (1.0 - r) + 0.02 * r } else { k_first };
            let a1 = 1.0 / (1.0 + g * (g + kk));
            let a2 = g * a1;
            let a3 = g * a2;
            let v0 = y[i];
            let v3 = v0 - ic2;
            let v1 = a1 * ic1 + a2 * v3;
            let v2 = ic2 + a2 * ic1 + a3 * v3;
            ic1 = 2.0 * v1 - ic1;
            ic2 = 2.0 * v2 - ic2;
            y[i] = match mode { 0 => v2, 1 => v0 - kk * v1 - v2, 2 => v1 * kk, _ => v0 - kk * v1 };
        }
    }
    y
}

/// shaping.apply: returns (left, right) when the voice pans, else (mono, empty).
fn shaping_apply(y: Vec<f64>, v: &Json, midi: f64, vel: f64, gate_s: f64, seed: u64, index: u64) -> (Vec<f64>, Vec<f64>) {
    let len = y.len();
    if len == 0 {
        return (y, vec![]);
    }
    let mut rng = Rng::new(&[seed & 0xFFFF_FFFF, index, 41, 0]);
    let vnorm = (vel / 127.0).clamp(0.0, 1.0);
    let random = rng.range(-1.0, 1.0);
    let key = (midi - 60.0) / 67.0;
    let lfos: Vec<Vec<f64>> = v.get("lfos").as_arr().iter().map(|lf| lfo_array(lf, len, &mut rng)).collect();
    let amp = if let Json::Obj(_) = v.get("amp") { Some(env_array(v.get("amp"), len, gate_s)) } else { None };
    let f = if let Json::Obj(_) = v.get("filter") { Some(v.get("filter")) } else { None };
    let fenv = f.and_then(|f| if let Json::Obj(_) = f.get("env") { Some(env_array(f.get("env"), len, gate_s)) } else { None });
    // acc per target, per sample
    let mut acc: [Option<Vec<f64>>; 5] = [None, None, None, None, None];
    let tix = |t: &str| match t { "pitch" => Some(0), "cutoff" => Some(1), "resonance" => Some(2), "gain" => Some(3), "pan" => Some(4), _ => None };
    for m in v.get("mods").as_arr() {
        let amount = m.num("amount", 0.0);
        let ti = match tix(s(m, "target", "")) { Some(i) => i, None => continue };
        let src: Option<Vec<f64>> = match s(m, "source", "") {
            "velocity" => Some(vec![vnorm; len]),
            "key" => Some(vec![key; len]),
            "random" => Some(vec![random; len]),
            "lfo1" => lfos.first().cloned(),
            "lfo2" => lfos.get(1).cloned(),
            "amp_env" => amp.clone(),
            "filter_env" => fenv.clone(),
            _ => None,
        };
        if let Some(sv) = src {
            let a = acc[ti].get_or_insert_with(|| vec![0.0; len]);
            for i in 0..len {
                a[i] += amount * sv[i];
            }
        }
    }
    let mut y = y;
    if let Some(p) = &acc[0] {
        if p.iter().any(|c| *c != 0.0) {
            let mut pos: f64 = 0.0;
            let src = y.clone();
            for i in 0..len {
                let i0 = pos.floor() as usize;
                y[i] = if i0 + 1 < len { src[i0] + (pos - i0 as f64) * (src[i0 + 1] - src[i0]) } else if i0 + 1 == len { src[i0] } else { 0.0 };
                pos += 2f64.powf(p[i] / 1200.0);
            }
        }
    }
    if let Some(f) = f {
        let base = f.num("key_track", 0.0) * (midi - 60.0) / 12.0 + f.num("vel_track", 0.0) * vnorm;
        let fc: Vec<f64> = (0..len)
            .map(|i| {
                let mut o = base + acc[1].as_ref().map_or(0.0, |a| a[i]);
                if let Some(fe) = &fenv {
                    o += f.num("env_amount", 0.0) * fe[i];
                }
                f.num("cutoff_hz", 8000.0) * 2f64.powf(o)
            })
            .collect();
        let res: Vec<f64> = (0..len).map(|i| f.num("resonance", 0.1) + acc[2].as_ref().map_or(0.0, |a| a[i])).collect();
        y = svf(&y, &fc, &res, s(f, "type", "lp"), f.num("slope", 12.0));
    }
    for i in 0..len {
        let mut g = amp.as_ref().map_or(1.0, |a| a[i]);
        if let Some(gd) = &acc[3] {
            g *= 10f64.powf(gd[i] / 20.0);
        }
        y[i] *= g;
    }
    let pan0 = v.num("pan", 0.0);
    let pans = pan0 != 0.0 || acc[4].as_ref().is_some_and(|a| a.iter().any(|x| *x != 0.0));
    if pans {
        let mut l = vec![0.0; len];
        let mut r = vec![0.0; len];
        for i in 0..len {
            let p = (pan0 + acc[4].as_ref().map_or(0.0, |a| a[i])).clamp(-1.0, 1.0);
            let th = (p + 1.0) * PI / 4.0;
            l[i] = y[i] * th.cos() * 2f64.sqrt();
            r[i] = y[i] * th.sin() * 2f64.sqrt();
        }
        return (l, r);
    }
    (y, vec![])
}

// ------------------------------------------------------------------------------------------------ one note
/// render.render_note_v2 for one key: (left, right) float samples at 44.1 kHz, pan centre, first take, attacked.
pub fn render_note(p: &Json, midi: f64, dur: f64, vel: f64, seed: u64) -> (Vec<f32>, Vec<f32>) {
    let sustain = is_sustained(p);
    let f_note = note_hz(midi);
    let voices = voices_for(p, midi);
    let ring = voices.iter().map(|v| chain_ring(&build_chain(v, f_note), v)).fold(f64::NAN, f64::max);
    let ring = if ring.is_nan() { 0.2 } else { ring };
    let rel = release_s(p);
    let total = if sustain { dur + 0.06 + rel } else { dur.max(ring) + 0.05 };
    let len = ((total * SR).round() as usize).max(1);
    let mut l = vec![0.0f64; len];
    let mut r = vec![0.0f64; len];
    for (i, voice) in voices.iter().enumerate() {
        if !shaping_active(voice) {
            let yv = voice_audio(voice, f_note, vel, total, seed, i as u64);
            for k in 0..len {
                l[k] += yv[k];
                r[k] += yv[k];
            }
            continue;
        }
        let zg = zone_gain(voice, midi, vel);
        if zg <= 0.0 {
            continue;
        }
        let f_v = f_note * 2f64.powf(voice.num("tune_cents", 0.0) / 1200.0);
        let (a, b) = shaping_apply(voice_audio(voice, f_v, vel, total, seed, i as u64), voice, midi, vel, dur, seed, i as u64);
        for k in 0..len {
            l[k] += a[k] * zg;
            r[k] += (if b.is_empty() { a[k] } else { b[k] }) * zg;
        }
    }
    let pk = peak(&l).max(peak(&r));
    let lvl = (vel / 127.0).clamp(0.0, 1.0).powf(p.get("velocity").num("level_exp", 1.2));
    let g = if pk > 0.0 { 0.5 / pk * lvl } else { lvl };
    for k in 0..len {
        l[k] *= g;
        r[k] *= g;
    }
    if sustain {
        let gate = ((dur + rel) * SR).round() as usize;
        let rl = ((0.03 * SR) as usize).max(1);
        if gate < len {
            let a = gate.saturating_sub(rl);
            for k in a..gate {
                let u = 1.0 - (k - a) as f64 / (gate - a) as f64;
                let w = u * u;
                l[k] *= w;
                r[k] *= w;
            }
            for k in gate..len {
                l[k] = 0.0;
                r[k] = 0.0;
            }
        }
    }
    let pk = peak(&l).max(peak(&r));
    if pk > 0.98 {
        for k in 0..len {
            l[k] *= 0.95 / pk;
            r[k] *= 0.95 / pk;
        }
    }
    // _ramps: 3 ms in, 20 ms out (np.linspace endpoints), then _stereo at pan 0
    let ramp = len.min(((0.003 * SR) as usize).max(1));
    for k in 0..ramp {
        let w = if ramp > 1 { k as f64 / (ramp - 1) as f64 } else { 0.0 };
        l[k] *= w;
        r[k] *= w;
    }
    let fade = len.min(((0.02 * SR) as usize).max(1));
    for k in 0..fade {
        let w = if fade > 1 { 1.0 - k as f64 / (fade - 1) as f64 } else { 0.0 };
        l[len - fade + k] *= w;
        r[len - fade + k] *= w;
    }
    let c = (PI / 4.0).cos();
    (l.iter().map(|v| (v * c) as f32).collect(), r.iter().map(|v| (v * c) as f32).collect())
}

// ------------------------------------------------------------------------------------------------ the wasm calls
struct State {
    text_in: Vec<u8>,
    preset: Option<Json>,
    msg: Vec<u8>,
    left: Vec<f32>,
    right: Vec<f32>,
}

static mut STATE: Option<State> = None;

#[allow(static_mut_refs)]
fn state() -> &'static mut State {
    unsafe {
        STATE.get_or_insert_with(|| State { text_in: Vec::new(), preset: None, msg: Vec::new(), left: Vec::new(), right: Vec::new() })
    }
}

/// A buffer of `n` bytes for the preset's JSON text (UTF-8).
#[no_mangle]
pub extern "C" fn model_text_buf(n: u32) -> *mut u8 {
    let s = state();
    s.text_in.clear();
    s.text_in.resize(n as usize, 0);
    s.text_in.as_mut_ptr()
}

/// Read the preset written into the text buffer. 0: ready; -1: not JSON (the message says where); -2: it asks for what this
/// engine does not do (the message lists it, one item a line), and the page plays the engine's render instead.
#[no_mangle]
pub extern "C" fn model_set_preset(n: u32) -> i32 {
    let s = state();
    s.preset = None;
    let n = (n as usize).min(s.text_in.len());
    let text = String::from_utf8_lossy(&s.text_in[..n]).into_owned();
    let p = match Json::parse(&text) {
        Ok(p) => p,
        Err(e) => {
            s.msg = e.into_bytes();
            return -1;
        }
    };
    let p = resolve_macros(&p);
    let miss = unported(&p);
    if !miss.is_empty() {
        s.msg = miss.join("\n").into_bytes();
        return -2;
    }
    s.msg.clear();
    s.preset = Some(p);
    0
}

/// Render one note of the preset: MIDI pitch (fractional allowed), held seconds, MIDI velocity 1..127, seed. Returns the
/// frames written (44.1 kHz, `model_out_ptr(0|1)`), or -1 without a preset.
#[no_mangle]
pub extern "C" fn model_render(midi: f64, dur: f64, vel: f64, seed: u32) -> i32 {
    let s = state();
    let p = match &s.preset {
        Some(p) => p,
        None => return -1,
    };
    let (l, r) = render_note(p, midi, dur.max(0.01), vel.clamp(1.0, 127.0), seed as u64);
    s.left = l;
    s.right = r;
    s.left.len() as i32
}

#[no_mangle]
pub extern "C" fn model_out_ptr(ch: u32) -> *const f32 {
    let s = state();
    if ch == 0 { s.left.as_ptr() } else { s.right.as_ptr() }
}

#[no_mangle]
pub extern "C" fn model_msg_ptr() -> *const u8 {
    state().msg.as_ptr()
}

#[no_mangle]
pub extern "C" fn model_msg_len() -> u32 {
    state().msg.len() as u32
}

#[no_mangle]
pub extern "C" fn model_sample_rate() -> f64 {
    SR
}

