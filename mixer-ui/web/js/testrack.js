// The designer's test rack: hear an audition through EQ, effects and a room, live, while it plays. It runs in the
// browser (Web Audio, the same effect builders the mixer's preview uses), so a change is heard at once with no render.
// It is for listening only: nothing here is saved in the instrument. Export with rack renders a take through it offline.
import { h } from './strip.js';
import { api } from './api.js';
import { SUPPORT, buildEffect, makeIR } from './fx.js';

const ROOMS = {
  small_room: { label: 'Small room', decay: 0.5, predelayMs: 4, dampHz: 7000 },
  studio: { label: 'Studio', decay: 0.9, predelayMs: 8, dampHz: 9000 },
  chamber: { label: 'Chamber', decay: 1.4, predelayMs: 12, dampHz: 8000 },
  plate: { label: 'Plate', decay: 1.8, predelayMs: 0, dampHz: 11000, hfDecay: 0.8 },
  hall: { label: 'Concert hall', decay: 2.4, predelayMs: 22, dampHz: 6500 },
  cathedral: { label: 'Cathedral', decay: 4.5, predelayMs: 35, dampHz: 5000 },
};
const SLOTS = 3;
const fresh = () => ({ on: true, low: 0, mid: 0, midHz: 1000, high: 0, fx: Array.from({ length: SLOTS }, () => ({ type: '', mix: 0.5 })), room: '', amount: 0.3,
  az: 0, el: 0, dist: 1, width: 1 });

