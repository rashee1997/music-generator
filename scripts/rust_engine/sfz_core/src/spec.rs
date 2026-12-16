//! The track spec: one JSON object the caller builds (`scripts/sfz_rs.py`, or the mixer page for the browser
//! preview), read here into [`Params`] and [`Event`]s, so the native engine and the browser read the same thing.
//!
//! ```json
//! {"sr": 44100, "tail_s": 3.0, "arch": [2.5, 0.12],
//!  "play": {"min_release_s": 0.03, "sample_end_fade_s": 0.04, "same_key": "release", "same_key_release_s": 0.12,
//!           "auto_loop": null, "sub_hp": null, "pedal": false, "vel_curve": null, "bend_range_cents": 200},
//!  "pedal_gap_s": 0.25, "polyphony": 256, "ccn": 11, "controls": {"11": 100}, "cc_curves": {"1": [[0, 40], [4, 110]]},
//!  "patch_name": "violin sustain", "slur": [0.025, -20, 0.04, 0.88], "phase_align": true, "dc_hp_hz": 0, "trim_db": 0,
//!  "events": [[t, pitch, vel, off, cents, keyswitch_or_-1, legato_0_1, dyn_at_onset_or_null], ...],
//!  "note_cc": [[event_index, controller, [[seconds_from_onset, value], ...]], ...]}
//! ```
//! `vel_curve` is null, `{"gamma": g}` or `[[x, y], ...]`; `auto_loop` null or the four fractions/seconds.
//! A small JSON reader lives here too: this crate takes no dependencies (it also builds to wasm32).

use std::collections::BTreeMap;

use crate::render::{AutoLoop, Event, Params, VelCurve};

#[derive(Clone, Debug, PartialEq)]
pub enum Json {
    Null,
    Bool(bool),
    Num(f64),
    Str(String),
    Arr(Vec<Json>),
    Obj(Vec<(String, Json)>),
}

impl Json {
    pub fn get(&self, k: &str) -> Option<&Json> {
        match self {
            Json::Obj(kv) => kv.iter().find(|(a, _)| a == k).map(|x| &x.1),
            _ => None,
        }
    }
    pub fn num(&self) -> Option<f64> {
        match self {
            Json::Num(x) => Some(*x),
            Json::Bool(b) => Some(*b as i32 as f64),
            _ => None,
        }
    }
    pub fn arr(&self) -> &[Json] {
        match self {
            Json::Arr(v) => v,
            _ => &[],
        }
    }
    pub fn is_null(&self) -> bool {
        matches!(self, Json::Null)
    }
}

pub fn parse_json(s: &str) -> Result<Json, String> {
    let b = s.as_bytes();
    let mut i = 0;
    let v = value(b, &mut i)?;
    ws(b, &mut i);
    if i != b.len() {
        return Err(format!("spec: unexpected text at byte {i}"));
    }
    Ok(v)
}

fn ws(b: &[u8], i: &mut usize) {
    while *i < b.len() && b[*i].is_ascii_whitespace() {
        *i += 1;
    }
}

