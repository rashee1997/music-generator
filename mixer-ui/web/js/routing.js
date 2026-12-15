// routing.js - buses, submix groups, VCAs, sends and sidechains: the page's copy of scripts/render_plan.py.
//
// The score holds `buses` ([{name, kind: aux|submix|vca, gain_db, mute, out, fx, room, vca, sends}]) and `routing`
// ({part: {out, vca, sends: [{bus, level_db, pre}], duck: {by, db} | false}}). The render compiles both into one plan
// (render_plan.compile_plan); the server checks a save the same way. It is a graph: a part or a bus sends to any aux
// or group, a bus feeds another bus (before or after its level), and any bus effect can be keyed (`sidechain`) by a
// part or a bus, as long as nothing comes back to itself.
// The WASM preview runs that graph for the parts it plays (previewGraph: each bus's level, mute, sends, its room and
// the effects the engine has, keyed as written), so only the VCAs fold into those parts' levels; a part on its Web
// Audio chain still gets its VCAs and groups folded in (foldDb), and its sends are heard in a render.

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
  if (Array.isArray(b.sends) && b.sends.length) out.sends = b.sends.map((x) => Object.assign({}, x));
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
export function problems(buses, routing, parts, max = 128) {
  const out = [], B = {}, names = new Set(parts);
  void max;                            // no bus limit: each bus is one more pass (scripts/render_budget.py)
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
  const sendable = (n) => isKind(n, 'aux') || isKind(n, 'submix');
  for (const [n, b] of Object.entries(B)) {
    if ((b.kind || 'submix') === 'vca') continue;
    const seen = new Set();
    for (const s of b.sends || []) {
      if (s.bus === n) out.push(`bus "${n}": a bus cannot send to itself`);
      else if (!sendable(s.bus)) out.push(`bus "${n}": "${s.bus}" is not an aux or a group`);
      else if (seen.has(s.bus)) out.push(`bus "${n}": a second send to "${s.bus}"`);
      seen.add(s.bus);
    }
    for (const k of fxKeys(b.fx)) {
      if (k === n) out.push(`bus "${n}": an effect cannot key from its own bus`);
      else if (!names.has(k) && !sendable(k)) out.push(`bus "${n}": sidechain "${k}" is not a part or a bus with sound`);
    }
  }
  const loop = graphLoop(B);
  if (loop) out.push(`a loop through ${loop.join(' -> ')} (a bus would hear itself)`);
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
    for (const s of r.sends || []) {
      if (!sendable(s.bus)) out.push(`${p}: "${s.bus}" is not an aux or a group`);
      else if (s.bus === (r.out || 'master')) out.push(`${p}: sends to "${s.bus}", which is already its out (it would play twice)`);
    }
    if (r.duck && (r.duck.by === p || !names.has(r.duck.by))) out.push(`${p}: ducked by "${r.duck.by}", which is not another part`);
  }
  return out;
}