// the rack as a test setup's JSON (testbed.py, "testbed/1"): {on, eq, fx, room} and {azimuth, elevation, distance, width}
export function rackJson(S) {
  return { on: S.on, eq: { low_db: S.low, mid_db: S.mid, mid_hz: S.midHz, high_db: S.high },
    fx: S.fx.filter((x) => x.type).map((x) => ({ ...x })), room: S.room ? { preset: S.room, amount: S.amount } : null };
}
export const placeJson = (S) => ({ azimuth: S.az, elevation: S.el, distance: S.dist, width: S.width });
export function stateOf(rack = {}, place = {}) {
  const S = fresh(), eq = rack.eq || {};
  S.on = rack.on !== false;
  S.low = +(eq.low_db ?? 0); S.mid = +(eq.mid_db ?? 0); S.midHz = +(eq.mid_hz ?? 1000); S.high = +(eq.high_db ?? 0);
  (rack.fx || []).slice(0, SLOTS).forEach((x, i) => { S.fx[i] = { ...x, type: x.type || '', mix: x.mix ?? 0.5 }; });
  if (rack.room && ROOMS[rack.room.preset]) { S.room = rack.room.preset; S.amount = +(rack.room.amount ?? 0.3); }
  S.az = +(place.azimuth ?? 0); S.el = +(place.elevation ?? 0); S.dist = +(place.distance ?? 1); S.width = +(place.width ?? 1);
  return S;
}
// EQ -> effects -> room -> placement, from `from` to `to`, in any context (live, or offline for an export or a mix)
// a room on its own (wet only): the shared room an arrangement's groups send to, or null for an unknown preset
export function roomConvolver(ctx, preset) {
  const r = ROOMS[preset];
  if (!r) return null;
  const conv = ctx.createConvolver(); conv.buffer = makeIR(ctx, r);
  return conv;
}
export function buildChain(ctx, from, to, S, lib) {
  const nodes = [], stops = [];
  const keep = (n) => { nodes.push(n); return n; };
  if (!S.on) { from.connect(to); return { nodes, stops }; }
  const bq = (type, f, g, q) => { const b = keep(ctx.createBiquadFilter()); b.type = type; b.frequency.value = f; b.gain.value = g; if (q) b.Q.value = q; return b; };
  let at = from;
  for (const b of [bq('lowshelf', 120, S.low), bq('peaking', S.midHz, S.mid, 1), bq('highshelf', 8000, S.high)]) { at.connect(b); at = b; }
  for (const slot of S.fx) {
    if (!slot.type || !lib || !(lib.effects || {})[slot.type]) continue;
    const e = buildEffect(ctx, { ...slot }, lib);       // the slot's own parameters too (a test setup can set them)
    e.schedule(0, ctx.currentTime);
    keep(e.input); keep(e.output);
    if (e.stop) stops.push(() => e.stop());
    at.connect(e.input); at = e.output;
  }
  const r = ROOMS[S.room];
  if (r) {
    const dry = keep(ctx.createGain()), wet = keep(ctx.createGain()), conv = keep(ctx.createConvolver());
    conv.buffer = makeIR(ctx, r);
    dry.gain.value = 1 - S.amount * 0.5; wet.gain.value = S.amount;
    at.connect(dry); at.connect(conv); conv.connect(wet);
    const sum = keep(ctx.createGain()); dry.connect(sum); wet.connect(sum); at = sum;
  }
  if (S.width < 1) {                 // width: 1 as rendered, 0 mono (each side takes (1-w)/2 of the other)
    const sp = keep(ctx.createChannelSplitter(2)), mg = keep(ctx.createChannelMerger(2));
    const a = (1 + S.width) / 2, b = (1 - S.width) / 2;
    const g = (v) => { const x = keep(ctx.createGain()); x.gain.value = v; return x; };
    at.connect(sp);
    const ll = g(a), rl = g(b), rr = g(a), lr = g(b);
    sp.connect(ll, 0); sp.connect(lr, 0); sp.connect(rr, 1); sp.connect(rl, 1);
    ll.connect(mg, 0, 0); rl.connect(mg, 0, 0); rr.connect(mg, 0, 1); lr.connect(mg, 0, 1);
    at = mg;
  }
  if (S.az || S.el || S.dist !== 1) {  // placement: a head-related panner (azimuth 0 ahead, 90 right), level falling gently with distance
    const pn = keep(ctx.createPanner());
    // a full 1/d law from 1 m made a part at 12 m 22 dB quieter, so far-placed setups played near silent. Distance now mostly
    // shows in the room (the rack's room and the group send) and costs little level: 0 dB up to 2 m, about -3 dB at 5 m,
    // -6 dB at 9 m, -8 dB at 12 m, -10 dB at 16 m (inverse law, reference 2 m, rolloff 0.3)
    pn.panningModel = 'HRTF'; pn.distanceModel = 'inverse'; pn.refDistance = 2; pn.rolloffFactor = 0.3;
    const az = S.az * Math.PI / 180, el = S.el * Math.PI / 180, d = Math.max(0.3, S.dist);
    const set = (prm, v) => { if (prm) prm.value = v; };
    if (pn.positionX) { set(pn.positionX, Math.sin(az) * Math.cos(el) * d); set(pn.positionY, Math.sin(el) * d); set(pn.positionZ, -Math.cos(az) * Math.cos(el) * d); }
    else pn.setPosition(Math.sin(az) * Math.cos(el) * d, Math.sin(el) * d, -Math.cos(az) * Math.cos(el) * d);
    at.connect(pn); at = pn;
  }
  at.connect(to);
  return { nodes, stops };
}

