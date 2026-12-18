// audio.js - live preview. One chain per stem in the engine's order (mix_engine/chains.process_chain, then
// placement._place), one shared room bus, one master chain. Where the browser cannot match the engine the node is an
// approximation and the UI says so; the offline render stays the reference.
//
//   source (stem WAV, or a note sketch when the project has no stems)
//   -> stage gain (telemetry stage_gain_db: what chains.gain_stage would apply)
//   -> role chain EQ + mix inst_eq + preset EQ  (BiquadFilterNode)   -> compressor (DynamicsCompressorNode)
//   -> fx: preset chain, then mix '*', '@role', named                 (fx.js)
//   -> level gain_db -> mute/solo
//   -> distance: one-pole air low-pass  max(min_cut, min(0.45 sr, 22000 / (1 + damp (d - ref))))   (dsp_utils._air_absorb)
//                direct gain 1 / (1 + falloff (d - 1))                                                (dsp_utils._direct_gain)
//   -> speakers: balance pan = sin(az), L = cos(th) sqrt2, R = sin(th) sqrt2, th = (pan+1) pi/4      (_pan_inplace legacy)
//      headphones: PannerNode HRTF on the (az, el) direction (the engine's measured/analytic HRTF differs)
//   send: reverb x (1 - dryness for recorded_wet) x clip((d/ref)^0.65, 0.7, 2.2)                      (reverb_send_level)
// A part with a trajectory (spatial.trajectory) moves: its air cutoff, direct gain, pan (or HRTF direction) and send
// are automated along the path (motion.js), the air filter being an exact one-pole AudioWorklet so its cutoff can move.
// A space with scenes gets one room per scene, each weighted over time as hoa.scene_weights does; on a mix that does
// not use the ambisonic bus the engine renders neither, and neither does the preview. Doppler is not previewed.
//
// The WASM engine (preview_dsp.wasm, preview-worklet.js) plays a rendered stem instead of its Web Audio chain when it
// can do the whole chain: stage gain, EQ bands and compressor (the engine's RBJ / feed-forward math), level, air,
// direct gain, balance pan and the room send. A part with insert effects is pre-rendered ("printed") through its own
// Web Audio chain (stage, EQ, compressor, every effect) in an OfflineAudioContext and that print plays in the engine,
// so its groups, sends, keys and room stay in one real-time graph on one clock (_print). Until its print is current
// (loading, or an edit being re-printed) the part plays live on its Web Audio chain and hands over with a short
// crossfade, never a restart (_refreshOwners). On headphones (ABI 7, order 5 since ABI 12) the engine encodes its parts
// into the render's order-5 field and decodes it with the piece's own MagLS filters (projectdocs.headphone_filters:
// the head set and decoder settings the render uses), turned by setRotation; until those filters arrive, headphone
// parts stay on the PannerNode HRTF. On a speaker layout (ABI 12, any channel count, 36 included) the same field is
// decoded by the render's AllRAD matrix (projectdocs.layout_decoder) to the layout's speakers for the fold, mono and
// solo monitors and the speaker meters, and the room monitor hears the field through the MagLS head filters: one
// matrix in the engine, where rig.js built hundreds of browser nodes. rig.js plays only until that decoder is in.
// Insert effects are printed by the engine itself (POST /live/print, fx_engine, enginePrint) when it can; the
// browser's offline print is the fallback. Stems are packed to 16-bit in a worker, off the main thread.
//
// One room for every part: the shared room's convolver plays the space's own impulse response, the one the render's
// stereo bus builds (rooms.py impulse -> mix_engine.dsp_utils.make_ir: image taps, a ray-traced or Eyring tail, any
// coupled or surreal layer), fetched after load and swapped in for the quick synthetic IR. The WASM engine hands its
// summed room send out as a second output (ABI 4, 'room-external') into the same convolver, so WASM parts and Web
// Audio parts are heard in one room. `?wasmroom=fdn` keeps the engine's own 8-line FDN instead.
//
// The routing graph (ABI 10, 'graph'): the engine runs the score's buses for the parts it plays (routing.previewGraph:
// each group's and aux's level, mute, sends, room and effects, keyed by parts or buses as written), so those parts
// fold only their VCAs into their level (graphOwns); a part on its Web Audio chain keeps its groups folded in.

import { SUPPORT, buildEffect, dbToGain, makeIR } from './fx.js';
import { modelNoteNamed } from './modelvoice.js';
import { loadPlugins, pluginContext } from './plugins.js';
import { sceneWeights } from './motion.js';
import { installed, mains, vbap } from './layouts.js';
import { buildRig, lr4 } from './rig.js';
import { panGains, sampled as laneSampled, shape as laneShape, valueAt as laneAt } from './automation.js';
import { gainAt as clipGainAt } from './cliplayers.js';
import { previewGraph } from './routing.js';
import * as rendercache from './rendercache.js';
import { BLOCK, carryPeaks, hasPeaks, peakBlocks, peaksOf, setPeaks } from './peaks.js';

const ONE_POLE = `class OnePole extends AudioWorkletProcessor {
  static get parameterDescriptors() { return [{ name: 'cutoff', defaultValue: 22050, minValue: 10, maxValue: 96000, automationRate: 'k-rate' }]; }
  constructor() { super(); this.z = [0, 0]; }
  process(ins, outs, p) {
    const i = ins[0], o = outs[0];
    if (!i || !i.length) return true;
    const fc = p.cutoff[0], off = fc >= sampleRate * 0.449, a = Math.exp(-2 * Math.PI * fc / sampleRate);
    for (let c = 0; c < o.length; c++) {
      const x = i[Math.min(c, i.length - 1)], y = o[c];
      if (off) { y.set(x); this.z[c] = x[x.length - 1]; continue; }
      let z = this.z[c] || 0;
      for (let n = 0; n < x.length; n++) { z = (1 - a) * x[n] + a * z; y[n] = z; }
      this.z[c] = z;
    }
    return true;
  }
}
registerProcessor('one-pole', OnePole);`;
const WASM_MAX_STEMS = 256;     // the engine's stem table (wasm max_stems); parts beyond it play through Web Audio
const WASM_ROOM_RETURN = 0.4;    // the WASM room return: same tail-to-dry ratio as the previous engine at equal sends
const CURVE_HZ = 50;           // automation points per second along a path
const POSE_HZ = 100;           // pose-track points per second sent to the WASM worklet (it interpolates per quantum)
const SKETCH_DB = -12;
// EQ band type -> the WASM engine's RBJ kind (0 peak, 1 high-pass, 2 low-pass, 3 low shelf, 4 high shelf)
const WASM_EQ_KIND = { peak: 0, bell: 0, notch: 0, hp: 1, highpass: 1, lp: 2, lowpass: 2, lowshelf: 3, highshelf: 4 };         // the RMS of one sketch voice at velocity 100, dBFS
// a stem's loudness where it plays: the 90th percentile of its 50 ms RMS frames (silence and fades do not pull it down)
// The sample rate written in a FLAC (STREAMINFO) or Ogg Vorbis (identification header) file, or 0 when unknown.
function nativeRate(b) {
  const tag = (i, s) => [...s].every((c, k) => b[i + k] === c.charCodeAt(0));
  if (b.length > 21 && tag(0, 'fLaC')) return (b[18] << 12) | (b[19] << 4) | (b[20] >> 4);
  if (b.length > 64 && tag(0, 'OggS')) {
    for (let i = 27; i < Math.min(b.length - 16, 512); i++) {
      if (b[i] === 1 && tag(i + 1, 'vorbis')) return (b[i + 12] | (b[i + 13] << 8) | (b[i + 14] << 16) | (b[i + 15] << 24)) >>> 0;
    }
  }
  return 0;
}

function activeDb(buf) {
  return activeDbOf(buf.getChannelData(0), buf.numberOfChannels > 1 ? buf.getChannelData(1) : null, buf.sampleRate);
}
// (the same arithmetic runs in the packing worker below, which is where a loaded stem is measured: it is a full pass)
function activeDbOf(x, y0, sr) {
  const y = y0 || x, n = Math.round(sr * 0.05), fr = [];
  for (let i = 0; i + n <= x.length; i += n) {
    let s = 0; for (let j = i; j < i + n; j += 4) s += (x[j] * x[j] + y[j] * y[j]) / 2;
    const db = 10 * Math.log10(s / (n / 4) + 1e-12); if (db > -70) fr.push(db);
  }
  if (!fr.length) return null;
  fr.sort((a, b) => a - b); return fr[Math.floor(fr.length * 0.9)];
}

const EQ_TYPE = { peak: 'peaking', bell: 'peaking', notch: 'notch', hp: 'highpass', lp: 'lowpass',
  lowshelf: 'lowshelf', highshelf: 'highshelf' };

export function bandNode(ctx, b) {
  const f = ctx.createBiquadFilter();
  f.type = EQ_TYPE[b.type] || 'peaking';
  f.frequency.value = Math.min(ctx.sampleRate * 0.45, Math.max(10, b.f || b.freq || 1000));
  const peakish = f.type === 'peaking' || f.type === 'notch';
  f.Q.value = b.q != null ? b.q : (peakish ? 1.0 : 0.707);
  if (f.type === 'lowshelf' || f.type === 'highshelf') f.Q.value = 0.707;   // the shelf's slope is fixed in Web Audio
  f.gain.value = b.gain || 0;
  return f;
}

// A part's EQ as the final mix runs it (mix_engine/dsp_utils.eq_object over _band): q 1 and gain 0 unless given, a
// pass filter at Butterworth Q, and a pass band with an `order` as that many Butterworth poles (dsp.slope_filter).
// Returns [[kind, f, gain_db, q], ...] for the WASM engine.
export function wasmBands(bands) {
  const out = [];
  for (const b of bands) {
    if (!b || b._bypass) continue;
    const kind = WASM_EQ_KIND[b.type || 'peak'];
    if (kind == null) continue;
    const f = Number(b.f ?? b.freq ?? 1000);
    if (!(f > 0)) continue;
    if (kind === 1 || kind === 2) {
      const n = Math.max(2, Math.round(Number(b.order) || 2)), m = Math.ceil(n / 2), N = 2 * m;
      for (let k = 0; k < m; k++) out.push([kind, f, 0, 1 / (2 * Math.sin(Math.PI * (2 * k + 1) / (2 * N)))]);
    } else {
      out.push([kind, f, Number(b.gain ?? 0) || 0, Number(b.q ?? 1) || 1]);
    }
  }
  return out;
}

// A DynamicsCompressorNode adds its own make-up gain, (1 / the curve's gain at 0 dBFS) ^ 0.6 (Web Audio spec,
// "makeup gain"); the engine's compressors (pedalboard, mix_fx) add none. This gain after the node takes it back off,
// so a compressed part is not ~7 dB louder in the preview than in the render (exact at knee 0, close with a soft knee).
export function compMakeupUndo(thrDb, ratio) {
  const thr = Math.min(0, Number(thrDb) || 0), r = Math.max(1, Number(ratio) || 1);
  return Math.pow(10, ((thr - thr / r) / 20) * 0.6);
}

export function sendLevel(v, mix) {
  const dry = v.library_profile === 'recorded_wet' ? ((mix.recorded_wet || {}).input_dryness ?? 0.75) : 0;
  const law = mix.distance_law || {};
  const ref = law.air_absorption_ref_distance || 1.5;
  const d = Math.max(0.5, (v.spatial || {}).distance ?? 1.5);
  const scale = (v.spatial && Object.keys(v.spatial).length) ? Math.min(2.2, Math.max(0.7, Math.pow(d / ref, 0.65))) : 1;
  return (v.send || 0) * (1 - dry) * scale;
}

export function airCutoff(d, law, sr) {
  const ref = law.air_absorption_ref_distance ?? 1.5, damp = law.air_absorption_damping ?? 0.4;
  const minCut = law.min_air_cutoff_hz ?? 3200;
  if (d <= ref) return null;
  return Math.max(minCut, Math.min(sr * 0.45, 22000 / (1 + damp * (d - ref))));
}

export function directGain(d, law) {
  const fall = law.direct_falloff_scale ?? 0.18;
  return d > 1 ? 1 / (1 + fall * (d - 1)) : 1;
}

const ROLE_VOICE = {
  bass: 'sine', sub: 'sine', drone: 'sine', pad: 'sawtooth', chord: 'sawtooth', texture: 'sawtooth',
  melody: 'triangle', lead: 'triangle', vocal: 'triangle', counter: 'triangle', arp: 'square', ostinato: 'square',
};

function dirXYZ(az, el) {
  const r = Math.PI / 180, ce = Math.cos(el * r);
  return [ce * Math.sin(az * r), Math.sin(el * r), -ce * Math.cos(az * r)];
}


// Live preview (not the render): plain stereo, and a part's insert effects running live on its Web Audio chain.
// The 3D, degree and HRTF settings are kept as they are and still go to the render and the export; only what the
// live preview plays changes. LIVE_STEREO: the engine pans every part (azimuth -> equal-power pan, distance -> gain and
// air), with no order-5 field, no MagLS head filters, no browser HRTF panners and no speaker-layout decode per block
// (those were the crackles). LIVE_FX: a part with insert effects plays its plain stem through those effects live, so an
// edit is heard at once, instead of a print (server or offline) that only lands after the edit. Effects that can only
// run in a render pass dry in the preview. localStorage LIVE_STEREO=off / LIVE_FX=print bring back the old preview.
const LS = typeof localStorage !== 'undefined' ? localStorage : null;
export const LIVE_STEREO = !(LS && LS.getItem('LIVE_STEREO') === 'off');
export const LIVE_FX = !(LS && LS.getItem('LIVE_FX') === 'print');

// The engine's print of a part's chain (POST /live/print, docs/LIVE-PLUGINS.md), when it matches the chain now.
// With live effects the preview plays the plain stem through the effects instead (a print would apply them twice).
export function printedUrl(t) {
  if (LIVE_FX) return null;
  const p = t && t.fx_print;
  return p && p.printed && p.current && !p.off ? p.url : null;
}

const PRINT_BROWSER_JOBS = 1;          // offline renders of a part's chain in flight at once: measured, more than one gained nothing (the engine's prints share 3 server workers)
// What stays of a stem the engine plays on its own: its size and its outline, not its 32-bit samples (an hour of stems
// is a gigabyte of them). Anything that needs samples asks audio.stemData(name), which decodes the stem again.
export class ReleasedBuffer {
  constructor(buf) { this.released = true; this.length = buf.length; this.sampleRate = buf.sampleRate; this.numberOfChannels = buf.numberOfChannels; this.duration = buf.duration; }
  getChannelData() { throw new Error('this stem was released from memory: ask audio.stemData(name) for its samples'); }
  copyFromChannel() { this.getChannelData(); }
}
const KEEP_BUFFERS = typeof localStorage !== 'undefined' && localStorage.getItem('MIXER_KEEP_BUFFERS') === '1';   // opt out of releasing stems

export class AudioEngine {
  constructor() {
    this.ctx = null; this.session = null; this.library = null;
    this.chains = new Map(); this._stemGen = new Map(); this.buffers = new Map(); this.stemDb = new Map(); this.sources = [];
    this.playing = false; this.pos0 = 0; this.t0 = 0; this.mode = 'stems'; this.route = 'speakers';
    // the WASM headphone monitor: {key, ok} once the piece's decoder is loaded; the listener's turn in degrees
    this.wasmBinaural = null; this.rotation = { yaw: 0, pitch: 0, roll: 0 };
    // ABI 12, a speaker layout in the engine: {key, ok, names, error}; the raw AllRAD rows per speaker set (cache)
    this.wasmLayout = null; this._decCache = new Map(); this.wasmSpk = null;
    this.enginePrint = null;       // (track) => Promise: the engine prints the part's inserts (app.js, POST /live/print)
    this._enginePrintBad = new Set();
    this._packer = null; this._packQ = []; this._packSeq = 0;
    this._moveQ = new Map(); this._moveRaf = 0; this._moveSettle = new Map();
    this.onHeadphones = null;          // called when headphoneState() changes (the Head menu redraws its status)
    // A project whose session takes seconds to build (a big band of parts, a long piece) leaves the page interactive
    // before its graph exists: `st.S` is set first, so Play used to start a transport against a half-built or absent
    // graph and the UI moved in silence. `ready` resolves only when the graph and the stems are in place.
    this.loading = false; this.ready = Promise.resolve();
    this.volume = 0.8; this.onEnded = null; this.timer = null; this.noteCursor = new Map();
    // edited parts: name -> [[start_s, dur_s, pitch, vel]] played as the note sketch (a rendered stem holds the old
    // notes until the next render); a recorded part (t.audio) always plays as clips: name -> [[start_s, dur_s, offset_s, gain]]
    this.noteOverride = new Map(); this.clipOverride = new Map();
    this.wasm = null; this.wasmTimer = null; this.wasmStems = new Set(); this._wasmWorkletAdded = false;
    this.wasmMotion = new Map();   // stemIdx -> the chain motion whose pose track the worklet holds
    this._stemTok = new Map();
    this.sfzLocal = new Set();     // parts whose stem the page rendered itself (sfz-worker.js): it starts at 0 s
    this.componentsMixUrl = (pid) => `/api/project/${pid}/components/mix`;
    this.sfzSourceOf = null;       // () => {preview, sample, score}: the URLs of mixer-ui/api/sfzpreview.py for the project
    this._sfzWorkers = []; this._sfzJobs = new Map(); this._sfzSeq = 0;
    // parts with insert effects play a print of their pre-fader chain in the engine: name -> {key, failed}
    this.prints = new Map(); this._printTimers = new Map(); this._printQs = new Map(); 
    this._bufIds = new WeakMap(); this._bufSeq = 0;
    this._wasmCopying = new Set();   // parts whose stem the worklet is still copying in (they play live meanwhile)
    // what the listener hears lags what is rendered by the output latency (device buffer, Bluetooth, OS mixer):
    // heardPosition() maps the moment the speakers play to a song position; avOffsetMs is a hand trim on top of it
    this.avOffsetMs = 0; this._clk = null; this._lastHeard = 0;
    this.onNotice = null;          // (message) => void: something the user should know (an out-of-date engine build)
    this.lanesOf = null;           // (track) => {gain_db, pan, send: [[s, value, shape], ...]}: the score's automation in seconds
    this.clipFadeOf = null;        // (track, clip index) => {fade_in_s, fade_out_s, shape}
    this.clipLayersOf = null;      // (track, clip index) => the clip's layers (scripts/clip_layers.py), or null
    this._reversed = new Map();    // file buffer -> the same buffer backwards, for reversed clips
    this._peaks = new Map();       // 'name|from|to' -> the clip stretch's peak, for normalise
    this._noticed = new Set();
  }

  _notice(msg) {
    if (!msg || this._noticed.has(msg)) return;
    this._noticed.add(msg);
    console.warn(msg);
    if (this.onNotice) try { this.onNotice(msg); } catch { /* */ }
  }

  // SFZ parts (VSCO CE and every other SFZ library) rendered in the browser by the engine's own sampler (sfz_core in
  // sfz-worker.js) in place of the server's stems: on by default, so a note edit is heard at once.
  // ?sfz=engine or localStorage SFZ_PREVIEW=engine keeps the server's stems.
  _sfzBrowser() {
    try {
      if (typeof window === 'undefined' || typeof Worker === 'undefined' || !this.sfzSourceOf) return false;
      const q = new URLSearchParams(window.location.search).get('sfz');
      if (q) return q !== 'engine';
      return !(window.localStorage && window.localStorage.getItem('SFZ_PREVIEW') === 'engine');
    } catch { return false; }
  }

  _useWasmPreview() {
    try {
      if (typeof window === 'undefined') return false;
      const q = new URLSearchParams(window.location.search).get('preview');
      if (q === 'webaudio') return false;
      if (window.localStorage && window.localStorage.getItem('PREVIEW_ENGINE') === 'webaudio') return false;
      return true;
    } catch { return true; }
  }

