// unit_vbap.mjs - layouts.js vbap: the hull-facet search must give the gains the all-triplets search gives (the page used to
// try all C(n,3) triplets per direction, 2.4 s of main thread for one 2 min path on 36 speakers). Prints @@REPORT@@{...}.
import fs from 'fs';
import { vbap, mains, vector } from '../../mixer-ui/web/js/layouts.js';
const out = { ok: [], bad: {}, ms: {} };
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const det = (m) => m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1]) - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0]) + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]);
// reference: every triplet, the rule the page had (smallest gain sum among the triplets that hold the direction)
function brute(az, el, spk) {
  const p = vector(az, el), v = spk.map((s) => vector(s.azimuth, s.elevation));
  for (let i = 0; i < v.length; i++) if (dot(p, v[i]) > 1 - 1e-6) return { [spk[i].name]: 1 };
  let best = null;
  for (let i = 0; i < v.length; i++) for (let j = i + 1; j < v.length; j++) for (let k = j + 1; k < v.length; k++) {
    const m = [v[i], v[j], v[k]], d = det(m); if (Math.abs(d) < 1e-4) continue;
    const cols = (c) => [0, 1, 2].map((r) => m.map((row, ri) => (ri === c ? p[r] : row[r])));   // Cramer: m^T g = p
    const g = [0, 1, 2].map((c) => { const mm = [0, 1, 2].map((ri) => [0, 1, 2].map((ci) => (ci === c ? p[ri] : m[ci][ri]))); return det(mm) / d; });
    if (Math.min(...g) < -1e-6) continue;
    const sum = g[0] + g[1] + g[2];
    if (!best || -sum > best[0] + 1e-9) best = [-sum, { [spk[i].name]: g[0], [spk[j].name]: g[1], [spk[k].name]: g[2] }];
  }
  if (!best) return null;
  const n = Math.sqrt(Object.values(best[1]).reduce((s, x) => s + x * x, 0)) || 1;
  return Object.fromEntries(Object.entries(best[1]).map(([k, x]) => [k, x / n]));
}
const dir = new URL('../../references/data/presets/layouts/', import.meta.url);
for (const name of ['ambix_qa_36.json', 'itu_bs2051_system_j.json', 'itu_bs2051_system_d.json']) {
  const spk = mains({ speakers: JSON.parse(fs.readFileSync(new URL(name, dir))).speakers });
  let worst = 0, n = 0;
  for (let i = 0; i < 400; i++) {                                       // scattered directions and a smooth path
    const az = i % 2 ? (i * 137.508) % 360 - 180 : 120 * Math.sin(i / 50 * 0.7), el = i % 2 ? Math.asin(((i * 0.618) % 1) * 2 - 1) * 180 / Math.PI : 40 * Math.sin(i / 50 * 0.31);
    const a = vbap(az, el, spk), b = brute(az, el, spk); if (!b) continue; n++;
    for (const k of new Set([...Object.keys(a), ...Object.keys(b)])) worst = Math.max(worst, Math.abs((a[k] || 0) - (b[k] || 0)));
  }
  if (worst < 1e-6 && n > 300) out.ok.push(`${name}: ${n} directions match the all-triplets search`); else out.bad[name] = `worst gain difference ${worst} over ${n} directions`;
}
{ // cost: a 120 s path at 50 Hz on 36 speakers must not take the page's thread for a second
  const spk = mains({ speakers: JSON.parse(fs.readFileSync(new URL('ambix_qa_36.json', dir))).speakers });
  const t = performance.now(); for (let i = 0; i < 6000; i++) vbap(120 * Math.sin(i / 50 * 0.7), 40 * Math.sin(i / 50 * 0.31), spk);
  const ms = performance.now() - t; out.ms.path_120s_36spk = Math.round(ms);
  if (ms < 400) out.ok.push(`a 120 s path on 36 speakers takes ${Math.round(ms)} ms`); else out.bad.cost = `${Math.round(ms)} ms for 6000 calls (limit 400)`;
}
console.log('@@REPORT@@' + JSON.stringify(out));
