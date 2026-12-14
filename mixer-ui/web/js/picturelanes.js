// picturelanes.js - the Picture tab of the bottom panel: the film's own lanes under the timeline, on the timeline's
// time axis (the timeline tells us its view with onView), and the cut review.
//   timecode ruler · filmstrip · cuts (candidates by scdet score; accepted ones solid) · scenes and no-music windows ·
//   motion · speech with the guide sound's level · hits with their class window (picture-locked: they move with the
//   picture offset, never with the music)
// The cut review works on a copy of the candidate list: a sensitivity slider (the scdet score a candidate needs), keep
// or drop, a one-frame nudge, a cut added at the playhead, before/after stills of the selected cut, then Save, which
// writes the spotting cut list (POST picture/cuts). Nothing here edits the picture.
// The hit review does the same for the hits: drag a hit's diamond (its placement, kept inside its class window), switch
// its class (dead on / reaction), drop it, add one at the playhead, then Save, which writes them into the cue sheet as
// the cue's own spotted hits (POST picture/hits); the next analysis places exactly those. "Picture's hits" gives the
// choice back to the analysis.
import { h } from './strip.js';
import { frameAt, framesToTc } from './timecode.js';

const ROWS = [['tc', 'Timecode', 16], ['strip', 'Filmstrip', 38], ['cuts', 'Cuts', 18], ['scenes', 'Scenes', 14],
  ['motion', 'Motion', 26], ['speech', 'Speech', 26], ['hits', 'Hits', 22]];
const CLASS_COLOR = { dead_on: '#ffd34d', reaction: '#6fd3ff' };