  async _initWasm(ctx, session) {
    if (this.wasm && this.wasm.node) {
      try { this.wasm.node.port.postMessage({ type: 'dispose' }); } catch { /* */ }
      for (const h of this.wasm.helpers || []) { try { h.w.terminate(); } catch { /* */ } }
      try { this.wasm.node.disconnect(); } catch { /* */ }
    }
    this.wasm = null;
    this.wasmStems.clear();
    this.wasmMeters = null;
    this.wasmSyncPos = null;
    this.wasmSyncAt = 0;
    this.wasmSyncRun = true;
    this.wasmMotion.clear();
    this.prints.clear(); this._wasmCopying.clear();
    for (const tm of this._printTimers.values()) clearTimeout(tm);
    this._printTimers.clear();
    if (!this._useWasmPreview() || !ctx.audioWorklet) return;
    try {
      const base = (typeof window !== 'undefined' && window.__apiBase) || '';
      const res = await fetch(base + '/wasm/preview_dsp.wasm');
      if (!res.ok) return;
      const wasmBytes = await res.arrayBuffer();
      if (!this._wasmWorkletAdded) {
        await ctx.audioWorklet.addModule('./js/preview-worklet.js');
        this._wasmWorkletAdded = true;
      }
      const node = new AudioWorkletNode(ctx, 'musicgen-preview-worklet', {
        numberOfInputs: 0, numberOfOutputs: 2, outputChannelCount: [2, 2],
      });
      const numStems = Math.max(1, Math.min(WASM_MAX_STEMS, (session.tracks || []).length));
      let helperBytes = null;
      const maxSamples = Math.max(ctx.sampleRate, Math.ceil(((session.duration_s || 0) + 4) * ctx.sampleRate));
      const ok = await new Promise((resolve) => {
        const timer = setTimeout(() => { console.warn('wasm preview init timed out'); resolve(false); }, 10000);
        node.port.onmessage = (ev) => {
          const d = ev.data;
          if (!d) return;
          if (d.type === 'ready') {
            clearTimeout(timer);
            if (!d.ok) this._notice(`Fast preview engine off, using the slower browser mixer: ${d.error || 'init failed'}`);
            resolve(!!d.ok);
          } else if (d.type === 'binaural-ready') {
            if (!this.wasm || this.wasm.node !== node) return;
            const ok = !!d.ok && this.wasmBinaural && this.wasmBinaural.key === d.key;
            if (!ok) {
              if (!d.ok && this.wasmBinaural && this.wasmBinaural.key === d.key) {
                this.wasmBinaural.error = `the engine refused the decoder filters (code ${d.code})`;
                this._notice('Headphone preview uses the browser HRTF: the decoder filters were refused');
                this._headChanged();
              }
              return;
            }
            this.wasmBinaural.ok = true;
            this._headChanged();
            if (this._phones() || this._rigLive()) this.rebuildAll();
          } else if (d.type === 'layout-ready') {
            if (!this.wasm || this.wasm.node !== node || !this.wasmLayout || this.wasmLayout.key !== d.key) return;
            if (d.ok) { this.wasmLayout.ok = true; this.rebuildAll(); }
            else { this.wasmLayout.error = `the engine refused the layout decoder (code ${d.code})`; this._notice('Speaker layout plays on the browser mixer: ' + this.wasmLayout.error); }
          } else if (d.type === 'graph-status') {
            if (!this.wasm || this.wasm.node !== node) return;
            this.wasm.graphOk = !!d.ok;
            if (!d.ok) { this._notice('The preview could not run the routing (a loop?): groups play as levels'); this._graphChanged(); }
          } else if (d.type === 'stem-error') {
            // the engine could not take this stem (memory): hand the part back to its Web Audio chain
            const name = this.wasm && this.wasm.nameByIdx[d.stemIdx];
            console.warn('wasm preview could not load stem', name, d.code);
            if (name != null) {
              this.wasmStems.delete(name); this._wasmCopying.delete(name);
              this._refreshOwners();          // it plays on, live, from where the transport is (no restart)
            }
          } else if (d.type === 'stem-ready') {
            // the stem is in: the part leaves its live Web Audio chain for the engine with a short crossfade
            if (!this.wasm || this.wasm.node !== node) return;
            const name = this.wasm.nameByIdx[d.stemIdx];
            if (name != null && this._wasmCopying.delete(name)) { this._refreshOwners(); this.scheduleRelease(); }
          } else if (d.type === 'telemetry') {
            if (!this.wasm || this.wasm.node !== node) return;     // a replaced engine's late message
            if (d.meters) this.wasmMeters = this._mergeMeters(d.meters);
            if (d.speakers) this.wasmSpk = d.speakers;
            // the worklet's playhead at the start of a render quantum, and that quantum's context time: an exact
            // anchor (the message's arrival time would add the main thread's delay to every reading)
            if (d.samplePos != null && this.ctx && this.playing) {
              this.wasmSyncPos = d.samplePos / this.ctx.sampleRate;
              this.wasmSyncAt = d.ctxTime != null ? d.ctxTime : this.ctx.currentTime;
              this.wasmSyncRun = d.running !== false;
            }
          }
        };
        helperBytes = this._helperCount(numStems) ? wasmBytes.slice(0) : null;   // the worklet takes the original
        node.port.postMessage({ type: 'init', wasmBytes, numStems, maxSamples }, [wasmBytes]);
      });
      if (!ok) {
        try { node.disconnect(); } catch { /* */ }
        return;
      }
      node.connect(this.master.input, 0);
      const external = !/[?&]wasmroom=fdn\b/.test((typeof location !== 'undefined' && location.search) || '');
      node.port.postMessage({ type: 'room-external', on: external });
      if (external && this.master.roomIn) node.connect(this.master.roomIn, 1);
      const owned = (session.tracks || []).slice(0, numStems);
      this.wasm = {
        node, external,
        idxByName: new Map(owned.map((t, i) => [t.name, i])),
        nameByIdx: owned.map((t) => t.name),
        maxSamples,
      };
      this.wasmBinaural = null;
      await this._startHelpers(node, helperBytes, numStems, ctx.sampleRate);
      node.port.postMessage({ type: 'rotation', ...this.rotation });
      this._wasmMonitor();
    } catch (e) {
      console.warn('wasm preview unavailable, using Web Audio fallback', e);
      this.wasm = null;
    }
  }

  // ---------------------------------------------------------------- render-ahead helpers (ABI 13)
  // With cross-origin isolation (the mixer server sends COOP/COEP), a big project's parts are shared between the
  // worklet's engine and a few Web Workers, each running its own engine a few blocks ahead into a SharedArrayBuffer
  // ring (render-worker.js); the worklet adds their blocks before it decodes, runs the graph and the room. A part in
  // the routing graph always stays on the worklet. localStorage PREVIEW_WORKERS = n sets the count (0 turns it off).
  _helperCount(numStems) {
    try {
      if (typeof SharedArrayBuffer === 'undefined' || !globalThis.crossOriginIsolated || typeof Worker === 'undefined') {
        if (numStems >= 16) this._notice('The page is not cross-origin isolated (COOP/COEP), so the render-ahead workers are off and the preview plays on the audio thread alone');
        return 0;
      }
      const ls = window.localStorage && window.localStorage.getItem('PREVIEW_WORKERS');
      if (ls != null && ls !== '') return Math.max(0, Math.min(4, parseInt(ls, 10) || 0));
      const cores = navigator.hardwareConcurrency || 4;
      return numStems >= 16 ? Math.max(0, Math.min(3, Math.floor(cores / 2) - 1)) : 0;
    } catch { return 0; }
  }

  async _startHelpers(node, bytes, numStems, sr) {
    const n = bytes ? this._helperCount(numStems) : 0;
    if (!n || !this.wasm) return;
    const RING = 32, XLEN = (36 + 4) * 128;      // ABI 13 xport_len at order 5 (the worklet checks it)
    const ctl = new SharedArrayBuffer(24);
    const helpers = [];
    for (let i = 0; i < n; i++) {
      const ring = { blocks: new SharedArrayBuffer(RING * XLEN * 4), pos: new SharedArrayBuffer(RING * 8) };
      let w;
      try { w = new Worker(new URL('./render-worker.js', import.meta.url), { type: 'module' }); } catch { break; }
      const ok = await new Promise((res) => {
        const tm = setTimeout(() => res(false), 8000);
        w.onmessage = (ev) => { if (ev.data && ev.data.type === 'helper-ready') { clearTimeout(tm); res(!!ev.data.ok); } };
        w.onerror = () => { clearTimeout(tm); res(false); };
        w.postMessage({ type: 'init', wasmBytes: bytes.slice(0), sr, numStems, ring, ctl });
      });
      if (!ok) {
        try { w.terminate(); } catch { /* */ }
        this._notice('The render-ahead worker could not start (a blocked or failed worker script: check the server sends Cross-Origin-Embedder-Policy on every file); the preview plays on the audio thread alone');
        break;
      }
      const k = helpers.length;
      w.onmessage = (ev) => this._helperMsg(node, k, ev.data);
      helpers.push({ w, ring });
    }
    if (!helpers.length || !this.wasm || this.wasm.node !== node) { helpers.forEach((h) => h.w.terminate()); return; }
    Object.assign(this.wasm, { helpers, routed: new Set(), owner: new Map(), helperMeters: [] });
    node.port.postMessage({ type: 'helpers', rings: helpers.map((h) => h.ring), ctl });
    this._routePort(node);
    this.wasm.lastSent = {};                  // the helpers have heard none of the settings sent so far: send them all again
    this._pushWasmRoom(this.playing ? this.position() : this.pos0);
  }

  _helperMsg(node, k, d) {
    if (!d || !this.wasm || this.wasm.node !== node) return;
    if (d.type === 'helper-meters') { this.wasm.helperMeters[k] = d.meters; return; }
    if (node.port.onmessage) node.port.onmessage({ data: d });     // stem-ready / stem-error, as from the worklet
  }

  // a part's meter is the loudest any engine reports for it (each part plays on one engine)
  _mergeMeters(m) {
    const hm = this.wasm && this.wasm.helperMeters;
    if (!hm || !hm.length) return m;
    const out = Float32Array.from(m);
    for (const h of hm) if (h) for (let i = 0; i < out.length && i < h.length; i++) if (h[i] > out[i]) out[i] = h[i];
    return out;
  }

  // Every message to the engine goes where its part plays: a part's stem and settings to its own engine, the
  // transport and the shared settings to all, the decoders, graph and room to the worklet alone.
  _routePort(node) {
    const port = node.port, send = port.postMessage.bind(port), W = this.wasm, N = W.helpers.length;
    const owner = (i) => (W.routed.has(i) ? 0 : i % (N + 1));
    const to = (k, m, tr) => (k === 0 ? send(m, tr) : W.helpers[k - 1].w.postMessage(m, tr));
    const ALL = new Set(['duck', 'law', 'cues', 'monitor', 'rotation', 'seek', 'play', 'dispose']);
    const OWNED = new Set(['stem', 'chain', 'stemSwell', 'motion']);
    port.postMessage = (m, tr) => {
      if (!m || !m.type) return send(m, tr);
      const idx = m.stemIdx | 0;
      if (m.type === 'clear') { for (let k = 0; k <= N; k++) to(k, m); W.owner.delete(idx); return; }
      if (OWNED.has(m.type)) {
        const k = owner(idx);
        if (m.type === 'stem') {
          const prev = W.owner.get(idx);
          if (prev != null && prev !== k) to(prev, { type: 'clear', stemIdx: idx });
          W.owner.set(idx, k);
        }
        return to(k, m, tr);
      }
      if (m.type === 'poses') {
        const parts = Array.from({ length: N + 1 }, () => []);
        for (const it of m.items || []) parts[owner(it[0] | 0)].push(it);
        parts.forEach((items, k) => { if (items.length || k === 0) to(k, { type: 'poses', items }); });
        return;
      }
      if (m.type === 'graph') {
        const routed = new Set();
        for (const pt of m.parts || []) if ((pt.out | 0) >= 0 || (pt.sends || []).length) routed.add(pt.idx >>> 0);
        for (const b of m.buses || []) for (const f of b.fx || []) if ((f.key ?? -1) >= 0) routed.add(f.key);
        W.routed = routed;
        send(m, tr);
        this._reown();
        return;
      }
      if (ALL.has(m.type)) {
        send(m, tr);
        for (const h of W.helpers) h.w.postMessage(m);
        if (m.type === 'dispose') for (const h of W.helpers) h.w.terminate();
        return;
      }
      return send(m, tr);
    };
  }

  // the graph moved a part between engines: load it on its new one (the old one is cleared as it goes)
  _reown() {
    const W = this.wasm;
    if (!W || !W.helpers || !this.session) return;
    const N = W.helpers.length;
    for (const [idx, k] of W.owner) {
      const want = W.routed.has(idx) ? 0 : idx % (N + 1);
      if (want === k) continue;
      const name = W.nameByIdx[idx], t = name != null && this.session.tracks.find((x) => x.name === name);
      const buf = name != null && this.buffers.get(name);
      if (t && buf && this.wasmStems.has(name)) this._pushWasmStem(t, buf);   // a print is made again on its new engine
    }
    this._pushWasmPoses(this.playing ? this.position() : this.pos0);
  }

  // A stem goes to the engine as 16-bit interleaved PCM scaled by its own peak (half the memory of float, and the
  // quantisation floor sits 96 dB under the stem's peak), keeping its stereo pair: a mono fold-down of a recorded
  // stereo stem combs and narrows it. The worklet copies it in a few chunks per block, never in one stall.
  // A part with insert effects goes in as its print (_print), every other part as its stem.
  _pushWasmStem(t, buf) {
    if (!this.wasm || !buf || !this.wasm.idxByName.has(t.name)) return;
    if (buf.released) { this.hydrate(t.name).then((b) => b && this._pushWasmStem(t, b)).catch(() => {}); return; }
    this.prints.delete(t.name);
    if (this._needsPrint(t)) { this._schedulePrint(t, 0); this._refreshOwners(); return; }
    this._sendStem(t, buf);
  }

  _sendStem(t, buf) {
    if (!this.wasm || !buf) return;
    if (buf.released) { this.hydrate(t.name).then((b) => b && this._sendStem(t, b)).catch(() => {}); return; }
    const idx = this.wasm.idxByName.get(t.name);
    if (idx == null) return;
    const channels = buf.numberOfChannels >= 2 ? 2 : 1;
    const start = Math.max(0, Math.round(this._stemStart(t) * this.ctx.sampleRate));
    const wasm = this.wasm;
    // the peak scan and the 16-bit packing run in a worker (a long stem used to hold the main thread for 100 ms or
    // more); replies come back in order, so a print that replaces a stem still lands after it
    const gen = this._stemGen.get(t.name) || 0;
    this._pack(buf, channels).then(({ data, scale, adb, blocks }) => {
      if (blocks && this.buffers.get(t.name) === buf) setPeaks(buf, blocks);      // the outline came with the pack, off this thread
      if ((this._stemGen.get(t.name) || 0) !== gen) return;      // the part was cleared or reloaded while this one was being packed
      if (this.buffers.get(t.name) === buf) { if (adb == null) this.stemDb.delete(t.name); else this.stemDb.set(t.name, adb); }   // measured off the page's thread
      if (this.wasm !== wasm) return;
      wasm.node.port.postMessage({ type: 'stem', stemIdx: idx, start, channels, scale, data }, [data.buffer]);
    }).catch((e) => console.warn('stem pack', t.name, e));
    this.wasmStems.add(t.name);
    this._wasmCopying.add(t.name);          // live on Web Audio until the worklet says the copy is complete
    this._pushWasmChain(t);
    this._pushWasmMotion(t);
    this._pushWasmDuck();
    this._refreshOwners();
    this._pushWasmRoom(this.playing ? this.position() : this.pos0);
  }

  // The channels are copied out of the AudioBuffer in slices of a few ms with a yield between (one .slice() of a long
  // stem held the thread for tens of ms, 24 stems in a row); copies run one after the other, so replies stay in order.
  async _copyChannels(buf, channels) {
    const len = buf.length, out = [];
    for (let c = 0; c < channels; c++) {
      const a = new Float32Array(len);
      for (let i = 0; i < len;) {
        const t0 = performance.now();
        while (i < len && performance.now() - t0 < 4) { const e = Math.min(len, i + (1 << 18)); buf.copyFromChannel(a.subarray(i, e), c, i); i = e; }
        if (i < len) await new Promise((r) => setTimeout(r, 0));
      }
      out.push(a);
    }
    return out;
  }

  _pack(buf, channels) {
    const cp = (this._packGate || Promise.resolve()).then(() => this._copyChannels(buf, channels));
    this._packGate = cp.catch(() => {});
    return cp.then(([c0, c1]) => this._packNow(buf, channels, c0, c1 || null));
  }

  _packNow(buf, channels, c0, c1) {
    const sr = buf.sampleRate;
    if (!this._packer && typeof Worker !== 'undefined' && typeof Blob !== 'undefined') {
      try {
        const src = `${activeDbOf.toString()}
          ${peakBlocks.toString()}
          onmessage = (ev) => { const { id, c0, c1, sr } = ev.data, len = c0.length; let peak = 0; const adb = activeDbOf(c0, c1, sr);
          const blocks = peakBlocks(c1 ? [c0, c1] : [c0], ${BLOCK});
          for (let i = 0; i < len; i++) { const a = Math.abs(c0[i]); if (a > peak) peak = a; }
          if (c1) for (let i = 0; i < len; i++) { const a = Math.abs(c1[i]); if (a > peak) peak = a; }
          const scale = peak > 0 && Number.isFinite(peak) ? peak / 32767 : 0, inv = scale > 0 ? 1 / scale : 0;
          const data = new Int16Array(len * (c1 ? 2 : 1));
          if (c1) for (let i = 0, k = 0; i < len; i++, k += 2) { data[k] = Math.round(c0[i] * inv); data[k + 1] = Math.round(c1[i] * inv); }
          else for (let i = 0; i < len; i++) data[i] = Math.round(c0[i] * inv);
          postMessage({ id, data, scale, adb, blocks }, [data.buffer, blocks.buffer]); };`;
        this._packer = new Worker(URL.createObjectURL(new Blob([src], { type: 'text/javascript' })));
        this._packer.onmessage = (ev) => {
          const j = this._packQ.findIndex((q) => q.id === ev.data.id);
          if (j >= 0) this._packQ.splice(j, 1)[0].resolve(ev.data);
        };
      } catch { this._packer = null; }
    }
    if (!this._packer) {          // no worker: pack here, as before
      const len = c0.length; let peak = 0;
      for (let i = 0; i < len; i++) { const a = Math.abs(c0[i]); if (a > peak) peak = a; }
      if (c1) for (let i = 0; i < len; i++) { const a = Math.abs(c1[i]); if (a > peak) peak = a; }
      const scale = peak > 0 && Number.isFinite(peak) ? peak / 32767 : 0, inv = scale > 0 ? 1 / scale : 0;
      const data = new Int16Array(len * channels);
      if (c1) for (let i = 0, k = 0; i < len; i++, k += 2) { data[k] = Math.round(c0[i] * inv); data[k + 1] = Math.round(c1[i] * inv); }
      else for (let i = 0; i < len; i++) data[i] = Math.round(c0[i] * inv);
      return Promise.resolve({ data, scale, adb: activeDbOf(c0, c1, sr) });
    }
    const id = ++this._packSeq;
    return new Promise((resolve) => {
      this._packQ.push({ id, resolve });
      this._packer.postMessage({ id, c0, c1, sr }, c1 ? [c0.buffer, c1.buffer] : [c0.buffer]);
    });
  }

  // ---------------------------------------------------------------- insert effects, printed for the engine
  // The engine has no chorus, saturator, plugin... of its own, and a part used to leave it for its Web Audio chain as
  // soon as it had one effect: its groups, sends and keys were then not heard, and two engines ran side by side.
  // Now the part's chain before its fader (stage gain, EQ, compressor, effects: the same nodes buildTrack makes) is
  // rendered offline, from the stem's start on the timeline so an effect's range and a sweep land where they play, with
  // a tail, and the engine plays that print with no chain of its own. An edit re-prints it (debounced); until the new
  // print is in, the part plays live through its Web Audio chain. Offline-only effects pass dry, as they always did.
  _inserts(t, v = this.valuesOf(t)) {
    if (printedUrl(t)) return [];                  // the file already carries the whole chain
    return this._chainOf(t, v);
  }

  // the part's insert chain as the render runs it (preset, shared, mix; bypassed effects left out)
  _chainOf(t, v = this.valuesOf(t)) {
    const shared = (t.fx_shared || []).flatMap((s) => s.chain || []);
    return [...(t.fx_preset || []), ...shared, ...(v.fx_mix || [])].filter((fx) => fx && !fx._bypass);
  }

  _needsPrint(t) { return !LIVE_FX && this.mode === 'stems' && !t.audio && this._inserts(t).length > 0; }

  // live effects: a part with inserts plays on its Web Audio chain (the engine has none of them)
  _liveFx(t) { return LIVE_FX && this.mode === 'stems' && !t.audio && this._inserts(t).length > 0; }

  // the headphone route and the speaker layout as the live preview hears them (none while it plays stereo)
  _phones() { return !LIVE_STEREO && this.route === 'headphones'; }
  _rigLive() { return LIVE_STEREO ? null : this.rigSpec; }

  // once per chain: name the effects the browser cannot run live (they are heard in the render)
  _dryNotice(t) {
    if (!LIVE_FX || !this._notice) return;
    const dry = [...new Set(this._inserts(t).filter((fx) => (SUPPORT[fx.type] || 'offline') === 'offline').map((fx) => fx.type))];
    const key = `${t.name}|${dry.join(',')}`;
    if (!dry.length || (this._dryShown || (this._dryShown = new Set())).has(key)) return;
    this._dryShown.add(key);
    this._notice(`${t.name}: ${dry.join(', ')} can only run in a render; the live preview passes ${dry.length > 1 ? 'them' : 'it'} dry`);
  }

