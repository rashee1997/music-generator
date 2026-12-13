// soundfield.js - where a delivered AmbiX field puts its sound: the band maps of scripts/spatial_map.py drawn as
// azimuth / elevation images (+90, the right, on the right; up at the top), with the strongest peaks and each part's
// placed direction, and the placed-versus-heard table. The analysis runs on the server (POST .../spatial/map, cached
// per file); this only draws it.
import { api } from './api.js';
import { h } from './strip.js';

// dark -> purple -> orange -> pale yellow, for -30 .. 0 dB below the band's own maximum
const STOPS = [[0, [8, 6, 20]], [0.35, [90, 24, 110]], [0.7, [230, 95, 50]], [1, [252, 240, 170]]];
function ramp(t) {
  t = Math.max(0, Math.min(1, t));
  for (let i = 1; i < STOPS.length; i++) {
    const [t1, c1] = STOPS[i], [t0, c0] = STOPS[i - 1];
    if (t <= t1) { const f = (t - t0) / (t1 - t0); return c0.map((v, k) => Math.round(v + (c1[k] - v) * f)); }
  }
  return STOPS[STOPS.length - 1][1];
}

const FLOOR_DB = 30;
const fmt = (d) => `${d > 0 ? '+' : ''}${Math.round(d)}°`;

// The image of one band: maps_db[band] is [elevation][azimuth] on the result's grid.
export function drawBand(canvas, doc, band, placed = []) {
  const az = doc.grid.azimuths, el = doc.grid.elevations, img = doc.maps_db[band];
  const W = canvas.width, H = canvas.height, g = canvas.getContext('2d');
  const cw = W / az.length, ch = H / el.length;
  for (let r = 0; r < el.length; r++) {
    for (let c = 0; c < az.length; c++) {
      const [R, G, B] = ramp(1 + img[r][c] / FLOOR_DB);
      g.fillStyle = `rgb(${R},${G},${B})`;
      g.fillRect(c * cw, H - (r + 1) * ch, Math.ceil(cw), Math.ceil(ch));
    }
  }
  const x = (a) => ((a - az[0]) / (az[az.length - 1] - az[0])) * W;
  const y = (e) => H - ((e - el[0]) / (el[el.length - 1] - el[0])) * H;
  g.strokeStyle = 'rgba(255,255,255,.25)'; g.lineWidth = 1;
  for (const a of [-90, 0, 90]) { g.beginPath(); g.moveTo(x(a), 0); g.lineTo(x(a), H); g.stroke(); }
  g.beginPath(); g.moveTo(0, y(0)); g.lineTo(W, y(0)); g.stroke();
  g.font = '10px sans-serif'; g.fillStyle = 'rgba(255,255,255,.7)';
  g.fillText('left', 4, 12); g.fillText('right', W - 28, 12); g.fillText('front', x(0) + 3, 12);
  g.strokeStyle = '#fff'; g.lineWidth = 1.5;
  for (const p of doc.bands[band].peaks || []) { g.beginPath(); g.arc(x(p.azimuth), y(p.elevation), 5, 0, 2 * Math.PI); g.stroke(); }
  g.strokeStyle = '#5ee0ff'; g.fillStyle = '#5ee0ff';
  for (const [a, e, label] of placed) {
    const px = x(a), py = y(e);
    g.beginPath(); g.moveTo(px - 4, py); g.lineTo(px + 4, py); g.moveTo(px, py - 4); g.lineTo(px, py + 4); g.stroke();
    g.fillText(label, Math.min(px + 5, W - 60), Math.max(py - 4, 10));
  }
}

// The card in Project, Delivery & space. `placements()` gives [[azimuth, elevation, part], ...] from the session.
export function soundFieldPanel(pid, placements) {
  const root = h('div', { class: 'sf' });
  let doc = null, band = 0, file = null;
  const canvas = h('canvas', { width: 540, height: 270, class: 'sf-map' });
  const pick = h('select', { title: 'The ambisonic deliverable to look at (out/)' });
  const bands = h('div', { class: 'sf-bands' });
  const info = h('div', { class: 'note' }, 'Maps an AmbiX deliverable in out/: where each band\'s sound arrives from. Render with the "ambix" deliverable first.');
  const table = h('div', { class: 'sf-table' });
  const run = h('button', { class: 'ds-x' }, 'Map the field');

  function show() {
    if (!doc) return;
    pick.replaceChildren(...doc.files.map((f) => h('option', { value: f.file, selected: f.file === doc.file }, `${f.file} (${f.channels} ch, ${f.seconds} s)`)));
    bands.replaceChildren(...doc.bands.map((b, i) => {
      const btn = h('button', { class: `ds-x${i === band ? ' on' : ''}`, title: `direction ${fmt(b.direction.azimuth)} ${fmt(b.direction.elevation)}, diffuseness ${b.diffuseness}` },
        `${b.band_hz[0]}–${b.band_hz[1]} Hz`);
      btn.addEventListener('click', () => { band = i; show(); });
      return btn;
    }));
    const b = doc.bands[band];
    drawBand(canvas, doc, band, placements());
    info.textContent = `Order ${doc.order}${doc.rust ? '' : ' (numpy: the Rust engine is not built)'}. This band arrives mostly from ${fmt(b.direction.azimuth)} `
      + `azimuth, ${fmt(b.direction.elevation)} elevation, diffuseness ${b.diffuseness} (0 = one direction, 1 = all around). `
      + 'Circles: the strongest peaks. Crosses: where the parts are placed.';
    const rows = doc.placed_vs_heard || [];
    table.replaceChildren(rows.length ? h('table', { class: 'sf-pvh' },
      h('tr', {}, h('th', {}, 'Part'), h('th', {}, 'Placed'), h('th', {}, 'Nearest peak'), h('th', {}, 'Off by')),
      ...rows.map((r) => h('tr', { class: r.error_deg != null && r.error_deg > 20 ? 'warn' : '' }, h('td', {}, r.label),
        h('td', {}, `${fmt(r.placed.azimuth)} ${fmt(r.placed.elevation)}`),
        h('td', {}, r.heard ? `${fmt(r.heard.azimuth)} ${fmt(r.heard.elevation)} (${r.heard.band_hz[0]}–${r.heard.band_hz[1]} Hz)` : 'not heard'),
        h('td', {}, r.error_deg != null ? `${Math.round(r.error_deg)}°` : '–')))) : '');
  }

  async function load() {
    run.disabled = true; run.textContent = 'Mapping…';
    try {
      doc = await api.spatialMap(pid, { file: file || undefined, expect: placements() });
      file = doc.file; band = Math.min(band, doc.bands.length - 1); show();
    } catch (e) { info.textContent = e.message; } finally { run.disabled = false; run.textContent = 'Map the field'; }
  }
  run.addEventListener('click', load);
  pick.addEventListener('change', () => { file = pick.value; load(); });
  root.append(h('div', { class: 'sf-head' }, run, pick), bands, canvas, info, table);
  return root;
}