fn value(b: &[u8], i: &mut usize) -> Result<Json, String> {
    ws(b, i);
    let c = *b.get(*i).ok_or("spec: unexpected end")?;
    match c {
        b'{' => {
            *i += 1;
            let mut kv = Vec::new();
            ws(b, i);
            if b.get(*i) == Some(&b'}') {
                *i += 1;
                return Ok(Json::Obj(kv));
            }
            loop {
                ws(b, i);
                let k = match value(b, i)? {
                    Json::Str(s) => s,
                    _ => return Err("spec: object key is not a string".into()),
                };
                ws(b, i);
                if b.get(*i) != Some(&b':') {
                    return Err(format!("spec: ':' expected at byte {i}"));
                }
                *i += 1;
                kv.push((k, value(b, i)?));
                ws(b, i);
                match b.get(*i) {
                    Some(b',') => *i += 1,
                    Some(b'}') => {
                        *i += 1;
                        return Ok(Json::Obj(kv));
                    }
                    _ => return Err(format!("spec: ',' or '}}' expected at byte {i}")),
                }
            }
        }
        b'[' => {
            *i += 1;
            let mut v = Vec::new();
            ws(b, i);
            if b.get(*i) == Some(&b']') {
                *i += 1;
                return Ok(Json::Arr(v));
            }
            loop {
                v.push(value(b, i)?);
                ws(b, i);
                match b.get(*i) {
                    Some(b',') => *i += 1,
                    Some(b']') => {
                        *i += 1;
                        return Ok(Json::Arr(v));
                    }
                    _ => return Err(format!("spec: ',' or ']' expected at byte {i}")),
                }
            }
        }
        b'"' => {
            *i += 1;
            let mut out = String::new();
            loop {
                let c = *b.get(*i).ok_or("spec: unterminated string")?;
                *i += 1;
                match c {
                    b'"' => return Ok(Json::Str(out)),
                    b'\\' => {
                        let e = *b.get(*i).ok_or("spec: unterminated string")?;
                        *i += 1;
                        match e {
                            b'n' => out.push('\n'),
                            b't' => out.push('\t'),
                            b'r' => out.push('\r'),
                            b'b' => out.push('\u{8}'),
                            b'f' => out.push('\u{c}'),
                            b'u' => {
                                let h = std::str::from_utf8(b.get(*i..*i + 4).ok_or("spec: bad \\u")?).map_err(|_| "spec: bad \\u")?;
                                let cp = u32::from_str_radix(h, 16).map_err(|_| "spec: bad \\u")?;
                                *i += 4;
                                out.push(char::from_u32(cp).unwrap_or('\u{fffd}'));
                            }
                            x => out.push(x as char),
                        }
                    }
                    _ => {
                        // copy the whole UTF-8 sequence
                        let start = *i - 1;
                        let mut end = *i;
                        while end < b.len() && (b[end] & 0xC0) == 0x80 {
                            end += 1;
                        }
                        out.push_str(std::str::from_utf8(&b[start..end]).map_err(|_| "spec: bad UTF-8")?);
                        *i = end;
                    }
                }
            }
        }
        b't' if b[*i..].starts_with(b"true") => {
            *i += 4;
            Ok(Json::Bool(true))
        }
        b'f' if b[*i..].starts_with(b"false") => {
            *i += 5;
            Ok(Json::Bool(false))
        }
        b'n' if b[*i..].starts_with(b"null") => {
            *i += 4;
            Ok(Json::Null)
        }
        b'N' if b[*i..].starts_with(b"NaN") => {
            *i += 3;
            Ok(Json::Null)
        }
        _ => {
            let s = *i;
            while *i < b.len() && matches!(b[*i], b'-' | b'+' | b'.' | b'e' | b'E' | b'0'..=b'9') {
                *i += 1;
            }
            std::str::from_utf8(&b[s..*i])
                .ok()
                .and_then(|t| t.parse::<f64>().ok())
                .map(Json::Num)
                .ok_or_else(|| format!("spec: bad value at byte {s}"))
        }
    }
}

fn f(j: &Json, k: &str, d: f64) -> f64 {
    j.get(k).and_then(|v| v.num()).unwrap_or(d)
}

fn points(j: &Json) -> Vec<(f64, f64)> {
    let mut v: Vec<(f64, f64)> = j
        .arr()
        .iter()
        .filter_map(|p| {
            let a = p.arr();
            Some((a.first()?.num()?, a.get(1)?.num()?))
        })
        .collect();
    v.sort_by(|a, b| a.0.partial_cmp(&b.0).unwrap_or(std::cmp::Ordering::Equal));
    v
}

fn cc_map(j: Option<&Json>) -> BTreeMap<u32, Vec<(f64, f64)>> {
    let mut m = BTreeMap::new();
    if let Some(Json::Obj(kv)) = j {
        for (k, v) in kv {
            if let Ok(n) = k.trim().parse::<u32>() {
                let p = points(v);
                if !p.is_empty() {
                    m.insert(n, p);
                }
            }
        }
    }
    m
}