  _printed(name) { const p = this.prints.get(name); return !!p && !p.failed; }

  _bufTag(buf) {
    if (!buf) return 0;
    let k = this._bufIds.get(buf);
    if (!k) { k = ++this._bufSeq; this._bufIds.set(buf, k); }
    return k;
  }

  // everything the print depends on: a change in any of it makes the print stale
  _printKey(t) {
    const v = this.valuesOf(t);
    return JSON.stringify([this._bufTag(this.buffers.get(t.name)), this._stemStart(t), this.mode === 'stems' ? v.stage_gain_db || 0 : 0,
      (t.role_chain || {}).eq || [], v.eq_mix || [], t.eq_preset || [], t.comp || (t.role_chain || {}).comp || null, this._inserts(t, v)]);
  }

  // after an edit: print again, or go back to the plain stem when the last effect came off
  _syncPrint(t) {
    if (!this.wasm || !this.wasm.idxByName.has(t.name) || t.audio || !this.buffers.has(t.name)) return;
    this._dryNotice(t);
    // an engine print whose chain was edited: the engine prints again from the plain stem (debounced); the old print
    // plays meanwhile, so an effect is never applied twice
    const fp = t.fx_print;
    if (this.enginePrint && fp && fp._chain != null && printedUrl(t) && fp._chain !== JSON.stringify(this._chainOf(t))) {
      clearTimeout(this._printTimers.get(t.name));
      this._printTimers.set(t.name, setTimeout(() => {
        this._printTimers.delete(t.name);
        // one queue per part (an edit waits only for its own part's earlier print, not for every other part's), and
        // at most three prints in flight, the server's worker pool
        const q = (this._printQs.get(t.name) || Promise.resolve()).then(() => this._withSlot(() => this._retryIfGone(() => this.enginePrint(t))))
          .catch((e) => {
            this._printFellBack(t.name, e);
            fp.off = true; this._enginePrintBad.add(`${t.name}|${JSON.stringify(this._chainOf(t))}`);
            return this.reloadStems([t.name], null, { rebuild: true });
          });
        this._printQs.set(t.name, q);
        q.finally(() => { if (this._printQs.get(t.name) === q) this._printQs.delete(t.name); });
      }, 400));
      return;
    }
    if (this._needsPrint(t)) {
      const p = this.prints.get(t.name);
      if (!p || p.key !== this._printKey(t)) this._schedulePrint(t, p ? 250 : 0);
    } else if (this.prints.has(t.name)) {
      this.prints.delete(t.name);
      this._sendStem(t, this.buffers.get(t.name));
    }
  }

  // one print at a time: offline renders share the CPU with the real-time thread
  _schedulePrint(t, delay) {
    const name = t.name;
    clearTimeout(this._printTimers.get(name));
    this._printTimers.set(name, setTimeout(() => {
      this._printTimers.delete(name);
      this._print(name).catch((e) => console.warn('print', name, e));
    }, delay));
  }

  // The server prints several parts at once (a small worker pool), so the page keeps a few requests in flight; the
  // browser's own offline render (the fallback) stays one at a time because it runs on this page's CPU.
  _withSlot(fn, max = 3, pool = '_slots') {
    const q = this._limits || (this._limits = {}), L = q[pool] || (q[pool] = { n: 0, wait: [] });
    const done = () => { const w = L.wait.shift(); if (w) w(); else L.n--; };   // a waiter inherits the slot
    const run = () => Promise.resolve().then(fn).finally(done);
    if (L.n < max) { L.n++; return run(); }
    return new Promise((res) => L.wait.push(res)).then(run);
  }

  // the browser's offline render of a part (the fallback): PRINT_BROWSER_JOBS at once
  _serially(fn) { return this._withSlot(fn, PRINT_BROWSER_JOBS, 'browser'); }

  async _print(name) {
    const t = this.session && this.session.tracks.find((x) => x.name === name);
    let buf = t && this.buffers.get(name);
    if (buf && buf.released) buf = await this.hydrate(name);
    if (!t || !buf || !this.wasm || this.rig || !this._needsPrint(t)) return;     // a speaker layout plays Web Audio
    const key = this._printKey(t), have = this.prints.get(name), wasm = this.wasm;
    if (have && have.key === key) return;
    // the engine's own print first (fx_engine, every effect the render runs, nothing passed dry); the part then plays
    // that file as its stem with no inserts left to print. The browser's offline print is the fallback.
    const chainKey = `${name}|${JSON.stringify(this._inserts(t))}`;
    if (this.sfzLocal.has(name) && this.pagePrintUrl && !this._enginePrintBad.has(chainKey)) {
      try {
        const out = await this._withSlot(() => this._retryIfGone(() => this._enginePrintPage(t, buf)));
        if (this.wasm !== wasm || this.buffers.get(name) !== buf || this._printKey(t) !== key) return;   // superseded
        this.prints.set(name, { key, engine: true });
        this._sendStem(t, out);
        return;
      } catch (e) {
        this._enginePrintBad.add(chainKey);
        this._printFellBack(name, e);
      }
      if (this.wasm !== wasm || this.buffers.get(name) !== buf || this._printKey(t) !== key) return;
    }
    if (this.enginePrint && t.stem && !this._enginePrintBad.has(chainKey)) {
      try {
        const sess = this.session;
        const got = await this._withSlot(() => this._retryIfGone(() => (this.session === sess ? this.enginePrint(t, true) : null)));   // not into another project
        if (printedUrl(t) || printedUrl({ fx_print: got })) return;     // current (the record switches when its file is in)
        // printed but not current: never loop on it, and do not leave the part dry - the browser prints it below
        this._enginePrintBad.add(chainKey);
        this._notice(`${name}: the engine's print of its effects is out of date; the browser prints them for now`);
      } catch (e) {
        this._enginePrintBad.add(chainKey);
        this._printFellBack(name, e);
      }
      if (this.wasm !== wasm || this.buffers.get(name) !== buf || this._printKey(t) !== key) return;
    }
    const dry = [...new Set(this._inserts(t).filter((fx) => (SUPPORT[fx.type] || 'offline') === 'offline').map((fx) => fx.type))];
    if (dry.length) this._notice(`${name}: ${dry.join(', ')} can only run in a render; the preview passes ${dry.length > 1 ? 'them' : 'it'} dry`);
    try {
      const out = await this._serially(() => this._renderPre(t, buf));
      if (this.wasm !== wasm || this.buffers.get(name) !== buf || this._printKey(t) !== key) return;   // superseded
      this.prints.set(name, { key });
      this._sendStem(t, out);
    } catch (e) {
      if (this.wasm !== wasm) return;
      this.prints.set(name, { key, failed: true });
      this._notice(`${name}: its effects could not be pre-rendered (${(e && e.message) || e}); it plays on the browser mixer`);
      this._refreshOwners();
    }
  }

  // A print request that never got an answer ("Failed to fetch": the server stopped, restarted or was swamped) waits
  // for the server to answer again (one shared wait for every part) and is tried once more.
  async _retryIfGone(fn) {
    try { return await fn(); } catch (e) {
      if (!(e instanceof TypeError) || !(await this._serverBack())) throw e;
      return fn();
    }
  }

  _serverBack() {
    if (this._backP) return this._backP;
    let url;
    try { url = new URL(this.pagePrintUrl ? this.pagePrintUrl('_') : '/api/projects', window.location.href); url.pathname = '/api/projects'; } catch { return Promise.resolve(false); }
    const t0 = Date.now();
    this._backP = (async () => {
      while (Date.now() - t0 < 20000) {
        try { if ((await fetch(url, { cache: 'no-store' })).ok) return true; } catch { /* still not answering */ }
        await new Promise((r) => setTimeout(r, 1500));
      }
      return false;
    })().finally(() => setTimeout(() => { this._backP = null; }, 2000));
    return this._backP;
  }

  // Parts whose effects the engine could not print, said once for all of them (not a red line per part): the browser
  // prints those effects instead, so the parts still play with them.
  _printFellBack(name, e) {
    const b = this._fellBack || (this._fellBack = { names: [], gone: 0, said: [] });
    b.names.push(name);
    if (e instanceof TypeError) b.gone++; else b.said.push((e && e.message) || String(e));
    console.warn('engine print', name, e);
    clearTimeout(b.timer);
    b.timer = setTimeout(() => {
      this._fellBack = null;
      const n = b.names.length, list = b.names.slice(0, 3).join(', ') + (n > 3 ? ` and ${n - 3} more` : '');
      const why = b.gone ? 'the server did not answer (check the server window for an error)' : `the server said: ${b.said[0]}`;
      const msg = `${n === 1 ? list : `${n} parts (${list})`}: the engine could not print the effects, because ${why}. `
        + 'The browser is printing them instead, so they still play with their effects.';
      if (this.onNotice) try { this.onNotice(msg, true); } catch { /* */ }
    }, 1500);
  }

  // A part the page rendered (no stem on the server) printed by the engine: its audio goes up as a float WAV with the chain,
  // the answer is the part through every effect the render runs (shimmer, freq_shift, reverse_swell... included), cut or
  // padded to the length of a browser print so the engine's memory for the part does not grow.
  async _enginePrintPage(t, buf) {
    const src = this.sfzSourceOf && this.sfzSourceOf(); if (!src) throw new Error('no project');
    const n = buf.length, ch = Math.min(2, buf.numberOfChannels), sr = buf.sampleRate;
    const head = new TextEncoder().encode(JSON.stringify({ track: t.name, chain: this._chainOf(t) }));
    const wav = new Uint8Array(44 + n * 2 * 4), dv = new DataView(wav.buffer);
    const tag = (o, s) => { for (let i = 0; i < s.length; i++) dv.setUint8(o + i, s.charCodeAt(i)); };
    tag(0, 'RIFF'); dv.setUint32(4, 36 + n * 8, true); tag(8, 'WAVEfmt '); dv.setUint32(16, 16, true); dv.setUint16(20, 3, true); dv.setUint16(22, 2, true);
    dv.setUint32(24, sr, true); dv.setUint32(28, sr * 8, true); dv.setUint16(32, 8, true); dv.setUint16(34, 32, true); tag(36, 'data'); dv.setUint32(40, n * 8, true);
    const f = new Float32Array(wav.buffer, 44, n * 2), L = buf.getChannelData(0), R = ch > 1 ? buf.getChannelData(1) : L;
    for (let i = 0; i < n; i++) { f[2 * i] = L[i]; f[2 * i + 1] = R[i]; }
    const len = new Uint8Array(4); new DataView(len.buffer).setUint32(0, head.length);
    const res = await fetch(this.pagePrintUrl(src.pid), { method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: new Blob([len, head, wav]) });
    if (!res.ok) { let j = null; try { j = await res.json(); } catch { /* */ } throw new Error((j && j.error) || `HTTP ${res.status}`); }
    const pb = await this.ctx.decodeAudioData(await res.arrayBuffer());
    const out = this.ctx.createBuffer(2, n + Math.round(6 * pb.sampleRate), pb.sampleRate), m = Math.min(out.length, pb.length);
    for (let c = 0; c < 2; c++) out.copyToChannel(pb.getChannelData(Math.min(c, pb.numberOfChannels - 1)).subarray(0, m), c);
    return out;
  }

  // The part's pre-fader chain, offline: the print the engine plays (stereo, the stem's rate, a fixed tail). Every
  // print of a part has the same length, so a re-print fits the memory the engine already holds for it: growing the
  // engine's memory happens on the audio thread and can drop a block.
  async _renderPre(t, buf) {
    const sr = buf.sampleRate, TAIL_S = 6;
    const oc = new OfflineAudioContext(2, buf.length + Math.round(TAIL_S * sr), sr);
    if (this._inserts(t).some((fx) => String(fx.type).startsWith('plugin:'))) await pluginContext(oc);
    const src = oc.createBufferSource(); src.buffer = buf;
    const input = oc.createGain(); src.connect(input);
    const { node, effects } = this._buildPre(oc, t, this.valuesOf(t), input);
    node.connect(oc.destination);
    effects.forEach((e) => e.schedule(this._stemStart(t), 0));
    src.start(0);
    const out = await oc.startRendering();
    effects.forEach((e) => { try { e.stop(); } catch { /* */ } });
    return out;
  }

  // The parts the engine plays changed (a stem or print came in, an edit made a print stale, a copy failed): a part
  // that leaves the engine starts live on its Web Audio chain from where the transport is, a part that joins it fades
  // its live source out while the engine fades it in. The transport never restarts, so nothing else is disturbed.
  _refreshOwners() {
    if (!this.session) return;
    for (const t of this.session.tracks) {
      const c = this.chains.get(t.name);
      if (!c) continue;
      const own = this._wasmOwns(t);
      if (c.owned === own) { if (!own) this._startLive(t); continue; }   // e.g. its new stem has just arrived
      c.owned = own;
      this._pushWasmChain(t);
      if (own) { this._fadeLive(t.name); setTimeout(() => this._gateChain(t), 40); }
      else { this._gateChain(t); this._startLive(t); }
    }
    this._pushWasmGraph();
    this._pushWasmPoses(this.playing ? this.position() : this.pos0);
  }

  // one part's stem on its Web Audio chain from the song position at `at` (context time), faded in
  _stemSource(t, pos, at) {
    const ctx = this.ctx, buf = this.buffers.get(t.name), c = this.chains.get(t.name);
    if (!buf || !c || t.audio || this._sketch(t.name)) return;
    if (buf.released) {                    // the engine played it; a live copy needs samples: decode, then start it where the transport is
      this.hydrate(t.name).then((b) => { if (b && this.playing && !this._wasmOwns(t)) this._startLive(t); }).catch(() => {});
      return;
    }
    const start = this._stemStart(t);
    if (pos - start >= buf.duration) return;
    const src = ctx.createBufferSource(); src.buffer = buf;
    const gn = ctx.createGain();
    const startAt = pos < start ? at + (start - pos) : at;
    gn.gain.setValueAtTime(0, startAt);
    gn.gain.linearRampToValueAtTime(1, startAt + 0.012);
    src.connect(gn); gn.connect(c.input);
    src.start(startAt, pos < start ? 0 : pos - start);
    this.sources.push({ node: src, gain: gn, name: t.name });
  }

  _startLive(t) {
    if (!this.playing || this.mode !== 'stems' || this.sources.some((s) => s.name === t.name)) return;
    const at = this.ctx.currentTime + 0.01;
    this._stemSource(t, this.posAt(at), at);
  }

  _fadeLive(name) {
    const now = this.ctx ? this.ctx.currentTime : 0;
    this.sources = this.sources.filter((s) => {
      if (s.name !== name) return true;
      try {
        s.gain.gain.cancelScheduledValues(now); s.gain.gain.setValueAtTime(s.gain.gain.value, now);
        s.gain.gain.linearRampToValueAtTime(0, now + 0.025); s.node.stop(now + 0.03);
      } catch { /* not started */ }
      return false;
    });
  }

  // A part the WASM engine plays has no Web Audio source, but its chain (EQ, compressor, fx with running LFOs,
  // delays, convolvers, HRTF panner) would still be pulled by the audio thread every block. Unhook the chain's
  // processing half from its level stage while the engine owns the part, so twenty idle chains cost nothing.
  _wasmOwns(t) {
    return !!(this.wasm && this.mode === 'stems' && this.wasmStems.has(t.name) && !this._wasmCopying.has(t.name) && !t.audio
      && !this._sketch(t.name) && this._wasmCan(t));
  }

  // What the engine can play as the final mix would: a stereo placement, or on headphones the piece's own binaural
  // decode, with the part's EQ and compressor, or with its print when it has insert effects (only while that print is
  // the current chain). Every part on a speaker layout plays through its Web Audio chain instead, so the preview never
  // drops a step the render takes.
  _wasmCan(t) {
    if (this.rig) return false;
    if (this._rigLive()) { if (!this._wasmField()) return false; }
    else if (this._phones() && !(this.wasmBinaural && this.wasmBinaural.ok)) return false;
    if (this._liveFx(t)) return false;
    if (!this._needsPrint(t)) return !this.prints.has(t.name);
    const p = this.prints.get(t.name);
    return !!p && !p.failed && p.key === this._printKey(t);
  }

  // The music's dip under a recorded voice (out/voice_duck.json from the last render): one curve the engine reads on
  // every stem it names, so the preview ducks the way the render did. Sent again as stems arrive (indices fill in).
  _pushWasmDuck() {
    if (!this.wasm || !this.session) return;
    const d = this.session.voice_duck;
    const stems = d && Array.isArray(d.music)
      ? d.music.map((n) => this.wasm.idxByName.get(n)).filter((i) => i != null) : [];
    const key = JSON.stringify([d ? d.gain.length : 0, d ? d.hz : 0, stems]);
    if (this.wasm.duckKey === key) return;
    this.wasm.duckKey = key;
    this.wasm.node.port.postMessage({ type: 'duck', hz: d ? d.hz : 0, gain: d ? d.gain : [], stems });
  }

  // The part's own chain in the engine: its EQ bands, then its compressor, which hears the stem at its stage gain.
  _pushWasmChain(t) {
    if (!this.wasm) return;
    const idx = this.wasm.idxByName.get(t.name);
    if (idx == null) return;
    const v = this.valuesOf(t), printed = this._printed(t.name);     // a print already carries its EQ and compressor
    const bands = printed ? [] : wasmBands([...((t.role_chain || {}).eq || []), ...(v.eq_mix || []), ...(t.eq_preset || [])]);
    const comp = printed ? null : t.comp || (t.role_chain || {}).comp;
    const c = comp ? { thr: comp.thr ?? -22, ratio: comp.ratio ?? 2.5, attack: comp.attack ?? 15, release: comp.release ?? 150,
      pre: this.mode === 'stems' ? dbToGain(v.stage_gain_db || 0) : 1 } : null;
    const key = JSON.stringify([bands, c]);
    if (this.wasm.chainKey && this.wasm.chainKey[idx] === key) return;
    (this.wasm.chainKey || (this.wasm.chainKey = []))[idx] = key;
    this.wasm.node.port.postMessage({ type: 'chain', stemIdx: idx, bands, comp: c });
  }

  setStemSwell(name, tiltDb = 6.0, f0Hz = 220.0, expr = 0.5) {
    if (!this.wasm) return;
    const idx = this.wasm.idxByName.get(name);
    if (idx == null) return;
    this.wasm.node.port.postMessage({ type: 'stemSwell', stemIdx: idx, tiltDb, f0Hz, expr });
  }

  liveNoteOn(midi, vel = 0.8, harmonics = 6, cutoffHz = 4000) {
    if (!this.wasm) return;
    this.wasm.node.port.postMessage({ type: 'liveNoteOn', midi, vel, harmonics, cutoffHz });
  }

  liveNoteOff(midi) {
    if (!this.wasm) return;
    this.wasm.node.port.postMessage({ type: 'liveNoteOff', midi });
  }

  _gateChain(t, forceOpen = false) {
    const c = this.chains.get(t.name);
    if (!c || !c.pre) return;
    const open = forceOpen || !this._wasmOwns(t);
    if (open === c.linked) return;
    try { if (open) c.pre.connect(c.level); else c.pre.disconnect(c.level); c.linked = open; } catch { /* rebuilt */ }
  }

  // Read by the meters of every part, several times a frame. Ownership means comparing the part's whole effect chain with
  // its print (a JSON string of it), which showed as 10% of the page's own time while playing; it only changes with an
  // edit, a print or a route change, so it is kept for a quarter of a second.
  _ownsName(name) {
    const now = performance.now(), memo = this._ownsMemo || (this._ownsMemo = new Map());
    if (now - (this._ownsAt || 0) > 250) { this._ownsAt = now; memo.clear(); }
    let r = memo.get(name);
    if (r === undefined) {
      const t = this.session && this.session.tracks.find((x) => x.name === name);
      r = !!t && this._wasmOwns(t);
      memo.set(name, r);
    }
    return r;
  }

  _gateChains() { if (this.session) for (const t of this.session.tracks) this._gateChain(t); this._pushWasmGraph(); }

  // The routing graph to the engine, for the parts it plays now; sent again when that set or the routing changes.
  // routingOf() is the page's {buses, routing}.
  _pushWasmGraph() {
    if (!this.wasm || !this.session || !this.routingOf) return;
    const { buses, routing } = this.routingOf() || {};
    const idx = new Map();
    for (const t of this.session.tracks) {
      const i = this.wasm.idxByName.get(t.name);
      if (i != null && this._wasmOwns(t)) idx.set(t.name, i);
    }
    const g = previewGraph(buses || [], routing || {}, idx);
    const msg = g ? { type: 'graph', buses: g.buses, parts: g.parts } : { type: 'graph', buses: [], parts: [] };
    const key = JSON.stringify(msg);
    if (this.wasm.graphKey === key) return;
    this.wasm.graphKey = key;
    this.wasm.graphOk = true;
    this.wasm.graphParts = g ? g.inGraph : new Set();
    if (g && g.skipped.length) this._notice(`The preview's routing leaves out (heard in a render): ${g.skipped.join('; ')}`);
    this.wasm.node.port.postMessage(msg);
    this._graphChanged();
  }

