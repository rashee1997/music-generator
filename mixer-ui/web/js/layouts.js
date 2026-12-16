// layouts.js - a piece on loudspeakers: the engine's panner, a room as installed, and what goes wrong in it.
//
// vbap()       spatial_engine/pan.gains, line for line (Pulkki 1997): a direction on a speaker is that speaker; a
//              layout with every speaker at ear height pans pairwise (equal power) by azimuth; otherwise every
//              non-degenerate triplet that holds the direction with non-negative gains is a candidate and the one
//              needing the least total gain wins; outside the hull the nearest speaker plays it; power-normalised.
// installed()  the room as it really is: each speaker's distance, direction, delay and level seen from the seat,
//              with the faults a real room has (a speaker moved, dead, wired in reverse, trimmed; the listener off
//              the sweet spot). Delay is distance / speed of sound; level follows 1/r from the layout's radius.
// check()      what that does to this mix, from the stem measurements (stems/telemetry.json) and the parts' places:
//              the layout's own gate thresholds (`gate` in the layout preset), the fold-down with the layout's own
//              coefficients (`downmix`), the LFE path (`lfe`), and the faults above.

const EPS = 1e-9;
const R = Math.PI / 180;

export const START = {          // starting values, named so a reader can find and question them
  wide_factor: 2,               // a phantom wider than twice the front stage's half-width (the stereo pair's aperture)
  image_err_deg: 15,            // ...the angle mess.js already calls "the same spot"
  fold_db: 3,                   // a part that moves this much in the stereo fold-down
  idle_db: 30,                  // a speaker this far under the busiest one carries next to nothing
  precedence_ms: 1.0,           // summing localisation holds below about 1 ms; beyond it the first speaker wins (Blauert 1997)
  min_share: 0.1,               // a speaker with less gain than this is not part of a part's image
};

export function vector(az, el) {
  const a = az * R, e = el * R;
  return [Math.cos(e) * Math.sin(a), Math.cos(e) * Math.cos(a), Math.sin(e)];
}
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const norm3 = (a) => Math.hypot(a[0], a[1], a[2]);
const angleDeg = (a, b) => Math.acos(Math.max(-1, Math.min(1, dot(a, b) / (norm3(a) * norm3(b) || 1)))) / R;

function det3(m) {
  return m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1]) - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
    + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]);
}
function inv3(m) {
  const d = det3(m), c = (r0, c0, r1, c1) => m[r0][c0] * m[r1][c1] - m[r0][c1] * m[r1][c0];
  return [[c(1, 1, 2, 2) / d, -c(0, 1, 2, 2) / d, c(0, 1, 1, 2) / d],
    [-c(1, 0, 2, 2) / d, c(0, 0, 2, 2) / d, -c(0, 0, 1, 2) / d],
    [c(1, 0, 2, 1) / d, -c(0, 0, 2, 1) / d, c(0, 0, 1, 1) / d]];
}
const mulv = (m, v) => [dot(m[0], v), dot(m[1], v), dot(m[2], v)];
const transpose = (m) => [[m[0][0], m[1][0], m[2][0]], [m[0][1], m[1][1], m[2][1]], [m[0][2], m[1][2], m[2][2]]];

const triCache = new Map(), triByArray = new WeakMap();
function triplets(spk) {
  // keyed by the array itself first: building the string key of 36 speakers on every call cost more than the lookup it saved
  const hit = triByArray.get(spk);
  if (hit) return hit;
  const key = spk.map((s) => `${s.name}:${s.azimuth}:${s.elevation}`).join('|');
  if (triCache.has(key)) { triByArray.set(spk, triCache.get(key)); return triCache.get(key); }
  const out = [], v = spk.map((s) => vector(s.azimuth, s.elevation));
  for (let i = 0; i < v.length; i++) for (let j = i + 1; j < v.length; j++) for (let k = j + 1; k < v.length; k++) {
    const m = [v[i], v[j], v[k]];
    if (Math.abs(det3(m)) < 1e-4) continue;
    const mt = transpose(m);
    out.push({ i, j, k, mt, inv: inv3(mt) });
  }
  out.v = v;
  triCache.set(key, out);
  triByArray.set(spk, out);
  return out;
}

