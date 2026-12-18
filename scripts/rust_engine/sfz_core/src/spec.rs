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
//! The JSON reader is `crate::json` (shared with the browser preview): this crate takes no dependencies.

use std::collections::BTreeMap;

use crate::json::{f, points, Json};
use crate::render::{AutoLoop, Event, Params, VelCurve};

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
    let j = Json::parse(text)?;
    let d = Params::default();
    let play = j.get("play");
    let vel_curve = match play.get("vel_curve") {
        Json::Obj(_) => VelCurve::Gamma(f(play.get("vel_curve"), "gamma", 1.0)),
        v @ Json::Arr(a) if a.len() >= 2 => VelCurve::Points(points(v)),
        _ => VelCurve::Off,
    };
    let auto_loop = match play.get("auto_loop") {
        a @ Json::Obj(_) => Some(AutoLoop {
            start_frac: f(a, "start_frac", 0.35),
            end_frac: f(a, "end_frac", 0.8),
            xfade_s: f(a, "xfade_s", 0.35),
            min_loop_s: f(a, "min_loop_s", 0.6),
        }),
        _ => None,
    };
    let arch = match j.get("arch") {
        Json::Arr(a) if a.len() == 2 => Some((a[0].as_f64().unwrap_or(0.0), a[1].as_f64().unwrap_or(0.0))),
        _ => None,
    };
    let slur = j.get("slur").as_arr();
    let sv = |k: usize, dv: f64| slur.get(k).and_then(|x| x.as_f64()).unwrap_or(dv);
    let mut controls = BTreeMap::new();
    if let Json::Obj(kv) = j.get("controls") {
        for (k, v) in kv {
            if let (Ok(n), Some(x)) = (k.trim().parse::<u32>(), v.as_f64()) {
                controls.insert(n, x);
            }
        }
    }
    let mut set_cc = BTreeMap::new();
    if let Json::Obj(kv) = j.get("set_cc") {
        for (k, v) in kv {
            if let (Ok(n), Some(x)) = (k.trim().parse::<u32>(), v.as_f64()) {
                set_cc.insert(n, x);
            }
        }
    }
    let p = Params {
        sr: f(&j, "sr", d.sr),
        tail_s: f(&j, "tail_s", d.tail_s),
        arch,
        min_release_s: f(play, "min_release_s", d.min_release_s),
        sample_end_fade_s: f(play, "sample_end_fade_s", d.sample_end_fade_s),
        same_key_release: !matches!(play.get("same_key"), Json::Str(s) if s == "stack"),
        same_key_release_s: f(play, "same_key_release_s", d.same_key_release_s),
        auto_loop,
        sub_hp: play.get("sub_hp").as_f64().filter(|x| *x > 0.0),
        pedal: play.get("pedal").as_f64().map(|x| x != 0.0).unwrap_or(false),
        pedal_gap_s: f(&j, "pedal_gap_s", d.pedal_gap_s),
        vel_curve,
        bend_range_cents: f(play, "bend_range_cents", d.bend_range_cents),
        polyphony: f(&j, "polyphony", 256.0).max(1.0) as usize,
        ccn: j.get("ccn").as_f64().map(|x| x as u32),
        controls,
        set_cc,
        cc_curves: cc_map(Some(j.get("cc_curves"))),
        patch_name: match j.get("patch_name") {
            Json::Str(s) => s.to_lowercase(),
            _ => String::new(),
        },
        legato_overlap_s: f(&j, "legato_overlap_s", d.legato_overlap_s),
        slur_overlap_s: sv(0, d.slur_overlap_s),
        slur_glide_cents: sv(1, d.slur_glide_cents),
        slur_glide_s: sv(2, d.slur_glide_s),
        slur_vel_scale: sv(3, d.slur_vel_scale),
        phase_align: j.get("phase_align").as_f64().map(|x| x != 0.0).unwrap_or(true),
        dc_hp_hz: f(&j, "dc_hp_hz", 0.0),
        trim_gain: 10f64.powf(f(&j, "trim_db", 0.0) / 20.0) as f32,
        player_vib_delay_ms: {
            let pv = j.get("player");
            if let Json::Obj(_) = pv { f(pv.get("vibrato"), "delay_ms", 200.0) } else { 200.0 }
        },
        player_vib_depth_cents: {
            let pv = j.get("player");
            if let Json::Obj(_) = pv { f(pv.get("vibrato"), "depth_cents", 0.0) } else { 0.0 }
        },
        player_vib_rate_hz: {
            let pv = j.get("player");
            if let Json::Obj(_) = pv { f(pv.get("vibrato"), "rate_hz", 5.0) } else { 5.0 }
        },
        player_vib_seed_base: {
            let pv = j.get("player");
            if let Json::Obj(_) = pv { pv.get("seed").as_f64().map(|x| x as u64).unwrap_or(0) } else { 0 }
        },
        player_bow_attack_ms: {
            let pv = j.get("player");
            if let Json::Obj(_) = pv { f(pv, "bow_attack_ms", 0.0) } else { 0.0 }
        },
        player_release_dip_db: {
            let pv = j.get("player");
            if let Json::Obj(_) = pv { f(pv, "release_dip_db", 0.0) } else { 0.0 }
        },
        spectral_on: {
            let sv = j.get("spectral");
            if let Json::Obj(_) = sv { sv.get("on").truthy() } else { false }
        },
        spectral_tilt_db: {
            let sv = j.get("spectral");
            if let Json::Obj(_) = sv { f(sv, "tilt_db", 6.0) } else { 6.0 }
        },
        spectral_brass_drive: {
            let sv = j.get("spectral");
            if let Json::Obj(_) = sv { f(sv, "brass_drive", 0.0) } else { 0.0 }
        },
        formant_fix: j.get("formant_fix").truthy(),
        release_ring: j.get("release_ring").truthy(),
        player_noise_db: j.get("player_noise_db").as_f64(),
        vel_xfade: f(&j, "vel_xfade", 0.0),
        rand_stream: Vec::new(),
    };
    let mut events: Vec<Event> = Vec::new();
    for (k, e) in j.get("events").as_arr().iter().enumerate() {
        let a = e.as_arr();
        let n = |i: usize| a.get(i).and_then(|x| x.as_f64());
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
    for x in j.get("note_cc").as_arr() {
        let a = x.as_arr();
        if let (Some(i), Some(num), Some(pts)) = (a.first().and_then(|v| v.as_f64()), a.get(1).and_then(|v| v.as_f64()), a.get(2)) {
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