  // the page's routing changed: send the graph again
  routingChanged() { this._pushWasmGraph(); }

  // A drag in the stage (a part's place or one key of its path): placement only, so nothing is rebuilt while the
  // pointer moves. A part the engine plays gets its new pose (or its re-sampled path) in one message per frame; its
  // idle browser chain is brought up to date once the drag settles. A part on its browser chain is rebuilt at most
  // once per frame.
  movePart(t) {
    this._moveQ.set(t.name, t);
    if (this._moveRaf) return;
    const run = () => {
      this._moveRaf = 0;
      const q = [...this._moveQ.values()]; this._moveQ.clear();
      let poses = false;
      for (const x of q) poses = this._moveNow(x) || poses;
      if (poses) this._pushWasmPoses(this.playing ? this.position() : this.pos0);
    };
    this._moveRaf = typeof requestAnimationFrame === 'function' ? requestAnimationFrame(run) : setTimeout(run, 16);
  }

  _moveNow(t) {
    const c = this.chains.get(t.name);
    if (!c || !this.wasm || !c.owned || !this.wasm.idxByName.has(t.name)) { this.buildTrack(t); return false; }
    if (c.motion && this.pathOf) {
      const path = this.pathOf(t);
      if (path) c.motion = Object.assign({}, c.motion, { path, v: this.valuesOf(t) });
    }
    // a part whose pose comes from a track (a path, or automation lanes over a fixed place) gets its track again;
    // the worklet ignores a plain pose for it
    const idx = this.wasm.idxByName.get(t.name), sent = this.wasmMotion.get(idx);
    if (sent) sent.key = null;
    if (c.motion || sent) this._pushWasmMotion(t);
    clearTimeout(this._moveSettle.get(t.name));
    this._moveSettle.set(t.name, setTimeout(() => {
      this._moveSettle.delete(t.name);
      if (this.session && this.session.tracks.includes(t)) this.buildTrack(t);
    }, 600));
    return true;
  }

  // whether the engine's graph plays this part's groups (so its level folds in only its VCAs)
  graphOwns(name) { return !!(this.wasm && this.wasm.graphOk && this.wasm.graphParts && this.wasm.graphParts.has(name)); }

  // the parts whose folded level changed with the graph get their lanes again
  _graphChanged() {
    if (!this.session) return;
    const now = new Set(this.session.tracks.filter((t) => this.graphOwns(t.name)).map((t) => t.name));
    const was = this._graphHeld || new Set();
    this._graphHeld = now;
    for (const t of this.session.tracks) if (now.has(t.name) !== was.has(t.name)) this.automationChanged(t);
  }

  _pushWasmPoses(tSec) {
    if (!this.wasm || !this.session) return;
    const DEG = Math.PI / 180;
    const items = [];
    for (const t of this.session.tracks) {
      const idx = this.wasm.idxByName.get(t.name);
      if (idx == null) continue;
      const v = this.valuesOf(t);
      const c = this.chains.get(t.name);
      let az = 0, el = 0, dist = 1.5;
      if (c && c.motion && tSec != null) {
        const p = c.motion.path(tSec) || {};
        az = p.azimuth ?? 0; el = p.elevation ?? 0; dist = Math.max(0.5, p.distance ?? 1.5);
      } else {
        // the same placement as the Web Audio speaker path: an explicit pan wins, then the azimuth, then the part's pan
        const sp = v.spatial || {}, placed = Object.keys(sp).length > 0;
        const pan = placed ? sp.pan : (v.pan || 0);
        az = sp.azimuth ?? 0; el = sp.elevation ?? 0; dist = Math.max(0.5, sp.distance ?? 1.5);
        if (pan != null) { az = Math.asin(Math.max(-1, Math.min(1, pan))) / DEG; el = 0; }
      }
      const gain = dbToGain((this._printed(t.name) ? 0 : v.stage_gain_db || 0) + (v.gain_db || 0));   // a print holds its stage gain
      const muted = !this.audible(t) || !this._wasmOwns(t);
      const send = sendLevel(c && c.motion ? Object.assign({}, v, { spatial: { azimuth: az, elevation: el, distance: dist } }) : v,
        this.session.mix || {});
      items.push([idx, az * DEG, el * DEG, dist, gain, muted ? 1 : 0, send]);
    }
    this.wasm.node.port.postMessage({ type: 'poses', items });
  }

  // A moving part's whole path as a pose track: the worklet sets the pose from its own playhead every quantum, so the
  // sound moves with the transport sample-exactly (a main-thread timer stepped it every 50 ms, late and jittery).
  _pushWasmMotion(t) {
    if (!this.wasm || !this.session) return;
    const idx = this.wasm.idxByName.get(t.name);
    if (idx == null) return;
    const c = this.chains.get(t.name), m = c && c.motion;
    const sent = this.wasmMotion.get(idx);
    const L = (this.lanesOf && this.lanesOf(t)) || {}, key = JSON.stringify(L);
    const lanes = !!(L.gain_db || L.send || L.pan);
    if (!m && !lanes) {
      if (sent) {                                    // back to a fixed place: clear the track, then send that place
        this.wasmMotion.delete(idx); this.wasm.node.port.postMessage({ type: 'motion', stemIdx: idx, clear: true });
        this._pushWasmPoses(this.position());
      }
      return;
    }
    const v = m ? m.v : this.valuesOf(t);
    if (sent && sent.m === m && sent.v === v && sent.key === key) return;
    const DEG = Math.PI / 180, mix = this.session.mix || {}, fin = (x, d) => (Number.isFinite(x) ? x : d);
    const n = Math.max(2, Math.ceil(((this.session.duration_s || 0) + 2) * POSE_HZ) + 1);
    const az = new Float32Array(n), el = new Float32Array(n), dist = new Float32Array(n), send = new Float32Array(n), gain = new Float32Array(n);
    const fixed = m ? null : this._staticPose(t, v);
    const panLane = !m && L.pan && !Object.keys(v.spatial || {}).length ? L.pan : null;   // a placed part keeps its place
    for (let j = 0; j < n; j++) {
      const ts = j / POSE_HZ;
      const p = m ? (m.path(ts) || {}) : fixed;
      const d = Math.max(0.5, fin(p.distance, 1.5)), e = fin(p.elevation, 0);
      const a = panLane ? Math.asin(Math.max(-1, Math.min(1, laneAt(panLane, ts)))) / DEG : fin(p.azimuth, 0);
      az[j] = a * DEG; el[j] = e * DEG; dist[j] = d;
      const base = m ? sendLevel(Object.assign({}, v, { spatial: { azimuth: a, elevation: e, distance: d } }), mix) : sendLevel(v, mix);
      send[j] = fin(base * (L.send ? Math.max(0, laneAt(L.send, ts)) : 1), 0);
      gain[j] = L.gain_db ? dbToGain(laneAt(L.gain_db, ts)) : 1;
    }
    this.wasmMotion.set(idx, { m, v, key });
    this.wasm.node.port.postMessage({ type: 'motion', stemIdx: idx, hz: POSE_HZ, az, el, dist, send, gain },
      [az.buffer, el.buffer, dist.buffer, send.buffer, gain.buffer]);
  }

  // A part's fixed place on the engine path, in degrees and metres (the same rule as _pushWasmPoses).
  _staticPose(t, v) {
    const sp = v.spatial || {}, placed = Object.keys(sp).length > 0, pan = placed ? sp.pan : (v.pan || 0);
    let azimuth = sp.azimuth ?? 0, elevation = sp.elevation ?? 0;
    const distance = Math.max(0.5, sp.distance ?? 1.5);
    if (pan != null) { azimuth = Math.asin(Math.max(-1, Math.min(1, pan))) * 180 / Math.PI; elevation = 0; }
    return { azimuth, elevation, distance };
  }

  _pushWasmRoom(tSec) {
    if (!this.wasm || !this.session) return;
    const sp = this.session.space || {};
    const sc = this.scenes();
    let rt60 = sp.rt60 || 1.2;
    if (sc.length > 1 && tSec != null) {
      const w = sceneWeights(sc, tSec);
      let num = 0, den = 0;
      for (let i = 0; i < sc.length; i++) {
        const wi = Math.max(0, Number.isFinite(w[i]) ? w[i] : 0);
        num += wi * (sc[i].rt60 || rt60);
        den += wi;
      }
      if (den > 1e-6) rt60 = num / den;
    }
    // each part reaches the room by its own send (set with its pose); this is the room's return level
    const wet = WASM_ROOM_RETURN;
    const law = (this.session.mix || {}).distance_law || {};
    // the engine keeps each of these until told otherwise: send one only when it changed (the scene timer calls this
    // every 50 ms, which posted about 60 identical messages a second to the audio thread)
    const W = this.wasm, last = W.lastSent || (W.lastSent = {});
    const send = (m) => { const k = JSON.stringify(m); if (last[m.type] === k) return; last[m.type] = k; W.node.port.postMessage(m); };
    send({ type: 'law', falloff: law.direct_falloff_scale ?? 0.18,
      ref: law.air_absorption_ref_distance ?? 1.5, damp: law.air_absorption_damping ?? 0.4, minHz: law.min_air_cutoff_hz ?? 3200 });
    // the stereo height cue (mix preset stereo_cues): the speaker preview hears what the plain stereo render adds
    const cues = (this.session.mix || {}).stereo_cues || {};
    send({ type: 'cues', db: cues.enabled ? (cues.height_db ?? 3) : 0,
      hz: cues.height_hz ?? 7500, q: cues.height_q ?? 1 });
    send({ type: 'room', rt60, wet });
  }

  // a file buffer backwards (kept while the buffer is), for reversed clips
  _reverse(buf) {
    let r = this._reversed.get(buf);
    if (r) return r;
    r = this.ctx.createBuffer(buf.numberOfChannels, buf.length, buf.sampleRate);
    for (let c = 0; c < buf.numberOfChannels; c++) { const a = buf.getChannelData(c), b = r.getChannelData(c); for (let i = 0, n = a.length; i < n; i++) b[i] = a[n - 1 - i]; }
    if (this._reversed.size > 8) this._reversed.clear();
    this._reversed.set(buf, r);
    return r;
  }

  // the gain that brings a stretch of a file (seconds) to peak_db
  _normGain(name, buf, a, b, peakDb) {
    const key = `${name}|${buf.length}|${a.toFixed(4)}|${b.toFixed(4)}`;
    let pk = this._peaks.get(key);
    if (pk == null) {
      pk = 0;
      const i0 = Math.max(0, Math.floor(a * buf.sampleRate)), i1 = Math.min(buf.length, Math.ceil(b * buf.sampleRate));
      for (let c = 0; c < buf.numberOfChannels; c++) { const x = buf.getChannelData(c); for (let i = i0; i < i1; i++) { const v = Math.abs(x[i]); if (v > pk) pk = v; } }
      if (this._peaks.size > 256) this._peaks.clear();
      this._peaks.set(key, pk);
    }
    return pk > 1e-9 ? Math.pow(10, peakDb / 20) / pk : 1;
  }

  clipsOf(t) {
    if (this.clipOverride.has(t.name)) return this.clipOverride.get(t.name);
    return (t.notes || []).map((n) => [n[0], n[1], n[8] || 0, (n[3] || 127) / 127]);
  }

  notesOf(t) { return this.noteOverride.get(t.name) || t.notes; }

  // the parts played from their notes: every part with no stem to play, and every part whose notes were edited.
  // A part that has audio on its way (a stem being fetched or swapped, an SFZ part the page is rendering) is not one:
  // a sketch started for it in that moment kept playing on top of the real stem for the rest of the play.
  sketched(t) {
    if (t.audio) return false;
    if (this.mode !== 'stems' || this._sketch(t.name)) return true;
    if (this.buffers.has(t.name)) return false;
    return !t.stem && !this.sfzLocal.has(t.name) && !(this._sfzPending && this._sfzPending.has(t.name));
  }

  setOverrides(notes, clips) {
    const was = this.playing, pos = this.position();
    if (was) this.pause();
    this.noteOverride = notes; this.clipOverride = clips;
    this._wantEdits();
    this._refreshOwners();
    if (was) this.play(pos);
  }

  // ---------------------------------------------------------------- an edited SFZ part heard as its samples
  // A part the page rendered itself (sfzLocal) is rendered again from its edited notes, alone, on the browser sampler
  // (the same path as the first render; its samples are already loaded), and swapped in when it is ready. Until then
  // the sketch (oscillators) plays, as it does for any edited part. Taking the edit back swaps the first render back.
  // audio.editNotesOf(name) -> the part's edited notes in the save payload's encoding, or null.
  _sketch(name) {
    if (!this.noteOverride.has(name)) return false;
    const e = this._edit && this._edit.get(name);
    return !(e && e.done && e.done === e.want);
  }

  _wantEdits() {
    if (!this.session || !this.editNotesOf || !this._sfzBrowser()) return;
    const map = this._edit || (this._edit = new Map());
    for (const t of this.session.tracks) {
      if (!t.sfz || t.audio) continue;
      let e = map.get(t.name);
      const spec = this.noteOverride.has(t.name) ? this.editNotesOf(t.name) : null;
      const want = spec ? JSON.stringify(spec) : '';
      if (!e) { if (!want) continue; e = { want: '', done: '', orig: null, timer: 0, seq: 0 }; map.set(t.name, e); }
      e.want = want;
      if (e.timer) { clearTimeout(e.timer); e.timer = 0; }
      if (want === e.done) continue;
      if (!want) { this._editBack(t, e); continue; }
      if (!this.sfzLocal.has(t.name)) continue;                  // not rendered by the page: stays a sketch
      e.timer = setTimeout(() => { e.timer = 0; this._editRender(t, e, spec, want); }, 350);
    }
  }

  async _editRender(t, e, spec, want) {
    const seq = ++e.seq;
    try {
      const buf = await this.renderSfz(t, null, spec);
      if (seq !== e.seq || e.want !== want || !this.session) return;            // edited again meanwhile: that edit renders
      if (!e.orig) e.orig = this.buffers.get(t.name) || null;
      this._swapStem(t, buf);
      e.done = want;
      this._refreshOwners();
      this.onEditRendered && this.onEditRendered(t.name);
    } catch (err) {
      console.warn('sfz edit render', t.name, err);
    }
  }

  _editBack(t, e) {
    e.seq++;
    if (e.orig) { this._swapStem(t, e.orig); e.orig = null; }
    e.done = '';
    this._refreshOwners();
  }

  // ---------------------------------------------------------------- an environment part heard from its components
  // The part's stems/components/<part>__<layer>.wav files summed by the server with the page's unsaved gain / mute edits
  // (POST /components/mix, envmix.py), swapped in for the bed when it arrives; taking every edit back swaps the bed back.
  setComponentMix(t, edits, solo) {
    const src = this.sfzSourceOf && this.sfzSourceOf(); if (!src || !this.session) return;
    const map = this._edit || (this._edit = new Map());
    let e = map.get(t.name);
    if (!e) { e = { want: '', done: '', orig: null, timer: 0, seq: 0 }; map.set(t.name, e); }
    const sl = solo && solo.length ? solo : null, clean = (edits && Object.keys(edits).length) || sl ? edits || {} : null, want = clean ? 'c:' + JSON.stringify([clean, sl]) : '';
    e.want = want; if (e.timer) { clearTimeout(e.timer); e.timer = 0; }
    if (want === e.done) return;
    if (!want) { this._editBack(t, e); return; }
    e.timer = setTimeout(() => { e.timer = 0; this._compRender(t, e, clean, want, src.pid, sl); }, 250);
  }

