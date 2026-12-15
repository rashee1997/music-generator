// Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU Affero General Public License as published
// by the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.

//! clap_host.rs - an offline CLAP host on clack-host, driven by one JSON job.
//!
//! Python (scripts/clap_host.py) builds the job; this renders it with no window and no audio device:
//!
//! ```json
//! {"path": ".../Surge XT.clap", "plugin_id": null, "sample_rate": 48000, "frames": 480000, "block": 256,
//!  "automation_step": 32,
//!  "params":     [{"param": "Filter 1 Cutoff", "value": 64.0}],
//!  "automation": [{"param": "#12", "points": [[0.0, 0.1], [4.0, 0.9]]}],
//!  "notes":      [{"id": 0, "key": 60, "channel": 0, "velocity": 0.8, "start_s": 0.0, "dur_s": 1.0}],
//!  "note_mods":  [{"note_id": 0, "param": "Filter 1 Cutoff", "points": [[0.0, 0.0], [1.0, 12.0]]}]}
//! ```
//!
//! A parameter is named by its display name, "module/name", or "#<id>" (CLAP's stable id). Values are the
//! plugin's own plain values (the range `clap_describe` reports). `automation` sends a CLAP param-value event every
//! `automation_step` frames while a lane moves. `note_mods` sends CLAP param-mod events addressed to one note
//! (note id, key and channel): per-note modulation, heard by plugins that support it (Surge XT, Six Sines, ...),
//! ignored by the rest. Times are seconds from the start of the render.
//!
//! The plugin's state (CLAP state extension) can be loaded before the render and is always saved after it, so a
//! project keeps the exact sound and the next render is repeatable.

use std::ffi::CString;
use std::io::Cursor;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::OnceLock;

