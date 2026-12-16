//! ABI 11: an SFZ part rendered in the browser by the same sampler as the native engine (`sfz_core`), so a part
//! played by an SFZ library is heard in the preview without a server render.
//!
//! This runs in its own instance of preview_dsp.wasm inside a Web Worker (`sfz-worker.js`), never on the audio
//! thread: a render takes as long as it takes, then the stem goes to the preview worklet like any other stem.
//!
//! The calls, in order:
//! 1. `sfz_text_buf(n)` -> a byte buffer the page fills with UTF-8, then `sfz_set_text(slot, n)` keeps it
//!    (slot 0: the patch's text, `#include` already resolved by the server; 1: the patch's path, relative to its
//!    library, so sample paths come out relative too; 2: the track spec JSON, `sfz_core::spec`).
//! 2. `sfz_f64_buf(slot, n)` -> room for n f64 (slot 0: the dynamics curve every `sfz_set_dyn_hop` frames; 1: the
//!    round-robin draws), filled by the page.
//! 3. `sfz_plan()`: parses the patch and plans the track without audio. Returns how many samples the render needs
//!    that are not loaded yet (their paths, one a line, at `sfz_text_out_ptr` / `sfz_text_out_len`), or < 0 on an
//!    error (its words at the same place). The page fetches only those.
//! 4. Per missing sample, its path in slot 3 (`sfz_set_text(3, n)`), then either `sfz_sample_wav(n)` with the file's
//!    bytes in the text buffer (WAV is decoded here), or `sfz_sample_pcm(frames, channels, fs)` -> a f32 buffer the
//!    page fills with interleaved frames it decoded itself, then `sfz_sample_commit(loop_start, loop_end)`.
//! 5. `sfz_render()` -> the stem's frames (interleaved stereo f32 at `sfz_out_ptr`), or < 0 with the words at
//!    `sfz_text_out_ptr`. `sfz_release()` frees the stem and every filtered copy.
//!
//! Memory: decoded samples stay between renders (re-rendering an edited part fetches nothing), least recently used
//! first out once they pass `sfz_set_budget_mb` (default 384 MB); a render's filtered copies are freed after it.

use std::collections::HashMap;
use std::sync::Arc;

use sfz_core::parse::{parse, Patch, TextSource};
use sfz_core::render::{finish, place_at, plan_track, render_job, Cache, DynCurve, SampleSource};
use sfz_core::spec::read_spec;
use sfz_core::wav::{decode, Sample};

/// The patch text the page sent: `#include` was resolved by the server, so nothing else is read.
struct GivenText;

impl TextSource for GivenText {
    fn read_text(&mut self, _path: &str) -> Option<String> {
        None
    }
}

struct Held {
    sample: Arc<Sample>,
    used: u64,
}

/// Decoded samples by path, least recently used out first.
#[derive(Default)]
struct Store {
    held: HashMap<String, Held>,
    clock: u64,
    budget: usize,
}

impl Store {
    fn bytes(&self) -> usize {
        self.held.values().map(|h| h.sample.data.len() * 4).sum()
    }
    /// Make room under the budget, never dropping a sample in `keep` (the render needs it).
    fn evict(&mut self, keep: &[String]) {
        while self.bytes() > self.budget {
            let victim = self
                .held
                .iter()
                .filter(|(k, _)| !keep.contains(k))
                .min_by_key(|(_, h)| h.used)
                .map(|(k, _)| k.clone());
            match victim {
                Some(k) => {
                    self.held.remove(&k);
                }
                None => break,
            }
        }
    }
}

/// Samples from the store; a sample it lacks is noted, and (while planning) stood in for by one silent frame.
struct StoreSource<'a> {
    store: &'a mut Store,
    missing: Vec<String>,
    probe: bool,
}

impl SampleSource for StoreSource<'_> {
    fn load(&mut self, path: &str) -> Result<Arc<Sample>, String> {
        self.store.clock += 1;
        let now = self.store.clock;
        if let Some(h) = self.store.held.get_mut(path) {
            h.used = now;
            return Ok(h.sample.clone());
        }
        if !self.missing.iter().any(|m| m == path) {
            self.missing.push(path.to_string());
        }
        if self.probe {
            return Ok(Arc::new(Sample { data: vec![0.0; 2], frames: 1, fs: 44100.0, smpl_loop: None }));
        }
        Err(format!("sample {} was not loaded", sfz_core::parse::basename(path)))
    }
}