/// The spec as engine inputs. `rand_stream` is set by the caller (it is not part of the JSON).
pub fn read_spec(text: &str) -> Result<(Params, Vec<Event>), String> {
    let j = parse_json(text)?;
    let d = Params::default();
    let null = Json::Null;
    let play = j.get("play").unwrap_or(&null);
    let vel_curve = match play.get("vel_curve") {
        Some(Json::Obj(_)) => VelCurve::Gamma(f(play.get("vel_curve").unwrap(), "gamma", 1.0)),
        Some(v @ Json::Arr(a)) if a.len() >= 2 => VelCurve::Points(points(v)),
        _ => VelCurve::Off,
    };
    let auto_loop = match play.get("auto_loop") {
        Some(a @ Json::Obj(_)) => Some(AutoLoop {
            start_frac: f(a, "start_frac", 0.35),
            end_frac: f(a, "end_frac", 0.8),
            xfade_s: f(a, "xfade_s", 0.35),
            min_loop_s: f(a, "min_loop_s", 0.6),
        }),
        _ => None,
    };
    let arch = match j.get("arch") {
        Some(Json::Arr(a)) if a.len() == 2 => Some((a[0].num().unwrap_or(0.0), a[1].num().unwrap_or(0.0))),
        _ => None,
    };
    let slur = j.get("slur").map(|s| s.arr()).unwrap_or(&[]);
    let sv = |k: usize, dv: f64| slur.get(k).and_then(|x| x.num()).unwrap_or(dv);
    let mut controls = BTreeMap::new();
    if let Some(Json::Obj(kv)) = j.get("controls") {
        for (k, v) in kv {
            if let (Ok(n), Some(x)) = (k.trim().parse::<u32>(), v.num()) {
                controls.insert(n, x);
            }
        }
    }
    let p = Params {
        sr: f(&j, "sr", d.sr),
        tail_s: f(&j, "tail_s", d.tail_s),
        arch,
        min_release_s: f(play, "min_release_s", d.min_release_s),
        sample_end_fade_s: f(play, "sample_end_fade_s", d.sample_end_fade_s),
        same_key_release: !matches!(play.get("same_key"), Some(Json::Str(s)) if s == "stack"),
        same_key_release_s: f(play, "same_key_release_s", d.same_key_release_s),
        auto_loop,
        sub_hp: play.get("sub_hp").and_then(|v| v.num()).filter(|x| *x > 0.0),
        pedal: play.get("pedal").and_then(|v| v.num()).map(|x| x != 0.0).unwrap_or(false),
        pedal_gap_s: f(&j, "pedal_gap_s", d.pedal_gap_s),
        vel_curve,
        bend_range_cents: f(play, "bend_range_cents", d.bend_range_cents),
        polyphony: f(&j, "polyphony", 256.0).max(1.0) as usize,
        ccn: j.get("ccn").and_then(|v| v.num()).map(|x| x as u32),
        controls,
        cc_curves: cc_map(j.get("cc_curves")),
        patch_name: match j.get("patch_name") {
            Some(Json::Str(s)) => s.to_lowercase(),
            _ => String::new(),
        },
        slur_overlap_s: sv(0, d.slur_overlap_s),
        slur_glide_cents: sv(1, d.slur_glide_cents),
        slur_glide_s: sv(2, d.slur_glide_s),
        slur_vel_scale: sv(3, d.slur_vel_scale),
        phase_align: j.get("phase_align").and_then(|v| v.num()).map(|x| x != 0.0).unwrap_or(true),
        dc_hp_hz: f(&j, "dc_hp_hz", 0.0),
        trim_gain: 10f64.powf(f(&j, "trim_db", 0.0) / 20.0) as f32,
        rand_stream: Vec::new(),
    };
    let mut events: Vec<Event> = Vec::new();
    for (k, e) in j.get("events").map(|x| x.arr()).unwrap_or(&[]).iter().enumerate() {
        let a = e.arr();
        let n = |i: usize| a.get(i).and_then(|x| x.num());
        let (t, pi, v, off) = match (n(0), n(1), n(2), n(3)) {
            (Some(t), Some(p), Some(v), Some(o)) => (t, p, v, o),
            _ => return Err(format!("spec: event {k} needs t, pitch, velocity and off")),
        };
        let ks = n(5).unwrap_or(-1.0);
        events.push(Event {
            t,
            p: pi as i32,
            v,
            off,
            c: n(4).unwrap_or(0.0),
            art_ks: if ks >= 0.0 { Some(ks as i32) } else { None },
            legato: n(6).unwrap_or(0.0) != 0.0,
            dyn_on: n(7).unwrap_or(f64::NAN),
            cc: Vec::new(),
        });
    }
    for x in j.get("note_cc").map(|x| x.arr()).unwrap_or(&[]) {
        let a = x.arr();
        if let (Some(i), Some(num), Some(pts)) = (a.first().and_then(|v| v.num()), a.get(1).and_then(|v| v.num()), a.get(2)) {
            if let Some(e) = events.get_mut(i as usize) {
                let pts = points(pts);
                if !pts.is_empty() {
                    e.cc.push((num as u32, pts));
                }
            }
        }
    }
    Ok((p, events))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reads_a_spec() {
        let (p, ev) = read_spec(
            r#"{"sr": 48000, "arch": null, "play": {"vel_curve": {"gamma": 0.8}, "same_key": "stack", "auto_loop": {"xfade_s": 0.2}},
                "ccn": 1, "controls": {"11": 90}, "cc_curves": {"1": [[2, 100], [0, 20]]}, "patch_name": "Violin é",
                "events": [[0.5, 60, 100, 1.0, 0, -1, 1, NaN], [1, 62, 90, 2, 10, 24, 0, 0.5]],
                "note_cc": [[1, 11, [[0, 64]]]]}"#,
        )
        .unwrap();
        assert_eq!(p.sr, 48000.0);
        assert!(p.arch.is_none() && !p.same_key_release);
        assert!(matches!(p.vel_curve, VelCurve::Gamma(g) if g == 0.8));
        assert_eq!(p.auto_loop.unwrap().xfade_s, 0.2);
        assert_eq!(p.cc_curves[&1], vec![(0.0, 20.0), (2.0, 100.0)]);
        assert_eq!(p.controls[&11], 90.0);
        assert_eq!(p.patch_name, "violin é");
        assert_eq!(ev.len(), 2);
        assert!(ev[0].legato && ev[0].art_ks.is_none() && ev[0].dyn_on.is_nan());
        assert_eq!(ev[1].art_ks, Some(24));
        assert_eq!(ev[1].cc, vec![(11, vec![(0.0, 64.0)])]);
    }
}