use clack_extensions::audio_ports::{AudioPortInfoBuffer, PluginAudioPorts};
use clack_extensions::params::{ParamInfoBuffer, PluginParams};
use clack_extensions::state::PluginState;
use clack_host::events::event_types::{NoteOffEvent, NoteOnEvent, ParamModEvent, ParamValueEvent};
use clack_host::prelude::*;
use numpy::{PyArray2, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::PyBytes;
use serde_json::{json, Value};

struct MgHost;

struct MgShared {
    params: OnceLock<Option<PluginParams>>,
    state: OnceLock<Option<PluginState>>,
    ports: OnceLock<Option<PluginAudioPorts>>,
    callback: AtomicBool,
}

impl<'a> SharedHandler<'a> for MgShared {
    fn initializing(&self, instance: InitializingPluginHandle<'a>) {
        let _ = self.params.set(instance.get_extension());
        let _ = self.state.set(instance.get_extension());
        let _ = self.ports.set(instance.get_extension());
    }
    fn request_restart(&self) {}
    fn request_process(&self) {}
    fn request_callback(&self) {
        self.callback.store(true, Ordering::SeqCst);
    }
}

impl HostHandlers for MgHost {
    type Shared<'a> = MgShared;
    type MainThread<'a> = ();
    type AudioProcessor<'a> = ();
}

fn err<E: std::fmt::Display>(e: E) -> PyErr {
    PyValueError::new_err(format!("clap: {e}"))
}

fn text(b: &[u8]) -> String {
    String::from_utf8_lossy(b).trim_end_matches('\0').to_string()
}

struct Param {
    id: u32,
    name: String,
    module: String,
    min: f64,
    max: f64,
    default: f64,
}

/// The entry, the chosen plugin's id and the list of every plugin in the bundle.
fn open_entry(path: &str) -> PyResult<PluginEntry> {
    // SAFETY: loading a plugin runs its code; the caller chose this file (a catalog download or the user's own).
    unsafe { PluginEntry::load(path) }.map_err(err)
}

fn descriptors(entry: &PluginEntry) -> PyResult<Vec<Value>> {
    let factory = entry.get_plugin_factory().ok_or_else(|| err("the bundle has no plugin factory"))?;
    let mut out = Vec::new();
    for d in factory.plugin_descriptors() {
        let s = |o: Option<&std::ffi::CStr>| o.map(|c| c.to_string_lossy().into_owned()).unwrap_or_default();
        out.push(json!({"id": s(d.id()), "name": s(d.name()), "vendor": s(d.vendor()), "version": s(d.version())}));
    }
    if out.is_empty() {
        return Err(err("the bundle holds no plugin"));
    }
    Ok(out)
}

fn pick_id(descs: &[Value], wanted: Option<&str>) -> PyResult<String> {
    match wanted {
        None => Ok(descs[0]["id"].as_str().unwrap_or_default().to_string()),
        Some(w) => descs
            .iter()
            .find(|d| d["id"].as_str() == Some(w) || d["name"].as_str().map(|n| n.eq_ignore_ascii_case(w)) == Some(true))
            .map(|d| d["id"].as_str().unwrap_or_default().to_string())
            .ok_or_else(|| err(format!("no plugin \"{w}\" in the bundle; it has {}", Value::from(descs.to_vec())))),
    }
}

fn instantiate(entry: &PluginEntry, id: &str) -> PyResult<PluginInstance<MgHost>> {
    let info = HostInfo::new("music-generator", "music-generator", "https://github.com/rashee1997/music-generator", "1.0")
        .map_err(err)?;
    let cid = CString::new(id).map_err(err)?;
    PluginInstance::<MgHost>::new(
        |_| MgShared { params: OnceLock::new(), state: OnceLock::new(), ports: OnceLock::new(), callback: AtomicBool::new(false) },
        |_| (),
        entry,
        &cid,
        &info,
    )
    .map_err(err)
}

fn list_params(inst: &mut PluginInstance<MgHost>) -> Vec<Param> {
    let ext = inst.access_shared_handler(|h| h.params.get().copied().flatten());
    let Some(ext) = ext else { return Vec::new() };
    let handle = inst.plugin_handle();
    let mut out = Vec::new();
    let mut buf = ParamInfoBuffer::new();
    for i in 0..ext.count(&handle) {
        if let Some(p) = ext.get_info(&handle, i, &mut buf) {
            out.push(Param {
                id: p.id.get(),
                name: text(p.name),
                module: text(p.module),
                min: p.min_value,
                max: p.max_value,
                default: p.default_value,
            });
        }
    }
    out
}

fn channel_count(inst: &mut PluginInstance<MgHost>, input: bool) -> usize {
    let ext = inst.access_shared_handler(|h| h.ports.get().copied().flatten());
    let Some(ext) = ext else { return if input { 2 } else { 2 } };
    let handle = inst.plugin_handle();
    if ext.count(&handle, input) == 0 {
        return 0;
    }
    let mut buf = AudioPortInfoBuffer::new();
    ext.get(&handle, 0, input, &mut buf).map(|p| p.channel_count as usize).unwrap_or(2)
}

fn params_json(ps: &[Param]) -> Value {
    Value::from(
        ps.iter()
            .map(|p| json!({"id": p.id, "name": p.name, "module": p.module, "min": p.min, "max": p.max, "default": p.default}))
            .collect::<Vec<_>>(),
    )
}

fn resolve<'a>(ps: &'a [Param], key: &str) -> PyResult<&'a Param> {
    if let Some(n) = key.strip_prefix('#') {
        let id: u32 = n.parse().map_err(|_| err(format!("\"{key}\": \"#\" is followed by a parameter id")))?;
        return ps.iter().find(|p| p.id == id).ok_or_else(|| err(format!("no parameter id {id}")));
    }
    ps.iter()
        .find(|p| p.name == key)
        .or_else(|| ps.iter().find(|p| format!("{}/{}", p.module, p.name) == key))
        .or_else(|| ps.iter().find(|p| p.name.eq_ignore_ascii_case(key)))
        .ok_or_else(|| err(format!("no parameter \"{key}\" (clap_describe lists them)")))
}

/// Every plugin in a CLAP bundle, and the parameters of one (`plugin_id`, or the first): JSON text.
#[pyfunction]
#[pyo3(signature = (path, plugin_id=None))]
pub fn clap_describe(path: &str, plugin_id: Option<&str>) -> PyResult<String> {
    let entry = open_entry(path)?;
    let descs = descriptors(&entry)?;
    let id = pick_id(&descs, plugin_id)?;
    let mut inst = instantiate(&entry, &id)?;
    let ps = list_params(&mut inst);
    let ins = channel_count(&mut inst, true);
    let outs = channel_count(&mut inst, false);
    Ok(json!({"plugins": descs, "plugin_id": id, "params": params_json(&ps), "inputs": ins, "outputs": outs}).to_string())
}