#[derive(Default)]
struct SfzPreview {
    text_in: Vec<u8>,
    texts: [String; 4],
    f64s: [Vec<f64>; 2],
    dyn_hop: usize,
    pcm: Vec<f32>,
    pcm_shape: (usize, usize, f64),
    text_out: Vec<u8>,
    out: Vec<f32>,
    store: Store,
    patch: Option<(String, Arc<Patch>)>,
    needed: Vec<String>,
}

static mut SFZ: Option<SfzPreview> = None;

#[allow(static_mut_refs)]
fn st() -> &'static mut SfzPreview {
    unsafe {
        if SFZ.is_none() {
            SFZ = Some(SfzPreview { store: Store { budget: 384 << 20, ..Default::default() }, ..Default::default() });
        }
        SFZ.as_mut().unwrap()
    }
}

fn say(s: &mut SfzPreview, msg: &str) {
    s.text_out = msg.as_bytes().to_vec();
}

impl SfzPreview {
    fn patch(&mut self) -> Result<Arc<Patch>, String> {
        let key = format!("{}\u{0}{}", self.texts[1], self.texts[0]);
        if let Some((k, p)) = &self.patch {
            if *k == key {
                return Ok(p.clone());
            }
        }
        let p = Arc::new(parse(&mut GivenText, &self.texts[1], Some(self.texts[0].clone()))?);
        self.patch = Some((key, p.clone()));
        Ok(p)
    }

    fn inputs(&mut self) -> Result<(Arc<Patch>, sfz_core::render::Params, Vec<sfz_core::render::Event>, DynCurve), String> {
        let patch = self.patch()?;
        let (mut params, events) = read_spec(&self.texts[2])?;
        params.rand_stream = self.f64s[1].clone();
        let dynv = DynCurve { hop: self.dyn_hop, vals: self.f64s[0].clone() };
        Ok((patch, params, events, dynv))
    }

    fn plan(&mut self) -> Result<usize, String> {
        let (patch, params, events, dynv) = self.inputs()?;
        let mut src = StoreSource { store: &mut self.store, missing: Vec::new(), probe: true };
        plan_track(&patch, &events, &params, &dynv, &mut src, &mut Cache::new(0))?;
        // every sample the track plays, loaded or not, is kept through the render
        let mut needed: Vec<String> = Vec::new();
        for r in patch.regions.iter() {
            if let Some(p) = &r.sample {
                if src.store.held.contains_key(p) && !needed.contains(p) {
                    needed.push(p.clone());
                }
            }
        }
        let missing = src.missing;
        needed.extend(missing.iter().cloned());
        self.needed = needed;
        self.text_out = missing.join("\n").into_bytes();
        Ok(missing.len())
    }

    fn keep(&mut self, sample: Sample) -> i32 {
        let path = self.texts[3].clone();
        self.store.clock += 1;
        let used = self.store.clock;
        self.store.held.insert(path, Held { sample: Arc::new(sample), used });
        let keep = self.needed.clone();
        self.store.evict(&keep);
        0
    }

    fn render(&mut self) -> Result<usize, String> {
        let (patch, params, events, dynv) = self.inputs()?;
        let mut src = StoreSource { store: &mut self.store, missing: Vec::new(), probe: false };
        let mut cache = Cache::new(0);
        let plan = plan_track(&patch, &events, &params, &dynv, &mut src, &mut cache)?;
        let n = plan.n;
        self.out = Vec::new();
        let mut out = vec![0f32; n * 2];
        for job in &plan.jobs {
            let y = render_job((&events, &params, &dynv, &patch), job);
            place_at(&mut out, n, job.at, params.sr, &y);
        }
        finish(&mut out, &params);
        drop(cache);
        self.out = out;
        Ok(n)
    }
}

