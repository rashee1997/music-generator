// routing.js - buses, submix groups, VCAs, sends and sidechains: the page's copy of scripts/render_plan.py.
//
// The score holds `buses` ([{name, kind: aux|submix|vca, gain_db, mute, out, fx, room, vca}]) and `routing`
// ({part: {out, vca, sends: [{bus, level_db, pre}], duck: {by, db} | false}}). The render compiles both into one plan
// (render_plan.compile_plan); the server checks a save the same way. The preview folds the levels it can hear into
// each part: its VCAs, and the submixes (and their mutes) between it and the master. The bus effects, the aux
// returns and the sidechains are heard in a render.

export const KINDS = ['aux', 'submix', 'vca'];
export const KIND_LABEL = { aux: 'Aux', submix: 'Group', vca: 'VCA' };
export const RESERVED = ['master', 'room'];
export const GAIN = [-60, 12];
export const DUCK = [-40, 0];

const dbLin = (d) => Math.pow(10, d / 20);
const linDb = (g) => (g <= 0 ? -Infinity : 20 * Math.log10(g));
const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));

export function cleanBus(b) {
  const kind = KINDS.includes(b.kind) ? b.kind : 'submix';
  const out = { name: String(b.name || '').trim(), kind, gain_db: clamp(+b.gain_db || 0, GAIN[0], GAIN[1]) };
  if (b.mute) out.mute = true;
  if (kind === 'vca') { if (b.vca) out.vca = b.vca; return out; }
  out.out = b.out || 'master';
  if (b.fx && b.fx.length) out.fx = b.fx;
  if (kind === 'aux' && b.room) out.room = b.room;
  return out;
}

// a name for a new bus of this kind that no bus or part has
export function freshName(kind, buses, parts) {
  const taken = new Set([...buses.map((b) => b.name), ...parts, ...RESERVED]);
  for (let i = 1; ; i++) { const n = `${KIND_LABEL[kind]} ${i}`; if (!taken.has(n)) return n; }
}

const byName = (buses) => Object.fromEntries(buses.map((b) => [b.name, b]));

// what is wrong, in a few words each (the server's render_plan.problems has the last word)
export function problems(buses, routing, parts, max = 8) {
  const out = [], B = {}, names = new Set(parts);
  if (buses.length > max) out.push(`at most ${max} buses`);
  for (const b of buses) {
    const n = String(b.name || '').trim();
    if (!n) { out.push('a bus needs a name'); continue; }
    if (RESERVED.includes(n.toLowerCase())) { out.push(`"${n}" is kept for the ${n.toLowerCase()}`); continue; }
    if (B[n]) { out.push(`the name "${n}" is used twice`); continue; }
    if (names.has(n)) { out.push(`"${n}" is already the name of a part`); continue; }
    if (!KINDS.includes(b.kind || 'submix')) out.push(`kind "${b.kind}" is unknown`);
    B[n] = b;
  }
  const isKind = (n, k) => B[n] && (B[n].kind || 'submix') === k;
  for (const [n, b] of Object.entries(B)) {
    if ((b.kind || 'submix') === 'vca') { if (b.vca && !isKind(b.vca, 'vca')) out.push(`bus "${n}": vca "${b.vca}" is not a VCA`); }
    else if ((b.out || 'master') !== 'master' && !isKind(b.out, 'submix')) out.push(`bus "${n}": out "${b.out}" is not the master or a group`);
  }
  for (const n of Object.keys(B)) {
    const seen = new Set(); let cur = n;
    for (;;) {
      const b = B[cur]; if (!b) break;
      const nxt = (b.kind || 'submix') === 'vca' ? b.vca : ((b.out || 'master') === 'master' ? null : b.out);
      if (!nxt || !B[nxt]) break;
      if (nxt === n) { out.push(`bus "${n}": its output comes back to itself`); break; }
      if (seen.has(nxt)) break; seen.add(nxt); cur = nxt;
    }
  }
  for (const [p, r] of Object.entries(routing || {})) {
    if (!names.has(p)) { out.push(`${p}: not a part`); continue; }
    if (r.out && r.out !== 'master' && !isKind(r.out, 'submix')) out.push(`${p}: out "${r.out}" is not the master or a group`);
    if (r.vca && !isKind(r.vca, 'vca')) out.push(`${p}: "${r.vca}" is not a VCA`);
    for (const s of r.sends || []) if (!isKind(s.bus, 'aux')) out.push(`${p}: "${s.bus}" is not an aux bus`);
    if (r.duck && (r.duck.by === p || !names.has(r.duck.by))) out.push(`${p}: ducked by "${r.duck.by}", which is not another part`);
  }
  return out;
}