// The triplets that can win a direction are the facets of the speakers' convex hull: the gains of a triplet sum to
// 1/t, t being where the direction's ray meets the triplet's plane, and the winner has the smallest sum, that is the
// outermost plane the ray crosses inside its triangle. All C(n,3) triplets were tried per direction (7,140 for 36
// speakers, 0.4 ms a call, so a 2 min path froze the page for 2.4 s); the hull has about 2n-4 facets. Coplanar
// triples (a flat quad) are all kept. Built once per speaker set.
function facetsOf(spk) {
  const all = triplets(spk);
  if (all.facets) return all.facets;
  const v = all.v, out = [], EPSH = 1e-9;
  for (const t of all) {
    const a = v[t.i], b = v[t.j], c = v[t.k];
    const u = [b[0] - a[0], b[1] - a[1], b[2] - a[2]], w = [c[0] - a[0], c[1] - a[1], c[2] - a[2]];
    const n = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]];
    const len = Math.hypot(n[0], n[1], n[2]);
    if (len < 1e-12) continue;
    n[0] /= len; n[1] /= len; n[2] /= len;
    let d = dot(n, a);
    if (d < 0) { n[0] = -n[0]; n[1] = -n[1]; n[2] = -n[2]; d = -d; }
    const ok = (nn, dd) => { for (let m = 0; m < v.length; m++) if (dot(nn, v[m]) > dd + EPSH) return false; return true; };
    if (ok(n, d) || (d < 1e-6 && ok([-n[0], -n[1], -n[2]], d))) { t.pn = n; t.pd = d; out.push(t); }
  }
  // a facet alone on its plane wins any direction it holds; coplanar siblings (a flat quad) still go through the full compare
  for (const t of out) t.uniq = !out.some((o) => o !== t && Math.abs(o.pd - t.pd) < 1e-7 && Math.abs(dot(o.pn, t.pn)) > 1 - 1e-9);
  all.facets = out;
  return out;
}

function pairGains(p, spk) {
  const az = Math.atan2(p[0], p[1]) / R;
  const ring = spk.map((s) => [s.azimuth, s.name]).sort((a, b) => a[0] - b[0]);
  const names = ring.map((x) => x[1]), azs = ring.map((x) => x[0]);
  const ext = [...azs, azs[0] + 360], extN = [...names, names[0]];
  const target = az >= azs[0] ? az : az + 360;
  for (let i = 0; i < azs.length; i++) {
    const lo = ext[i], hi = ext[i + 1];
    if (lo - EPS <= target && target <= hi + EPS) {
      const frac = hi === lo ? 0 : (target - lo) / (hi - lo), th = frac * Math.PI / 2;
      const g = {}; g[extN[i]] = Math.cos(th); g[extN[i + 1]] = Math.sin(th);
      const n = Math.sqrt(Object.values(g).reduce((s, x) => s + x * x, 0)) || 1;
      for (const k of Object.keys(g)) g[k] /= n;
      return g;
    }
  }
  return { [names[0]]: 1 };
}

// {speaker: gain} for a direction over the non-LFE speakers `spk` ([{name, azimuth, elevation}]). sum(g^2) = 1.
export function vbap(az, el, spk) {
  const p = vector(az, el), sv = triplets(spk).v;       // the speakers' unit vectors, built once per set
  for (let i = 0; i < spk.length; i++) if (dot(p, sv[i]) > 1 - 1e-6) return { [spk[i].name]: 1 };
  if (spk.every((s) => Math.abs(s.elevation) < EPS)) return pairGains(p, spk);
  const fac0 = facetsOf(spk);
  const search = (list) => {
    let found = null;
    for (const t of list) {
      const m = t.inv, g0 = m[0][0] * p[0] + m[0][1] * p[1] + m[0][2] * p[2];
      if (g0 < -1e-6) continue;                                     // most facets fail on the first coefficient: no allocation
      const g1 = m[1][0] * p[0] + m[1][1] * p[1] + m[1][2] * p[2];
      if (g1 < -1e-6) continue;
      const g2 = m[2][0] * p[0] + m[2][1] * p[1] + m[2][2] * p[2];
      if (g2 < -1e-6) continue;
      const g = [g0, g1, g2];
      const back = mulv(t.mt, g);
      if (Math.hypot(back[0] - p[0], back[1] - p[1], back[2] - p[2]) > 1e-9) continue;
      const score = -(g[0] + g[1] + g[2]);
      if (!found || score > found[0] + 1e-9) { found = [score, { [spk[t.i].name]: g[0], [spk[t.j].name]: g[1], [spk[t.k].name]: g[2] }]; found.t = t; }
    }
    if (found && list === fac0) list.last = found.t;
    return found;
  };
  const fac = facetsOf(spk);
  let best = null;
  // a path moves a little between samples: the facet that held the last direction usually holds this one
  const lt = fac.last;
  if (lt && lt.uniq) {
    const m = lt.inv, g0 = m[0][0] * p[0] + m[0][1] * p[1] + m[0][2] * p[2], g1 = m[1][0] * p[0] + m[1][1] * p[1] + m[1][2] * p[2], g2 = m[2][0] * p[0] + m[2][1] * p[1] + m[2][2] * p[2];
    if (g0 > 1e-6 && g1 > 1e-6 && g2 > 1e-6) best = [0, { [spk[lt.i].name]: g0, [spk[lt.j].name]: g1, [spk[lt.k].name]: g2 }];
  }
  if (!best) best = search(fac);
  if (!best) best = search(triplets(spk));      // a direction no facet holds (a layout with a hole): every triplet, as before
  if (!best) {
    let bi = 0, bd = -2;
    spk.forEach((s, i) => { const d = dot(p, sv[i]); if (d > bd) { bd = d; bi = i; } });
    return { [spk[bi].name]: 1 };
  }
  const g = best[1], n = Math.sqrt(Object.values(g).reduce((s, x) => s + x * x, 0)) || 1;
  for (const k of Object.keys(g)) g[k] /= n;
  return g;
}