#[no_mangle]
pub extern "C" fn sfz_text_buf(n: u32) -> *mut u8 {
    let s = st();
    s.text_in.clear();
    s.text_in.resize(n as usize, 0);
    s.text_in.as_mut_ptr()
}

/// Keep the first `n` bytes of the text buffer in `slot` (0 patch text, 1 patch path, 2 spec JSON, 3 sample path).
#[no_mangle]
pub extern "C" fn sfz_set_text(slot: u32, n: u32) -> i32 {
    let s = st();
    let n = (n as usize).min(s.text_in.len());
    match s.texts.get_mut(slot as usize) {
        Some(t) => {
            *t = String::from_utf8_lossy(&s.text_in[..n]).into_owned();
            0
        }
        None => -1,
    }
}

#[no_mangle]
pub extern "C" fn sfz_f64_buf(slot: u32, n: u32) -> *mut f64 {
    let s = st();
    let v = &mut s.f64s[(slot as usize).min(1)];
    v.clear();
    v.resize(n as usize, 0.0);
    v.as_mut_ptr()
}

#[no_mangle]
pub extern "C" fn sfz_set_dyn_hop(hop: u32) {
    st().dyn_hop = hop as usize;
}

/// The decoded-sample budget, in MB (least recently used samples leave past it).
#[no_mangle]
pub extern "C" fn sfz_set_budget_mb(mb: u32) {
    let s = st();
    s.store.budget = (mb.max(16) as usize) << 20;
    let keep = s.needed.clone();
    s.store.evict(&keep);
}

#[no_mangle]
pub extern "C" fn sfz_plan() -> i32 {
    let s = st();
    match s.plan() {
        Ok(n) => n as i32,
        Err(e) => {
            say(s, &e);
            -1
        }
    }
}

#[no_mangle]
pub extern "C" fn sfz_text_out_ptr() -> *const u8 {
    st().text_out.as_ptr()
}

#[no_mangle]
pub extern "C" fn sfz_text_out_len() -> u32 {
    st().text_out.len() as u32
}

/// The sample at the path in slot 3 is the WAV file in the first `n` bytes of the text buffer.
#[no_mangle]
pub extern "C" fn sfz_sample_wav(n: u32) -> i32 {
    let s = st();
    let n = (n as usize).min(s.text_in.len());
    let got = decode(&s.text_in[..n]);
    s.text_in = Vec::new();
    match got {
        Ok(smp) if smp.frames > 0 => s.keep(smp),
        Ok(_) => {
            say(s, "the sample is empty");
            -2
        }
        Err(e) => {
            say(s, &e);
            -1
        }
    }
}

/// Room for a sample the page decoded itself: `frames` interleaved frames of `channels` channels at `fs`.
#[no_mangle]
pub extern "C" fn sfz_sample_pcm(frames: u32, channels: u32, fs: f64) -> *mut f32 {
    let s = st();
    let ch = channels.max(1) as usize;
    s.pcm = vec![0.0; frames as usize * ch];
    s.pcm_shape = (frames as usize, ch, fs);
    s.pcm.as_mut_ptr()
}

/// Keep the decoded sample for the path in slot 3; a loop end <= its start means the file has no loop.
#[no_mangle]
pub extern "C" fn sfz_sample_commit(loop_start: i32, loop_end: i32) -> i32 {
    let s = st();
    let (_frames, ch, fs) = s.pcm_shape;
    let lp = if loop_end > loop_start && loop_start >= 0 { Some((loop_start as usize, loop_end as usize)) } else { None };
    let pcm = std::mem::take(&mut s.pcm);
    match Sample::from_interleaved(&pcm, ch, fs, lp) {
        Ok(smp) if smp.frames > 0 => s.keep(smp),
        Ok(_) => {
            say(s, "the sample is empty");
            -2
        }
        Err(e) => {
            say(s, &e);
            -1
        }
    }
}

#[no_mangle]
pub extern "C" fn sfz_render() -> i32 {
    let s = st();
    match s.render() {
        Ok(n) => n as i32,
        Err(e) => {
            say(s, &e);
            -1
        }
    }
}

#[no_mangle]
pub extern "C" fn sfz_out_ptr() -> *const f32 {
    st().out.as_ptr()
}