export function createPictureLanes(host, api, cb) {
  let pic = null, pid = null, fps = 25, view = { t0: 0, t1: 60 }, gut = 140, sel = -1, items = [], thr = 0, dirty = false;
  let hits = [], hsel = -1, hdirty = false, drag = null;
  const stripImg = new Image();
  const cv = h('canvas', { class: 'pl-c' });
  const gutEl = h('div', { class: 'pl-gut' }, ...ROWS.map(([, label, hh]) => h('div', { style: `height:${hh}px` }, label)));
  const slider = h('input', { type: 'range', min: 0, max: 100, step: 0.5, value: 0, title: 'Sensitivity: the scdet score a candidate needs to count as a cut (higher = fewer cuts)',
    oninput: () => { thr = Number(slider.value); dirty = true; tools(); draw(); } });
  const count = h('span', { class: 'sub mono' });
  const before = h('img', { class: 'pl-still', alt: 'frame before the cut' }), after = h('img', { class: 'pl-still', alt: 'frame after the cut' });
  const btn = (txt, title, fn) => h('button', { class: 'pill', title, onclick: fn }, txt);
  const keepBtn = btn('Drop', 'Keep or drop the selected cut', () => { const c = items[sel]; if (c) { c.keep = !c.keep; dirty = true; tools(); draw(); } });
  const saveBtn = btn('Save cut list', 'Write the kept cuts to the spotting cut list (spotting/cutlist.json)', save);
  const bar = h('div', { class: 'pl-tools' },
    h('b', {}, 'Cut review'), count,
    h('label', { class: 'sub', title: slider.title }, 'score ≥ ', slider),
    btn('◀', 'Previous cut', () => go(-1)), btn('▶', 'Next cut', () => go(1)),
    btn('−1f', 'Move the selected cut one frame earlier', () => nudge(-1)), btn('+1f', 'Move the selected cut one frame later', () => nudge(1)),
    keepBtn, btn('＋ Cut here', 'Add a cut at the playhead', addHere), saveBtn,
    h('span', { class: 'grow' }), before, after);
  const hcount = h('span', { class: 'sub mono' });
  const clsBtn = btn('Reaction', 'Switch the selected hit between dead on (on the frame) and reaction (after the audience\'s reaction time)', () => {
    const x = hits[hsel]; if (!x) return;
    x.cls = x.cls === 'reaction' ? 'dead_on' : 'reaction'; x.offset = classes()[x.cls]?.after_s ?? 0; hdirty = true; htools(); draw();
  });
  const hdropBtn = btn('Drop hit', 'Take the selected hit out', () => { if (hits[hsel]) { hits.splice(hsel, 1); hsel = -1; hdirty = true; htools(); draw(); } });
  const hsaveBtn = btn('Save hits', 'Write these hits into the cue sheet: the next analysis places exactly these', saveHits);
  const fitBtn = btn('Fit bar', 'Move the nearest bar line onto the selected hit: the tempo from the bar before the previous hit changes to land it (staged; Save writes it)', fitBar);
  const hresetBtn = btn('Picture\'s hits', 'Forget the spotted hits: the analysis places them from the cuts and the motion again', resetHits);
  const hbar = h('div', { class: 'pl-tools' }, h('b', {}, 'Hits'), hcount,
    btn('＋ Hit here', 'A dead-on hit at the playhead', () => {
      const t = frameAt(cb.time() - off(), fps) / fps; if (t < 0) return;
      hits.push({ event_t: t, offset: 0, cls: 'dead_on', kind: 'cut' }); hsel = hits.length - 1; hdirty = true; htools(); draw();
    }), clsBtn, hdropBtn, fitBtn, hsaveBtn, hresetBtn);
  const empty = h('div', { class: 'note' }, 'Open a film cue that has been scored against its picture.');
  const ph = h('div', { class: 'pl-ph' });
  const body = h('div', { class: 'pl-body' }, gutEl, cv, ph);
  host.replaceChildren(bar, hbar, empty, body);

  const off = () => cb.offset();
  const visible = () => items.map((c, i) => [c, i]).filter(([c]) => c.score >= thr).sort((a, b) => a[0].t - b[0].t);
  const kept = () => visible().filter(([c]) => c.keep).map(([c]) => c.t);

  function setPicture(p, id) {
    pic = p; pid = id; fps = (p && p.source && p.source.fps) || 25; sel = -1; dirty = false;
    const cand = (p && p.cuts) || [];
    thr = p && p.accepted && p.accepted.threshold != null ? p.accepted.threshold : (p && p.scdet_threshold) || 0;
    const minScore = Math.min(thr, ...cand.map((c) => c.score));
    slider.min = Math.floor(Number.isFinite(minScore) ? minScore : 0); slider.value = thr;
    items = cand.map((c) => ({ t: c.t, score: c.score, keep: true }));
    if (p && p.accepted) {                                  // the saved review: kept, dropped and nudged cuts come back
      const acc = p.accepted.cuts.slice(), near = (a, b) => Math.abs(a - b) < 3.5 / fps;
      for (const c of items) { const j = acc.findIndex((a) => near(a, c.t)); c.keep = j >= 0; if (j >= 0) c.t = acc.splice(j, 1)[0]; }
      for (const a of acc) items.push({ t: a, score: Infinity, keep: true, manual: true });
    }
    if (p && p.prepared && p.prepared.filmstrip && id) stripImg.src = api.url(`/api/project/${id}/picture/filmstrip.jpg?v=${Date.now()}`);
    hits = ((p && p.hits) || []).map((x) => ({ event_t: x.event_t, offset: x.t - x.event_t, cls: x.cls || 'dead_on', kind: x.kind || 'cut' }));
    hsel = -1; hdirty = false;
    const has = !!(p && p.source);
    empty.hidden = has; body.hidden = !has; bar.hidden = !has; hbar.hidden = !has;
    tools(); htools(); draw();
  }
  function tools() {
    const vis = visible(), k = vis.filter(([c]) => c.keep).length;
    count.textContent = `${k} kept of ${vis.length}${dirty ? ' · not saved' : ''}`;
    saveBtn.disabled = !dirty; keepBtn.textContent = items[sel] && !items[sel].keep ? 'Keep' : 'Drop';
    const c = items[sel];
    before.hidden = after.hidden = !c || !pid;
    if (c && pid) {
      const n = frameAt(c.t, fps);
      before.src = api.url(`/api/project/${pid}/picture/frame?n=${Math.max(0, n - 1)}`); after.src = api.url(`/api/project/${pid}/picture/frame?n=${n}`);
      before.title = `last frame before the cut (${framesToTc(n - 1 + (pic.timecode?.start_frame || 0), fps, !!pic.timecode?.drop_frame)})`;
      after.title = `first frame of the new shot (${framesToTc(n + (pic.timecode?.start_frame || 0), fps, !!pic.timecode?.drop_frame)})`;
    }
  }
  const classes = () => (pic && pic.hit_classes) || {};
  // a placement stays inside its class's window (seconds after the picture moment)
  function clampOffset(x, o) { const w = classes()[x.cls]?.window_s; return w ? Math.max(w[0], Math.min(w[1], o)) : o; }
  function htools() {
    hcount.textContent = `${hits.length}${pic && pic.hits_spotted ? ' spotted' : ' from the picture'}${hdirty ? ' · not saved' : ''}`;
    const x = hits[hsel];
    clsBtn.disabled = hdropBtn.disabled = !x;
    fitBtn.disabled = !x || !cb.fitBar; fitBtn.hidden = !cb.fitBar; clsBtn.textContent = x && x.cls === 'reaction' ? 'Dead on' : 'Reaction';
    hsaveBtn.disabled = !hdirty; hresetBtn.hidden = !(pic && pic.hits_spotted);
  }
  // a bar line onto the selected hit, where it is placed (the moment plus its class's offset), in timeline time;
  // the previous hit's bar stays put, so hits fitted left to right keep their bars
  async function fitBar() {
    const x = hits[hsel];
    if (!x || !cb.fitBar) return null;
    const at = x.event_t + x.offset, prev = hits.map((q) => q.event_t + q.offset).filter((p) => p < at - 1e-3).sort((a, b) => a - b).pop();
    fitBtn.disabled = true;
    try { return await cb.fitBar(at + off(), prev != null ? prev + off() : null); } catch (e) { cb.toast && cb.toast(e.message, true); return null; } finally { htools(); }
  }
  async function saveHits() {
    try {
      const body = hits.map((x) => ({ t: +x.event_t.toFixed(4), class: x.cls, offset_s: +x.offset.toFixed(4), kind: x.kind }));
      const r = await api.savePictureHits(pid, body);
      hdirty = false; if (pic) pic.hits_spotted = true; htools();
      cb.toast && cb.toast(`${r.hits} hits saved in the cue sheet: analyse the picture again to place them in the score`);
    } catch (e) { cb.toast && cb.toast(e.message, true); }
  }
  async function resetHits() {
    try { await api.savePictureHits(pid, null); cb.toast && cb.toast('The picture places the hits again: analyse the picture to see them'); if (pic) pic.hits_spotted = false; hdirty = false; htools(); }
    catch (e) { cb.toast && cb.toast(e.message, true); }
  }
  function select(i) { sel = i; tools(); draw(); if (items[i]) cb.seek(items[i].t + 0.5 / fps + off()); }
  function go(d) {
    const vis = visible(); if (!vis.length) return;
    const now = cb.time() - off(), at = vis.findIndex(([, i]) => i === sel);
    let j = at >= 0 ? at + d : (d > 0 ? vis.findIndex(([c]) => c.t > now + 0.5 / fps) : vis.map(([c]) => c.t < now - 0.5 / fps).lastIndexOf(true));
    j = Math.max(0, Math.min(vis.length - 1, j < 0 ? (d > 0 ? vis.length - 1 : 0) : j));
    select(vis[j][1]);
  }
  function nudge(n) { const c = items[sel]; if (!c) return; c.t = Math.max(0, (frameAt(c.t, fps) + n) / fps); dirty = true; select(sel); }
  function addHere() {
    const t = frameAt(cb.time() - off(), fps) / fps;
    if (t < 0) return;
    items.push({ t, score: Infinity, keep: true, manual: true }); dirty = true; select(items.length - 1);
  }
  async function save() {
    try {
      const r = await api.savePictureCuts(pid, { cuts: kept(), threshold: thr });
      dirty = false; tools(); cb.toast && cb.toast(`Cut list saved: ${r.cuts} cuts in ${r.path}`);
      if (pic) pic.accepted = { cuts: kept(), threshold: thr };
      cb.onCuts && cb.onCuts();
    } catch (e) { cb.toast && cb.toast(e.message, true); }
  }

  // ------------------------------------------------------------------ drawing, on the timeline's axis
  function onView(v, g) { view = { t0: v.t0, t1: v.t1 }; gut = g; draw(); }
  function draw() {
    if (!pic || !pic.source || body.hidden) return;
    gutEl.style.width = `${gut}px`;
    const w = Math.max(50, body.clientWidth - gut), hh = ROWS.reduce((s, r) => s + r[2], 0), k = window.devicePixelRatio || 1;
    cv.width = Math.round(w * k); cv.height = Math.round(hh * k); cv.style.width = `${w}px`; cv.style.height = `${hh}px`;
    const g = cv.getContext('2d'); g.setTransform(k, 0, 0, k, 0, 0); g.clearRect(0, 0, w, hh);
    const o = off(), span = Math.max(1e-6, view.t1 - view.t0);
    const X = (pt) => (pt + o - view.t0) / span * w;          // picture time -> x
    const css = getComputedStyle(host), line = css.getPropertyValue('--line') || '#333', sub = css.getPropertyValue('--sub') || '#999';
    let y = 0;
    for (const [id, , rh] of ROWS) {
      g.save(); g.beginPath(); g.rect(0, y, w, rh); g.clip();
      LANE[id](g, y, rh, w, X, { sub, o });
      g.restore();
      g.fillStyle = line; g.fillRect(0, y + rh - 1, w, 1); y += rh;
    }
    setTime(cb.time());
  }
  // per frame: only the playhead moves (a div over the canvas, as on the timeline)
  function setTime(t) {
    if (body.hidden) return;
    const x = (t - view.t0) / Math.max(1e-6, view.t1 - view.t0) * Math.max(50, body.clientWidth - gut);
    ph.style.display = x >= 0 && x <= body.clientWidth - gut ? 'block' : 'none'; ph.style.left = `${gut + x}px`;
  }
  const LANE = {
    tc(g, y, rh, w, X, s) {
      const dur = pic.source.duration_s, px = w / Math.max(1e-6, view.t1 - view.t0);
      const steps = [1 / fps, 5 / fps, 0.5, 1, 2, 5, 10, 30, 60, 300], stepS = steps.find((d) => d * px >= 90) || 600;
      g.font = '10px ui-monospace, monospace'; g.fillStyle = s.sub;
      for (let t = Math.max(0, Math.floor((view.t0 - s.o) / stepS) * stepS); t <= Math.min(dur, view.t1 - s.o); t += stepS) {
        const x = X(t); g.fillRect(x, y + rh - 5, 1, 5);
        g.fillText(framesToTc(frameAt(t, fps) + (pic.timecode?.start_frame || 0), fps, !!pic.timecode?.drop_frame), x + 3, y + 11);
      }
    },
    strip(g, y, rh, w, X) {
      const idx = pic.prepared && pic.prepared.filmstrip;
      if (!idx || !stripImg.complete || !stripImg.naturalWidth) return;
      const tw = idx.tile_w, th = stripImg.naturalHeight, dw = Math.max(8, rh * tw / th);
      for (let x = Math.max(0, X(0)); x < Math.min(w, X(pic.source.duration_s)); x += dw) {
        const t = (x - X(0)) / (X(1) - X(0)), i = Math.min(idx.count - 1, Math.floor(t / idx.step_s));
        g.drawImage(stripImg, i * tw, 0, tw, th, x, y, dw, rh - 1);
      }
    },
    cuts(g, y, rh) {
      visible().forEach(([c, i]) => {
        const x = X0(c.t); g.globalAlpha = c.keep ? 1 : 0.35;
        g.fillStyle = i === sel ? '#ff5a5a' : c.manual ? '#9be27a' : '#e8e8e8';
        g.fillRect(x - (i === sel ? 1 : 0.5), y + 2, i === sel ? 3 : 1.5, rh - 4);
      });
      g.globalAlpha = 1;
    },
    scenes(g, y, rh, w, X) {
      for (const [a, b] of pic.silence_windows || []) { g.fillStyle = 'rgba(255,90,90,.25)'; g.fillRect(X(a), y, X(b) - X(a), rh); }
      (pic.scenes || []).forEach((sc, i) => { g.fillStyle = i % 2 ? 'rgba(130,160,255,.35)' : 'rgba(130,160,255,.18)'; g.fillRect(X(sc.start_s), y + 2, X(sc.end_s) - X(sc.start_s), rh - 4); });
    },
    motion(g, y, rh, w, X) {
      const m = pic.motion || {}, c = m.curve || [];
      if (!c.length || !m.fps) return;
      const top = Math.max(...c) || 1; g.strokeStyle = '#c792ea'; g.beginPath();
      c.forEach((v, i) => { const x = X(i / m.fps), yy = y + rh - 2 - v / top * (rh - 4); i ? g.lineTo(x, yy) : g.moveTo(x, yy); });
      g.stroke();
    },
    speech(g, y, rh, w, X) {
      g.fillStyle = 'rgba(120,220,160,.3)';
      for (const [a, b] of pic.speech || []) g.fillRect(X(a), y, X(b) - X(a), rh);
      const env = pic.prepared && pic.prepared.guide;
      if (!env || !env.db) return;
      g.strokeStyle = '#78dca0'; g.beginPath();
      env.db.forEach((d, i) => { const x = X(i * env.hop_s), yy = y + rh - 1 - Math.max(0, (d + 60) / 60) * (rh - 2); i ? g.lineTo(x, yy) : g.moveTo(x, yy); });
      g.stroke();
    },
    hits(g, y, rh, w, X) {
      hits.forEach((e, i) => {
        const win = classes()[e.cls]?.window_s;
        const x = { event_t: e.event_t, t: e.event_t + e.offset, cls: e.cls, window_s: win };
        const col = i === hsel ? '#ffffff' : (CLASS_COLOR[x.cls] || '#ffd34d'), ev = X(x.event_t);
        if (x.window_s) { g.fillStyle = col; g.globalAlpha = 0.18; g.fillRect(X(x.event_t + x.window_s[0]), y + 2, X(x.event_t + x.window_s[1]) - X(x.event_t + x.window_s[0]), rh - 4); }
        const late = x.window_s && (x.t - x.event_t < x.window_s[0] || x.t - x.event_t > x.window_s[1]);
        g.globalAlpha = 1; g.fillStyle = col; g.fillRect(ev - 0.5, y + 2, 1, rh - 4);   // the picture moment
        g.fillStyle = late ? '#ff5a5a' : col; const hx = X(x.t);                         // where the hit was placed
        g.beginPath(); g.moveTo(hx, y + 4); g.lineTo(hx + 5, y + rh / 2); g.lineTo(hx, y + rh - 4); g.lineTo(hx - 5, y + rh / 2); g.fill();
      });
      g.globalAlpha = 1;
    },
  };
  const X0 = (pt) => (pt + off() - view.t0) / Math.max(1e-6, view.t1 - view.t0) * Math.max(50, body.clientWidth - gut);
  stripImg.onload = () => draw();

  // a click on a lane seeks there; on the cut lane it selects the nearest cut
  cv.addEventListener('pointerdown', (e) => {
    const r = cv.getBoundingClientRect(), t = view.t0 + (e.clientX - r.left) / r.width * (view.t1 - view.t0);
    const lane = laneAt(e.clientY - r.top);
    if (lane === 'hits') {                // pick the nearest hit's diamond and drag its placement
      const px = e.clientX - r.left;
      const near = hits.map((x, i) => [Math.abs(X0(x.event_t + x.offset) - px), i]).sort((a, b) => a[0] - b[0])[0];
      if (near && near[0] < 8) {
        hsel = near[1]; htools(); draw();
        drag = { i: hsel, x0: px, o0: hits[hsel].offset };
        cv.setPointerCapture(e.pointerId);
        return;
      }
    }
    if (lane === 'cuts') {
      const near = visible().map(([c, i]) => [Math.abs(X0(c.t) - (e.clientX - r.left)), i]).sort((a, b) => a[0] - b[0])[0];
      if (near && near[0] < 8) return select(near[1]);
    }
    cb.seek(Math.max(0, t));
  });
  cv.addEventListener('pointermove', (e) => {
    if (!drag) return;
    const r = cv.getBoundingClientRect(), x = hits[drag.i];
    const dt = (e.clientX - r.left - drag.x0) / r.width * (view.t1 - view.t0);
    x.offset = clampOffset(x, Math.round((drag.o0 + dt) * fps * 4) / (fps * 4));     // quarter frames
    hdirty = true; htools(); draw();
  });
  cv.addEventListener('pointerup', () => { drag = null; });
  const laneAt = (yy) => { let y = 0; for (const [id, , rh] of ROWS) { if (yy < y + rh) return id; y += rh; } return null; };
  window.addEventListener('resize', () => draw());

  return {
    setPicture, onView, draw, setTime, cuts: () => kept(),
    // for the control API: the hits as placed (picture seconds), and a hit picked by its number
    hits: () => hits.map((x, i) => ({ n: i + 1, t: +(x.event_t + x.offset).toFixed(4), event_t: +x.event_t.toFixed(4), class: x.cls, kind: x.kind })),
    selectHit: (n) => { if (!hits[n - 1]) throw new Error(`no hit ${n}: there are ${hits.length}`); hsel = n - 1; htools(); draw(); return hits[hsel]; },
    fitBar,
  };
}