export const mains = (L) => L.speakers.filter((s) => !s.lfe);
export const lfeSpeakers = (L) => L.speakers.filter((s) => s.lfe);

export function group(L, s) {
  if (s.lfe) return 'lfe';
  if (s.elevation > 0) return 'height';
  return Math.abs(s.azimuth) <= ((L.reverb || {}).front_azimuth_max ?? 30) ? 'front' : 'surround';
}

// ------------------------------------------------------------------------------------------------ the room as installed
export function defaultInstall(L) {
  return { radius: 2.5, listener: { x: 0, y: 0, z: 0 }, monitor: 'room',
    speakers: Object.fromEntries(L.speakers.map((s) => [s.name, { dAz: 0, dEl: 0, dDist: 0, mute: false, invert: false, trim_db: 0 }])) };
}

export function isFaulty(I) {
  if (!I) return false;
  if (Math.hypot(I.listener.x, I.listener.y, I.listener.z) > 1e-6) return true;
  return Object.values(I.speakers).some((s) => s.dAz || s.dEl || s.dDist || s.mute || s.invert || s.trim_db);
}

// Each speaker seen from the seat: {name, pos (m, x right / y front / z up), dir (unit), dist, delay_s, amp, sign}
export function installed(L, I, c = 343) {
  const out = {};
  const raw = L.speakers.map((s) => {
    const d = I.speakers[s.name] || {};
    const r = Math.max(0.3, I.radius + (d.dDist || 0)), v = vector(s.azimuth + (d.dAz || 0), s.elevation + (d.dEl || 0));
    const pos = [v[0] * r, v[1] * r, v[2] * r];
    const rel = [pos[0] - I.listener.x, pos[1] - I.listener.y, pos[2] - I.listener.z], dist = Math.max(0.3, norm3(rel));
    return { s, d, pos, rel, dist };
  });
  const tMin = Math.min(...raw.map((x) => x.dist)) / c;
  for (const { s, d, pos, rel, dist } of raw) {
    out[s.name] = { name: s.name, lfe: s.lfe, pos, dir: rel.map((x) => x / dist), dist, delay_s: dist / c - tMin,
      amp: d.mute ? 0 : Math.pow(10, (d.trim_db || 0) / 20) * (I.radius / dist), sign: d.invert ? -1 : 1,
      az: Math.atan2(rel[0], rel[1]) / R, el: Math.asin(Math.max(-1, Math.min(1, rel[2] / dist))) / R };
  }
  return out;
}

// ------------------------------------------------------------------------------------------------ the checks
const fmt = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
function runsOf(flags, minLen = 2) {
  const out = []; let a = -1;
  for (let f = 0; f <= flags.length; f++) {
    if (f < flags.length && flags[f]) { if (a < 0) a = f; } else if (a >= 0) { if (f - a >= minLen) out.push([a, f]); a = -1; }
  }
  return out;
}
const when = (rs, hop) => rs.slice(0, 3).map(([a, b]) => `${fmt(a * hop)}–${fmt(b * hop)}`).join(', ') + (rs.length > 3 ? ` and ${rs.length - 3} more` : '');