/// Frees the stem and the inputs (the decoded samples stay, under the budget).
#[no_mangle]
pub extern "C" fn sfz_release() {
    let s = st();
    s.out = Vec::new();
    s.pcm = Vec::new();
    s.text_in = Vec::new();
    s.f64s = [Vec::new(), Vec::new()];
    s.needed.clear();
    let keep: Vec<String> = Vec::new();
    s.store.evict(&keep);
}

/// Drops every decoded sample too.
#[no_mangle]
pub extern "C" fn sfz_forget() {
    unsafe {
        SFZ = None;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn wav_bytes(frames: usize, fs: u32) -> Vec<u8> {
        let mut b = Vec::new();
        let data_len = frames * 2;
        b.extend_from_slice(b"RIFF");
        b.extend_from_slice(&((36 + data_len) as u32).to_le_bytes());
        b.extend_from_slice(b"WAVEfmt ");
        b.extend_from_slice(&16u32.to_le_bytes());
        b.extend_from_slice(&1u16.to_le_bytes());
        b.extend_from_slice(&1u16.to_le_bytes());
        b.extend_from_slice(&fs.to_le_bytes());
        b.extend_from_slice(&(fs * 2).to_le_bytes());
        b.extend_from_slice(&2u16.to_le_bytes());
        b.extend_from_slice(&16u16.to_le_bytes());
        b.extend_from_slice(b"data");
        b.extend_from_slice(&(data_len as u32).to_le_bytes());
        for i in 0..frames {
            let v = ((i as f64 * 440.0 * 2.0 * std::f64::consts::PI / fs as f64).sin() * 12000.0) as i16;
            b.extend_from_slice(&v.to_le_bytes());
        }
        b
    }

    fn put(slot: u32, text: &str) {
        let p = sfz_text_buf(text.len() as u32);
        unsafe { std::ptr::copy_nonoverlapping(text.as_ptr(), p, text.len()) };
        assert_eq!(sfz_set_text(slot, text.len() as u32), 0);
    }

    #[test]
    fn plans_loads_and_renders() {
        sfz_forget();
        put(0, "<region> sample=s/a4.wav pitch_keycenter=69 lokey=0 hikey=127 ampeg_release=0.1");
        put(1, "Strings/violin.sfz");
        put(2, r#"{"sr": 22050, "tail_s": 0.5, "ccn": null, "events": [[0.1, 69, 100, 0.6, 0, -1, 0, null], [0.4, 72, 90, 0.9, 0, -1, 0, null]]}"#);
        sfz_f64_buf(0, 0);
        sfz_f64_buf(1, 0);
        assert_eq!(sfz_plan(), 1);
        let need = String::from_utf8(st().text_out.clone()).unwrap();
        assert_eq!(need, "Strings/s/a4.wav");
        assert!(sfz_render() < 0, "a render with a sample missing is refused");
        put(3, &need);
        let wav = wav_bytes(22050, 22050);
        let p = sfz_text_buf(wav.len() as u32);
        unsafe { std::ptr::copy_nonoverlapping(wav.as_ptr(), p, wav.len()) };
        assert_eq!(sfz_sample_wav(wav.len() as u32), 0);
        assert_eq!(sfz_plan(), 0, "nothing left to fetch");
        let n = sfz_render();
        assert!(n as f64 >= (0.9 + 0.5) * 22050.0, "{n}");
        let out = unsafe { std::slice::from_raw_parts(sfz_out_ptr(), n as usize * 2) };
        let peak = out.iter().fold(0f32, |a, &x| a.max(x.abs()));
        assert!(peak > 0.05 && out.iter().all(|x| x.is_finite()), "peak {peak}");
        // the first note starts at 0.1 s
        assert!(out[..(0.09 * 22050.0) as usize * 2].iter().all(|x| *x == 0.0));
        sfz_release();
        assert!(st().out.is_empty());
        // the sample stays under the budget, so a re-render fetches nothing
        assert_eq!(sfz_plan(), 0);
        sfz_set_budget_mb(16);
        sfz_release();
        sfz_forget();
    }
}
