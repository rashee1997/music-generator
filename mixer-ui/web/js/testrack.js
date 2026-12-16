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
const fresh = () => ({ on: true, low: 0, mid: 0, midHz: 1000, high: 0, fx: Array.from({ length: SLOTS }, () => ({ type: '', mix: 0.5 })), room: '', amount: 0.3 });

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
  function chain(ctx, from, to) {
    const nodes = [], stops = [];
    const keep = (n) => { nodes.push(n); return n; };
    if (!S.on) { from.connect(to); return { nodes, stops }; }
    const bq = (type, f, g, q) => { const b = keep(ctx.createBiquadFilter()); b.type = type; b.frequency.value = f; b.gain.value = g; if (q) b.Q.value = q; return b; };
    let at = from;
    for (const b of [bq('lowshelf', 120, S.low), bq('peaking', S.midHz, S.mid, 1), bq('highshelf', 8000, S.high)]) { at.connect(b); at = b; }
    for (const slot of S.fx) {
      if (!slot.type || !lib) continue;
      const e = buildEffect(ctx, { type: slot.type, mix: slot.mix }, lib);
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
    at.connect(to);
    return { nodes, stops };
  }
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
  const active = () => S.on && (S.low || S.mid || S.high || S.room || S.fx.some((x) => x.type));

  // ---- the cards
  const slider = (min, max, step, get, set, fmt) => {
    const v = h('span', { class: 'sub' }, fmt(get()));
    const r = h('input', { type: 'range', min, max, step, value: get() });
    r.addEventListener('input', () => { set(+r.value); v.textContent = fmt(+r.value); rebuild(); });
    return { row: h('label', { class: 'ds-rk-row' }, r, v), r, v };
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
    const sel = h('select', { onchange: () => { S.fx[i].type = sel.value; rebuild(); } }, h('option', { value: '' }, 'Empty'));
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

  const onBox = h('input', { type: 'checkbox', checked: true, onchange: () => { S.on = onBox.checked; rebuild(); } });
  const status = h('span', { class: 'sub' });
  function note() {
    const n = S.fx.filter((x) => x.type).length;
    status.textContent = !S.on ? 'off: you hear the take as rendered'
      : `on: EQ${n ? `, ${n} effect${n > 1 ? 's' : ''}` : ''}${S.room ? `, ${ROOMS[S.room].label.toLowerCase()}` : ''}`;
  }
  const reset = h('button', { onclick: () => {
    S = fresh();
    for (const [s, v] of [[lowS, 0], [midS, 0], [highS, 0], [midF, 1000], [amt, 0.3]]) { s.r.value = v; s.r.dispatchEvent(new Event('input')); }
    fxSel.forEach((f) => { f.sel.value = ''; f.mix.r.value = 0.5; f.mix.r.dispatchEvent(new Event('input')); });
    roomSel.value = ''; onBox.checked = true; rebuild();
  } }, 'Reset');
  note();

  const el = h('div', { class: 'ds-rack' },
    h('div', { class: 'ds-rk-top' },
      h('span', { class: 'ds-h' }, 'Test rack'),
      h('label', { title: 'Switch it off and on while a take plays to compare' }, onBox, ' On'), status, reset),
    h('div', { class: 'sub' }, 'For listening only: nothing here is saved in the instrument. Export dry saves a take without the rack, and Export with rack saves it as you hear it. The rack plays live in your browser, so changes are heard at once while a take plays.'),
    h('div', { class: 'ds-rk-cards' }, eqCard, fxCard, roomCard));

  return { el, input, ready, render, active };
}
