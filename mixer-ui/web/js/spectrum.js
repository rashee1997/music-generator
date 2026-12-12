// spectrum.js - the Spectrum tab: the live spectrum of the master (filled) and of the selected part (line), on a log
// frequency axis, with a peak-hold line that falls slowly. It reads the preview's analysers (audio.spectrum), so it
// shows what the browser plays, not the engine's render.

import { BANDS } from './mess.js';
import { h } from './strip.js';

const FMIN = 20, FMAX = 20000, DBMIN = -100, DBMAX = -10, FALL_DB_S = 12;

export function createSpectrum(el, cb) {
  const cv = h('canvas', { class: 'sp-c' });
  const who = h('span', { class: 'sub' });
  let hold = null, holdOn = true, last = 0;
  el.replaceChildren(h('div', { class: 'pr-bar' }, h('b', {}, 'Spectrum'), who,
    h('label', { class: 'sub' }, h('input', { type: 'checkbox', checked: true, onchange: (e) => { holdOn = e.target.checked; hold = null; } }), ' peak hold'),
    h('span', { class: 'grow' }), h('span', { class: 'sub' }, 'filled: master · line: the selected part')), cv);

  const fx = (f, w) => Math.log(f / FMIN) / Math.log(FMAX / FMIN) * w;
  const yy = (db, hh) => (1 - (db - DBMIN) / (DBMAX - DBMIN)) * hh;

  function curve(spec, w) {             // one value per pixel column: the loudest bin under it
    const out = new Float32Array(Math.ceil(w)).fill(DBMIN), binHz = spec.sr / spec.size;
    for (let i = 1; i < spec.db.length; i++) {
      const f = i * binHz; if (f < FMIN || f > FMAX) continue;
      const x = Math.floor(fx(f, w)); if (x >= 0 && x < out.length && spec.db[i] > out[x]) out[x] = spec.db[i];
    }
    for (let x = 1; x < out.length; x++) if (out[x] <= DBMIN + 0.01) out[x] = out[x - 1];      // fill the gaps of the low bins
    return out;
  }

  function update() {
    if (el.offsetParent === null) return;
    const k = window.devicePixelRatio || 1, w = cv.clientWidth, hh = cv.clientHeight;
    if (!w || !hh) return;
    if (cv.width !== Math.round(w * k) || cv.height !== Math.round(hh * k)) { cv.width = Math.round(w * k); cv.height = Math.round(hh * k); }
    const g = cv.getContext('2d'); g.setTransform(k, 0, 0, k, 0, 0);
    g.fillStyle = '#0b0e1a'; g.fillRect(0, 0, w, hh);
    // the bands the "Is it a mess?" lights use, named under the axis
    BANDS.forEach(([n, lo, hi], i) => {
      g.fillStyle = i % 2 ? 'rgba(255,255,255,0.02)' : 'rgba(255,255,255,0.045)'; g.fillRect(fx(lo, w), 0, fx(hi, w) - fx(lo, w), hh);
      g.fillStyle = '#5b6480'; g.font = '10px system-ui'; g.fillText(n, fx(lo, w) + 3, hh - 4);
    });
    g.fillStyle = 'rgba(255,255,255,0.12)'; g.font = '10px system-ui';
    for (const f of [50, 100, 200, 500, 1000, 2000, 5000, 10000]) { const x = fx(f, w); g.fillRect(x, 0, 1, hh - 14); g.fillStyle = '#8790a8'; g.fillText(f >= 1000 ? `${f / 1000}k` : String(f), x + 2, 11); g.fillStyle = 'rgba(255,255,255,0.12)'; }
    for (let db = -20; db > DBMIN; db -= 20) { const y = yy(db, hh); g.fillRect(0, y, w, 1); g.fillStyle = '#8790a8'; g.fillText(`${db}`, 3, y - 2); g.fillStyle = 'rgba(255,255,255,0.12)'; }
    const sel = cb.selected();
    who.textContent = sel ? `· ${sel}` : '';
    if (!cb.playing()) { last = 0; g.fillStyle = '#8790a8'; g.font = '12px system-ui'; g.fillText('Press play to see the spectrum.', w / 2 - 80, hh / 2); if (hold) drawLine(g, hold, hh, '#ffd23f', 1); return; }
    const m = cb.spectrum(null);
    if (m) {
      const c = curve(m, w);
      g.beginPath(); g.moveTo(0, hh);
      for (let x = 0; x < c.length; x++) g.lineTo(x, yy(c[x], hh));
      g.lineTo(w, hh); g.closePath();
      const grad = g.createLinearGradient(0, 0, 0, hh); grad.addColorStop(0, 'rgba(111,124,255,0.75)'); grad.addColorStop(1, 'rgba(111,124,255,0.08)');
      g.fillStyle = grad; g.fill();
      if (holdOn) {
        const now = performance.now(), dt = last ? (now - last) / 1000 : 0; last = now;
        if (!hold || hold.length !== c.length) hold = Float32Array.from(c);
        for (let x = 0; x < c.length; x++) hold[x] = Math.max(c[x], hold[x] - FALL_DB_S * dt);
        drawLine(g, hold, hh, '#ffd23f', 1);
      }
    }
    if (sel) { const s = cb.spectrum(sel); if (s) drawLine(g, curve(s, w), hh, cb.colorOf(sel), 2); }
  }
  function drawLine(g, c, hh, col, lw) {
    g.beginPath(); for (let x = 0; x < c.length; x++) { const y = yy(c[x], hh); if (x) g.lineTo(x, y); else g.moveTo(x, y); }
    g.strokeStyle = col; g.lineWidth = lw; g.stroke();
  }
  return { update };
}