// every sidechain an effect chain names, inside containers too
export function fxKeys(fx) {
  const out = [];
  const walk = (list) => {
    for (const st of list || []) {
      if (!st || typeof st !== 'object') continue;
      if (typeof st.sidechain === 'string' && st.sidechain) out.push(st.sidechain);
      for (const k of ['chain', 'low', 'mid', 'high', 'side', 'layers', 'bands']) if (Array.isArray(st[k])) walk(st[k]);
    }
  };
  walk(fx);
  return out;
}
// what each bus needs to run first: whatever feeds it (outs, sends) and the buses its effects key from
export function busEdges(B) {
  const need = Object.fromEntries(Object.keys(B).map((n) => [n, []]));
  const add = (to, from) => { if (need[to] && from !== to && B[from] && !need[to].includes(from)) need[to].push(from); };
  for (const [n, b] of Object.entries(B)) {
    if ((b.kind || 'submix') === 'vca') continue;
    if ((b.out || 'master') !== 'master') add(b.out, n);
    for (const s of b.sends || []) add(s.bus, n);
    for (const k of fxKeys(b.fx)) add(n, k);
  }
  return need;
}
// the first loop found, as a path of names, or null
export function graphLoop(B) {
  const need = busEdges(B), state = {}, path = [];
  const dfs = (n) => {
    state[n] = 1; path.push(n);
    for (const u of need[n]) {
      if (state[u] === 1) return path.slice(path.indexOf(u)).concat([u]).reverse();
      if (!state[u]) { const r = dfs(u); if (r) return r; }
    }
    state[n] = 2; path.pop();
    return null;
  };
  for (const n of Object.keys(B)) if (!state[n]) { const r = dfs(n); if (r) return r; }
  return null;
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
// (`inGraph`: the preview's graph plays this part, so its groups are heard there and only its VCAs fold in)
export function foldDb(buses, routing, part, inGraph = false) {
  if (!buses.length) return 0;
  const g = vcaGain(buses, routing, part) * (inGraph ? 1 : submixGain(buses, routing, part));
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

// ---------------------------------------------------------------------------------------------- bus effects
// An aux or a group runs its own effect chain (`fx`), in the same form as a part's chain: [{type, mix, start_s, end_s,
// <param>: value, automate}] with the types and ranges of the fx library (references/data/presets/fx/effects.json).
// The render runs it on the summed bus (scripts/mix_engine/bus.py, fx_engine.apply); a VCA carries no sound, so no fx.
export const FX_KINDS = ['aux', 'submix'];
const COMMON_FX_KEYS = ['mix', 'start_s', 'end_s'];

export function busFx(buses, name) { const b = buses.find((x) => x.name === name); return b ? (b.fx || []) : null; }
// the buses with one bus's chain replaced (an empty chain removes the key)
export function withBusFx(buses, name, chain) {
  return buses.map((b) => {
    if (b.name !== name) return b;
    const c = Object.assign({}, b);
    if (chain && chain.length) c.fx = chain; else delete c.fx;
    return c;
  });
}
// one effect, checked against the library: what is wrong with it, in a few words each
export function fxStepProblems(step, lib) {
  if (!step || typeof step !== 'object' || !step.type) return ['an effect needs a type'];
  const meta = lib && lib.effects && lib.effects[step.type];
  if (lib && lib.effects && !meta) return [`"${step.type}" is not an effect of the library`];
  const out = [], specs = Object.assign({}, (lib && lib.common) || {}, (meta && meta.params) || {});
  for (const [k, v] of Object.entries(step)) {
    const m = specs[k];
    if (!m || typeof v !== 'number' || m.min == null || m.max == null) continue;
    if (v < m.min || v > m.max) out.push(`${step.type}: ${k} ${v} is outside ${m.min}..${m.max}`);
  }
  if (typeof step.start_s === 'number' && typeof step.end_s === 'number' && step.end_s <= step.start_s) out.push(`${step.type}: end_s must be after start_s`);
  return out;
}
// an effect with some values changed: null (or undefined) removes a value, so the engine's default plays
export function fxPatch(step, patch) {
  const c = Object.assign({}, step);
  for (const [k, v] of Object.entries(patch || {})) {
    if (k === 'type') continue;
    if (v === null || v === undefined) delete c[k]; else c[k] = v;
  }
  return c;
}
export function fxMove(chain, from, to) {
  const c = chain.slice(), n = c.length;
  if (from < 0 || from >= n) throw new Error(`no effect ${from + 1} (there are ${n})`);
  const [x] = c.splice(from, 1); c.splice(Math.max(0, Math.min(n - 1, to)), 0, x);
  return c;
}
// a step's own values (not the type, the time range, the mix or the automation): what fx.list shows as `params`
export function fxParams(step) {
  return Object.fromEntries(Object.entries(step).filter(([k]) => k !== 'type' && k !== 'automate' && !COMMON_FX_KEYS.includes(k) && !k.startsWith('_')));
}

// ---------------------------------------------------------------------------------------------- groups on the timeline
// The timeline shows each group (a submix with parts in it, directly or through a group inside it) as a header with
// its parts under it, so a group folds. Parts in no group stay where they are; a group sits where its first part was.
// Returns rows in order: {kind: 'group', name, depth, parts: [every part inside]} | {kind: 'part', name, depth, group}.
export function groupLayout(buses, routing, partNames) {
  const G = Object.fromEntries((buses || []).filter((b) => (b.kind || 'submix') === 'submix').map((b) => [b.name, b]));
  const parentOfGroup = (g) => { const o = (G[g] || {}).out; return o && o !== 'master' && G[o] && o !== g ? o : null; };
  const chainOf = (p) => {                                // the groups a part plays through, innermost first
    const out = [], seen = new Set();
    let g = ((routing || {})[p] || {}).out;
    while (g && G[g] && !seen.has(g) && out.length < 8) { out.push(g); seen.add(g); g = parentOfGroup(g); }
    return out;
  };
  const order = new Map(partNames.map((n, i) => [n, i]));
  const kids = new Map([[null, []]]), parts = new Map(), first = new Map();
  const node = (key) => { if (!kids.has(key)) kids.set(key, []); return kids.get(key); };
  for (const p of partNames) {
    const ch = chainOf(p), i = order.get(p);
    node(ch[0] || null).push({ kind: 'part', name: p, i });
    for (let k = 0; k < ch.length; k++) {
      const g = ch[k];
      if (!parts.has(g)) { parts.set(g, []); first.set(g, i); const up = ch[k + 1] || null; node(up).push({ kind: 'group', name: g, i }); }
      parts.get(g).push(p);
    }
  }
  const out = [];
  const walk = (key, depth) => {
    const list = (kids.get(key) || []).slice().sort((a, b) => a.i - b.i);
    for (const it of list) {
      if (it.kind === 'part') out.push({ kind: 'part', name: it.name, depth, group: key });
      else { out.push({ kind: 'group', name: it.name, depth, parts: parts.get(it.name).slice() }); walk(it.name, depth + 1); }
    }
  };
  walk(null, 0);
  return out;
}

// ---------------------------------------------------------------------------------------------- the preview's graph
// The routing graph as the WASM preview runs it (preview-worklet 'graph', ABI 10). `idx` maps each part the engine
// plays to its stem index. Returns {buses: [{gain, mute, out, sends, fx}], parts: [{idx, out, sends}], skipped,
// inGraph} with buses as indices (out -1 = the master), or null when there is no bus with sound. An effect the engine
// does not have (chorus, a pitch effect...), or one keyed by a part the engine does not play, is left out and named in
// `skipped`; an effect's time range is not previewed. An aux room plays as the engine's room at that room's decay.
export const ROOM_RT60 = {
  dry: [0.25, 0], studio: [0.55, 6], room_warm: [0.85, 8], chamber: [1.2, 12], plate: [1.8, 4], hall: [2.3, 24],
  forest_canopy: [2.8, 18], large_hall: [3.2, 34], cathedral: [5.2, 45], cave: [6.5, 60],
};
const n0 = (v, d) => (typeof v === 'number' && Number.isFinite(v) ? v : d);
// one bus effect as [kind, six numbers, mix scale] for the engine, or null
export function previewFx(st) {
  const p = st || {};
  switch (p.type) {
    case 'compressor':
      return [1, [n0(p.threshold_db, -18), n0(p.ratio, 3), n0(p.attack_ms, 5), n0(p.release_ms, 120), n0(p.makeup_db, 3), 0], 1];
    case 'parallel_comp':
      return [1, [n0(p.threshold_db, -30), n0(p.ratio, 8), n0(p.attack_ms, 3), n0(p.release_ms, 80), n0(p.makeup_db, 6), 0], 0.5];
    case 'gate':
      return [2, [n0(p.threshold_db, -45), n0(p.ratio, 20), n0(p.range_db, 40), n0(p.attack_ms, 1), n0(p.release_ms, 120), n0(p.hold_ms, 40)], 1];
    case 'delay':
      return [3, [n0(p.time_s, 0.28), n0(p.feedback, 0.35), n0(p.damp_hz, 8000), n0(p.wet_db, -12), 0, 0], 1];
    case 'ping_delay':
      return [3, [n0(p.time_ms, 375) / 1000, n0(p.feedback, 0.35), n0(p.lp_hz, 5500), n0(p.wet_db, -9), n0(p.spread, 1), 0], 1];
    case 'reverb':
      return [4, [n0(p.decay_s, 1.8), n0(p.predelay_ms, 12), n0(p.damp_hz, 9000), n0(p.wet_db, -12), 1, 0], 1];
    case 'stereo_width':
      return [5, [n0(p.width, 1.4), 0, 0, 0, 0, 0], 1];
    case 'tilt_eq':
      return [6, [n0(p.tilt_db, 3), n0(p.pivot_hz, 1000), 0, 0, 0, 0], 1];
    default:
      return null;
  }
}
export function previewGraph(buses, routing, idx) {
  const real = (buses || []).filter((b) => (b.kind || 'submix') !== 'vca' && b.name);
  if (!real.length) return null;
  const at = new Map(real.map((b, i) => [b.name, i])), skipped = [];
  const keyOf = (name) => (at.has(name) ? -(at.get(name) + 2) : (idx.has(name) ? idx.get(name) : null));
  const out = real.map((b) => {
    const fx = [];
    if ((b.kind || 'submix') === 'aux' && b.room) {
      const [rt, pre] = ROOM_RT60[b.room] || [1.5, 12];
      fx.push({ kind: 4, p: [rt, pre, 9000, 0, 0, 0], mix: 1, key: -1, duck: 0 });
    }
    for (const st of b.fx || []) {
      if (!st || st._bypass) continue;
      const m = previewFx(st);
      let key = -1;
      if (st.sidechain) { const k = keyOf(st.sidechain); if (k == null) { skipped.push(`${b.name}: ${st.type} keyed by ${st.sidechain}`); continue; } key = k; }
      if (!m) { skipped.push(`${b.name}: ${st.type}`); continue; }
      fx.push({ kind: m[0], p: m[1], mix: clamp(n0(st.mix, 1), 0, 1) * m[2], key, duck: n0(st.sidechain_db, -12) });
    }
    return {
      gain: dbLin(clamp(+b.gain_db || 0, GAIN[0], GAIN[1])), mute: !!b.mute,
      out: (b.out || 'master') !== 'master' && at.has(b.out) ? at.get(b.out) : -1,
      sends: (b.sends || []).filter((s) => at.has(s.bus)).map((s) => ({ to: at.get(s.bus), level: dbLin(n0(s.level_db, 0)), pre: !!s.pre })),
      fx,
    };
  });
  const parts = [], inGraph = new Set();
  for (const [name, i] of idx) {
    const r = (routing || {})[name] || {};
    const o = r.out && r.out !== 'master' && at.has(r.out) ? at.get(r.out) : -1;
    const sends = (r.sends || []).filter((s) => at.has(s.bus)).map((s) => ({ bus: at.get(s.bus), level: dbLin(n0(s.level_db, 0)), pre: !!s.pre }));
    if (o >= 0 || sends.length) { parts.push({ idx: i, out: o, sends }); inGraph.add(name); }
  }
  return { buses: out, parts, skipped, inGraph };
}