#[derive(Clone, Copy)]
enum Ev {
    Value { id: u32, v: f64 },
    Off { ch: u16, key: u16, nid: u32 },
    On { ch: u16, key: u16, nid: u32, vel: f64 },
    Mod { id: u32, ch: u16, key: u16, nid: u32, amount: f64 },
}

fn rank(e: &Ev) -> u8 {
    match e {
        Ev::Value { .. } => 0,
        Ev::Off { .. } => 1,
        Ev::On { .. } => 2,
        Ev::Mod { .. } => 3,
    }
}

fn points(v: &Value) -> PyResult<Vec<(f64, f64)>> {
    let arr = v.as_array().ok_or_else(|| err("points: a list of [seconds, value]"))?;
    let mut out = Vec::new();
    for p in arr {
        let t = p.get(0).and_then(Value::as_f64);
        let y = p.get(1).and_then(Value::as_f64);
        match (t, y) {
            (Some(t), Some(y)) if t.is_finite() && y.is_finite() => out.push((t, y)),
            _ => return Err(err("points: a list of [seconds, value] numbers")),
        }
    }
    if out.is_empty() {
        return Err(err("points: at least one [seconds, value]"));
    }
    out.sort_by(|a, b| a.0.partial_cmp(&b.0).unwrap());
    Ok(out)
}

fn interp(pts: &[(f64, f64)], t: f64) -> f64 {
    if t <= pts[0].0 {
        return pts[0].1;
    }
    for w in pts.windows(2) {
        if t <= w[1].0 {
            let u = (t - w[0].0) / (w[1].0 - w[0].0).max(1e-12);
            return w[0].1 + (w[1].1 - w[0].1) * u;
        }
    }
    pts[pts.len() - 1].1
}

/// Events of a moving value: one at every `step` frames from the first point to the last.
fn lane(pts: &[(f64, f64)], sr: f64, step: u64, frames: u64, mut make: impl FnMut(f64) -> Ev, out: &mut Vec<(u64, Ev)>) {
    let a = ((pts[0].0 * sr).round().max(0.0) as u64).min(frames.saturating_sub(1));
    let b = ((pts[pts.len() - 1].0 * sr).round().max(0.0) as u64).min(frames.saturating_sub(1));
    let mut f = a;
    loop {
        out.push((f, make(interp(pts, f as f64 / sr))));
        if f >= b {
            break;
        }
        f = (f + step).min(b);
    }
}

