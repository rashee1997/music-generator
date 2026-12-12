// mixerview.js - the Mixer tab: one strip per part and the master, with live meters.
//
// A strip edits what the part panel edits (Loudness = gain_db, Left/Right = spatial.azimuth, Echo = send), through the
// same undoable edit, so the mixer, the stage and the panel never disagree. Meters are post-chain: RMS as the bar, the
// sample peak as a line that holds for PEAK_HOLD_S and then falls at PEAK_FALL_DB_S, and the held peak as a number.

import { h } from './strip.js';

export const METER = { floor_db: -60, peak_hold_s: 1.5, peak_fall_db_s: 20, hot_db: -1 };

export function meterState() { return { peak: -100, held: -100, heldAt: 0, rms: -100, max: -100, last: 0 }; }

// advance a meter by one frame: m = meterState(), v = {rms, peak} in dBFS
export function stepMeter(m, v, now) {
  const dt = m.last ? Math.min(0.2, (now - m.last) / 1000) : 1 / 60;
  m.last = now;
  m.rms = v.rms > m.rms ? v.rms : m.rms + (v.rms - m.rms) * 0.25;
  if (v.peak >= m.held) { m.held = v.peak; m.heldAt = now; }
  else if (now - m.heldAt > METER.peak_hold_s * 1000) m.held = Math.max(v.peak, m.held - METER.peak_fall_db_s * dt);
  m.max = Math.max(m.max, v.peak);
  return m;
}

export function drawMeter(cv, m, vertical = true) {
  const k = window.devicePixelRatio || 1, w = cv.clientWidth, hh = cv.clientHeight;
  if (!w || !hh) return;
  if (cv.width !== Math.round(w * k) || cv.height !== Math.round(hh * k)) { cv.width = Math.round(w * k); cv.height = Math.round(hh * k); }
  const g = cv.getContext('2d'); g.setTransform(k, 0, 0, k, 0, 0);
  const L = vertical ? hh : w, f = (db) => Math.max(0, Math.min(1, (db - METER.floor_db) / -METER.floor_db));
  g.fillStyle = '#0b0e1a'; g.fillRect(0, 0, w, hh);
  const r = f(m.rms) * L, pk = f(m.held) * L;
  const grad = vertical ? g.createLinearGradient(0, hh, 0, 0) : g.createLinearGradient(0, 0, w, 0);
  grad.addColorStop(0, '#2fbf86'); grad.addColorStop(0.75, '#3ee0a1'); grad.addColorStop(0.9, '#ffd23f'); grad.addColorStop(1, '#ff6b6b');
  g.fillStyle = grad;
  if (vertical) g.fillRect(0, hh - r, w, r); else g.fillRect(0, 0, r, hh);
  g.fillStyle = m.held > METER.hot_db ? '#ff6b6b' : '#e8ecf7';
  if (vertical) g.fillRect(0, hh - pk - 1, w, 2); else g.fillRect(pk - 1, 0, 2, hh);
  if (vertical) {                                     // a tick every 6 dB
    g.fillStyle = 'rgba(255,255,255,0.18)';
    for (let db = 0; db >= METER.floor_db; db -= 6) g.fillRect(0, hh - f(db) * hh, w, 1);
  }
}

