// mess.js - four "is this a mess?" lights, from numbers only.
//
// Input per stem: a level and eight band energies on one frame grid (HOP seconds), plus onset times.
//   with stems:    stems/telemetry.json (scripts/stem_telemetry.py), shifted by the stem's stage gain, level, EQ and
//                  distance as currently edited, so the lights follow the faders;
//   without stems: a sketch from the notes (fundamental + five harmonics at 1/k, velocity -> level). Clearly an estimate.
//
// Thresholds: overlap_db / overlap_bands come from the mix preset's `diagnostics` (mix_defaults.json: 4 dB, 3 bands),
// the active floor from `gain_staging.active_db` (-55 dB). The rest are starting values named in START below.
//
// Time-varying space (opts): `pathOf(track)` gives a moving part's place at any time, so its distance loss and its
// crowding are judged frame by frame; `rtAt(t)` gives the decay of the room heard at t (a scene's own rt60), so an
// echo is judged by the room it rings in.

import { bandNode, directGain } from './audio.js';
import { dbToGain } from './fx.js';

export const BANDS = [
  ['rumble', 20, 80], ['body', 80, 250], ['mud', 250, 500], ['warmth', 500, 1000],
  ['voice', 1000, 2000], ['presence', 2000, 4000], ['bite', 4000, 8000], ['air', 8000, 16000],
];
export const HOP = 0.25;
export const START = {
  audible_below_loudest_db: 24,   // a part more than this under the loudest part of a frame is not counted as present
  clash_top_db: 12,               // both parts must be within this of the band's loudest part to "fight" for it
  crowd_deg: 15,                  // closer than this (angle between directions) reads as one blurred source
  crowd_m: 1.0,                   // ... at about the same distance
  tail_floor_db: 40,              // a reverb tail is audible until it falls this far under the part's direct level
  clutter_min_parts: 5,           // fewer simultaneous parts than this is never clutter
  clutter_sigma: 1.5,             // a spike: more than mean + sigma * std parts at once
};
const RHYTHM_CENTRE = new Set(['bass', 'sub', 'drum', 'percussion']);
const centre = (lo, hi) => Math.sqrt(lo * hi);

function eqOffsets(ctx, bands) {
  if (!bands.length || !ctx) return BANDS.map(() => 0);
  const f = new Float32Array(BANDS.map(([, lo, hi]) => centre(lo, hi)));
  const mag = new Float32Array(f.length), ph = new Float32Array(f.length), out = BANDS.map(() => 0);
  for (const b of bands) {
    if (b._bypass) continue;
    bandNode(ctx, b).getFrequencyResponse(f, mag, ph);
    for (let i = 0; i < f.length; i++) out[i] += 20 * Math.log10(mag[i] + 1e-9);
  }
  return out;
}

