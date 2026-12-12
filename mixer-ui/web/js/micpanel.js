// micpanel.js - the simulated microphones of a modelled part (performance.mic_array, scripts/instrument_engine/mic_array.py).
// A model has no recording, so these are microphone POSITIONS the engine simulates (distance law, arrival delay, air,
// off-axis loss, proximity, one room level): always shown and saved as SIMULATED. A sampled or recorded part carries its
// own microphones and gets none; a modal/1 model's engine applies none, and the panel says so instead of offering it.
// The plan: the source at the bottom, facing up; drag a microphone to set its distance (log scale) and angle.
import { api } from './api.js';
import { h } from './strip.js';
import { knob } from './synthkit.js';

const DMIN = 0.05, DMAX = 30;
const clone = (x) => JSON.parse(JSON.stringify(x));

export function createMicPanel(cb) {
  const el = h('details', { class: 'mic', open: true });
  const st = { track: null, info: null, block: null, seg: null, src: null, busy: false, err: '', dirty: false, sel: 0 };
  const plan = h('canvas', { class: 'mic-plan', title: 'Top view: the instrument at the bottom, facing up. Drag a microphone to move it.' });
  let drag = null;

  function geom() {
    const W = plan.clientWidth, H = plan.clientHeight, cx = W / 2, cy = H - 14, R = Math.min(W / 2 - 14, H - 28);
    return { W, H, cx, cy, R };
  }
  const rOf = (d, R) => (Math.log(d / DMIN) / Math.log(DMAX / DMIN)) * R;
  const dOf = (r, R) => DMIN * Math.pow(DMAX / DMIN, Math.max(0, Math.min(1, r / R)));
  function micXY(m, g) { const r = rOf(m.distance_m, g.R), a = (m.azimuth_deg || 0) * Math.PI / 180; return [g.cx + r * Math.sin(a), g.cy - r * Math.cos(a)]; }

  function drawPlan() {
    if (!st.block) return;
    const k = devicePixelRatio || 1, W = Math.max(10, plan.clientWidth), H = Math.max(10, plan.clientHeight);
    if (plan.width !== Math.round(W * k) || plan.height !== Math.round(H * k)) { plan.width = Math.round(W * k); plan.height = Math.round(H * k); }
    const g = plan.getContext('2d'), G = geom(); g.setTransform(k, 0, 0, k, 0, 0);
    g.fillStyle = '#0d1020'; g.fillRect(0, 0, W, H);
    g.strokeStyle = '#232a44'; g.fillStyle = '#59617d'; g.font = '10px system-ui'; g.lineWidth = 1;
    for (const d of [0.1, 0.3, 1, 3, 10, 30]) {
      const r = rOf(d, G.R); g.beginPath(); g.arc(G.cx, G.cy, r, Math.PI, 2 * Math.PI); g.stroke();
      g.fillText(`${d} m`, G.cx + 3, G.cy - r - 2);
    }
    for (const a of [-90, -45, 0, 45, 90]) { const t = a * Math.PI / 180; g.beginPath(); g.moveTo(G.cx, G.cy); g.lineTo(G.cx + G.R * Math.sin(t), G.cy - G.R * Math.cos(t)); g.stroke(); }
    g.fillStyle = cb.colorOf && st.track ? cb.colorOf(st.track) : '#6f7cff';
    g.beginPath(); g.arc(G.cx, G.cy, 6, 0, 7); g.fill();
    (st.block.mics || []).forEach((m, i) => {
      const [x, y] = micXY(m, G);
      g.strokeStyle = i === st.sel ? '#fff' : '#8a93ad'; g.fillStyle = i === st.sel ? '#ffcf7a' : '#c9cfe6';
      g.beginPath(); g.arc(x, y, 6, 0, 7); g.fill(); g.stroke();
      // the capsule's pattern, pointed at the source
      const toSrc = Math.atan2(G.cy - y, G.cx - x);
      g.save(); g.translate(x, y); g.rotate(toSrc); g.strokeStyle = 'rgba(255,207,122,.45)'; g.beginPath();
      for (let t = 0; t <= 2 * Math.PI + 0.01; t += 0.1) {
        const rr = 18 * (m.capsule === 'omni' ? 1 : m.capsule === 'figure8' ? Math.abs(Math.cos(t)) : 0.5 * (1 + Math.cos(t)));
        g.lineTo(rr * Math.cos(t), rr * Math.sin(t));
      }
      g.stroke(); g.restore();
      g.fillStyle = '#e6eaf5'; g.fillText(`${m.name} ${(+m.distance_m).toFixed(2)} m`, x + 9, y - 6);
    });
  }
  plan.addEventListener('pointerdown', (e) => {
    if (!st.block) return;
    const r = plan.getBoundingClientRect(), G = geom(), x = e.clientX - r.left, y = e.clientY - r.top;
    let best = -1, bd = 14;
    st.block.mics.forEach((m, i) => { const [mx, my] = micXY(m, G), d = Math.hypot(mx - x, my - y); if (d < bd) { bd = d; best = i; } });
    if (best < 0) return;
    st.sel = best; drag = best; plan.setPointerCapture(e.pointerId); draw();
  });
  plan.addEventListener('pointermove', (e) => {
    if (drag == null) return;
    const r = plan.getBoundingClientRect(), G = geom(), x = e.clientX - r.left - G.cx, y = G.cy - (e.clientY - r.top);
    const m = st.block.mics[drag];
    m.distance_m = +dOf(Math.hypot(x, Math.max(0, y)), G.R).toFixed(2);
    m.azimuth_deg = Math.round(Math.max(-90, Math.min(90, Math.atan2(x, Math.max(0.001, y)) * 180 / Math.PI)));
    st.dirty = true; drawPlan();
  });
  plan.addEventListener('pointerup', () => { if (drag != null) { drag = null; draw(); } });

  function draw() {
    const t = st.track, i = st.info;
    if (!t) { el.replaceChildren(); return; }
    const head = h('summary', {}, 'Microphones ', h('span', { class: 'mic-sim', title: 'Positions the engine simulates for a modelled instrument: not a recording, not a measurement' }, 'SIMULATED'));
    if (!i) { el.replaceChildren(head, h('div', { class: 'fxp-hint' }, 'Reading…')); return; }
    if (!i.model || !i.supported) { el.replaceChildren(head, h('div', { class: 'fxp-hint' }, i.why || 'Not available for this part.')); el.open = false; return; }
    const b = st.block, lim = i.limits;
    const m = b.mics[st.sel] || b.mics[0];
    const setups = Object.keys(i.setups || {});
    const top = h('div', { class: 'ds-row' },
      h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: b.enabled !== false, onchange: (e) => { b.enabled = e.target.checked; st.dirty = true; draw(); } }), 'on'),
      h('label', { class: 'ds-f' }, 'Setup', h('select', { onchange: (e) => { const s = i.setups[e.target.value]; if (s) { delete b.align_to; delete b.space; delete b.room_db; Object.assign(b, clone(s)); delete b.setup; delete b.character; st.sel = 0; st.dirty = true; draw(); } } },
        h('option', { value: '' }, '— load a setup —'), ...setups.map((n) => h('option', { value: n, title: i.setups[n].character || '' }, n.replace(/_/g, ' '))))),
      h('label', { class: 'ds-f' }, 'Space', h('select', { onchange: (e) => { b.space = e.target.value; st.dirty = true; } }, ...(i.spaces || []).map((s) => h('option', { value: s, selected: (b.space || 'hall') === s }, s.replace(/_/g, ' '))))),
      h('label', { class: 'ds-f' }, 'Align to', h('select', { title: 'Nearer microphones are delayed to arrive with this one', onchange: (e) => { b.align_to = e.target.value; st.dirty = true; } },
        h('option', { value: '' }, 'none'), ...b.mics.map((x) => h('option', { value: x.name, selected: b.align_to === x.name }, x.name)))));
    const dirt = () => { st.dirty = true; const sb = el.querySelector('.mic-save'); if (sb) sb.disabled = false; };
    // a knob of the array: the limits are the engine's (mic_array LIMITS); drag, wheel once clicked, or type the value
    const kn = (label, value, lo, hi, unit, step, set, help, live) => knob({ label, value, def: value, min: lo, max: hi, unit, step, size: 38, help, log: unit === 'm',
      onInput: (v) => { set(v); if (live) drawPlan(); }, onChange: (v) => { set(v); dirt(); drawPlan(); } });
    const room = h('div', { class: 'sk-knobs mic-room' }, kn('Room level', b.room_db ?? -22, lim.room_db[0], lim.room_db[1], 'dB', 0.5, (v) => { b.room_db = v; }, 'One reverberant level for the whole array, relative to the close mic\'s direct sound'));
    const tabs = h('div', { class: 'mic-tabs' }, ...b.mics.map((x, j) => h('button', { class: j === st.sel ? 'on' : '', onclick: () => { st.sel = j; draw(); } }, x.name)),
      b.mics.length < lim.max_mics ? h('button', { title: 'Add a microphone', onclick: () => { let n = b.mics.length + 1; while (b.mics.some((x) => x.name === `mic${n}`)) n++; b.mics.push({ name: `mic${n}`, distance_m: 1.5, azimuth_deg: 0, gain_db: 0, room_gain_db: 0, capsule: 'cardioid' }); st.sel = b.mics.length - 1; st.dirty = true; draw(); } }, '+') : '');
    const one = m ? h('div', { class: 'mic-one' },
      h('div', { class: 'ds-row' },
        h('label', { class: 'ds-f' }, 'Name', h('input', { value: m.name, class: 'ds-num', onchange: (e) => { const v = e.target.value.trim(); if (v && !b.mics.some((x) => x !== m && x.name === v)) { if (b.align_to === m.name) b.align_to = v; m.name = v; st.dirty = true; } draw(); } })),
        h('label', { class: 'ds-f' }, 'Capsule', h('select', { onchange: (e) => { m.capsule = e.target.value; st.dirty = true; drawPlan(); } }, ...(i.capsules || []).map((c) => h('option', { value: c, selected: (m.capsule || 'cardioid') === c }, c)))),
        b.mics.length > 1 ? h('button', { title: 'Remove this microphone', onclick: () => { b.mics.splice(st.sel, 1); if (b.align_to === m.name) b.align_to = ''; st.sel = 0; st.dirty = true; draw(); } }, 'Remove') : ''),
      h('div', { class: 'sk-knobs' },
        kn('Distance', m.distance_m, lim.distance_m[0], lim.distance_m[1], 'm', 0, (v) => { m.distance_m = +v.toFixed(2); }, 'How far the microphone is from the instrument (distance law, arrival delay, air)', true),
        kn('Angle', m.azimuth_deg || 0, lim.azimuth_deg[0], lim.azimuth_deg[1], '°', 1, (v) => { m.azimuth_deg = Math.round(v); }, 'Where it stands around the instrument: 0 is in front', true),
        kn('Gain', m.gain_db || 0, lim.gain_db[0], lim.gain_db[1], 'dB', 0.5, (v) => { m.gain_db = v; }, 'This microphone\'s level in the array'),
        kn('Room share', m.room_gain_db || 0, lim.room_gain_db[0], lim.room_gain_db[1], 'dB', 0.5, (v) => { m.room_gain_db = v; }, 'How much of the room this microphone hears, relative to the array\'s room level'))) : '';
    const actions = h('div', { class: 'ds-row' },
      h('button', { class: st.src ? 'on' : '', onclick: () => (st.src ? stop() : hear()), title: 'The part\'s notes in the preview segment, rendered by its model through these microphones' }, st.busy ? 'rendering…' : st.src ? '■ Stop' : '▶ Hear through these mics'),
      h('button', { class: 'primary mic-save', disabled: !st.dirty, onclick: save, title: `Write performance.mic_array into ${i.file || 'the project preset'}${i.owned ? '' : ' (a project override over the shipped model)'}` }, 'Save to model'),
      h('span', { class: 'sub' }, i.model));
    el.replaceChildren(head, top, plan, tabs, one, room, actions, st.err ? h('div', { class: 'ds-p' }, st.err) : '');
    requestAnimationFrame(drawPlan);
  }

  async function hear() {
    if (!st.seg) return;
    const myTrack = st.track && st.track.name;
    st.busy = true; st.err = ''; draw();
    try {
      const wav = await api.fx.micPreview(cb.pid(), { track: myTrack, mic_array: st.block, start_s: st.seg.a, end_s: Math.min(st.seg.b, st.seg.a + 15) });
      if (!st.track || st.track.name !== myTrack) return;
      const ctx = cb.ctx();
      if (ctx.state === 'suspended') await ctx.resume();
      const buf = await ctx.decodeAudioData(wav);
      if (!st.track || st.track.name !== myTrack) return;
      stop(); cb.stopMain && cb.stopMain();
      const s = ctx.createBufferSource(); s.buffer = buf; s.connect(ctx.monitor || ctx.destination); s.start();
      s.onended = () => { if (st.src === s) { st.src = null; draw(); } };
      st.src = s;
    } catch (e) { if (st.track && st.track.name === myTrack) st.err = String(e.message || e); }
    st.busy = false; draw();
  }
  function stop() { if (st.src) { const s = st.src; st.src = null; s.onended = null; try { s.stop(); } catch { /* ended */ } } }
  async function save() {
    try {
      const r = await api.fx.micSave(cb.pid(), { track: st.track.name, mic_array: st.block });
      st.dirty = false; st.err = ''; cb.toast(`Saved the simulated microphones to ${r.file}`); draw();
    } catch (e) { st.err = String(e.message || e); draw(); }
  }

  return {
    el,
    async setTrack(t, seg) {
      st.seg = seg;
      if (!t) { st.track = null; draw(); return; }
      if (st.track && st.track.name === t.name && st.info) { draw(); return; }
      stop(); st.track = t; st.info = null; st.err = ''; st.dirty = false; st.sel = 0; draw();
      try {
        const i = await api.fx.mics(cb.pid(), t.name);
        if (!st.track || st.track.name !== t.name) return;
        st.info = i;
        st.block = clone(i.mic_array || (i.setups && i.setups.solo_stage) || { mics: [] });
        for (const k of ['character', 'provenance', 'setup', 'note']) delete st.block[k];
        if (!st.block.mics || !st.block.mics.length) st.block.mics = [{ name: 'close', distance_m: 0.35, azimuth_deg: 0, gain_db: 0, room_gain_db: 0, capsule: 'cardioid' }];
      } catch (e) { st.info = { why: String(e.message || e) }; }
      draw();
    },
    reset() { stop(); st.track = null; st.info = null; },
    stop,
  };
}