  async _compRender(t, e, edits, want, pid, solo) {
    const seq = ++e.seq;
    try {
      const res = await fetch(this.componentsMixUrl(pid), { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ track: t.name, edits, solo: solo || undefined }) });
      if (!res.ok) { let j = null; try { j = await res.json(); } catch { /* */ } throw new Error((j && j.error) || `HTTP ${res.status}`); }
      const buf = await this.ctx.decodeAudioData(await res.arrayBuffer());
      if (seq !== e.seq || e.want !== want || !this.session) return;
      if (!e.orig) e.orig = this.buffers.get(t.name) || null;
      this._swapStem(t, buf);
      e.done = want; this._refreshOwners();
      this.onEditRendered && this.onEditRendered(t.name);
    } catch (err) {
      console.warn('component mix', t.name, err); this._notice && this._notice(`${t.name}: ${err.message || err}`);
    }
  }

  _swapStem(t, buf) {
    this.buffers.set(t.name, buf);
    if (!(this.wasm && this.wasm.idxByName.has(t.name))) this.stemDb.set(t.name, activeDb(buf));
    this._pushWasmStem(t, buf);
    if (this.playing && !this._wasmOwns(t)) { this._fadeLive(t.name); this._startLive(t); }
  }

  async loadAudioClips() {                     // the recorded parts' files, whatever the mode
    await Promise.all(this.session.tracks.filter((t) => t.audio && t.audio.url && !this.buffers.has(t.name)).map(async (t) => {
      try {
        const res = await fetch((window.__apiBase || '') + t.audio.url);
        this.buffers.set(t.name, await this.ctx.decodeAudioData(await res.arrayBuffer()));
      } catch (e) { console.warn('recording', t.name, e); }
    }));
  }

  ensure() {
    if (!this.ctx) {
      this.ctx = new (window.AudioContext || window.webkitAudioContext)({ latencyHint: 'playback' });
      // the monitor: every preview outside the mix (designers, auditions, the fx panel) plays through it, so the
      // master volume reaches them too; ctx.monitor is read where a preview used to connect to ctx.destination
      this.ctx.monitor = this.ctx.createGain();
      this.ctx.monitor.gain.value = this.volume;
      this.ctx.monitor.connect(this.ctx.destination);
    }
    return this.ctx;
  }

  // Browsers keep the context suspended until a user gesture. Call on the first pointer/key event so
  // play, audition and the fx LFOs can start without the "AudioContext was not allowed to start" flood.
  unlock() {
    const c = this.ctx;
    if (c && c.state === 'suspended') c.resume().catch(() => {});
  }

  // The song position being rendered at context time `ct` (now, by default). With the WASM engine the anchor is
  // the worklet's own playhead (it holds while stems are still loading); otherwise the transport's start.
  posAt(ct) {
    if (!this.playing) return this.pos0;
    if (this.wasm && this.wasmStems.size > 0 && this.wasmSyncPos != null) {
      if (!this.wasmSyncRun) return this.wasmSyncPos;
      return Math.max(this.pos0, this.wasmSyncPos + Math.max(-0.5, Math.min(0.25, ct - this.wasmSyncAt)));
    }
    return Math.max(this.pos0, this.pos0 + (ct - this.t0));
  }

  position() { return this.ctx ? this.posAt(this.ctx.currentTime) : this.pos0; }

  // The context time the speakers are playing at the moment `nowMs` (performance.now()). getOutputTimestamp() gives
  // that directly (it includes the device's output latency); without it, currentTime less the reported latencies.
  // The offset to the page clock is smoothed, so the result advances evenly every animation frame instead of in the
  // steps of the audio callback.
  heardCtxTime(nowMs = performance.now()) {
    const ctx = this.ctx;
    if (!ctx) return 0;
    let raw = null;
    try {
      const ts = ctx.getOutputTimestamp && ctx.getOutputTimestamp();
      if (ts && ts.performanceTime > 0 && ts.contextTime > 0) raw = ts.contextTime - ts.performanceTime / 1000;
    } catch { /* */ }
    if (raw == null) raw = ctx.currentTime - (ctx.outputLatency || 0) - (ctx.baseLatency || 0) - nowMs / 1000;
    if (this._clk == null || Math.abs(raw - this._clk) > 0.05) this._clk = raw;
    else this._clk += (raw - this._clk) * 0.08;
    return this._clk + nowMs / 1000 - (this.avOffsetMs || 0) / 1000;
  }

  // How far behind the render the listener is, in ms (for the stage's sync readout).
  latencyMs() {
    if (!this.ctx) return 0;
    return Math.max(0, (this.ctx.currentTime - this.heardCtxTime()) * 1000);
  }

  // The song position the listener hears now: what the stage, the playhead and the meters follow, so what moves on
  // screen is what is heard, not what the audio thread rendered a buffer ago. Never runs backwards while playing.
  heardPosition(nowMs = performance.now()) {
    if (!this.playing || !this.ctx) { this._lastHeard = this.pos0; return this.pos0; }
    let p = this.posAt(this.heardCtxTime(nowMs));
    if (p < this._lastHeard && this._lastHeard - p < 0.08) p = this._lastHeard;
    this._lastHeard = p;
    return p;
  }

  async load(session, library, valuesOf) {
    let done = () => {};
    this.ready = new Promise((r) => { done = r; });
    this.loading = true;
    try {
      return await this._load(session, library, valuesOf);
    } finally {
      this.loading = false; done();
    }
  }

  async _load(session, library, valuesOf) {
    this.stop();
    this.session = session; this.library = library; this.valuesOf = valuesOf;
    this.buffers.clear(); this.stemDb.clear(); this._stemTok.clear(); this.sfzLocal.clear(); this._noteBufs = null; this._warm = null; this._edit = new Map(); this.pos0 = 0;
    const ctx = this.ensure();
    if (this.worklet == null) {
      try {
        await ctx.audioWorklet.addModule(URL.createObjectURL(new Blob([ONE_POLE], { type: 'application/javascript' })));
        this.worklet = true;
      } catch (e) { console.warn('one-pole worklet unavailable: a moving part uses a biquad low-pass', e); this.worklet = false; }
    }
    if (this.masterWorklet == null || this.masterWorklet.ctx !== ctx) {
      try { await ctx.audioWorklet.addModule('./js/master-worklet.js'); this.masterWorklet = { ctx }; }
      catch (e) { console.warn('master worklet unavailable: the preview limits with a compressor and does not match loudness', e); this.masterWorklet = false; }
    }
    this.loudness = null;
    await loadPlugins(ctx);                     // installed plugins' effects (live when they have a WebAssembly build)
    this.buildMaster();
    for (const t of session.tracks) this.buildTrack(t);
    this.mode = session.tracks.some((t) => t.stem) ? 'stems' : 'notes';
    await this._initWasm(ctx, session);
    this._gateChains();                         // a fallback to Web Audio reopens every chain
    this.loadEngineRoom();                      // the space's own IR replaces the synthetic room when it arrives
    return ctx;
  }

  async loadAll(onProgress) {
    let done = () => {};
    const prev = this.ready;
    this.ready = new Promise((r) => { done = r; });
    this.loading = true;
    try {
      await prev;
      const sfz = this._sfzParts();
      if (sfz.length) this.mode = 'stems';
      // the SFZ parts render in the browser while every other stem is fetched, instead of after them
      this._sfzPending = new Set(sfz.map((t) => t.name));
      const sfzDone = sfz.length ? this.loadSfzStems(sfz, onProgress).finally(() => this._sfzPending.clear()) : Promise.resolve();
      if (this.mode === 'stems' && this.session) await Promise.all([sfzDone, this.loadStems(onProgress)]); else await sfzDone;
      if (sfz.length && this.mode === 'stems' && this.session) await this.loadStems(onProgress);   // what failed in the browser loads as before
      if (this.session) await this.loadAudioClips();
    } finally {
      this.loading = false; done();
    }
  }

  // Every stem at once over a pool of fetches (a slow one never holds the others back), in the score's order so the
  // first parts arrive first. onProgress(done, total, name) after each, so the page can draw a part as it lands.
  async loadStems(onProgress) {
    const withStem = this.session.tracks.filter((t) => t.stem && !t.audio && !this.buffers.has(t.name) && !(this._sfzPending && this._sfzPending.has(t.name)));
    let done = 0, next = 0;
    const POOL = 6;
    const one = async (t) => {
      const tok = {};                              // a newer load of this part (or a new project) supersedes this one
      this._stemTok.set(t.name, tok);
      try {
        const src = printedUrl(t) || t.stem.url;   // a print of the chain (live_fx) plays in place of the stem
        const res = await fetch(src.startsWith('http') ? src : (window.__apiBase || '') + src);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const buf = await this.ctx.decodeAudioData(await res.arrayBuffer());
        if (this._stemTok.get(t.name) !== tok) return;
        this.buffers.set(t.name, buf);
        if (!(this.wasm && this.wasm.idxByName.has(t.name))) this.stemDb.set(t.name, activeDb(buf));   // an engine part is measured in the packing worker
        this._pushWasmStem(t, buf);
      } catch (e) { console.warn('stem', t.name, e); }
      onProgress && onProgress(++done, withStem.length, t.name);
    };
    const worker = async () => { while (next < withStem.length) await one(withStem[next++]); };
    await Promise.all(Array.from({ length: Math.min(POOL, withStem.length) }, worker));
  }

  // A part's audio changed on the server (a new engine print, a re-rendered stem) or must be rendered again (an SFZ
  // part): the new file is fetched and decoded FIRST and swapped in when it is ready (_installStem). Until then the part
  // keeps playing what it had. It used to drop its buffer and clear the engine's copy up front, so for the whole fetch
  // and decode it played nothing, or, if Play was pressed in that window, the note sketch (oscillators, a noise burst
  // for an ambience) on top of the real stem for the rest of the play.
  // `rebuild`: the part's chain changes with its file (a print carries the inserts, so the live chain drops them); the
  // chain is rebuilt in the same step as the swap, never before (the old file would play dry) or after (twice wet).
  // `src(t)`: the URL to load in place of the part's own (a new print); `onSwap(t)`: state that changes with the file
  // (the part's print record), applied in the same step as the swap so nothing reads it while the old file plays.
  async reloadStems(names, onProgress, { rebuild = false, src = null, onSwap = null } = {}) {
    if (!this.session) return;
    const set = new Set(names || []);
    const tracks = this.session.tracks.filter((t) => set.has(t.name) && !t.audio);
    const sfz = this._sfzParts(set), sfzNames = new Set(sfz.map((t) => t.name));
    let done = 0;
    const total = tracks.length;
    const one = async (t) => {
      const tok = {};
      this._stemTok.set(t.name, tok);
      try {
        const buf = await this._fetchStem(t, src && src(t));
        if (this._stemTok.get(t.name) !== tok || !this.session) return;   // a newer load of this part wins
        if (onSwap) onSwap(t);
        this._installStem(t, buf, rebuild);
      } catch (e) { console.warn('stem', t.name, e); }
      onProgress && onProgress(++done, total, t.name);
    };
    await Promise.all([
      sfz.length ? this.loadSfzStems(sfz, onProgress, true) : null,
      ...tracks.filter((t) => t.stem && !sfzNames.has(t.name)).map((t) => this._withSlot(() => one(t), 4, '_reload')),
    ]);
    // a part the page rendered whose browser render failed falls back to its engine stem, as on the first load
    const failed = sfz.filter((t) => t.stem && !this.sfzLocal.has(t.name));
    if (failed.length) await Promise.all(failed.map((t) => one(t)));
  }

  // the part's file as the preview should hear it: its engine print when that is current, else its stem
  async _fetchStem(t, url = null) {
    if (!t.stem) throw new Error('no stem');
    const src = url || printedUrl(t) || t.stem.url;
    const res = await fetch(src.startsWith('http') ? src : (window.__apiBase || '') + src);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return this.ctx.decodeAudioData(await res.arrayBuffer());
  }

  // a decoded replacement goes in without a gap: the engine is handed the new copy while the part plays it on its Web
  // Audio chain (_swapStem), and an older pack still in flight for the part is dropped (_stemGen)
  _installStem(t, buf, rebuild = false) {
    this._stemGen.set(t.name, (this._stemGen.get(t.name) || 0) + 1);
    this.prints.delete(t.name);
    this.buffers.set(t.name, buf);
    if (rebuild && this.chains.has(t.name)) this.buildTrack(t);
    this._swapStem(t, buf);
  }

  // where a part's stem starts on the timeline: the engine's stem says so; a part the page rendered starts at 0 s
  _stemStart(t) { return this.sfzLocal.has(t.name) ? 0 : (t.stem && t.stem.start_s) || 0; }

  // ---------------------------------------------------------------- SFZ parts rendered in the browser
  // POST /sfz/preview gives what the engine's SFZ renderer would take for the part (the flattened .sfz, the event
  // spec, the dynamics curve, the random stream); sfz-worker.js fetches only the samples it plays, renders the stem
  // with its own preview_dsp.wasm and hands it back, and the stem plays like the engine's (worklet or Web Audio).
  // The page renders from the saved score: post-sampler stages of the engine's render are not applied.
  _sfzParts(names) {
    if (!this.session || !this._sfzBrowser()) return [];
    return this.session.tracks.filter((t) => t.sfz && !t.audio && (!names || names.has(t.name)));
  }

  async loadSfzStems(tracks, onProgress, swap = false) {
    let done = 0, next = 0;
    const one = async (t) => {
      const tok = {};
      this._stemTok.set(t.name, tok);
      try {
        const buf = await this.renderSfz(t);
        if (this._stemTok.get(t.name) !== tok) return;
        this.sfzLocal.add(t.name);
        if (swap) { this._installStem(t, buf); onProgress && onProgress(++done, tracks.length, t.name); return; }   // a re-render: no gap
        this.buffers.set(t.name, buf);
        if (!(this.wasm && this.wasm.idxByName.has(t.name))) this.stemDb.set(t.name, activeDb(buf));   // an engine part is measured in the packing worker
        this._pushWasmStem(t, buf);
      } catch (e) {
        this.sfzLocal.delete(t.name);
        console.warn('sfz browser render', t.name, e);
        this._notice && this._notice(`${t.name}: the browser render failed (${e.message || e}); the part plays as before`);
      }
      onProgress && onProgress(++done, tracks.length, t.name);
    };
    const lane = async () => { while (next < tracks.length) await one(tracks[next++]); };      // the parts, in the score's order, over the pool
    await Promise.all(Array.from({ length: Math.min(this._sfzPoolSize(), tracks.length) }, lane));
  }

  // A small pool: every worker is one wasm instance with one set of input slots, so a part renders on one worker and
  // several parts render side by side. The sample budget is split between them so memory stays what it was.
  _sfzPoolSize() { return Math.max(1, Math.min(3, Math.floor(((typeof navigator !== 'undefined' && navigator.hardwareConcurrency) || 2) / 2))); }

  _sfzWorkerGet() {
    const busy = (w) => { let n = 0; for (const j of this._sfzJobs.values()) if (j.w === w) n++; return n; };
    const idle = this._sfzWorkers.find((w) => busy(w) === 0);
    if (idle) return idle;
    if (this._sfzWorkers.length >= this._sfzPoolSize()) return this._sfzWorkers.reduce((a, w) => (busy(w) < busy(a) ? w : a));
    const w = new Worker(new URL('./sfz-worker.js', import.meta.url));
    w.onmessage = (ev) => {
      const d = ev.data || {};
      if (d.type === 'decode') { this._sfzDecode(w, d); return; }
      const job = this._sfzJobs.get(d.id);
      if (!job) return;
      if (d.type === 'progress') { job.onProgress && job.onProgress(d.done, d.total); return; }
      this._sfzJobs.delete(d.id);
      if (d.type === 'done') job.resolve(d); else job.reject(new Error(d.error || 'sfz worker'));
    };
    w.onerror = (e) => {
      for (const [id, job] of this._sfzJobs) if (job.w === w) { job.reject(new Error(e.message || 'sfz worker failed')); this._sfzJobs.delete(id); }
      this._sfzWorkers = this._sfzWorkers.filter((x) => x !== w);
      try { w.terminate(); } catch { /* already gone */ }
    };
    this._sfzWorkers.push(w);
    return w;
  }

  // A FLAC/OGG/AIFF sample the worker cannot decode: decoded here at its own rate (an OfflineAudioContext at the
  // file's rate, so offsets and loop points in the .sfz stay in the file's frames), interleaved for wasm.
  async _sfzDecode(w, d) {
    try {
      const fs = nativeRate(new Uint8Array(d.bytes)) || this.ctx.sampleRate;
      const oc = new OfflineAudioContext(1, 1, fs);
      const buf = await oc.decodeAudioData(d.bytes);
      const ch = Math.min(2, buf.numberOfChannels), n = buf.length;
      const pcm = new Float32Array(n * ch);
      for (let c = 0; c < ch; c++) { const x = buf.getChannelData(c); for (let i = 0; i < n; i++) pcm[i * ch + c] = x[i]; }
      w.postMessage({ type: 'decoded', reqId: d.reqId, pcm, channels: ch, fs: buf.sampleRate }, [pcm.buffer]);
    } catch (e) {
      w.postMessage({ type: 'decoded', reqId: d.reqId, error: String((e && e.message) || e) });
    }
  }

  async renderSfz(t, onProgress, notes) {
    const src = this.sfzSourceOf && this.sfzSourceOf();
    if (!src) throw new Error('no project');
    const ctx = this.ensure(), sr = ctx.sampleRate;
    const abs = (u) => new URL(u, window.location.href).href;     // the worker resolves against its own URL
    const res = await fetch(src.preview, { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ track: t.name, score: src.score || undefined, sr, notes: notes || undefined }) });
    const answerText = await res.text();      // parsed once, in the worker (a large answer was parsed here and cloned again)
    if (!res.ok) { let e = null; try { e = JSON.parse(answerText); } catch { /* */ } throw new Error((e && e.error) || `HTTP ${res.status}`); }
    const base = (typeof window !== 'undefined' && window.__apiBase) || '';
    // a render kept on disk (OPFS) under everything it depends on: the same notes, patches and engine give the same samples
    const pid = src.pid; let ck = null;
    if (pid && rendercache.enabled()) {
      rendercache.sweepOnce(pid);              // other projects' entries go, the folder is capped
      ck = await rendercache.keyOf(pid, sr, await this._renderEngineTag(abs(base + '/wasm/preview_dsp.wasm')), answerText);
      const hit = await rendercache.get(pid, ck);
      if (hit && hit.l.length) {
        const cached = ctx.createBuffer(2, hit.l.length, sr);
        cached.copyToChannel(hit.l, 0); cached.copyToChannel(hit.r, 1);
        return cached;
      }
    }
    const id = ++this._sfzSeq, w = this._sfzWorkerGet();
    const d = await new Promise((resolve, reject) => {
      this._sfzJobs.set(id, { resolve, reject, onProgress, w });
      w.postMessage({ type: 'render', id, wasmUrl: abs(base + '/wasm/preview_dsp.wasm'), sampleUrl: abs(src.sample), answerText, budgetMb: Math.max(96, Math.floor(384 / this._sfzPoolSize())) });
    });
    const n = Math.max(1, d.frames);
    const buf = ctx.createBuffer(2, n, sr);
    if (d.frames) { buf.copyToChannel(d.l, 0); buf.copyToChannel(d.r, 1); }
    if (ck && d.frames) rendercache.put(pid, ck, d.l, d.r);      // written in the background (the arrays are handed over)
    return buf;
  }

  // which build of the renderer made a cached render: the wasm file's own headers
  _renderEngineTag(url) {
    if (!this._engineTag) {
      this._engineTag = fetch(url, { method: 'HEAD' }).then((r) => [r.headers.get('etag'), r.headers.get('last-modified'), r.headers.get('content-length')].join('|')).catch(() => 'unknown');
    }
    return this._engineTag;
  }

  // ---------------------------------------------------------------- releasing and decoding stems again
  // A part the engine plays on its own (its stem is in the engine's memory, no Web Audio copy, no speaker layout)
  // does not need its decoded float32 copy: the page keeps its size, outline and identity (ReleasedBuffer) and decodes
  // the stem again for whatever needs samples (the editor's waveform, a follower, the fx panel, an audition, a layout).
  // The selected part, a follower's source and anything pinned (app.js) stay decoded.
  _releasable(t, buf) {
    return !KEEP_BUFFERS && buf && !buf.released && !(this._edit && this._edit.get(t.name) && this._edit.get(t.name).done) && this.wasm && !this._rigLive() && !this.rig && this.mode === 'stems'
      && (t.stem || this.sfzLocal.has(t.name)) && !t.audio && this._wasmOwns(t) && this.wasmStems.has(t.name) && !this._wasmCopying.has(t.name) && hasPeaks(buf);
  }

  scheduleRelease(ms = 4000) {
    if (KEEP_BUFFERS || this._releaseTimer) return;
    this._releaseTimer = setTimeout(() => { this._releaseTimer = 0; this.releaseIdle(); }, ms);
  }

  releaseIdle() {
    if (!this.session || !this.wasm) return 0;
    const pin = (this.pinned && this.pinned()) || new Set(); let n = 0;
    for (const t of this.session.tracks) {
      const buf = this.buffers.get(t.name);
      if (pin.has(t.name) || (this._hydratedAt && performance.now() - (this._hydratedAt.get(t.name) || -1e9) < 8000)) continue;
      if (!this._releasable(t, buf)) continue;
      const stub = new ReleasedBuffer(buf);
      this._bufIds.set(stub, this._bufTag(buf));            // the print key must not notice the swap
      carryPeaks(buf, stub);
      this.buffers.set(t.name, stub); n++;
    }
    return n;
  }

  // the part's decoded stem, or null while it is released (and being decoded again: audio.onHydrate(name) says when)
  stemData(name) {
    const b = this.buffers.get(name);
    if (b && b.released) { this.hydrate(name).catch(() => {}); return null; }
    return b || null;
  }

  hydrate(name) {
    const cur = this.buffers.get(name);
    if (!cur || !cur.released) return Promise.resolve(cur || null);
    const jobs = this._hydrating || (this._hydrating = new Map());
    if (jobs.has(name)) return jobs.get(name);
    const t = this.session && this.session.tracks.find((x) => x.name === name);
    const job = (async () => {
      let buf;
      if (t && this.sfzLocal.has(name)) buf = await this.renderSfz(t);            // a part the page rendered: rendered again, same notes, same samples
      else {
        if (!t || !t.stem) throw new Error('no stem to decode');
        const src = printedUrl(t) || t.stem.url;
        const res = await fetch(src.startsWith('http') ? src : (window.__apiBase || '') + src);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        buf = await this.ctx.decodeAudioData(await res.arrayBuffer());
      }
      const now = this.buffers.get(name);
      if (now !== cur) return now && !now.released ? now : null;          // reloaded meanwhile: that one wins
      if (buf.length !== cur.length || buf.sampleRate !== cur.sampleRate) { this.buffers.delete(name); throw new Error('the stem changed on disk: reload it'); }
      this._bufIds.set(buf, this._bufTag(cur)); carryPeaks(cur, buf);
      this.buffers.set(name, buf);
      (this._hydratedAt || (this._hydratedAt = new Map())).set(name, performance.now());
      this.onHydrate && this.onHydrate(name);
      this.scheduleRelease(10000);
      return buf;
    })().finally(() => jobs.delete(name));
    jobs.set(name, job);
    return job;
  }

  hydrateAll() {
    const names = [...this.buffers].filter(([, b]) => b && b.released).map(([n]) => n);
    return Promise.all(names.map((n) => this.hydrate(n).catch(() => null)));
  }

  syncWasmStems() {
    if (!this.wasm || !this.session) return;
    for (const t of this.session.tracks) {
      const buf = this.buffers.get(t.name);
      if (buf && !t.audio && !this.wasmStems.has(t.name)) this._pushWasmStem(t, buf);
    }
  }

  // ---------------------------------------------------------------- the film program bus
  // The cue as the dialogue program will hear it: the mixer's output (after its master chain) through the program
  // bus of preview_dsp.wasm (program-worklet.js), ducked by the render's own curves, with the guide voice added and
  // metered (BS.1770). `curves` is GET /api/project/<p>/program; `guide` the AudioBuffer of its program_voice.wav.
  // setProgram(null) takes it out: the mix plays as before.
  async setProgram(curves, guide, onMeters) {
    const ctx = this.ensure();
    if (!curves) {
      if (this.program && this.program.node) {
        try { this.program.node.port.postMessage({ type: 'dispose' }); } catch { /* */ }
        this._wireProgram(false);
      }
      this.program = null;
      return true;
    }
    if (!this.program) {
      const base = (typeof window !== 'undefined' && window.__apiBase) || '';
      const res = await fetch(base + '/wasm/preview_dsp.wasm');
      if (!res.ok) throw new Error('preview_dsp.wasm is not built: run python scripts/setup_skill.py');
      const wasmBytes = await res.arrayBuffer();
      if (!this._programWorkletAdded) { await ctx.audioWorklet.addModule('./js/program-worklet.js'); this._programWorkletAdded = true; }
      const node = new AudioWorkletNode(ctx, 'musicgen-program-worklet', {
        numberOfInputs: 1, numberOfOutputs: 1, outputChannelCount: [2], channelCount: 2, channelCountMode: 'explicit',
      });
      const ok = await new Promise((resolve) => {
        const timer = setTimeout(() => resolve('the program bus did not start'), 10000);
        node.port.onmessage = (ev) => {
          const d = ev.data || {};
          if (d.type === 'ready') { clearTimeout(timer); resolve(d.ok ? true : (d.error || 'init failed')); }
          else if (d.type === 'meters' && this.program && this.program.onMeters) this.program.onMeters(d.m, d.running);
        };
        node.port.postMessage({ type: 'init', wasmBytes }, [wasmBytes]);
      });
      if (ok !== true) throw new Error(ok);
      this.program = { node, onMeters };
      this._wireProgram(true);
    }
    this.program.onMeters = onMeters || this.program.onMeters;
    const port = this.program.node.port;
    port.postMessage({ type: 'curves', hz: curves.hz, pre: curves.pre, split: curves.split,
      rest: Float32Array.from(curves.rest), band: Float32Array.from(curves.band), shape: Float32Array.from(curves.shape) });
    if (guide) {
      const ch = Math.min(2, guide.numberOfChannels), n = guide.length;
      let peak = 0;
      const chans = [...Array(ch)].map((_, c) => guide.getChannelData(c));
      for (const d of chans) for (let i = 0; i < n; i++) { const a = Math.abs(d[i]); if (a > peak) peak = a; }
      const scale = (peak || 1) / 32767, data = new Int16Array(n * ch);
      for (let i = 0; i < n; i++) for (let c = 0; c < ch; c++) data[i * ch + c] = Math.round(chans[c][i] / scale);
      port.postMessage({ type: 'guide', data, channels: ch, frames: n, scale }, [data.buffer]);
    }
    port.postMessage({ type: 'seek', samplePos: Math.max(0, Math.round(this.position() * ctx.sampleRate)) });
    if (this.playing) this.seek(this.position());
    return true;
  }

  setProgramLevels(duck, bedDb, guideDb) {
    if (!this.program || !this.program.node) return;
    this.program.node.port.postMessage({ type: 'set', duck: !!duck, bed: Math.pow(10, bedDb / 20), guide: Math.pow(10, guideDb / 20) });
  }

  _wireProgram(on) {
    const m = this.master, node = this.program && this.program.node;
    if (!m || !m.preVol || !node) return;
    try { m.preVol.disconnect(m.vol); } catch { /* not wired */ }
    try { m.preVol.disconnect(node); } catch { /* not wired */ }
    try { node.disconnect(); } catch { /* not wired */ }
    if (on) { m.preVol.connect(node); node.connect(m.vol); } else m.preVol.connect(m.vol);
  }

  // ---------------------------------------------------------------- master and room
  // The master's loudness (master-worklet.js): what is heard (momentary, short-term, integrated) against the target, and
  // the gain that brings the mix there, kept per project so the next play starts at it instead of learning it again.
  _onLoudness(d) {
    this.loudness = d;
    const id = this.session && this.session.id;
    if (id && d.gain_db != null && typeof localStorage !== 'undefined') {
      try { localStorage.setItem(`musicgen.loudgain.${id}`, String(Math.round(d.gain_db * 10) / 10)); } catch { /* private mode */ }
    }
  }
  _savedLoudGain() {
    const id = this.session && this.session.id;
    try { const v = id && typeof localStorage !== 'undefined' ? localStorage.getItem(`musicgen.loudgain.${id}`) : null; return v == null ? null : +v; }
    catch { return null; }
  }
  setMatchLoudness(on) {
    this.matchLoudness = !!on;
    if (this.masterNode) this.masterNode.port.postMessage({ type: 'config', match: !!on,
      target: ((this.session || {}).master || {}).lufs ?? ((this.session || {}).preview_master || {}).lufs ?? -16,
      width: ((this.session || {}).preview_master || {}).width, mono_below: ((this.session || {}).preview_master || {}).mono_below });
  }

  buildMaster() {
    const ctx = this.ctx, s = this.session, mix = s.mix || {};
    if (this.master) { try { this.master.input.disconnect(); this.master.out.disconnect(); } catch { /* fresh */ } }
    if (this.masterNode) {                       // the old master's worklet stops (it would meter silence and spend CPU)
      try { this.masterNode.port.onmessage = null; this.masterNode.port.postMessage({ type: 'dispose' }); this.masterNode.disconnect(); } catch { /* gone */ }
      this.masterNode = null;
    }
    const input = ctx.createGain();
    const ms = mix.mastering || {};
    let node = input;
    const chainTo = (n) => { node.connect(n); node = n; };
    const hp = ctx.createBiquadFilter(); hp.type = 'highpass'; hp.frequency.value = ms.highpass_hz || 24; chainTo(hp);
    const tone = ((ms.tones || {})[(s.master || {}).tone || 'neutral']) || [];
    for (const b of tone) chainTo(bandNode(ctx, b));
    const prof = (ms.profiles || {})[ms.profile || 'default'] || {};
    if (prof.glue !== false && ms.glue) {
      const g = ctx.createDynamicsCompressor();
      g.threshold.value = ms.glue.threshold_db; g.ratio.value = ms.glue.ratio; g.knee.value = 6;
      g.attack.value = ms.glue.attack_ms / 1000; g.release.value = ms.glue.release_ms / 1000; chainTo(g);
      const mk = ctx.createGain(); mk.gain.value = compMakeupUndo(g.threshold.value, g.ratio.value); chainTo(mk);
    }
    const fxIn = ctx.createGain(); chainTo(fxIn);
    this.masterFx = [];
    for (const fx of (this.masterChain || mix.master_fx || [])) {
      if (fx._bypass) continue;
      const e = buildEffect(ctx, fx, this.library); node.connect(e.input); node = e.output; this.masterFx.push(e);
    }
    // the render's end of the master (mastering.master_chain): width, mono_below, the gain to the LUFS target and the
    // brickwall limiter at the ceiling, in master-worklet.js; a compressor stand-in only where the worklet cannot load
    const pm = s.preview_master || {};
    const ceiling = (s.master || {}).true_peak ?? pm.true_peak ?? -1.5;
    if (this.masterWorklet && this.masterWorklet.ctx === ctx) {
      const lim = new AudioWorkletNode(ctx, 'musicgen-master', { numberOfInputs: 1, numberOfOutputs: 1, outputChannelCount: [2] });
      lim.port.onmessage = (e) => { if (e.data && e.data.type === 'meters') this._onLoudness(e.data); };
      lim.port.postMessage({ type: 'config', target: (s.master || {}).lufs ?? pm.lufs ?? -16, ceiling_db: ceiling,
        match: this.matchLoudness !== false, width: pm.width, mono_below: pm.mono_below, gain_db: this._savedLoudGain() });
      this.masterNode = lim;
      chainTo(lim);
    } else {
      const lim = ctx.createDynamicsCompressor();
      lim.threshold.value = ceiling; lim.ratio.value = 20; lim.knee.value = 0;
      lim.attack.value = 0.001; lim.release.value = 0.12; chainTo(lim);
      const mk = ctx.createGain(); mk.gain.value = compMakeupUndo(lim.threshold.value, lim.ratio.value); chainTo(mk);
      this.masterNode = null;
    }
    const preVol = node;                                 // the film program bus goes here, after the limiter
    const vol = ctx.createGain(); vol.gain.value = this.volume; chainTo(vol);
    const an = ctx.createAnalyser(); an.fftSize = 2048; an.smoothingTimeConstant = 0.7; chainTo(an);
    an.connect(ctx.destination);
    // on a speaker layout the parts and the room return go to the virtual loudspeakers (rig.js), which feed the master
    if (this.rig) this.rig.dispose();
    // a layout the engine decodes itself (ABI 12) needs no browser speakers at all
    const rs = this._rigLive();
    this.rig = rs && !this._wasmField() ? buildRig(ctx, rs.L, rs.I, input, rs.c) : null;
    const room = this.roomGraph();
    try { room.out.disconnect(); } catch { /* new */ }
    room.out.connect(this.rig ? this.rig.reverbIn : input);
    this.master = { input, out: an, analyser: an, vol, preVol, roomIn: room.roomIn, rooms: room.rooms };
    if (this.program && this.program.node) this._wireProgram(true);
    if (this.wasm && this.wasm.node) {
      try { this.wasm.node.disconnect(); } catch { /* fresh */ }
      this.wasm.node.connect(input, 0);
      if (this.wasm.external) this.wasm.node.connect(room.roomIn, 1);    // its room send: into the shared room
    }
    this.setRoomWeights(this.pos0);
  }

  // The shared room: one IR from the space preset (or one per scene), the return filtered as mix `space.return` says.
  // Its convolvers are kept while the room is the same, so changing the speaker layout, the route or the master chain
  // does not rebuild seconds-long impulse responses (that made the preview fall silent for over half a second).
  roomGraph() {
    const ctx = this.ctx, s = this.session, mix = s.mix || {}, sp = s.space || {}, ret = ((mix.space || {}).return) || {};
    // one room, or one per scene (hoa.HoaBus._states): each scene's decay is the engine's late_cfg (Eyring for "auto"),
    // its level relative to the first room's late level, its weight over time hoa.scene_weights
    const scenes = this.scenes();
    const specs = (scenes.length > 1 ? scenes : [{ rt60: sp.rt60, pre_delay_ms: sp.pre_delay_ms, hf_decay: sp.hf_decay }]).map((sc) => ({
      decay: Math.min(12, sc.rt60 || sp.rt60 || 1.2), predelayMs: sc.pre_delay_ms ?? sp.pre_delay_ms ?? 10, dampHz: 9000, hfDecay: sc.hf_decay ?? 0.5,
      lvl: (sc.level_db != null && scenes[0] && scenes[0].level_db != null) ? dbToGain(sc.level_db - scenes[0].level_db) : 1 }));
    // one room with the engine's own IR (when it has arrived), else the synthetic stand-in shaped from rt60
    const eng = specs.length === 1 && this.engineIR && this.engineIR.ctx === ctx && this.engineIR.name === sp.name ? this.engineIR : null;
    // the render's return (dsp_utils.reverb_bus x mix.reverb_return): first-order high- and low-pass at the band
    // spatial_hrtf.room.return_band gives this space, its low band added back at low_db, then the return level
    const pm = s.preview_master || {}, band = pm.return_band || {};
    const hpHz = band.highpass_hz ?? ret.highpass_hz ?? 150, lpHz = band.lowpass_hz ?? ret.lowpass_hz ?? 7500;
    const lowDb = band.low_db ?? ret.low_gain_db ?? 0, retGain = pm.reverb_return ?? 1;
    const key = JSON.stringify([specs, hpHz, lpHz, lowDb, retGain, eng ? eng.id : null]);
    if (this._room && this._room.key === key && this._room.ctx === ctx) return this._room;
    if (this._room) { try { this._room.roomIn.disconnect(); this._room.out.disconnect(); } catch { /* */ } }
    const first = (hz, high) => {                 // pedalboard's High/LowpassFilter: first order, bilinear
      const K = Math.tan(Math.PI * Math.min(hz, ctx.sampleRate * 0.45) / ctx.sampleRate), a1 = (K - 1) / (K + 1);
      return high ? ctx.createIIRFilter([1 / (1 + K), -1 / (1 + K)], [1, a1]) : ctx.createIIRFilter([K / (1 + K), K / (1 + K)], [1, a1]);
    };
    const rhp = first(hpHz, true), rlp = first(lpHz, false);
    const rls = ctx.createGain(); rls.gain.value = retGain;
    const lowBand = ctx.createBiquadFilter(); lowBand.type = 'lowpass'; lowBand.frequency.value = Math.min(ctx.sampleRate * 0.45, 2 * hpHz);
    const lowAmt = ctx.createGain(); lowAmt.gain.value = Math.pow(10, lowDb / 20) - 1;
    const roomIn = ctx.createGain();
    rhp.connect(rlp); rlp.connect(rls); rlp.connect(lowBand); lowBand.connect(lowAmt); lowAmt.connect(rls);
    const rooms = specs.map(({ lvl, ...ir }) => {
      const conv = ctx.createConvolver();
      if (eng) conv.normalize = false;             // the engine's IR carries its own level, as the render convolves it
      conv.buffer = eng ? eng.buffer : makeIR(ctx, ir);
      const w = ctx.createGain();
      roomIn.connect(conv); conv.connect(w); w.connect(rhp);
      return { w, lvl };
    });
    this._room = { key, ctx, roomIn, rooms, out: rls, engine: !!eng };
    return this._room;
  }

  // Fetch the space's impulse response from the engine (the same make_ir the render's stereo bus uses) and swap it
  // into the shared room. A room with scenes keeps one synthetic IR per scene (their weights move over time).
  async loadEngineRoom() {
    const s = this.session, ctx = this.ctx, sp = (s && s.space) || {};
    if (!ctx || !s || !s.id || !sp.name || this.scenes().length > 1) return false;
    if (this.engineIR && this.engineIR.ctx === ctx && this.engineIR.name === sp.name && this.engineIR.version === s.version) return true;
    const base = (typeof window !== 'undefined' && window.__apiBase) || '';
    try {
      const res = await fetch(`${base}/api/project/${s.id}/room/impulse`, { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ space: sp.name, sr: ctx.sampleRate === 44100 ? 44100 : 48000, max_s: 12 }) });
      if (!res.ok) return false;
      const buffer = await ctx.decodeAudioData(await res.arrayBuffer());
      if (this.session !== s) return false;
      this.engineIR = { ctx, name: sp.name, version: s.version, buffer, id: `${sp.name}@${s.version}@${buffer.length}` };
      this._rewireRoom();
      return true;
    } catch (e) { console.warn('engine room IR unavailable, keeping the synthetic room', e); return false; }
  }

  _rewireRoom() {
    const m = this.master;
    if (!m) return;
    const old = this._room, room = this.roomGraph();
    if (room === old) return;
    try { room.out.disconnect(); } catch { /* new */ }
    room.out.connect(this.rig ? this.rig.reverbIn : m.input);
    for (const c of this.chains.values()) { try { c.send.disconnect(); } catch { /* */ } c.send.connect(room.roomIn); }
    if (this.wasm && this.wasm.node && this.wasm.external) {
      try { this.wasm.node.disconnect(1); } catch { /* */ }
      this.wasm.node.connect(room.roomIn, 1);
    }
    m.roomIn = room.roomIn; m.rooms = room.rooms;
    this.setRoomWeights(this.pos0);
  }

  scenes() {
    const sp = (this.session && this.session.space) || {};
    if (!sp.route || !sp.route.hoa) return [];
    return this.scenesOf ? this.scenesOf() : (sp.scenes || []);
  }

  setRoomWeights(t) {
    const m = this.master, sc = this.scenes();
    if (!m) return;
    const w = sc.length > 1 ? sceneWeights(sc, t) : [1];
    const now = this.ctx.currentTime;            // a short glide, so scrubbing across a scene change is a crossfade, not a click
    m.rooms.forEach((r, i) => {
      const target = Math.max(0, Number.isFinite(w[i]) ? w[i] : 0) * r.lvl;
      r.w.gain.cancelScheduledValues(0);
      r.w.gain.setValueAtTime(r.w.gain.value, now);
      r.w.gain.linearRampToValueAtTime(target, now + 0.02);
    });
    if (this.wasm) this._pushWasmRoom(t);
  }

  scheduleRooms(from, when) {
    const m = this.master, sc = this.scenes();
    if (!m || sc.length < 2) return;
    const end = Math.max(from + 0.1, (this.session.duration_s || 0) + 2), n = Math.max(2, Math.ceil((end - from) * CURVE_HZ));
    const curves = m.rooms.map(() => new Float32Array(n));
    for (let j = 0; j < n; j++) {
      const w = sceneWeights(sc, from + j / CURVE_HZ);
      m.rooms.forEach((r, i) => {
        const val = (Number.isFinite(w[i]) ? w[i] : 0) * r.lvl;
        curves[i][j] = Number.isFinite(val) ? val : 0;
      });
    }
    const now = this.ctx.currentTime;          // linear ramp to curve start (never setTargetAtTime before setValueCurveAtTime)
    const start = Math.max(when, now + 0.025);
    m.rooms.forEach((r, i) => {
      r.w.gain.cancelScheduledValues(0);
      r.w.gain.setValueAtTime(r.w.gain.value, now);
      r.w.gain.linearRampToValueAtTime(curves[i][0], start);
      r.w.gain.setValueCurveAtTime(curves[i], start, (n - 1) / CURVE_HZ);
    });
  }

  // spec: {L (layout), I (the room as installed), c (speed of sound)} or null for the stereo/headphone mix
  setRig(spec) {
    this.rigSpec = spec;
    // a speaker layout plays every part on Web Audio, which needs samples: decode the released ones first, and go on
    // playing on the engine until they are in
    const go = () => { if (this.rigSpec !== spec) return; this._wasmMonitor(); this.rebuildAll(); };
    const need = [...this.buffers].filter(([, b]) => b && b.released).length;
    if (spec && need && !KEEP_BUFFERS && !LIVE_STEREO) { this._notice && this._notice(`decoding ${need} stems again for the speaker layout; they keep playing on the engine until then`); this.hydrateAll().then(go, go); } else go();
  }

  speakerDb(name) {
    if (this.rig) return this.rig.level(name);
    const L = this.wasmLayout, m = this.wasmSpk;
    if (!L || !L.ok || !m || !this.rigSpec) return -100;
    const i = L.names.indexOf(name), v = i >= 0 ? m[i] : 0;
    return v > 0 ? 20 * Math.log10(v) : -100;
  }

  // The layout's monitor as the engine's sub-mode: 0 the room (head filters), 1 the fold, 2 mono, 3 one speaker.
  _layoutSub() {
    const mon = (this.rigSpec && this.rigSpec.I && this.rigSpec.I.monitor) || 'room';
    if (mon === 'fold') return { sub: 1, solo: 0 };
    if (mon === 'mono') return { sub: 2, solo: 0 };
    if (mon.startsWith('solo:')) {
      const i = mains(this.rigSpec.L).findIndex((s) => s.name === mon.slice(5));
      return { sub: 3, solo: Math.max(0, i) };     // the LFE alone has no field feed: it is silent here
    }
    return { sub: 0, solo: 0 };
  }

  // whether the engine plays the speaker layout (its decoder is in, and for the room the head filters too)
  _wasmField() {
    const L = this.wasmLayout;
    if (!this._rigLive() || !this.wasm || !L || !L.ok) return false;
    return this._layoutSub().sub !== 0 || !!(this.wasmBinaural && this.wasmBinaural.ok);
  }

  // The layout's decoder for the engine: the render's AllRAD rows (fetched once per speaker set), each scaled by the
  // speaker's installed trim and polarity, then the fold-down coefficients.
  async _wasmLayoutLoad() {
    const w = this.wasm, s = this.session, spec = this.rigSpec;
    if (!w || !s || !s.id || !spec) return;
    const spk = mains(spec.L), I = spec.I || {};
    const setKey = JSON.stringify(spk.map((x) => [x.name, x.azimuth, x.elevation || 0]));
    const key = JSON.stringify([setKey, I.speakers || {}, I.radius, spec.L.downmix || {}]);
    if (this.wasmLayout && this.wasmLayout.key === key && !this.wasmLayout.error) return;
    this.wasmLayout = { key, ok: false, names: spk.map((x) => x.name), pending: true };
    try {
      let rows = this._decCache.get(setKey);
      if (!rows) {
        const base = (typeof window !== 'undefined' && window.__apiBase) || '';
        const res = await fetch(`${base}/api/project/${s.id}/spatial/layout-decoder`, { method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ speakers: spk.map((x) => ({ name: x.name, azimuth: x.azimuth, elevation: x.elevation || 0 })) }) });
        if (!res.ok) throw new Error((await res.json().catch(() => ({}))).error || `HTTP ${res.status}`);
        rows = new Float32Array(await res.arrayBuffer());
        this._decCache.set(setKey, rows);
      }
      if (this.wasm !== w || !this.wasmLayout || this.wasmLayout.key !== key) return;
      const n = spk.length, k = rows.length / n, inst = spec.I ? installed(spec.L, spec.I, spec.c) : {};
      const data = new Float32Array(n * k + 2 * n);
      spk.forEach((x, i) => {
        const q = inst[x.name] || { amp: 1, sign: 1 }, g = (q.amp ?? 1) * (q.sign ?? 1);
        for (let j = 0; j < k; j++) data[i * k + j] = rows[i * k + j] * g;
        const cf = (spec.L.downmix || {})[x.name] || [0, 0];
        data[n * k + 2 * i] = +cf[0] || 0; data[n * k + 2 * i + 1] = +cf[1] || 0;
      });
      w.node.port.postMessage({ type: 'layout-decoder', key, speakers: n, data }, [data.buffer]);
    } catch (e) {
      console.warn('layout decoder unavailable, keeping the browser speakers', e);
      if (this.wasmLayout && this.wasmLayout.key === key) this.wasmLayout = { key, ok: false, names: [], error: String(e.message || e) };
    }
  }

  setMasterChain(chain) { this.masterChain = chain; this.rebuildAll(); }

  setVolume(v) {
    this.volume = v;
    if (this.master) this.master.vol.gain.value = v;
    if (this.ctx && this.ctx.monitor) this.ctx.monitor.gain.setTargetAtTime(v, this.ctx.currentTime, 0.01);
  }

  setRoute(route) { this.route = route; this._wasmMonitor(); this.rebuildAll(); this._headChanged(); }

  // The listener's turn of the headphone field in degrees (immersive.rotation's convention: yaw +30 moves a source at
  // 30 deg to 60 deg). A head tracker passes the negative of the head's own turn, so the scene stays put.
  setRotation(yaw = 0, pitch = 0, roll = 0) {
    const f = (v) => (Number.isFinite(+v) ? +v : 0);
    this.rotation = { yaw: f(yaw), pitch: f(pitch), roll: f(roll) };
    if (this.wasm) this.wasm.node.port.postMessage({ type: 'rotation', ...this.rotation });
  }

  // Tell the engine which monitor plays, and on headphones fetch the piece's decoder once per session version.
  async _wasmMonitor() {
    const w = this.wasm, s = this.session, ctx = this.ctx;
    if (!w || !s || !ctx) return;
    const phones = this._phones(), layout = !!this._rigLive();
    const { sub, solo } = this._layoutSub();
    w.node.port.postMessage({ type: 'monitor', mode: layout ? 'layout' : phones ? 'headphones' : 'speakers', sub, solo });
    if (layout) this._wasmLayoutLoad();
    const key = `${s.id}@${s.version}@${ctx.sampleRate}`;
    if (!(phones || (layout && sub === 0)) || !s.id || (this.wasmBinaural && this.wasmBinaural.key === key)) return;
    this.wasmBinaural = { key, ok: false };
    const base = (typeof window !== 'undefined' && window.__apiBase) || '';
    try {
      const res = await fetch(`${base}/api/project/${s.id}/spatial/headphone-filters`, { method: 'POST',
        headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ sr: ctx.sampleRate === 44100 ? 44100 : 48000 }) });
      if (!res.ok) throw new Error((await res.json().catch(() => ({}))).error || `HTTP ${res.status}`);
      const meta = JSON.parse(res.headers.get('X-Filters') || '{}');
      const data = new Float32Array(await res.arrayBuffer());
      if (this.wasm !== w || !this.wasmBinaural || this.wasmBinaural.key !== key) return;
      this.wasmBinaural.head = meta.head_set || null;
      w.node.port.postMessage({ type: 'binaural-filters', key, taps: meta.taps | 0, channels: meta.channels | 0, data }, [data.buffer]);
    } catch (e) {
      console.warn('headphone decoder unavailable, keeping the browser HRTF', e);
      if (this.wasmBinaural && this.wasmBinaural.key === key) this.wasmBinaural = { key, ok: false, error: String(e.message || e) };
      this._headChanged();
    }
  }

  // What the headphone preview plays through: the piece's own decoder ('piece'), the browser panner while the
  // decoder loads ('loading'), or the browser panner because it could not be had ('browser', with the reason).
  _headChanged() { if (this.onHeadphones) { try { this.onHeadphones(this.headphoneState()); } catch (e) { console.warn(e); } } }

  headphoneState() {
    const b = this.wasmBinaural;
    if (LIVE_STEREO && this.route === 'headphones') {
      return { route: this.route, decoder: 'stereo', head_set: null, reason: 'the live preview plays stereo; the 3D is heard in the render',
        rotation: { ...this.rotation } };
    }
    const decoder = !this.wasm ? 'browser' : b && b.ok ? 'piece' : b && !b.error ? 'loading' : 'browser';
    return { route: this.route, decoder, head_set: (b && b.head) || null,
      reason: !this.wasm ? 'the fast preview engine is off' : (b && b.error) || null, rotation: { ...this.rotation } };
  }

  rebuilding = false;
  rebuildAll() {
    if (this.rebuilding) return;
    const pos = this.position(), was = this.playing;
    if (was) this.pause();
    this.rebuilding = true;
    this.buildMaster();
    for (const t of this.session.tracks) this.buildTrack(t);
    this.rebuilding = false;
    this._refreshOwners();
    if (was) this.play(pos);
    this.loadEngineRoom();
  }

  // ---------------------------------------------------------------- one stem's chain
  // The part's chain before its fader, from `input`: stage gain, EQ bands, compressor, insert effects. buildTrack
  // plays it live; _renderPre prints it offline for the engine, from the very same nodes.
  _buildPre(ctx, t, v, input) {
    const stage = ctx.createGain();
    stage.gain.value = this.mode === 'stems' ? dbToGain(v.stage_gain_db || 0) : 1;
    input.connect(stage);
    let node = stage;
    const to = (n) => { node.connect(n); node = n; };
    for (const b of [...((t.role_chain || {}).eq || []), ...(v.eq_mix || []), ...(t.eq_preset || [])]) {
      if (b._bypass) continue;
      to(bandNode(ctx, b));
    }
    const comp = t.comp || (t.role_chain || {}).comp;
    if (comp) {
      const c = ctx.createDynamicsCompressor();
      c.threshold.value = comp.thr ?? -22; c.ratio.value = Math.min(20, comp.ratio ?? 2.5); c.knee.value = 0;
      c.attack.value = (comp.attack ?? 15) / 1000; c.release.value = (comp.release ?? 150) / 1000; to(c);
      const mk = ctx.createGain(); mk.gain.value = compMakeupUndo(c.threshold.value, c.ratio.value); to(mk);
    }
    const effects = [];
    for (const fx of this._inserts(t, v)) {
      const e = buildEffect(ctx, fx, this.library);
      node.connect(e.input); node = e.output; effects.push(e);
    }
    return { node, effects };
  }

  buildTrack(t) {
    const ctx = this.ctx, mix = this.session.mix || {};
    const old = this.chains.get(t.name);
    if (old) { old.effects.forEach((e) => e.stop()); try { old.input.disconnect(); old.out.disconnect(); old.send.disconnect(); } catch { /* */ } }
    const v = this.valuesOf(t);
    // the same input node across rebuilds: a part playing live keeps its source through an edit (it used to go silent
    // until the next seek, its source still feeding the old chain)
    const input = old ? old.input : ctx.createGain();
    const built = this._buildPre(ctx, t, v, input), effects = built.effects;
    let node = built.node;
    const to = (n) => { node.connect(n); node = n; };
    const pre = node;
    const level = ctx.createGain(); level.gain.value = dbToGain(v.gain_db); to(level);
    const ride = ctx.createGain(); to(ride);                 // the score's gain lane, on top of the mixed level
    const mute = ctx.createGain(); mute.gain.value = this.audible(t) ? 1 : 0; to(mute);
    const meter = ctx.createAnalyser(); meter.fftSize = 2048; mute.connect(meter);
    // placement
    const law = mix.distance_law || {};
    const sp = v.spatial || {};
    const path = this.session.space && this.session.space.route && this.session.space.route.hoa && this.pathOf ? this.pathOf(t) : null;
    const here = path ? path(this.position()) : sp;
    const d = Math.max(0.5, here.distance ?? 1.5), az = here.azimuth ?? 0, el = here.elevation ?? 0;
    const cut = airCutoff(d, law, ctx.sampleRate);
    let air = null;
    if (path && this.worklet) {
      air = new AudioWorkletNode(ctx, 'one-pole', { outputChannelCount: [2] });
      air.parameters.get('cutoff').value = cut || ctx.sampleRate / 2; to(air);
    } else if (path) {
      air = ctx.createBiquadFilter(); air.type = 'lowpass'; air.Q.value = 0.5; air.frequency.value = cut || ctx.sampleRate * 0.45; to(air);
    } else if (cut) {
      const a = Math.exp(-2 * Math.PI * cut / ctx.sampleRate);      // one-pole low-pass, as the engine's butter(1)
      to(ctx.createIIRFilter([1 - a], [1, -a]));
    }
    const dg = ctx.createGain(); dg.gain.value = directGain(d, law); to(dg);
    let panner = null, gl = null, gr = null, spk = null;
    if (this.rig) {
      // LayoutBus.add: one mono feed; the LFE roles split at the crossover; the mains by VBAP over the layout's speakers
      const mono = ctx.createGain(); mono.channelCount = 1; mono.channelCountMode = 'explicit'; mono.channelInterpretation = 'speakers';
      to(mono);
      let feed = mono;
      if (this.rig.roles.has(t.role) && this.rig.crossover) {
        const hp = lr4(ctx, 'high', this.rig.crossover); mono.connect(hp.input); feed = hp.output;
        mono.connect(this.rig.lfeIn);
      }
      spk = {};
      const g0 = vbap(az, el, mains(this.rig.L));
      for (const s of mains(this.rig.L)) {
        if (!path && !g0[s.name]) continue;
        const g = ctx.createGain(); g.gain.value = g0[s.name] || 0; feed.connect(g); g.connect(this.rig.inputs[s.name]); spk[s.name] = g;
      }
    } else if (this._phones()) {
      panner = ctx.createPanner();
      panner.panningModel = 'HRTF'; panner.distanceModel = 'linear'; panner.rolloffFactor = 0;   // distance: the engine's law
      const [x, y, z] = dirXYZ(az, el);
      panner.positionX.value = x; panner.positionY.value = y; panner.positionZ.value = z;
      to(panner);
    } else {
      const pan = Math.max(-1, Math.min(1, path ? Math.sin(az * Math.PI / 180) : (sp.pan ?? (Object.keys(sp).length ? Math.sin(az * Math.PI / 180) : (v.pan || 0)))));
      const th = (pan + 1) * Math.PI / 4;
      const split = ctx.createChannelSplitter(2), merge = ctx.createChannelMerger(2);
      gl = ctx.createGain(); gr = ctx.createGain();
      gl.gain.value = Math.cos(th) * Math.SQRT2; gr.gain.value = Math.sin(th) * Math.SQRT2;
      node.connect(split); split.connect(gl, 0); split.connect(gr, 1); gl.connect(merge, 0, 0); gr.connect(merge, 0, 1);
      node = merge;
    }
    if (!this.rig) node.connect(this.master.input);
    const send = ctx.createGain(); send.gain.value = sendLevel(Object.assign({}, v, { spatial: path ? here : sp }), mix);
    const sendRide = ctx.createGain();                       // the score's send lane, a factor on the send
    mute.connect(send); send.connect(sendRide); sendRide.connect(this.master.roomIn);
    const chain = { input, out: node, send, sendRide, ride, meter, mute, level, pre, linked: true, effects, buf: new Float32Array(1024),
      motion: path ? { path, air, dg, panner, gl, gr, spk, v } : null, t,
      // a pan lane moves a part that has no place of its own, on the stereo speaker path (the render's rule)
      panFree: !path && !this.rig && !this._phones() && !Object.keys(sp).length ? { gl, gr } : null };
    chain.owned = old ? old.owned : this._wasmOwns(t);
    this.chains.set(t.name, chain);
    this._gateChain(t);
    if (this.wasm && this.wasmStems.has(t.name)) { this._pushWasmChain(t); this._pushWasmMotion(t); }
    // an edit to its EQ, compressor or effects makes a part's print stale: it plays live until the new print is in
    // (_refreshOwners hands it over without restarting anything)
    this._syncPrint(t);
    if (!this.rebuilding) this._refreshOwners();
    if (this.playing) {
      effects.forEach((e) => e.schedule(this.position(), ctx.currentTime));
      if (chain.motion) this.scheduleMotion(chain, this.position(), ctx.currentTime);
      this.scheduleAuto(chain, this.position(), ctx.currentTime);
    } else this.holdAuto(chain, this.pos0);
    return chain;
  }

  // Every placement parameter of a moving part as a value curve from `from` (piece seconds) at `when` (context time).
  scheduleMotion(c, from, when) {
    const m = c.motion, ctx = this.ctx, mix = this.session.mix || {}, law = mix.distance_law || {};
    const end = Math.max(from + 0.1, (this.session.duration_s || 0) + 2), n = Math.max(2, Math.ceil((end - from) * CURVE_HZ)), dur = (n - 1) / CURVE_HZ;
    const air = new Float32Array(n), dg = new Float32Array(n), snd = new Float32Array(n), a1 = new Float32Array(n), a2 = new Float32Array(n), a3 = new Float32Array(n);
    const sc = m.spk ? Object.fromEntries(Object.keys(m.spk).map((k) => [k, new Float32Array(n)])) : null;
    const fin = (x, dflt = 0) => (Number.isFinite(x) ? x : dflt);
    const spkMains = sc ? mains(this.rig.L) : null;
    for (let j = 0; j < n; j++) {
      const p = m.path(from + j / CURVE_HZ) || {}, d = Math.max(0.5, fin(p.distance, 1.5)), az = fin(p.azimuth, 0), el = fin(p.elevation, 0);
      if (sc) { const g = vbap(az, el, spkMains); for (const k of Object.keys(sc)) sc[k][j] = fin(g[k], 0); }
      air[j] = fin(airCutoff(d, law, ctx.sampleRate), this.worklet ? ctx.sampleRate / 2 : ctx.sampleRate * 0.45);
      dg[j] = fin(directGain(d, law), 1);
      snd[j] = fin(sendLevel(Object.assign({}, m.v, { spatial: { azimuth: az, elevation: el, distance: d } }), mix), 0);
      if (m.panner) { const [x, y, z] = dirXYZ(az, el); a1[j] = fin(x, 0); a2[j] = fin(y, 0); a3[j] = fin(z, -1); } else {
        const th = (Math.max(-1, Math.min(1, Math.sin(az * Math.PI / 180))) + 1) * Math.PI / 4;
        a1[j] = Math.cos(th) * Math.SQRT2; a2[j] = Math.sin(th) * Math.SQRT2;
      }
    }
    const now = ctx.currentTime, start = Math.max(when, now + 0.005);
    const curve = (param, arr) => {
      param.cancelScheduledValues(0);
      param.setValueAtTime(param.value, now);
      param.linearRampToValueAtTime(arr[0], start);
      param.setValueCurveAtTime(arr, start, dur);
    };
    if (m.air) curve(m.air instanceof AudioWorkletNode ? m.air.parameters.get('cutoff') : m.air.frequency, air);
    curve(m.dg.gain, dg); curve(c.send.gain, snd);
    if (sc) for (const k of Object.keys(sc)) curve(m.spk[k].gain, sc[k]);
    else if (m.panner) { curve(m.panner.positionX, a1); curve(m.panner.positionY, a2); curve(m.panner.positionZ, a3); } else { curve(m.gl.gain, a1); curve(m.gr.gain, a2); }
  }

  // The score's automation lanes of one part as value curves from `from` (piece seconds) at `when` (context time).
  scheduleAuto(c, from, when) {
    const L = (this.lanesOf && c.t && this.lanesOf(c.t)) || {}, ctx = this.ctx;
    c.lanes = L;
    const dur = Math.max(0.1, (this.session.duration_s || 0) + 2 - from);
    const now = ctx.currentTime, start = Math.max(when, now + 0.005);
    const curve = (param, arr) => {
      param.cancelScheduledValues(0);
      param.setValueAtTime(param.value, now);
      param.linearRampToValueAtTime(arr[0], start);
      param.setValueCurveAtTime(arr, start, (arr.length - 1) / CURVE_HZ);
    };
    const flat = (param, v) => { param.cancelScheduledValues(0); param.setTargetAtTime(v, now, 0.01); };
    if (L.gain_db) curve(c.ride.gain, laneSampled(L.gain_db, from, dur, CURVE_HZ, dbToGain)); else flat(c.ride.gain, 1);
    if (L.send) curve(c.sendRide.gain, laneSampled(L.send, from, dur, CURVE_HZ, (x) => Math.max(0, x))); else flat(c.sendRide.gain, 1);
    if (c.panFree && L.pan) {
      curve(c.panFree.gl.gain, laneSampled(L.pan, from, dur, CURVE_HZ, (x) => panGains(x)[0]));
      curve(c.panFree.gr.gain, laneSampled(L.pan, from, dur, CURVE_HZ, (x) => panGains(x)[1]));
    } else if (c.panFree && c.panCurved) this.holdAuto(c, from);
    c.panCurved = !!(c.panFree && L.pan);
  }

  // Every part's automation held at `t` (paused, seeked, edited while stopped).
  holdAuto(c, t) {
    const L = (this.lanesOf && c.t && this.lanesOf(c.t)) || {};
    c.lanes = L;
    const set = (param, v) => { param.cancelScheduledValues(0); param.value = v; };
    set(c.ride.gain, L.gain_db ? dbToGain(laneAt(L.gain_db, t)) : 1);
    set(c.sendRide.gain, L.send ? Math.max(0, laneAt(L.send, t)) : 1);
    if (c.panFree) {
      const v = this.valuesOf(c.t), [l, r] = panGains(L.pan ? laneAt(L.pan, t) : (v.pan || 0));
      set(c.panFree.gl.gain, l); set(c.panFree.gr.gain, r);
    }
  }

  // A part's lanes were edited: hear the new curve from where the transport is.
  automationChanged(t) {
    this._pushWasmGraph();                         // the routing may have moved with it (an edit, an undo)
    const c = this.chains.get(t.name);
    if (!c || !this.ctx) return;
    if (this.playing) this.scheduleAuto(c, this.position(), this.ctx.currentTime); else this.holdAuto(c, this.pos0);
    if (this.wasm && this.wasmStems.has(t.name)) { this.wasmMotion.delete(this.wasm.idxByName.get(t.name)); this._pushWasmMotion(t); this._pushWasmPoses(this.position()); }
  }

  // Stop the curves and leave every moving part where it is at `t`.
  holdMotion(t) {
    for (const c of this.chains.values()) if (c.ride) this.holdAuto(c, t);
    for (const c of this.chains.values()) {
      if (!c.motion) continue;
      const m = c.motion, mix = this.session.mix || {}, law = mix.distance_law || {}, p = m.path(t), d = Math.max(0.5, p.distance);
      const set = (param, v) => { param.cancelScheduledValues(0); param.value = v; };
      if (m.air) set(m.air instanceof AudioWorkletNode ? m.air.parameters.get('cutoff') : m.air.frequency,
        airCutoff(d, law, this.ctx.sampleRate) || (this.worklet ? this.ctx.sampleRate / 2 : this.ctx.sampleRate * 0.45));
      set(m.dg.gain, directGain(d, law)); set(c.send.gain, sendLevel(Object.assign({}, m.v, { spatial: p }), mix));
      if (m.spk) { const g = vbap(p.azimuth, p.elevation, mains(this.rig.L)); for (const k of Object.keys(m.spk)) set(m.spk[k].gain, g[k] || 0); } else if (m.panner) { const [x, y, z] = dirXYZ(p.azimuth, p.elevation); set(m.panner.positionX, x); set(m.panner.positionY, y); set(m.panner.positionZ, z); } else {
        const th = (Math.max(-1, Math.min(1, Math.sin(p.azimuth * Math.PI / 180))) + 1) * Math.PI / 4;
        set(m.gl.gain, Math.cos(th) * Math.SQRT2); set(m.gr.gain, Math.sin(th) * Math.SQRT2);
      }
    }
    this.setRoomWeights(t);
    if (this.wasm) {
      this._pushWasmPoses(t);
      if (!this.playing) this.wasm.node.port.postMessage({ type: 'seek', samplePos: Math.max(0, Math.round(t * this.ctx.sampleRate)) });
    }
    if (this.program && this.program.node && !this.playing) {
      this.program.node.port.postMessage({ type: 'seek', samplePos: Math.max(0, Math.round(t * this.ctx.sampleRate)) });
    }
  }

  audible(t) {
    const solo = this.session.tracks.some((x) => x._solo);
    return !t._mute && (!solo || t._solo);
  }

  refreshMutes() {
    for (const t of this.session.tracks) {
      const c = this.chains.get(t.name);
      if (c) c.mute.gain.setTargetAtTime(this.audible(t) ? 1 : 0, this.ctx.currentTime, 0.01);
    }
    if (this.wasm) {
      const now = this.position();
      this._pushWasmPoses(now);
      this._pushWasmRoom(now);
    }
  }

  // light updates that do not need a rebuild
  setLevel(t) {
    const c = this.chains.get(t.name), v = this.valuesOf(t);
    if (!c) return;
    c.level.gain.setTargetAtTime(dbToGain(v.gain_db), this.ctx.currentTime, 0.02);
    if (c.motion) {                                   // the send follows the path: rebuild its curve with the new level
      c.motion.v = v;
      this._pushWasmMotion(t);
      if (this.wasm) this._pushWasmPoses(this.position());   // its gain and mute ride on the pose, not the track
      if (this.playing) this.scheduleMotion(c, this.position(), this.ctx.currentTime); else this.holdMotion(this.pos0);
      return;
    }
    const now = this.ctx.currentTime;
    c.send.gain.cancelScheduledValues(0);
    c.send.gain.setTargetAtTime(sendLevel(v, this.session.mix || {}), now, 0.02);
    if (this.wasm) {
      const pos = this.position();
      this._pushWasmPoses(pos);
      this._pushWasmRoom(pos);
    }
  }

  // {rms, peak} in dBFS of one part after its chain (the meters of the track headers and the mixer)
  meter(name) {
    if (!this.playing) return { rms: -100, peak: -100 };
    if (this.wasm && this.wasmStems.has(name) && this.wasmMeters && this._ownsName(name)) {
      const idx = this.wasm.idxByName.get(name);
      if (idx != null && idx < this.wasmMeters.length) {
        const db = 20 * Math.log10((this.wasmMeters[idx] || 0) + 1e-9);
        return { rms: db, peak: db };
      }
    }
    const c = this.chains.get(name);
    if (!c) return { rms: -100, peak: -100 };
    c.meter.getFloatTimeDomainData(c.buf);
    let s = 0, pk = 0;
    for (let i = 0; i < c.buf.length; i++) { const x = c.buf[i]; s += x * x; if (Math.abs(x) > pk) pk = Math.abs(x); }
    return { rms: 10 * Math.log10(s / c.buf.length + 1e-12), peak: 20 * Math.log10(pk + 1e-9) };
  }

  // the spectrum (dB per FFT bin) of the master, or of one part when `name` is given; null when nothing plays
  spectrum(name) {
    const a = name ? (this.chains.get(name) || {}).meter : this.master && this.master.analyser;
    if (!a) return null;
    if (!a._spec || a._spec.length !== a.frequencyBinCount) a._spec = new Float32Array(a.frequencyBinCount);
    a.getFloatFrequencyData(a._spec);
    return { db: a._spec, sr: this.ctx.sampleRate, size: a.fftSize };
  }

  levelDb(name) {
    if (this.wasm && this.wasmStems.has(name) && this.wasmMeters && this._ownsName(name)) {
      const idx = this.wasm.idxByName.get(name);
      if (idx != null && idx < this.wasmMeters.length) {
        return 20 * Math.log10((this.wasmMeters[idx] || 0) + 1e-9);
      }
    }
    const c = this.chains.get(name);
    if (!c) return -100;
    c.meter.getFloatTimeDomainData(c.buf);
    let s = 0;
    for (let i = 0; i < c.buf.length; i++) s += c.buf[i] * c.buf[i];
    return 10 * Math.log10(s / c.buf.length + 1e-12);
  }

  masterDb() {
    if (!this.master) return { rms: -100, peak: -100 };
    const an = this.master.analyser;
    if (!this.master._buf || this.master._buf.length !== an.fftSize) this.master._buf = new Float32Array(an.fftSize);
    const b = this.master._buf;
    an.getFloatTimeDomainData(b);
    let s = 0, pk = 0;
    for (let i = 0; i < b.length; i++) { const x = b[i]; s += x * x; const ax = Math.abs(x); if (ax > pk) pk = ax; }
    return { rms: 10 * Math.log10(s / b.length + 1e-12), peak: 20 * Math.log10(pk + 1e-9) };
  }

  // ---------------------------------------------------------------- transport
  async play(from = this.pos0) {
    // never "start before rendering": wait for the project's graph, then for a rebuild and the stem decode
    if (this.loading) await this.ready;
    for (let i = 0; i < 200 && this.rebuilding; i++) await new Promise((r) => setTimeout(r, 10));
    if (this.mode === 'stems' && this.session) {
      const missing = this.session.tracks.some((t) => t.stem && !t.audio && !this.buffers.has(t.name));
      if (missing) { try { await this.loadStems(); } catch (e) { console.warn('stems', e); } }
    }
    const ctx = this.ensure();
    if (ctx.state === 'suspended') { try { await ctx.resume(); } catch (e) { console.warn('resume', e); } }
    this.stopSources();
    this.pos0 = Math.max(0, from); this.t0 = ctx.currentTime + 0.02; this.playing = true;
    this.wasmSyncPos = this.pos0; this.wasmSyncAt = this.t0; this.wasmSyncRun = true; this._lastHeard = this.pos0;
    if (this.masterFx) this.masterFx.forEach((e) => e.schedule(this.pos0, this.t0));
    for (const c of this.chains.values()) {
      c.effects.forEach((e) => e.schedule(this.pos0, this.t0));
      if (c.motion) this.scheduleMotion(c, this.pos0, this.t0);
      if (c.ride) this.scheduleAuto(c, this.pos0, this.t0);
    }
    this.scheduleRooms(this.pos0, this.t0);
    for (const t of this.session.tracks) {              // recorded parts: each clip from its offset in the file
      const buf = t.audio && this.buffers.get(t.name), c = this.chains.get(t.name);
      if (!buf || !c) continue;
      this.clipsOf(t).forEach(([s, d, off, g0], ci) => {
        if (s + d <= this.pos0) return;
        // the clip's layers as the page can hear them: varispeed as the playback rate, reverse from a reversed copy of
        // the file, normalise from the stretch's own peak, polarity as a negative gain, the gain envelope in the curve.
        // The render applies them in their order (clip_layers.py); here a normalise reads the stretch before the envelope
        const ly = (this.clipLayersOf && this.clipLayersOf(t, ci)) || [];
        const vs = ly.find((x) => x.type === 'varispeed'), rate = vs ? Math.pow(2, (+vs.semitones || 0) / 12) : 1;
        const rev = ly.some((x) => x.type === 'reverse'), env = ly.filter((x) => x.type === 'gain');
        let g = ly.reduce((k, x) => (x.type === 'invert' ? -k : k), g0);
        const nm = ly.find((x) => x.type === 'normalise');
        if (nm) g *= this._normGain(t.name, buf, off, off + d * rate, nm.peak_db ?? -1);
        const skip = Math.max(0, this.pos0 - s), len = d - skip;
        // where in the file the playhead is: forwards from off, or backwards from the end of the stretch
        const o = rev ? buf.duration - (off + (d - skip) * rate) : off + skip * rate;
        if (len <= 0 || o >= buf.duration || (rev && off >= buf.duration)) return;
        const src = ctx.createBufferSource(); src.buffer = rev ? this._reverse(buf) : buf;
        if (rate !== 1) src.playbackRate.value = rate;
        const gn = ctx.createGain();
        const startAt = this.t0 + Math.max(0, s - this.pos0);
        const fd = (this.clipFadeOf && this.clipFadeOf(t, ci)) || {};
        if (fd.fade_in_s > 0 || fd.fade_out_s > 0 || env.length) {   // fades in their shape and the envelope, from where play starts
          const fi = Math.min(d / 2, fd.fade_in_s || 0), fo = Math.min(d / 2, fd.fade_out_s || 0);
          const curve = new Float32Array(Math.max(2, Math.ceil(len * 200)));
          for (let j = 0; j < curve.length; j++) {
            const u = skip + (j / (curve.length - 1)) * len;
            let k = 1;
            if (fi > 0 && u < fi) k = laneShape(u / fi, fd.shape);                 // the render's envelope (automation.clip_envelope)
            if (fo > 0 && u > d - fo) k = Math.min(k, laneShape((d - u) / fo, fd.shape));
            for (const e of env) k *= clipGainAt(e.points, d > 0 ? u / d : 0);
            curve[j] = g * Math.max(0, k);
          }
          gn.gain.setValueAtTime(curve[0], startAt);
          gn.gain.setValueCurveAtTime(curve, startAt, len);
        } else {
          gn.gain.setValueAtTime(0, startAt);
          gn.gain.linearRampToValueAtTime(g, startAt + 0.008);
        }
        src.connect(gn); gn.connect(c.input);
        const pre = o < 0 ? -o / rate : 0;                          // a stretch past the file's end is silence first when reversed
        if (len - pre <= 0) return;
        const from = Math.max(0, o);
        src.start(startAt + pre, from, Math.min((len - pre) * rate, buf.duration - from));
        this.sources.push({ node: src, gain: gn });
      });
    }
    this._gateChains();                         // an auditioned part goes back to the engine
    if (this.program && this.program.node) {    // the program bus follows the same transport, from the same moment
      this.program.node.port.postMessage({ type: 'play', playing: true, at: this.t0, samplePos: Math.max(0, Math.round(this.pos0 * ctx.sampleRate)) });
    }
    if (this.mode === 'stems') {
      if (this.wasm) {
        for (const t of this.session.tracks) if (this.wasmStems.has(t.name)) this._pushWasmMotion(t);
        this._pushWasmPoses(this.pos0);
        this._pushWasmRoom(this.pos0);
        // the engine starts at t0, the same context time as the Web Audio parts, so the two stay sample-aligned
        this.wasm.node.port.postMessage({ type: 'play', playing: true, at: this.t0, samplePos: Math.max(0, Math.round(this.pos0 * ctx.sampleRate)) });
        // moving parts follow their pose tracks inside the worklet; only the scene crossfade (room) still steps here
        if (this.scenes().length > 1) this.wasmTimer = setInterval(() => this._pushWasmRoom(this.position()), 50);
      }
      for (const t of this.session.tracks) {
        const c = this.chains.get(t.name), own = this._wasmOwns(t);
        if (c) c.owned = own;                       // _refreshOwners hands a part over from here on
        if (!own) this._stemSource(t, this.pos0, this.t0);
      }
    }
    this.noteCursor.clear();
    for (const t of this.session.tracks) {
      if (!this.sketched(t)) continue;
      const ns = this.notesOf(t);
      let i = 0;
      while (i < ns.length && ns[i][0] + ns[i][1] < this.pos0) i++;
      this.noteCursor.set(t.name, i);
    }
    if (this.noteCursor.size) { this.scheduleNotes(); this.timer = setInterval(() => this.scheduleNotes(), 60); }
    this.endTimer = setInterval(() => {
      if (this.position() > (this.session.duration_s || 0) + 2) { this.pause(); this.pos0 = 0; this.onEnded && this.onEnded(); }
    }, 250);
  }

  // A sketch of each part from its notes, so a project with no stems can still be balanced and placed.
  scheduleNotes() {
    const ctx = this.ctx, horizon = this.position() + 0.3;
    for (const t of this.session.tracks) {
      const c = this.chains.get(t.name);
      if (!c || !this.noteCursor.has(t.name)) continue;
      if (!this.sketched(t)) { this.noteCursor.delete(t.name); this._stopSketch(t.name); continue; }   // its audio came in: the sketch stops here
      const ns = this.notesOf(t);
      let i = this.noteCursor.get(t.name) || 0;
      while (i < ns.length && ns[i][0] < horizon) {
        const [s, d, p, vel] = ns[i];
        const when = this.t0 + (s - this.pos0);
        if (when + d > ctx.currentTime) this.voice(t, c.input, Math.max(ctx.currentTime, when), d, p, vel);
        i++;
      }
      this.noteCursor.set(t.name, i);
    }
  }

  voice(t, dest, when, dur, pitch, vel) {
    // one voice at velocity 100 peaks near -8 dBFS (about -12 dB RMS), where a rendered stem usually sits before its
    // fader; a part that has a stem (an edited part) is matched to that stem's own loudness, so editing notes does not
    // make it jump louder or vanish
    const sd = this.stemDb.get(t.name), trim = sd == null ? 1 : dbToGain(Math.max(-30, Math.min(6, sd - SKETCH_DB)));
    const ctx = this.ctx, amp = 0.5 * ((vel || 80) / 127) * trim;
    const role = t.role || 'chord';
    const g = ctx.createGain(); g.gain.value = 0; g.connect(dest);
    if (role === 'environment') {
      // an ambience is a bed for the whole note: filtered noise held at its level with slow edges. It used to be the
      // percussion burst (gone in 0.4 s), heard as a tick at the start of play and then nothing.
      const len = Math.max(0.05, Math.min(dur, 600)), sr = ctx.sampleRate, loop = Math.floor(sr * Math.min(len, 4));
      const b = ctx.createBuffer(2, loop, sr);
      for (let c = 0; c < 2; c++) { const x = b.getChannelData(c); for (let i = 0; i < loop; i++) x[i] = Math.random() * 2 - 1; }
      const src = ctx.createBufferSource(); src.buffer = b; src.loop = true;
      const lp = ctx.createBiquadFilter(); lp.type = 'lowpass'; lp.frequency.value = 5000; lp.Q.value = 0.5;
      const hp = ctx.createBiquadFilter(); hp.type = 'highpass'; hp.frequency.value = 120; hp.Q.value = 0.5;
      src.connect(hp); hp.connect(lp); lp.connect(g);
      const edge = Math.min(1.5, len / 4), lvl = amp * 0.35;
      g.gain.setValueAtTime(0, when); g.gain.linearRampToValueAtTime(lvl, when + edge);
      g.gain.setValueAtTime(lvl, when + len - edge); g.gain.linearRampToValueAtTime(0, when + len);
      src.start(when); src.stop(when + len + 0.05); this.sources.push({ node: src, gain: g, sketch: t.name });
      return;
    }
    if (role === 'drum' || role === 'percussion' || role === 'sfx') {
      const n = Math.floor(ctx.sampleRate * Math.min(dur, 0.4) + 1);
      const b = ctx.createBuffer(1, n, ctx.sampleRate), x = b.getChannelData(0);
      for (let i = 0; i < n; i++) x[i] = Math.random() * 2 - 1;
      const src = ctx.createBufferSource(); src.buffer = b;
      const bp = ctx.createBiquadFilter(); bp.type = 'bandpass';
      bp.frequency.value = 220 * Math.pow(2, (pitch - 48) / 24); bp.Q.value = 0.8;
      src.connect(bp); bp.connect(g);
      g.gain.setValueAtTime(amp * 1.6, when); g.gain.exponentialRampToValueAtTime(0.0005, when + Math.min(0.4, dur) + 0.01);
      src.start(when); src.stop(when + n / ctx.sampleRate + 0.02); this.sources.push(src);
      return;
    }
    const o = ctx.createOscillator(); o.type = ROLE_VOICE[role] || 'triangle';
    o.frequency.value = 440 * Math.pow(2, (pitch - 69) / 12);
    const lp = ctx.createBiquadFilter(); lp.type = 'lowpass'; lp.frequency.value = 1200 + 30 * (vel || 80);
    o.connect(lp); lp.connect(g);
    const atk = role === 'pad' || role === 'drone' ? 0.25 : 0.01;
    g.gain.setValueAtTime(0, when); g.gain.linearRampToValueAtTime(amp, when + atk);
    g.gain.setTargetAtTime(0, when + Math.max(atk, dur), 0.08);
    o.start(when); o.stop(when + dur + 0.6); this.sources.push({ node: o, gain: g, sketch: t.name });
  }

  // a part's sketch voices, faded out (its real audio is in)
  _stopSketch(name) {
    const now = this.ctx ? this.ctx.currentTime : 0;
    this.sources = this.sources.filter((s) => {
      if (!s || s.sketch !== name) return true;
      try { s.gain.gain.cancelScheduledValues(now); s.gain.gain.setValueAtTime(s.gain.gain.value, now); s.gain.gain.linearRampToValueAtTime(0, now + 0.03); s.node.stop(now + 0.04); } catch { /* */ }
      return false;
    });
  }

  audition(t, pitch, vel = 100) {               // one note through the part's chain, for the note editor
    const ctx = this.ensure(), c = this.chains.get(t.name);
    if (!c || t.audio) return;
    if (ctx.state === 'suspended') ctx.resume();
    this._gateChain(t, true);                    // the note plays through the part's own chain
    // a modelled part (synth:): the engine's note rendered in the browser (modelvoice.js), so the key answers at once;
    // a preset the browser port lacks falls back to the stem slice below, for the rest of the session
    const mtr = this.session && this.session.tracks.find((x) => x.name === t.name);
    const msrc = this.sfzSourceOf && this.sfzSourceOf();
    const minst = mtr && String(mtr.instrument || '');
    if (minst && minst.startsWith('synth:') && msrc && msrc.pid && !(this._modelOff && this._modelOff.has(minst))) {
      modelNoteNamed(ctx, msrc.pid, minst.slice(6), pitch, 0.5, vel || 100).then((mb) => {
        if (!mb) { (this._modelOff = this._modelOff || new Set()).add(minst); this.audition(t, pitch, vel); return; }
        const src = ctx.createBufferSource(); src.buffer = mb; src.connect(c.input);
        src.onended = () => this._gateChain(t);
        src.start(); this.sources.push(src);
      });
      return;
    }
    // An SFZ part: this one note rendered by the engine's own sampler in the browser (sfz-worker.js, the WASM build
    // of the render's SFZ code), kept per pitch and loudness, so a key sounds at once after its first press.
    if (t.sfz && this._sfzBrowser()) { this._auditionSfz(t, c, pitch, vel); return; }
    // Otherwise real sound first: a rendered stem sliced at a note of this pitch, or at the nearest pitch within an
    // octave played back faster or slower (the engine's instrument, not the sketch oscillator). The sketch plays only
    // before any render.
    const buf = !this._sketch(t.name) && this.stemData(t.name);
    const tr = this.session && this.session.tracks.find((x) => x.name === t.name);
    let sec = null, dur = 0.35, rate = 1;
    if (buf && tr && tr.notes) {
      let best = null;
      for (const n of tr.notes) {
        if (!(n.p > 0) || Math.abs(n.p - pitch) > 12) continue;
        const d = Math.abs(n.p - pitch), bd = best && Math.abs(best.p - pitch);
        if (best == null || d < bd || (d === bd && n.t < best.t)) best = n;
      }
      if (best != null) {
        rate = Math.pow(2, (pitch - best.p) / 12);
        sec = this.clock ? this.clock.sec(best.t) : 0; dur = Math.max(0.2, (best.d || 1) * (this.clock && this.clock.sec ? (this.clock.sec(best.t + best.d) - this.clock.sec(best.t)) / (best.d || 1) : 0.5));
      }
    }
    if (buf && sec != null && sec < buf.duration) {
      const src = ctx.createBufferSource(); src.buffer = buf; src.playbackRate.value = rate;
      const g = ctx.createGain(); g.gain.value = Math.max(0.05, (vel || 100) / 127);
      src.connect(g); g.connect(c.input);
      src.start(ctx.currentTime + 0.01, sec, Math.min(buf.duration - sec, Math.max(dur, 0.35) * rate));
      src.onended = () => this._gateChain(t);       // back to the engine once the note has played
      this.sources.push(src);
      return;
    }
    this.voice(t, c.input, ctx.currentTime + 0.01, 0.35, pitch, vel);
    setTimeout(() => this._gateChain(t), 1200);     // the sketch voice rings out in under a second
  }

  // One note of an SFZ part, rendered in the browser on the engine's sampler and kept (per part, pitch and a loudness
  // step); the part's other pitches render in the background after its first key, so the rest answer at once too.
  async _auditionSfz(t, c, pitch, vel) {
    const ctx = this.ctx, v = Math.max(8, Math.min(127, Math.round((vel || 100) / 16) * 16 - 1));
    const at = ctx.currentTime, t0 = performance.now();
    let buf = null;
    try { buf = await this._sfzNote(t, pitch, v); } catch (e) { console.warn('sfz note', t.name, e); }
    if (!buf || performance.now() - t0 > 2000 || this.playing) { this._gateChain(t); return; }   // too late to be the key that was pressed
    const src = ctx.createBufferSource(); src.buffer = buf; src.connect(c.input);
    src.start(Math.max(at, ctx.currentTime) + 0.005);
    src.onended = () => this._gateChain(t);
    this.sources.push(src);
    this._sfzWarm(t, v);
  }

  _sfzNote(t, pitch, v) {
    const m = this._noteBufs || (this._noteBufs = new Map()), key = `${t.name}|${pitch}|${v}`;
    if (m.has(key)) return m.get(key);
    const job = this.renderSfz(t, null, [[0, 1, pitch, v, null, null, null, null]]).catch((e) => { m.delete(key); throw e; });
    m.set(key, job);
    if (m.size > 400) m.delete(m.keys().next().value);
    return job;
  }

  _sfzWarm(t, v) {
    const w = this._warm || (this._warm = new Set()), key = `${t.name}|${v}`;
    if (w.has(key)) return; w.add(key);
    const tr = this.session && this.session.tracks.find((x) => x.name === t.name);
    const ps = [...new Set(((tr && tr.notes) || []).map((n) => n.p).filter((p) => p > 0))].slice(0, 48);
    (async () => { for (const p of ps) { try { await this._sfzNote(t, p, v); } catch { return; } } })();
  }

  stopSources() {
    clearInterval(this.timer); clearInterval(this.endTimer);
    clearInterval(this.wasmTimer); this.wasmTimer = null;
    if (this.wasm) {
      try { this.wasm.node.port.postMessage({ type: 'play', playing: false }); } catch { /* */ }
    }
    if (this.program && this.program.node) {
      try { this.program.node.port.postMessage({ type: 'play', playing: false }); } catch { /* */ }
    }
    const now = this.ctx ? this.ctx.currentTime : 0;
    for (const s of this.sources) {
      if (s && s.node && s.gain) {
        try {
          s.gain.gain.cancelScheduledValues(now);
          s.gain.gain.setValueAtTime(s.gain.gain.value, now);
          s.gain.gain.linearRampToValueAtTime(0, now + 0.012);
          s.node.stop(now + 0.015);
        } catch { /* not started */ }
      } else {
        try { s.stop(); } catch { /* not started */ }
      }
    }
    this.sources = [];
  }

  pause() {
    if (!this.playing) return;
    // stop where the listener is, not a device buffer ahead of it: the stage and playhead stay put, and Play resumes
    // from the last moment heard
    this.pos0 = this.heardPosition(); this.playing = false; this.stopSources(); this.holdMotion(this.pos0);
  }

  stop() { this.pause(); this.pos0 = 0; if (this.ctx && this.master) this.holdMotion(0); }

  seek(t) {
    const was = this.playing;
    this.pause(); this.pos0 = Math.max(0, t);
    if (was) this.play(this.pos0); else if (this.master) this.holdMotion(this.pos0);
  }
}
