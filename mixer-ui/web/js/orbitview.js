// orbitview.js - the parts as rings around the listener: one ring per part, one dot per note, the playhead as a glow that
// travels round once per turn (the whole piece, or 8 / 16 s looped). A flat 2D canvas next to the 3D stage (a tab in
// the same card): it reads the notes the player plays (audio.notesOf: the edited notes while a part is edited), the
// time the stage is drawn at, and the part's place; it never writes to the engine, a click only selects the part.
//
//   notes of a part  [start_s, dur_s, pitch, velocity, ...] sorted by start; the angle of a dot is start / turn (0 at the top, clockwise)
//   ring             parts are ordered by their distance from the listener, the nearest innermost
//   dot offset       the pitch moves a dot a little in or out of its ring (low pitch inward), as a pitch contour
const TAU = Math.PI * 2;
const TURNS = [['piece', 'Whole piece'], ['16', '16 s'], ['8', '8 s']];

export function createOrbit(el, cb) {
  const wrap = document.createElement('div'); wrap.className = 'orbit-wrap';
  const c = document.createElement('canvas'); wrap.appendChild(c);
  const bar = document.createElement('div'); bar.className = 'orbit-bar';
  const sel = document.createElement('select'); sel.className = 'orbit-turn'; sel.title = 'How long one turn of the rings is';
  for (const [v, l] of TURNS) { const o = document.createElement('option'); o.value = v; o.textContent = `1 turn = ${l}`; sel.appendChild(o); }
  const chips = document.createElement('div'); chips.className = 'orbit-chips';
  bar.append(chips, sel); wrap.appendChild(bar); el.appendChild(wrap);
  const g = c.getContext('2d'), stat = document.createElement('canvas'), sg = stat.getContext('2d');
  let tracks = [], notesOf = () => [], colorOf = () => '#7aa2ff', distOf = () => 1.5, timeOf = () => 0, durOf = () => 60, levelOf = () => -60;
  let selected = null, rings = [], sig = '', W = 0, H = 0, dpr = 1, geo = null;

  const turn = () => (sel.value === 'piece' ? Math.max(1, durOf()) : +sel.value);
  const sorted = (a) => { let ok = true; for (let i = 1; i < a.length; i++) if (a[i][0] < a[i - 1][0]) { ok = false; break; } return ok ? a : a.slice().sort((x, y) => x[0] - y[0]); };

  function layout() {
    const vis = tracks.filter((t) => !t.audio && (notesOf(t) || []).length);
    vis.sort((a, b) => distOf(a) - distOf(b));
    const R = Math.min(W, H) / 2 * 0.92, r0 = R * 0.16, gap = vis.length > 1 ? (R - r0) / (vis.length - 1) : 0;
    rings = vis.map((t, i) => {
      const notes = sorted(notesOf(t)); let lo = 127, hi = 0, maxD = 0;
      for (const n of notes) { lo = Math.min(lo, n[2]); hi = Math.max(hi, n[2]); maxD = Math.max(maxD, n[1]); }
      return { t, r: vis.length > 1 ? r0 + gap * i : (r0 + R) / 2, notes, lo, hi, maxD: Math.min(8, maxD), band: Math.min(gap * 0.32, 14 * dpr) };
    });
    geo = { cx: W / 2, cy: H / 2 - 18 * dpr, R, r0 };
  }
  const pos = (ring, n, T) => {
    const a = ((n[0] % T) / T) * TAU - Math.PI / 2, span = ring.hi - ring.lo || 1;
    const rr = ring.r + ((n[2] - ring.lo) / span - 0.5) * 2 * ring.band * 0.6;
    return [geo.cx + Math.cos(a) * rr, geo.cy + Math.sin(a) * rr, a];
  };

  function paintStatic() {
    stat.width = W; stat.height = H; sg.clearRect(0, 0, W, H);
    if (!geo) return;
    const T = turn();
    for (const ring of rings) {
      sg.strokeStyle = 'rgba(190,205,235,0.32)'; sg.lineWidth = 1 * dpr; sg.beginPath(); sg.arc(geo.cx, geo.cy, ring.r, 0, TAU); sg.stroke();
      sg.fillStyle = colorOf(ring.t); sg.globalAlpha = ring.t.name === selected ? 1 : 0.78;
      const rad = (ring.t.name === selected ? 3 : 2.2) * dpr;
      for (const n of ring.notes) { const [x, y] = pos(ring, n, T); sg.beginPath(); sg.arc(x, y, rad, 0, TAU); sg.fill(); }
      sg.globalAlpha = 1;
    }
  }

  function draw() {
    g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, W, H);
    if (!geo) return;
    g.drawImage(stat, 0, 0);
    const T = turn(), now = timeOf(), a0 = ((now % T) / T) * TAU - Math.PI / 2;
    // the listener
    const lg = g.createRadialGradient(geo.cx, geo.cy, 0, geo.cx, geo.cy, geo.r0 * 1.3); lg.addColorStop(0, 'rgba(120,170,255,0.35)'); lg.addColorStop(1, 'rgba(120,170,255,0)');
    g.fillStyle = lg; g.beginPath(); g.arc(geo.cx, geo.cy, geo.r0 * 1.3, 0, TAU); g.fill();
    g.fillStyle = '#0f1a2c'; g.strokeStyle = '#dfe9ff'; g.lineWidth = 2 * dpr; g.beginPath(); g.arc(geo.cx, geo.cy, geo.r0 * 0.42, 0, TAU); g.fill(); g.stroke();
    // the playhead: a faint spoke
    g.strokeStyle = 'rgba(160,200,255,0.35)'; g.lineWidth = 1 * dpr; g.beginPath(); g.moveTo(geo.cx, geo.cy); g.lineTo(geo.cx + Math.cos(a0) * geo.R, geo.cy + Math.sin(a0) * geo.R); g.stroke();
    g.globalCompositeOperation = 'lighter';
    for (const ring of rings) {
      const ns = ring.notes; let lo = 0, hi = ns.length;
      const from = now - ring.maxD - 0.5;
      while (lo < hi) { const m = (lo + hi) >> 1; if (ns[m][0] < from) lo = m + 1; else hi = m; }
      const col = colorOf(ring.t);
      for (let i = lo; i < ns.length && ns[i][0] <= now; i++) {
        const n = ns[i], age = now - (n[0] + n[1]);          // < 0 while it sounds, then fades for half a second
        if (age > 0.5) continue;
        const k = age <= 0 ? 1 : 1 - age / 0.5, [x, y] = pos(ring, n, T);
        const rad = (4 + 7 * (n[3] || 80) / 127) * dpr * (0.6 + 0.4 * k);
        const gr = g.createRadialGradient(x, y, 0, x, y, rad * 2.4); gr.addColorStop(0, '#fff'); gr.addColorStop(0.25, col); gr.addColorStop(1, 'rgba(0,0,0,0)');
        g.globalAlpha = 0.25 + 0.75 * k; g.fillStyle = gr; g.beginPath(); g.arc(x, y, rad * 2.4, 0, TAU); g.fill();
      }
    }
    g.globalAlpha = 1; g.globalCompositeOperation = 'source-over';
    for (const ring of rings) if (ring.t.name === selected) { g.strokeStyle = colorOf(ring.t); g.lineWidth = 2 * dpr; g.beginPath(); g.arc(geo.cx, geo.cy, ring.r, 0, TAU); g.stroke(); }
  }

  function chipsSync() {
    if (chips.dataset.key === rings.map((r) => r.t.name).join('|') + '#' + selected) return;
    chips.dataset.key = rings.map((r) => r.t.name).join('|') + '#' + selected; chips.textContent = '';
    for (const ring of rings) {
      const b = document.createElement('button'); b.className = 'orbit-chip' + (ring.t.name === selected ? ' on' : ''); b.textContent = ring.t.name;
      b.style.borderColor = colorOf(ring.t); b.onclick = () => cb.onSelect && cb.onSelect(ring.t);
      chips.appendChild(b);
    }
  }

  function check() {
    const s = tracks.map((t) => { const n = notesOf(t); return `${t.name}:${n ? n.length : 0}:${n && n[0] ? n[0][0] + '/' + n[0][2] : ''}`; }).join(',') + `|${turn()}|${W}x${H}|${selected}`;
    if (s === sig) return false;
    sig = s; layout(); paintStatic(); chipsSync(); return true;
  }
  function resize() {
    dpr = window.devicePixelRatio || 1; W = Math.max(1, wrap.clientWidth * dpr); H = Math.max(1, (wrap.clientHeight - bar.offsetHeight) * dpr);
    c.width = W; c.height = H; c.style.width = '100%'; c.style.height = H / dpr + 'px'; sig = '';
  }
  new ResizeObserver(resize).observe(wrap); sel.addEventListener('change', () => { sig = ''; });
  c.addEventListener('pointerdown', (ev) => {
    if (!geo) return;
    const r = c.getBoundingClientRect(), x = (ev.clientX - r.left) * dpr, y = (ev.clientY - r.top) * dpr, d = Math.hypot(x - geo.cx, y - geo.cy);
    let best = null, bd = 1e9;
    for (const ring of rings) { const e = Math.abs(ring.r - d); if (e < bd) { bd = e; best = ring; } }
    if (best && bd < Math.max(10 * dpr, (geo.R - geo.r0) / Math.max(1, rings.length) / 2)) cb.onSelect && cb.onSelect(best.t); else cb.onSelect && cb.onSelect(null);
  });
  (function loop() { if (wrap.offsetParent !== null && wrap.clientWidth) { check(); draw(); } requestAnimationFrame(loop); })();
  return {
    setData: (tr, acc = {}) => { tracks = tr; notesOf = acc.notesOf || notesOf; colorOf = acc.colorOf || colorOf; distOf = acc.distOf || distOf; timeOf = acc.timeOf || timeOf; durOf = acc.durOf || durOf; sig = ''; },
    setSelected: (n) => { selected = n; },
    resize,
  };
}