// Per stem: {lvl: Float32Array[frames], band: Float32Array[frames*8], onsets: [s], active fraction}
export function frames(session, telemetry, valuesOf, ctx, opts = {}) {
  const n = Math.ceil((session.duration_s || 1) / HOP) + 1;
  const out = new Map();
  const law = (session.mix || {}).distance_law || {};
  for (const t of session.tracks) {
    const v = valuesOf(t);
    const eq = eqOffsets(ctx, [...((t.role_chain || {}).eq || []), ...(v.eq_mix || []), ...(t.eq_preset || [])]);
    const d = Math.max(0.5, (v.spatial || {}).distance ?? 1.5);
    const path = opts.pathOf ? opts.pathOf(t) : null;
    const base = (v.gain_db || 0) + (t._mute ? -120 : 0);
    const dist = new Float32Array(n).fill(20 * Math.log10(directGain(d, law)));
    if (path) for (let f = 0; f < n; f++) dist[f] = 20 * Math.log10(directGain(Math.max(0.5, path(f * HOP).distance), law));
    const lvl = new Float32Array(n).fill(-120), band = new Float32Array(n * 8).fill(-120);
    let onsets = [];
    const tel = (telemetry && telemetry.stems && telemetry.stems[t.name])
      || (telemetry && telemetry.components && t.component && telemetry.components[t.component])
      || (telemetry && telemetry.components && telemetry.components[t.name]);
    if (tel) {
      const r = Math.max(1, Math.round(HOP / telemetry.hop_s)), sg = tel.stage_gain_db || 0;
      for (let i = 0; i < tel.rms_db.length; i++) {
        const f = Math.floor((tel.start_frame + i) / r);
        if (f >= n) break;
        const shift = base + dist[f];
        lvl[f] = Math.max(lvl[f], tel.rms_db[i] + sg + shift);
        for (let b = 0; b < 8; b++) band[f * 8 + b] = Math.max(band[f * 8 + b], tel.bands_db[i][b] + sg + shift + eq[b]);
      }
      onsets = tel.onsets_s;
    } else {
      const pow = new Float32Array(n * 8);
      const perc = RHYTHM_CENTRE.has(t.role) && t.role !== 'bass' && t.role !== 'sub';
      for (const [s, dur, p, vel] of t.notes) {
        const a = Math.pow((vel || 80) / 127, 2) * 0.05;
        const f0 = 440 * Math.pow(2, (p - 69) / 12);
        const f1 = Math.min(n - 1, Math.floor((s + dur) / HOP));
        for (let f = Math.floor(s / HOP); f <= f1; f++) {
          for (let k = 1; k <= 6; k++) {
            const hz = perc ? 120 * Math.pow(2, k) : f0 * k;          // percussion: broadband from the body up
            const b = BANDS.findIndex(([, lo, hi]) => hz >= lo && hz < hi);
            if (b >= 0) pow[f * 8 + b] += a / k;
          }
        }
        if (vel > 0) onsets.push(s);
      }
      for (let f = 0; f < n; f++) {
        let tot = 0; const shift = base + dist[f];
        for (let b = 0; b < 8; b++) {
          const p = pow[f * 8 + b];
          tot += p;
          band[f * 8 + b] = p > 0 ? 10 * Math.log10(p) + shift + eq[b] : -120;
        }
        lvl[f] = tot > 0 ? 10 * Math.log10(tot) + shift : -120;
      }
    }
    out.set(t.name, { lvl, band, onsets, estimated: !tel,
      place: path ? Array.from({ length: n }, (_, f) => path(f * HOP)) : null });
  }
  return { n, stems: out };
}

const fmt = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;

function runs(flags, minLen = 2) {        // [[f0, f1]] of consecutive true frames
  const out = []; let a = -1;
  for (let i = 0; i <= flags.length; i++) {
    if (i < flags.length && flags[i]) { if (a < 0) a = i; } else if (a >= 0) { if (i - a >= minLen) out.push([a, i]); a = -1; }
  }
  return out;
}

function angle(a, b) {
  const r = Math.PI / 180;
  const v = (s) => { const az = (s.azimuth ?? 0) * r, el = (s.elevation ?? 0) * r; return [Math.cos(el) * Math.sin(az), Math.sin(el), Math.cos(el) * Math.cos(az)]; };
  const x = v(a), y = v(b);
  return Math.acos(Math.max(-1, Math.min(1, x[0] * y[0] + x[1] * y[1] + x[2] * y[2]))) / r;
}