function chain(B, start, next) {
  let g = 1, cur = start, hops = 0;
  while (cur && B[cur] && hops++ <= 8) { const b = B[cur]; g *= b.mute ? 0 : dbLin(+b.gain_db || 0); cur = next(b); }
  return g;
}
export function vcaGain(buses, routing, part) { const B = byName(buses); return chain(B, ((routing || {})[part] || {}).vca, (b) => b.vca); }
export function submixGain(buses, routing, part) {
  const B = byName(buses), o = ((routing || {})[part] || {}).out;
  return chain(B, o && o !== 'master' ? o : null, (b) => ((b.out || 'master') === 'master' ? null : b.out));
}
// the level, in dB, that the preview adds to a part for its VCAs and groups (−60 for a muted one: as quiet as a lane goes)
export function foldDb(buses, routing, part) {
  if (!buses.length) return 0;
  const g = vcaGain(buses, routing, part) * submixGain(buses, routing, part);
  return Math.max(GAIN[0], linDb(g));
}

// the routing after a bus is renamed (every reference follows) or removed (every reference goes)
export function renameBus(buses, routing, from, to) {
  const swap = (v) => (v === from ? to : v);
  const nb = buses.map((b) => Object.assign({}, b, { name: swap(b.name) }, b.out ? { out: swap(b.out) } : {}, b.vca ? { vca: swap(b.vca) } : {}));
  const nr = {};
  for (const [p, r] of Object.entries(routing || {})) {
    nr[p] = Object.assign({}, r, r.out ? { out: swap(r.out) } : {}, r.vca ? { vca: swap(r.vca) } : {},
      r.sends ? { sends: r.sends.map((s) => Object.assign({}, s, { bus: swap(s.bus) })) } : {});
  }
  return { buses: nb, routing: nr };
}
export function removeBus(buses, routing, name) {
  const nb = buses.filter((b) => b.name !== name).map((b) => {
    const c = Object.assign({}, b);
    if (c.out === name) c.out = 'master';
    if (c.vca === name) delete c.vca;
    return c;
  });
  const nr = {};
  for (const [p, r] of Object.entries(routing || {})) {
    const c = Object.assign({}, r);
    if (c.out === name) delete c.out;
    if (c.vca === name) delete c.vca;
    if (c.sends) { c.sends = c.sends.filter((s) => s.bus !== name); if (!c.sends.length) delete c.sends; }
    if (Object.keys(c).length) nr[p] = c;
  }
  return { buses: nb, routing: nr };
}

// a part's route with one change ({out, vca, duck}: undefined leaves, null clears)
export function withRoute(r, patch) {
  const c = Object.assign({}, r || {});
  for (const k of ['out', 'vca', 'duck']) {
    if (!(k in patch)) continue;
    const v = patch[k];
    if (v === null || v === undefined || v === '' || (k === 'out' && v === 'master')) delete c[k]; else c[k] = v;
  }
  return c;
}
// a part's route with a send set (level_db null removes it)
export function withSend(r, bus, level_db, pre) {
  const c = Object.assign({}, r || {}), sends = (c.sends || []).filter((s) => s.bus !== bus);
  if (level_db !== null && level_db !== undefined) {
    const old = (c.sends || []).find((s) => s.bus === bus) || {};
    const s = { bus, level_db: clamp(+level_db, GAIN[0], GAIN[1]) };
    if (pre ?? old.pre) s.pre = true;
    sends.push(s);
  }
  if (sends.length) c.sends = sends; else delete c.sends;
  return c;
}

// one line about where a part goes, for its strip and the timeline
export function summary(r) {
  if (!r) return '';
  const bits = [];
  if (r.out && r.out !== 'master') bits.push(`→ ${r.out}`);
  if (r.vca) bits.push(r.vca);
  if (r.sends && r.sends.length) bits.push(`${r.sends.length} send${r.sends.length > 1 ? 's' : ''}`);
  if (r.duck === false) bits.push('no duck');
  else if (r.duck) bits.push(`duck ${r.duck.by}`);
  return bits.join(' · ');
}