export function createMixerView(el, cb) {
  let strips = [];
  const fmtDb = (x) => (x <= -99 ? '−∞' : x.toFixed(1));

  function build() {
    const S = cb.session();
    if (!S) { el.replaceChildren(h('div', { class: 'note' }, 'Choose a project.')); return; }
    strips = S.tracks.map((t) => {
      const v = cb.valuesOf(t), m = meterState();
      const cv = h('canvas', { class: 'mx-meter' }), num = h('div', { class: 'mx-peak mono', title: 'held peak (click to reset)', onclick: () => { m.max = -100; m.held = -100; } }, '−∞');
      const fader = h('input', { type: 'range', class: 'mx-fader', min: -30, max: 12, step: 0.5, value: v.gain_db ?? 0,
        title: 'Loudness (gain_db)', oninput: (e) => { cb.edit(t, { gain_db: +e.target.value }); val.textContent = `${(+e.target.value).toFixed(1)} dB`; },
        onchange: () => cb.commit(), ondblclick: () => { fader.value = 0; val.textContent = '0.0 dB'; cb.edit(t, { gain_db: 0 }); cb.commit(); } });
      const val = h('div', { class: 'mx-val mono' }, `${(v.gain_db ?? 0).toFixed(1)} dB`);
      const az = (v.spatial || {}).azimuth ?? 0;
      const pan = h('input', { type: 'range', class: 'mx-pan', min: -180, max: 180, step: 1, value: az, disabled: !!t.motion,
        title: t.motion ? 'This part moves: edit its path in Movement' : 'Left / right (spatial.azimuth, degrees)',
        oninput: (e) => cb.edit(t, { spatial: Object.assign({}, cb.valuesOf(t).spatial, { azimuth: +e.target.value }) }),
        onchange: (e) => { cb.edit(t, { spatial: Object.assign({}, cb.valuesOf(t).spatial, { azimuth: +e.target.value }) }, { rebuild: true }); cb.commit(); } });
      const echo = h('input', { type: 'range', class: 'mx-pan', min: 0, max: 1, step: 0.01, value: v.send ?? 0, title: 'Echo (reverb send)',
        oninput: (e) => cb.edit(t, { send: +e.target.value }), onchange: () => cb.commit() });
      const sel = cb.selected() === t.name;
      const root = h('div', { class: `mx-strip ${sel ? 'sel' : ''} ${t._mute ? 'muted' : ''}`, onclick: (e) => { if (e.target === root || e.target.classList.contains('mx-name')) cb.select(t); } },
        h('div', { class: 'mx-color', style: `background:${cb.colorOf(t)}` }),
        h('div', { class: 'mx-name', title: `${t.name} · ${t.instrument}` }, t.name),
        h('div', { class: 'sub mx-role' }, t.audio ? 'recording' : t.role || ''),
        h('label', { class: 'mx-small' }, 'L·R', pan), h('label', { class: 'mx-small' }, 'Echo', echo),
        h('div', { class: 'mx-body' }, fader, cv),
        val, num,
        h('div', { class: 'mx-ms' },
          h('button', { class: t._mute ? 'on' : '', onclick: () => { cb.mute(t); build(); } }, 'M'),
          h('button', { class: t._solo ? 'on solo' : '', onclick: () => { cb.solo(t); build(); } }, 'S')));
      return { t, m, cv, num };
    });
    const mm = meterState(), mcv = h('canvas', { class: 'mx-meter wide' }), mnum = h('div', { class: 'mx-peak mono', title: 'held peak (click to reset)', onclick: () => { mm.max = -100; mm.held = -100; } }, '−∞');
    const mval = h('div', { class: 'mx-val mono' }, `${Math.round(cb.volume() * 100)}%`);
    const vol = h('input', { type: 'range', class: 'mx-fader', min: 0, max: 1.5, step: 0.01, value: cb.volume(), title: 'Preview volume (not saved)',
      oninput: (e) => { cb.setVolume(+e.target.value); mval.textContent = `${Math.round(+e.target.value * 100)}%`; } });
    strips.push({ t: null, m: mm, cv: mcv, num: mnum });
    el.replaceChildren(h('div', { class: 'mx' }, ...strips.slice(0, -1).map((s) => s.cv.closest('.mx-strip')),
      h('div', { class: 'mx-strip master' }, h('div', { class: 'mx-color', style: 'background:#fff' }), h('div', { class: 'mx-name' }, 'Master'),
        h('div', { class: 'sub mx-role' }, 'preview'), h('div', { class: 'mx-body' }, vol, mcv), mval, mnum)));
  }

  function update() {
    if (!strips.length || el.offsetParent === null) return;
    const now = performance.now();
    for (const s of strips) {
      const v = s.t ? cb.meter(s.t.name) : cb.masterMeter();
      stepMeter(s.m, v, now); drawMeter(s.cv, s.m);
      const txt = fmtDb(s.m.max);
      if (s.num.textContent !== txt) { s.num.textContent = txt; s.num.classList.toggle('hot', s.m.max > METER.hot_db); }
    }
  }
  return { build, update };
}