export function detect(session, F, valuesOf, opts = {}) {
  const mix = session.mix || {}, diag = mix.diagnostics || {};
  const overlapDb = diag.overlap_db ?? 4, overlapBands = diag.overlap_bands ?? 3;
  const floor = (mix.gain_staging || {}).active_db ?? -55;
  const tracks = session.tracks.filter((t) => F.stems.has(t.name) && !t._mute);
  const n = F.n, issues = [];
  const heat = { clash: new Float32Array(n), crowd: new Float32Array(n), bleed: new Float32Array(n), clutter: new Float32Array(n) };
  // which parts are present in each frame
  const loud = new Float32Array(n).fill(-120);
  for (const t of tracks) { const s = F.stems.get(t.name); for (let f = 0; f < n; f++) loud[f] = Math.max(loud[f], s.lvl[f]); }
  const present = (s, f) => s.lvl[f] > floor && s.lvl[f] > loud[f] - START.audible_below_loudest_db;
  const bandTop = new Float32Array(n * 8).fill(-120);
  for (const t of tracks) { const s = F.stems.get(t.name); for (let i = 0; i < n * 8; i++) bandTop[i] = Math.max(bandTop[i], s.band[i]); }

  // 1 clash: two present parts within overlap_db of each other in >= overlap_bands bands, both near the band's top
  for (let i = 0; i < tracks.length; i++) for (let j = i + 1; j < tracks.length; j++) {
    const A = tracks[i], B = tracks[j];
    if (A.duck_by === B.name || B.duck_by === A.name) continue;      // a declared duck is the fix already
    const a = F.stems.get(A.name), b = F.stems.get(B.name);
    const flags = new Array(n).fill(false), bandHits = new Array(8).fill(0);
    for (let f = 0; f < n; f++) {
      if (!present(a, f) || !present(b, f)) continue;
      let k = 0; const hit = [];
      for (let q = 0; q < 8; q++) {
        const x = a.band[f * 8 + q], y = b.band[f * 8 + q], top = bandTop[f * 8 + q];
        if (Math.abs(x - y) <= overlapDb && x > top - START.clash_top_db && y > top - START.clash_top_db && x > floor) { k++; hit.push(q); }
      }
      if (k >= overlapBands) { flags[f] = true; hit.forEach((q) => bandHits[q]++); }
    }
    const rs = runs(flags, 4);
    if (!rs.length) continue;
    const bands = bandHits.map((c, q) => [c, q]).filter(([c]) => c > 0).sort((x, y) => y[0] - x[0]).slice(0, 2).map(([, q]) => BANDS[q][0]);
    const secs = rs.reduce((s, [f0, f1]) => s + (f1 - f0) * HOP, 0);
    const sev = Math.min(1, secs / 20);
    for (const [f0, f1] of rs) for (let f = f0; f < f1; f++) heat.clash[f] = Math.max(heat.clash[f], 0.4 + 0.6 * sev);
    const when = rs.slice(0, 3).map(([f0, f1]) => `${fmt(f0 * HOP)}–${fmt(f1 * HOP)}`).join(', ') + (rs.length > 3 ? ` and ${rs.length - 3} more` : '');
    issues.push({ kind: 'clash', severity: sev, t0: rs[0][0] * HOP, t1: rs[0][1] * HOP, stems: [A.name, B.name], bands,
      text: `${A.name} and ${B.name} fight over the same sound (${bands.join(', ')}) for ${secs.toFixed(0)} s: ${when}`,
      fix: `Lower one of them, move them apart on the stage, or cut "${bands[0]}" on one with Tone.` });
  }

  // 2 crowding: two parts at nearly the same place, while both play, sharing bands. A moving part is placed frame by
  // frame along its path, so two paths that cross are caught where they cross and nowhere else.
  const still = (t) => { const s = valuesOf(t).spatial || {}; return { azimuth: s.azimuth ?? 0, elevation: s.elevation ?? 0, distance: s.distance ?? 1.5 }; };
  const at = (t, s, f) => (s.place ? s.place[f] : still(t));
  for (let i = 0; i < tracks.length; i++) for (let j = i + 1; j < tracks.length; j++) {
    const A = tracks[i], B = tracks[j];
    if (RHYTHM_CENTRE.has(A.role) && RHYTHM_CENTRE.has(B.role)) continue;   // the floor centre is their seat by design
    const a = F.stems.get(A.name), b = F.stems.get(B.name), moving = !!(a.place || b.place);
    if (!moving) {
      const pa = still(A), pb = still(B);
      if (angle(pa, pb) >= START.crowd_deg || Math.abs(pa.distance - pb.distance) >= START.crowd_m) continue;
    }
    let both = 0, either = 0, dot = 0, na = 0, nb = 0, close = 0, angSum = 0;
    const flags = new Array(n).fill(false);
    for (let f = 0; f < n; f++) {
      const x = present(a, f), y = present(b, f);
      if (x || y) either++;
      if (!(x && y)) continue;
      both++;
      const pa = at(A, a, f), pb = at(B, b, f), ang = angle(pa, pb);
      if (ang >= START.crowd_deg || Math.abs(pa.distance - pb.distance) >= START.crowd_m) continue;
      close++; angSum += ang; flags[f] = true;
      for (let q = 0; q < 8; q++) {
        const u = dbToGain(a.band[f * 8 + q]), w = dbToGain(b.band[f * 8 + q]); dot += u * w; na += u * u; nb += w * w;
      }
    }
    if (!close) continue;
    if (!moving && both / Math.max(1, either) < 0.2) continue;
    const rs = moving ? runs(flags, 3) : [[0, n]];
    if (!rs.length) continue;
    const sim = dot / Math.sqrt(na * nb + 1e-30), ang = angSum / close;
    const sev = (1 - ang / START.crowd_deg) * 0.5 + sim * 0.5;
    for (let f = 0; f < n; f++) if (flags[f]) heat.crowd[f] = Math.max(heat.crowd[f], sev);
    const when = moving ? ` while ${rs.slice(0, 2).map(([f0, f1]) => `${fmt(f0 * HOP)}–${fmt(f1 * HOP)}`).join(', ')}` : '';
    issues.push({ kind: 'crowd', severity: sev, t0: moving ? rs[0][0] * HOP : 0, t1: moving ? rs[0][1] * HOP : session.duration_s,
      stems: [A.name, B.name], moving,
      text: `${A.name} and ${B.name} stand in the same spot (${ang.toFixed(0)}° apart)${when} and blur into one`,
      fix: moving ? 'Move a keyframe of the moving part (stage drag at that moment, or its Movement keys) so the paths do not meet.'
        : 'Drag one of them left/right or up on the stage, or push one further back.' });
  }

  // 3 reverb tail bleed: a part stops, its echo is still ringing when another part hits in the same bands
  const rt0 = (session.space || {}).rt60 || 0, rtAt = opts.rtAt || (() => rt0);
  let rtMax = rt0;
  for (let f = 0; f < n; f += 4) rtMax = Math.max(rtMax, rtAt(f * HOP));
  for (const A of tracks) {
    const v = valuesOf(A), a = F.stems.get(A.name);
    const fxRev = [...(A.fx_preset || []), ...(v.fx_mix || [])].filter((x) => x.type === 'reverb' && !x._bypass);
    const tails = [];
    const fxTails = fxRev.map((x) => [x.decay_s ?? 1.8, x.wet_db ?? -12]);
    const sendDb = (v.send || 0) > 0 ? 20 * Math.log10(v.send) : null;
    const tailAt = (t) => Math.max(0, ...[...fxTails, ...(sendDb != null ? [[rtAt(t), sendDb]] : [])]
      .map(([r, w]) => r * Math.max(0, w + START.tail_floor_db) / 60));
    if (!fxTails.length && sendDb == null) continue;
    const T = Math.max(...[...fxTails, ...(sendDb != null ? [[rtMax, sendDb]] : [])].map(([r, w]) => r * Math.max(0, w + START.tail_floor_db) / 60));
    if (T < 0.3) continue;
    // an exposed tail: the part goes quiet and stays quiet for at least min(T, 1 s); a tail under the part's own next
    // note is covered by that note
    const quiet = Math.ceil(Math.min(T, 1) / HOP), ends = [];
    for (let f = 1; f + quiet < n; f++) {
      if (!(a.lvl[f - 1] > floor && a.lvl[f] <= floor)) continue;
      let q = true;
      for (let k = f; k < f + quiet; k++) if (a.lvl[k] > floor) { q = false; break; }
      if (q) ends.push(f * HOP);
    }
    for (const B of tracks) {
      if (B === A) continue;
      const b = F.stems.get(B.name);
      let dot = 0, na = 0, nb = 0;
      for (let q = 0; q < 8; q++) {
        let u = 0, w = 0;
        for (let f = 0; f < n; f += 4) { u += dbToGain(a.band[f * 8 + q]); w += dbToGain(b.band[f * 8 + q]); }
        dot += u * w; na += u * u; nb += w * w;
      }
      if (dot / Math.sqrt(na * nb + 1e-30) < 0.5) continue;
      const hits = [];
      for (const e of ends) { const Te = tailAt(e); if (Te < 0.3) continue; for (const o of b.onsets) if (o > e + 0.05 && o < e + Te) { hits.push([e, o, Te]); break; } }
      if (!hits.length) continue;
      const groups = [];
      for (const [e, o] of hits) {
        const g = groups[groups.length - 1];
        if (g && o - g.t1 < 4) g.t1 = o; else groups.push({ t0: e, t1: o });
      }
      const Tw = Math.max(...hits.map((x) => x[2]));
      const sev = Math.min(1, Tw / 3) * Math.min(1, 0.4 + groups.length / 10);
      for (const g of groups) for (let f = Math.floor(g.t0 / HOP); f <= Math.min(n - 1, Math.ceil(g.t1 / HOP)); f++) heat.bleed[f] = Math.max(heat.bleed[f], sev);
      const when = groups.slice(0, 3).map((g) => fmt(g.t1)).join(', ') + (groups.length > 3 ? ` and ${groups.length - 3} more` : '');
      issues.push({ kind: 'bleed', severity: sev * 0.8, t0: groups[0].t0, t1: groups[0].t1, stems: [A.name, B.name],
        text: `The echo of ${A.name} (~${Tw.toFixed(1)} s${opts.rtAt ? ' in that room' : ''}) is still ringing when ${B.name} comes in (${when})`,
        fix: `Less Echo on ${A.name}, or a shorter reverb in its effects.` });
    }
  }

  // 4 clutter: more parts at once than the piece usually carries, or than its section's energy asks for
  const count = new Float32Array(n);
  for (const t of tracks) { const s = F.stems.get(t.name); for (let f = 0; f < n; f++) if (present(s, f)) count[f]++; }
  const live = Array.from(count).filter((c) => c > 0);
  const mean = live.reduce((x, y) => x + y, 0) / Math.max(1, live.length);
  const sd = Math.sqrt(live.reduce((x, y) => x + (y - mean) ** 2, 0) / Math.max(1, live.length));
  const lim = Math.max(START.clutter_min_parts, mean + START.clutter_sigma * sd);
  const energyAt = (s) => { const sec = (session.sections || []).find((x) => s >= x.start_s && (x.end_s == null || s < x.end_s)); return sec ? sec.energy : null; };
  const flags = Array.from(count, (c, f) => {
    const e = energyAt(f * HOP);
    return c > lim || (e != null && e <= 0.5 && c >= START.clutter_min_parts + 1);
  });
  for (const [f0, f1] of runs(flags, 3)) {
    let peak = 0; for (let f = f0; f < f1; f++) peak = Math.max(peak, count[f]);
    const sev = Math.min(1, (peak - mean) / Math.max(1, mean));
    for (let f = f0; f < f1; f++) heat.clutter[f] = Math.max(heat.clutter[f], 0.4 + 0.6 * sev);
    const who = tracks.filter((t) => { const s = F.stems.get(t.name); for (let f = f0; f < f1; f++) if (present(s, f)) return true; return false; })
      .sort((x, y) => F.stems.get(x.name).lvl[f0] - F.stems.get(y.name).lvl[f0]).map((t) => t.name);
    issues.push({ kind: 'clutter', severity: sev, t0: f0 * HOP, t1: f1 * HOP, stems: who,
      text: `${peak} parts at once ${fmt(f0 * HOP)}–${fmt(f1 * HOP)} (usually ${mean.toFixed(1)})`,
      fix: `Thin it out: mute or lower the quietest ones here (${who.slice(0, 3).join(', ')}).` });
  }
  issues.sort((x, y) => y.severity - x.severity);
  return { issues, heat, count, estimated: [...F.stems.values()].some((s) => s.estimated) };
}