// issues: [{kind: 'rig', sub, severity, t0, t1, stems, text, fix}]; energy: {speaker: total linear power}
export function check(S, F, valuesOf, L, I, opts = {}) {
  const hop = opts.hop || 0.25, c = opts.c || 343, n = F.n;
  const spk = mains(L), names = spk.map((s) => s.name), lfeS = lfeSpeakers(L);
  const inst = installed(L, I, c), faulty = isFaulty(I);
  const floor = ((S.mix || {}).gain_staging || {}).active_db ?? -55;
  const roles = new Set((L.lfe || {}).roles || []);
  const frontMax = (L.reverb || {}).front_azimuth_max ?? 30;
  const issues = [], energy = Object.fromEntries(L.speakers.map((s) => [s.name, 0]));
  const add = (o) => issues.push(Object.assign({ kind: 'rig' }, o));
  const gainCache = new Map();
  const gainsAt = (az, el) => {
    const k = `${Math.round(az * 10)}:${Math.round(el * 10)}`;
    if (!gainCache.has(k)) gainCache.set(k, vbap(az, el, spk));
    return gainCache.get(k);
  };
  const tracks = S.tracks.filter((t) => F.stems.has(t.name) && !t._mute);
  const groupE = { front: 0, surround: 0, height: 0 };
  for (const t of tracks) {
    const st = F.stems.get(t.name), sp = valuesOf(t).spatial || {}, isLfe = roles.has(t.role) && (L.lfe || {}).lowpass_hz;
    // the share of the part below the crossover (telemetry band 0 is 20-80 Hz, the layouts' 80 Hz crossover)
    let low = 0, all = 0;
    for (let f = 0; f < n; f++) {
      if (st.lvl[f] <= floor) continue;
      low += Math.pow(10, st.band[f * 8] / 10);
      for (let b = 0; b < 8; b++) all += Math.pow(10, st.band[f * 8 + b] / 10);
    }
    const lowShare = all > 0 ? low / all : 0;
    const wide = new Array(n).fill(false), drop = new Array(n).fill(false), moved = new Array(n).fill(false), prec = new Array(n).fill(false);
    let foldW = 0, foldSum = 0, deadW = 0, deadSum = 0, errSum = 0, errW = 0, aperture = 0, pair = '', early = '', spread = 0, polar = '', polarDb = 0;
    for (let f = 0; f < n; f++) {
      if (st.lvl[f] <= floor) continue;
      const w = Math.pow(10, st.lvl[f] / 10);
      const pl = st.place ? st.place[f] : sp, g = gainsAt(pl.azimuth ?? 0, pl.elevation ?? 0);
      const share = isLfe ? 1 - lowShare : 1;
      for (const [nm, x] of Object.entries(g)) {
        energy[nm] += w * share * x * x;
        const sg = group(L, spk[names.indexOf(nm)]);
        if (groupE[sg] != null) groupE[sg] += w * share * x * x;
      }
      if (isLfe) for (const s of lfeS) energy[s.name] += w * lowShare / lfeS.length;
      const act = Object.entries(g).filter(([, x]) => x >= START.min_share);
      // 1 a phantom wider than the front pair
      if (act.length > 1) {
        let ap = 0, pr = '';
        for (let a = 0; a < act.length; a++) for (let b = a + 1; b < act.length; b++) {
          const sa = spk[names.indexOf(act[a][0])], sb = spk[names.indexOf(act[b][0])];
          const ang = angleDeg(vector(sa.azimuth, sa.elevation), vector(sb.azimuth, sb.elevation));
          if (ang > ap) { ap = ang; pr = `${sa.name} and ${sb.name}`; }
        }
        if (ap > START.wide_factor * frontMax) { wide[f] = true; if (ap > aperture) { aperture = ap; pair = pr; } }
      }
      // 2 the stereo fold-down with the layout's own coefficients (and the room's wiring: a reversed speaker folds reversed)
      let Lf = 0, Rf = 0, pw = 0;
      for (const [nm, x] of Object.entries(g)) {
        const cf = L.downmix[nm] || [0, 0], sg = faulty ? inst[nm].sign : 1;
        Lf += cf[0] * x * sg; Rf += cf[1] * x * sg; pw += x * x;
      }
      if (isLfe) { pw = pw * (1 - lowShare) + lowShare; Lf *= Math.sqrt(1 - lowShare); Rf *= Math.sqrt(1 - lowShare); }
      const fd = 10 * Math.log10((Lf * Lf + Rf * Rf) / (pw || 1) + 1e-12);
      foldSum += w * fd; foldW += w;
      if (Math.abs(fd) > START.fold_db) drop[f] = true;
      if (!faulty) continue;
      // 3 the room as installed: dead speakers, a moved image, the first arrival winning, a reversed pair
      let alive = 0, tot = 0;
      for (const [nm, x] of Object.entries(g)) { const a = inst[nm].amp; alive += (x * a) ** 2; tot += x * x; }
      if (isLfe) { alive = alive * (1 - lowShare) + lowShare * Math.max(0, ...lfeS.map((s) => inst[s.name].amp)) ** 2; tot = tot * (1 - lowShare) + lowShare; }
      deadSum += w * 10 * Math.log10(alive / (tot || 1) + 1e-6); deadW += w;
      const eNom = [0, 0, 0], eIn = [0, 0, 0];
      for (const [nm, x] of Object.entries(g)) {
        const s = spk[names.indexOf(nm)], v = vector(s.azimuth, s.elevation), q = inst[nm], wi = (x * q.amp) ** 2;
        for (let k = 0; k < 3; k++) { eNom[k] += x * x * v[k]; eIn[k] += wi * q.dir[k]; }
      }
      if (norm3(eIn) > 1e-9) {
        const err = angleDeg(eNom, eIn);
        errSum += w * err; errW += w;
        if (err > START.image_err_deg) moved[f] = true;
      }
      if (act.length > 1) {
        const ds = act.map(([nm]) => [nm, inst[nm].delay_s]).filter(([nm]) => inst[nm].amp > 0).sort((a, b) => a[1] - b[1]);
        if (ds.length > 1 && (ds[ds.length - 1][1] - ds[0][1]) * 1000 > START.precedence_ms) {
          prec[f] = true; early = ds[0][0]; spread = Math.max(spread, (ds[ds.length - 1][1] - ds[0][1]) * 1000);
        }
        const inv = act.filter(([nm]) => inst[nm].sign < 0), ok = act.filter(([nm]) => inst[nm].sign > 0);
        if (inv.length && ok.length) { polar = `${inv.map((x) => x[0]).join('/')} (reversed) and ${ok.map((x) => x[0]).join('/')}`; polarDb = Math.min(polarDb, fd); }
      }
    }
    const secs = (fl) => fl.filter(Boolean).length * hop;
    const rw = runsOf(wide, 4);
    if (rw.length) add({ sub: 'wide', severity: Math.min(1, secs(wide) / 20) * 0.7, t0: rw[0][0] * hop, t1: rw[0][1] * hop, stems: [t.name],
      text: `${t.name} is a phantom between ${pair} (${aperture.toFixed(0)}° apart) for ${secs(wide).toFixed(0)} s (${when(rw, hop)})`,
      fix: `Wider than the ${(2 * frontMax).toFixed(0)}° front pair: the image pulls to whichever speaker is nearer the seat. Move the part onto or nearer one speaker for this layout.` });
    const mean = foldW ? foldSum / foldW : 0, rd = runsOf(drop, 4);
    if (Math.abs(mean) > START.fold_db || secs(drop) > 8) add({ sub: 'fold', severity: Math.min(1, Math.abs(mean) / 9 + secs(drop) / 60), t0: rd.length ? rd[0][0] * hop : 0, t1: rd.length ? rd[0][1] * hop : S.duration_s, stems: [t.name],
      text: `${t.name} is ${Math.abs(mean).toFixed(1)} dB ${mean < 0 ? 'quieter' : 'louder'} in the stereo fold-down of this layout${rd.length ? ` (worst ${when(rd, hop)})` : ''}`,
      fix: mean < 0 ? 'The layout folds its surrounds and heights down at -3/-6 dB (its `downmix`): a part that lives there thins out on stereo. Check the fold-down monitor.' : 'Two front speakers carrying the same part add up in the fold-down. Check the fold-down monitor.' });
    if (isLfe && lowShare > 0.05) {
      const loss = 10 * Math.log10(1 - lowShare + 1e-6);
      const dm = lfeS.every((s) => { const cf = L.downmix[s.name] || [0, 0]; return !cf[0] && !cf[1]; });
      if (dm && loss < -1) add({ sub: 'lfe_fold', severity: Math.min(1, -loss / 6), t0: 0, t1: S.duration_s, stems: [t.name],
        text: `${t.name} sends ${(lowShare * 100).toFixed(0)}% of its level below ${(L.lfe || {}).lowpass_hz} Hz to the LFE, which the fold-down drops: ${loss.toFixed(1)} dB on stereo`,
        fix: 'The layout\'s downmix gives the LFE no share (as ITU fold-downs do). Keep the part\'s fundamental above the crossover, or accept the thinner stereo fold.' });
    }
    if (!faulty) continue;
    const dl = deadW ? deadSum / deadW : 0;
    if (dl < -3) add({ sub: 'dead', severity: Math.min(1, -dl / 12), t0: 0, t1: S.duration_s, stems: [t.name],
      text: `${t.name} loses ${(-dl).toFixed(1)} dB in this room (dead or trimmed speakers it plays through)`, fix: 'Fix the speaker, or see which part depends on it most.' });
    const em = errW ? errSum / errW : 0, rm = runsOf(moved, 4);
    if (rm.length) add({ sub: 'moved', severity: Math.min(1, em / 45), t0: rm[0][0] * hop, t1: rm[0][1] * hop, stems: [t.name],
      text: `${t.name} is heard ${em.toFixed(0)}° from where the mix puts it (${when(rm, hop)})`, fix: 'The speakers it plays through are moved, trimmed or off-axis from this seat.' });
    const rp = runsOf(prec, 4);
    if (rp.length) add({ sub: 'seat', severity: Math.min(1, spread / 5) * 0.8, t0: rp[0][0] * hop, t1: rp[0][1] * hop, stems: [t.name],
      text: `${t.name} collapses into ${early}: from this seat it arrives up to ${spread.toFixed(1)} ms earlier than its other speakers (${when(rp, hop)})`,
      fix: `Beyond ~${START.precedence_ms} ms the first speaker wins (precedence). Sit nearer the centre, or delay the near speaker in the room.` });
    if (polar) add({ sub: 'polarity', severity: 0.9, t0: 0, t1: S.duration_s, stems: [t.name],
      text: `${t.name} straddles ${polar}: its phantom smears and folds down to stereo ${polarDb.toFixed(1)} dB`, fix: 'Rewire the reversed speaker (+ to +).' });
  }
  // the layout's own gate thresholds, on the direct sound
  const gate = L.gate || {}, fE = groupE.front || 1e-12;
  if (gate.surround_ratio_db && groupE.surround > 0) {
    const r = 10 * Math.log10(groupE.surround / fE), [lo, hi] = gate.surround_ratio_db;
    if (r < lo || r > hi) add({ sub: 'balance', severity: 0.6, t0: 0, t1: S.duration_s, stems: [],
      text: `Surround vs front: ${r.toFixed(1)} dB (the layout's gate wants ${lo} to ${hi} dB)`, fix: r < lo ? 'Little reaches the surrounds: place a part or the room further round.' : 'The surrounds outweigh the front.' });
  }
  if (gate.height_max_rel_db != null && groupE.height > 0) {
    const r = 10 * Math.log10(groupE.height / fE);
    if (r > gate.height_max_rel_db) add({ sub: 'balance', severity: 0.6, t0: 0, t1: S.duration_s, stems: [],
      text: `Height vs front: ${r.toFixed(1)} dB (the layout's gate allows up to ${gate.height_max_rel_db} dB)`, fix: 'Lower the high parts or bring them down.' });
  }
  const top = Math.max(...Object.values(energy), 1e-12);
  for (const s of L.speakers) {
    const r = 10 * Math.log10(energy[s.name] / top + 1e-12);
    if (r < -START.idle_db) add({ sub: 'idle', severity: 0.3, t0: 0, t1: S.duration_s, stems: [],
      text: `${s.name} carries almost nothing (${r < -100 ? 'silent' : `${r.toFixed(0)} dB under the busiest speaker`})${s.lfe ? ': no part in the LFE roles' : ''}`,
      fix: s.lfe ? `Only ${[...roles].join(', ') || 'no'} roles feed the LFE.` : 'Direct sound only (the room return also reaches it). Fine if intended.' });
  }
  issues.sort((a, b) => b.severity - a.severity);
  return { issues, energy };
}