/// Render one job (JSON text). `input` is (frames, channels) float32 for an effect, None for an instrument;
/// `state` is a saved state to load first. Returns (audio (frames, channels), state after the render, report JSON).
#[pyfunction]
#[pyo3(signature = (job, input=None, state=None))]
pub fn clap_render<'py>(
    py: Python<'py>,
    job: &str,
    input: Option<PyReadonlyArray2<'py, f32>>,
    state: Option<Vec<u8>>,
) -> PyResult<(Bound<'py, PyArray2<f32>>, Bound<'py, PyBytes>, String)> {
    let job: Value = serde_json::from_str(job).map_err(err)?;
    let path = job["path"].as_str().ok_or_else(|| err("job.path is required"))?;
    let sr = job["sample_rate"].as_f64().unwrap_or(48000.0);
    let block = job["block"].as_u64().unwrap_or(256).clamp(16, 4096) as usize;
    let step = job["automation_step"].as_u64().unwrap_or(32).max(1);
    let entry = open_entry(path)?;
    let descs = descriptors(&entry)?;
    let id = pick_id(&descs, job["plugin_id"].as_str())?;
    let mut inst = instantiate(&entry, &id)?;
    let ps = list_params(&mut inst);
    let in_ch = channel_count(&mut inst, true);
    let out_ch = channel_count(&mut inst, false).max(1);

    let (x, n_in) = match &input {
        Some(a) => {
            let sh = a.shape();
            (Some(a.as_array().to_owned()), sh[0])
        }
        None => (None, 0),
    };
    let frames = job["frames"].as_u64().unwrap_or(n_in as u64).max(1);

    let mut warnings: Vec<String> = Vec::new();
    if let Some(bytes) = &state {
        let st = inst.access_shared_handler(|h| h.state.get().copied().flatten());
        match st {
            Some(st) => st.load(&mut inst.plugin_handle(), &mut Cursor::new(bytes.as_slice())).map_err(err)?,
            None => warnings.push("the plugin has no state extension: the saved state was not loaded".into()),
        }
    }

    // ---------------------------------------------------------------- the events of the whole render
    let mut evs: Vec<(u64, Ev)> = Vec::new();
    for p in job["params"].as_array().cloned().unwrap_or_default() {
        let key = p["param"].as_str().ok_or_else(|| err("params[]: \"param\" is a name or \"#id\""))?;
        let v = p["value"].as_f64().ok_or_else(|| err(format!("params[{key}]: \"value\" is a number")))?;
        let info = resolve(&ps, key)?;
        evs.push((0, Ev::Value { id: info.id, v: v.clamp(info.min, info.max) }));
    }
    for l in job["automation"].as_array().cloned().unwrap_or_default() {
        let key = l["param"].as_str().ok_or_else(|| err("automation[]: \"param\" is a name or \"#id\""))?;
        let info = resolve(&ps, key)?;
        let (id, lo, hi) = (info.id, info.min, info.max);
        lane(&points(&l["points"])?, sr, step, frames, |v| Ev::Value { id, v: v.clamp(lo, hi) }, &mut evs);
    }
    let mut keys: std::collections::HashMap<u32, (u16, u16)> = std::collections::HashMap::new();
    for (i, n) in job["notes"].as_array().cloned().unwrap_or_default().iter().enumerate() {
        let nid = n["id"].as_u64().unwrap_or(i as u64) as u32;
        let key = n["key"].as_u64().ok_or_else(|| err("notes[]: \"key\" is a MIDI key 0-127"))?.min(127) as u16;
        let ch = n["channel"].as_u64().unwrap_or(0).min(15) as u16;
        let vel = n["velocity"].as_f64().unwrap_or(0.8).clamp(0.0, 1.0);
        let t0 = n["start_s"].as_f64().ok_or_else(|| err("notes[]: \"start_s\" is required"))?;
        let d = n["dur_s"].as_f64().unwrap_or(0.5).max(0.001);
        let f0 = ((t0 * sr).round().max(0.0) as u64).min(frames - 1);
        let f1 = (((t0 + d) * sr).round().max(0.0) as u64).min(frames - 1).max(f0 + 1);
        evs.push((f0, Ev::On { ch, key, nid, vel }));
        evs.push((f1, Ev::Off { ch, key, nid }));
        keys.insert(nid, (ch, key));
    }
    for m in job["note_mods"].as_array().cloned().unwrap_or_default() {
        let nid = m["note_id"].as_u64().ok_or_else(|| err("note_mods[]: \"note_id\" is required"))? as u32;
        let (ch, key) = *keys.get(&nid).ok_or_else(|| err(format!("note_mods[]: no note with id {nid}")))?;
        let key_name = m["param"].as_str().ok_or_else(|| err("note_mods[]: \"param\" is a name or \"#id\""))?;
        let id = resolve(&ps, key_name)?.id;
        lane(&points(&m["points"])?, sr, step, frames, |amount| Ev::Mod { id, ch, key, nid, amount }, &mut evs);
    }
    evs.sort_by(|a, b| a.0.cmp(&b.0).then(rank(&a.1).cmp(&rank(&b.1))));

    // ---------------------------------------------------------------- activate and process, block by block
    let config = PluginAudioConfiguration { sample_rate: sr, min_frames_count: 1, max_frames_count: block as u32 };
    let stopped = inst.activate(|_, _| (), config).map_err(err)?;
    let mut proc = stopped.start_processing().map_err(err)?;
    let mut in_bufs: Vec<Vec<f32>> = vec![vec![0.0; block]; in_ch];
    let mut out_bufs: Vec<Vec<f32>> = vec![vec![0.0; block]; out_ch];
    let mut in_ports = AudioPorts::with_capacity(in_ch.max(1), 1);
    let mut out_ports = AudioPorts::with_capacity(out_ch, 1);
    let mut y = vec![0.0f32; frames as usize * out_ch];
    let mut ev_buf = EventBuffer::new();
    let mut out_ev = EventBuffer::new();
    let mut k = 0usize;
    let mut start = 0u64;
    let mut steady = 0u64;
    while start < frames {
        let len = ((frames - start) as usize).min(block);
        ev_buf.clear();
        while k < evs.len() && evs[k].0 < start + len as u64 {
            let t = (evs[k].0 - start) as u32;
            match evs[k].1 {
                Ev::Value { id, v } => ev_buf.push(&ParamValueEvent::new(t, ClapId::new(id), Pckn::match_all(), v)),
                Ev::On { ch, key, nid, vel } => ev_buf.push(&NoteOnEvent::new(t, Pckn::new(0u16, ch, key, nid), vel)),
                Ev::Off { ch, key, nid } => ev_buf.push(&NoteOffEvent::new(t, Pckn::new(0u16, ch, key, nid), 0.0)),
                Ev::Mod { id, ch, key, nid, amount } => {
                    ev_buf.push(&ParamModEvent::new(t, ClapId::new(id), Pckn::new(0u16, ch, key, nid), amount))
                }
            }
            k += 1;
        }
        for (c, b) in in_bufs.iter_mut().enumerate() {
            b.iter_mut().for_each(|s| *s = 0.0);
            if let Some(x) = &x {
                let cols = x.shape()[1];
                for i in 0..len {
                    let r = start as usize + i;
                    if r < x.shape()[0] && cols > 0 {
                        b[i] = x[[r, c.min(cols - 1)]];
                    }
                }
            }
        }
        out_ev.clear();
        {
            let ports_in: Vec<AudioPortBuffer<_, _>> = if in_ch > 0 {
                vec![AudioPortBuffer {
                    latency: 0,
                    channels: AudioPortBufferType::f32_input_only(
                        in_bufs.iter_mut().map(|b| InputChannel::variable(&mut b[..len])).collect::<Vec<_>>(),
                    ),
                }]
            } else {
                Vec::new()
            };
            let input_audio = in_ports.with_input_buffers(ports_in);
            let mut output_audio = out_ports.with_output_buffers([AudioPortBuffer {
                latency: 0,
                channels: AudioPortBufferType::f32_output_only(out_bufs.iter_mut().map(|b| &mut b[..len])),
            }]);
            proc.process(
                &input_audio,
                &mut output_audio,
                &InputEvents::from_buffer(&ev_buf),
                &mut OutputEvents::from_buffer(&mut out_ev),
                Some(steady),
                None,
            )
            .map_err(err)?;
        }
        for (c, b) in out_bufs.iter().enumerate() {
            for i in 0..len {
                let s = b[i];
                y[(start as usize + i) * out_ch + c] = if s.is_finite() { s } else { 0.0 };
            }
        }
        if inst.access_shared_handler(|h| h.callback.swap(false, Ordering::SeqCst)) {
            inst.call_on_main_thread_callback();
        }
        start += len as u64;
        steady += len as u64;
    }
    let stopped = proc.stop_processing();
    inst.deactivate(stopped);

    let mut saved: Vec<u8> = Vec::new();
    match inst.access_shared_handler(|h| h.state.get().copied().flatten()) {
        Some(st) => st.save(&mut inst.plugin_handle(), &mut saved).map_err(err)?,
        None => warnings.push("the plugin has no state extension: nothing was saved".into()),
    }
    let desc = descs.iter().find(|d| d["id"].as_str() == Some(id.as_str())).cloned().unwrap_or(Value::Null);
    let report = json!({"plugin": desc, "params": params_json(&ps), "inputs": in_ch, "outputs": out_ch,
                        "events": evs.len(), "frames": frames, "warnings": warnings});
    let arr = numpy::ndarray::Array2::from_shape_vec((frames as usize, out_ch), y).map_err(err)?;
    Ok((PyArray2::from_owned_array_bound(py, arr), PyBytes::new_bound(py, &saved), report.to_string()))
}