export function testRack() {
  let S = fresh(), lib = null, built = null;
  const ready = api.fxLibrary().then((l) => { lib = l; fillFx(); rebuild(); }).catch(() => { lib = { effects: {}, common: {} }; fillFx(); });

  // ---- the audio graph: input and output stay the same nodes, so a take that is playing keeps playing through edits
  function input(ctx) {
    if (!built || built.ctx !== ctx) {
      built = { ctx, input: ctx.createGain(), output: ctx.createGain(), inner: [], stops: [] };
      built.output.connect(ctx.monitor || ctx.destination);
      rebuild();
    }
    return built.input;
  }
  // the chain from `from` to `to` in any context: the live one while a take plays, an offline one for an export
  function chain(ctx, from, to) { return buildChain(ctx, from, to, S, lib); }
  function rebuild() {
    if (!built) return;
    built.input.disconnect();
    built.inner.forEach((n) => { try { n.disconnect(); } catch { /* */ } });
    built.stops.forEach((f) => { try { f(); } catch { /* */ } });
    const c = chain(built.ctx, built.input, built.output);
    built.inner = c.nodes; built.stops = c.stops;
    note();
  }
  // a take through the rack, offline: the same sound as heard, with the room's tail added (an export "with the rack")
  async function render(buf) {
    await ready;
    const r = S.on ? ROOMS[S.room] : null;
    const tail = r ? Math.round((r.decay * 1.2 + 0.1) * buf.sampleRate) : 0;
    const oc = new OfflineAudioContext(2, buf.length + tail, buf.sampleRate);
    const src = oc.createBufferSource(); src.buffer = buf;
    const c = chain(oc, src, oc.destination);
    src.start(0);
    const out = await oc.startRendering();
    c.stops.forEach((f) => { try { f(); } catch { /* */ } });
    return out;
  }
  const active = () => S.on && (S.low || S.mid || S.high || S.room || S.fx.some((x) => x.type) || S.az || S.el || S.dist !== 1 || S.width < 1);

  // ---- the cards
  const slider = (min, max, step, get, set, fmt) => {
    const v = h('span', { class: 'sub' }, fmt(get()));
    const r = h('input', { type: 'range', min, max, step, value: get() });
    r.addEventListener('input', () => { set(+r.value); v.textContent = fmt(+r.value); rebuild(); });
    return { row: h('label', { class: 'ds-rk-row' }, r, v), r, v, fmt };
  };
  const db = (x) => `${x > 0 ? '+' : ''}${x.toFixed(1)} dB`;
  const lowS = slider(-12, 12, 0.5, () => S.low, (x) => { S.low = x; }, db);
  const midS = slider(-12, 12, 0.5, () => S.mid, (x) => { S.mid = x; }, db);
  const midF = slider(200, 6000, 50, () => S.midHz, (x) => { S.midHz = x; }, (x) => `${x >= 1000 ? (x / 1000).toFixed(2) + ' kHz' : x + ' Hz'}`);
  const highS = slider(-12, 12, 0.5, () => S.high, (x) => { S.high = x; }, db);
  const eqCard = h('div', { class: 'ds-rk-card' }, h('div', { class: 'ds-rk-h' }, 'EQ'),
    h('div', { class: 'ds-rk-lbl' }, 'Low (120 Hz)'), lowS.row,
    h('div', { class: 'ds-rk-lbl' }, 'Mid'), midS.row, midF.row,
    h('div', { class: 'ds-rk-lbl' }, 'High (8 kHz)'), highS.row);

  const fxSel = S.fx.map((slot, i) => {
    const sel = h('select', { onchange: () => { S.fx[i] = { type: sel.value, mix: S.fx[i].mix }; rebuild(); } }, h('option', { value: '' }, 'Empty'));
    const mix = slider(0, 1, 0.05, () => S.fx[i].mix, (x) => { S.fx[i].mix = x; }, (x) => `mix ${Math.round(x * 100)} %`);
    return { sel, mix, row: h('div', { class: 'ds-rk-slot' }, h('span', { class: 'ds-rk-lbl' }, `Slot ${i + 1}`), sel, mix.row) };
  });
  function fillFx() {
    const names = Object.keys((lib && lib.effects) || {}).filter((k) => k !== 'reverb' && (SUPPORT[k] === 'live' || SUPPORT[k] === 'approx')).sort();
    for (const f of fxSel) {
      const cur = f.sel.value;
      f.sel.replaceChildren(h('option', { value: '' }, 'Empty'), ...names.map((n) => h('option', { value: n }, n.replace(/_/g, ' '))));
      f.sel.value = cur;
    }
  }
  const fxCard = h('div', { class: 'ds-rk-card' }, h('div', { class: 'ds-rk-h' }, 'Effects'), ...fxSel.map((f) => f.row));

  const roomSel = h('select', { onchange: () => { S.room = roomSel.value; rebuild(); } },
    h('option', { value: '' }, 'No room'), ...Object.entries(ROOMS).map(([k, r]) => h('option', { value: k }, r.label)));
  const amt = slider(0, 1, 0.05, () => S.amount, (x) => { S.amount = x; }, (x) => `${Math.round(x * 100)} %`);
  const roomCard = h('div', { class: 'ds-rk-card' }, h('div', { class: 'ds-rk-h' }, 'Room'), roomSel, h('div', { class: 'ds-rk-lbl' }, 'Amount'), amt.row);

  const azS = slider(-180, 180, 5, () => S.az, (x) => { S.az = x; }, (x) => (x === 0 ? 'ahead' : `${Math.abs(x)}° ${x > 0 ? 'right' : 'left'}`));
  const elS = slider(-90, 90, 5, () => S.el, (x) => { S.el = x; }, (x) => (x === 0 ? 'level' : `${Math.abs(x)}° ${x > 0 ? 'up' : 'down'}`));
  const dS = slider(0.3, 20, 0.1, () => S.dist, (x) => { S.dist = x; }, (x) => `${x.toFixed(1)} m`);
  const wS = slider(0, 1, 0.05, () => S.width, (x) => { S.width = x; }, (x) => (x === 0 ? 'mono' : `${Math.round(x * 100)} %`));
  const placeCard = h('div', { class: 'ds-rk-card' }, h('div', { class: 'ds-rk-h' }, 'Placement'),
    h('div', { class: 'ds-rk-lbl' }, 'Azimuth'), azS.row, h('div', { class: 'ds-rk-lbl' }, 'Elevation'), elS.row,
    h('div', { class: 'ds-rk-lbl' }, 'Distance'), dS.row, h('div', { class: 'ds-rk-lbl' }, 'Width'), wS.row);
  // the controls shown from S (after a reset or a pasted setup)
  function sync() {
    for (const [c, v] of [[lowS, S.low], [midS, S.mid], [highS, S.high], [midF, S.midHz], [amt, S.amount], [azS, S.az], [elS, S.el], [dS, S.dist], [wS, S.width]]) {
      c.r.value = v; c.v.textContent = c.fmt(v);
    }
    fxSel.forEach((f, i) => { f.sel.value = S.fx[i].type; f.mix.r.value = S.fx[i].mix; f.mix.v.textContent = f.mix.fmt(S.fx[i].mix); });
    roomSel.value = S.room; onBox.checked = S.on; rebuild();
  }
  const onBox = h('input', { type: 'checkbox', checked: true, onchange: () => { S.on = onBox.checked; rebuild(); } });
  const status = h('span', { class: 'sub' });
  function note() {
    const n = S.fx.filter((x) => x.type).length;
    status.textContent = !S.on ? 'off: you hear the take as rendered'
      : `on: EQ${n ? `, ${n} effect${n > 1 ? 's' : ''}` : ''}${S.room ? `, ${ROOMS[S.room].label.toLowerCase()}` : ''}${S.az || S.el || S.dist !== 1 ? ', placed' : ''}`;
  }
  const reset = h('button', { onclick: () => { S = fresh(); sync(); } }, 'Reset');
  note();

  const el = h('div', { class: 'ds-rack' },
    h('div', { class: 'ds-rk-top' },
      h('span', { class: 'ds-h' }, 'Test rack'),
      h('label', { title: 'Switch it off and on while a take plays to compare' }, onBox, ' On'), status, reset),
    h('div', { class: 'sub' }, 'For listening only: nothing here is saved in the instrument. Export dry saves a take without the rack, and Export with rack saves it as you hear it. The rack plays live in your browser, so changes are heard at once while a take plays.'),
    h('div', { class: 'ds-rk-cards' }, eqCard, fxCard, roomCard, placeCard));

  return { el, input, ready, render, active, lib: () => lib,
    json: () => ({ rack: rackJson(S), place: placeJson(S) }),
    setJson: (rack, place) => { S = stateOf(rack, place); sync(); } };
}
