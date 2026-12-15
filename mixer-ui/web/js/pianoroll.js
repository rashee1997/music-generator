// pianoroll.js - the note editor of one part (the Editor tab of the bottom panel), and the clip editor of a recorded part.
//
// Notes are edited in beats, as the score holds them ({t, d, p, v (0..127), idx (its index in the score, null for a new
// note), off (a clip's offset in its file, s)}). The editor never writes: every finished gesture hands the whole new
// list to cb.setNotes, which makes it one undoable step. Tools: Select (V), Draw (B), Slice (C), Erase (E).
//   Select  click a note, Shift adds; drag moves (Alt copies), the right edge resizes, empty space draws a box;
//           double-click empty space adds a note
//   Draw    click adds a note of the snap length, drag sets its length;  Erase: click or sweep over notes
//   Slice   click a note to cut it at the snapped beat (every selected note there, when it is selected)
//   keys    Del, Ctrl+A/C/X/V/D, arrows (Shift: octave / bar), Q quantize, +/- velocity, L loops the selection
//   Notes   the menu of transforms (legato, reverse, invert, strum, chop, glue, swing...), notetools.js
//   view    Fold shows only the pitches in use; Ghosts shows the other parts' notes faintly behind; Follow keeps the
//           playhead in view while playing. The velocity lane's top edge drags to make it taller.
//   Velocity  the lane: drag paints the notes under the pointer, Shift+drag draws a line (a ramp); the Velocity menu sets,
//           scales, ramps, humanizes, compresses, limits or accents the selection (or every note), velocity.js
// A recorded part shows one lane of clips over its waveform: move, trim either edge (the left edge moves the offset
// into the file), and the lane below sets each clip's gain.

import { NOTE_NAMES, SNAPS, pitchName, snapBeat, stepOf } from './beats.js';
import { h } from './strip.js';
import { OPS, line as velLine, stats as velStats } from './velocity.js';
import { TRANSFORMS, sliceAt, transform as runTransform } from './notetools.js';
import { palette } from './theme.js';

const KEY_W = 54, RULER_H = 20, EDGE = 6, PREFS_KEY = 'mixer.pianoroll';

export function createPianoRoll(el, cb) {
  let t = null, notes = [], sel = new Set(), tool = 'select', snap = 0.25, clip = false, laneMode = 'vel';
  const view = { b0: 0, b1: 16, top: 84, rowH: 12, foldTop: 0 };
  let drag = null, clipboard = [], hoverPitch = null, rows = null, P = palette();
  const prefs = Object.assign({ fold: false, ghosts: true, follow: true, velH: 64 }, (() => { try { return JSON.parse(localStorage.getItem(PREFS_KEY) || '{}'); } catch { return {}; } })());
  const savePrefs = () => { try { localStorage.setItem(PREFS_KEY, JSON.stringify(prefs)); } catch { /* private mode */ } };
  const artSel = h('select', {
    title: 'Set articulation (art) on selected notes (for SFZ keyswitches / multi-patch)',
    onchange: (e) => {
      const a = e.target.value || null;
      if (!sel.size) return;
      const next = notes.map((n, i) => (sel.has(i) ? Object.assign(copy(n), { art: a }) : copy(n)));
      commit(next, a ? `art: ${a}` : 'clear art', new Set(sel));
    },
  }, h('option', { value: '' }, 'Art: default'));
  const laneSel = h('select', {
    title: 'Bottom lane: Velocity, CC11 Expression, or Pitch Bend / Glide (cents)',
    onchange: (e) => { laneMode = e.target.value; draw(); },
  },
  h('option', { value: 'vel' }, 'Lane: Velocity'),
  h('option', { value: 'cc11' }, 'Lane: CC11 Expr'),
  h('option', { value: 'bend' }, 'Lane: Bend/Glide'));

  const cv = h('canvas', { class: 'pr-c', tabindex: 0 });
  const info = h('div', { class: 'pr-info' });
  const toolBtn = (k, label, title) => h('button', { 'data-tool': k, title, onclick: () => setTool(k) }, label);
  const snapSel = h('select', { title: 'Snap to the grid', onchange: (e) => { const v = e.target.value; snap = v === 'bar' ? 'bar' : +v; } },
    ...SNAPS.map(([v, n]) => h('option', { value: v }, n)));
  snapSel.value = '0.25';
  const viewBtn = (key, label, title) => {
    const b = h('button', { class: 'pr-tog', 'data-view': key, title, onclick: () => setPref(key, !prefs[key]) }, label);
    b.classList.toggle('on', !!prefs[key]); return b;
  };
  const bar = h('div', { class: 'pr-bar' },
    h('span', { class: 'pr-tools seg' }, toolBtn('select', '↖', 'Select, move, resize (V)'), toolBtn('draw', '✎', 'Draw notes (B)'),
      toolBtn('slice', '✂', 'Slice a note at the snapped beat (C)'), toolBtn('erase', '⌫', 'Erase (E)')),
    h('label', { class: 'sub pr-snap' }, 'Snap ', snapSel),
    h('button', { title: 'Quantize the selected notes (or all) to the snap (Q)', onclick: () => quantize() }, 'Quantize'),
    h('span', { class: 'pr-tools seg', title: 'Transpose the selection' },
      h('button', { title: 'Down an octave (Shift+↓)', onclick: () => shift(0, -12) }, '−12'),
      h('button', { title: 'Down a semitone (↓)', onclick: () => shift(0, -1) }, '−1'),
      h('button', { title: 'Up a semitone (↑)', onclick: () => shift(0, 1) }, '+1'),
      h('button', { title: 'Up an octave (Shift+↑)', onclick: () => shift(0, 12) }, '+12')),
    notesMenu(),
    velMenu(),
    artSel,
    laneSel,
    h('button', { title: 'The part\'s articulation map, its takes and the comp of them', onclick: () => cb.openLanes && cb.openLanes() }, 'Lanes'),
    h('span', { class: 'grow' }),
    h('span', { class: 'pr-tools seg pr-views' },
      viewBtn('fold', 'Fold', 'Show only the pitches this part uses'),
      viewBtn('ghosts', 'Ghosts', 'Show the other parts\' notes faintly behind'),
      viewBtn('follow', 'Follow', 'Keep the playhead in view while playing')),
    h('button', { title: 'Loop playback over the selected notes (L)', onclick: () => loopSelection() }, 'Loop sel.'),
    h('span', { class: 'pr-tools seg' },
      h('button', { title: 'Show every note', onclick: () => fit() }, 'Fit'),
      h('button', { title: 'Zoom out (Ctrl+wheel)', onclick: () => zoom(1.5) }, '−'),
      h('button', { title: 'Zoom in (Ctrl+wheel)', onclick: () => zoom(1 / 1.5) }, '+')),
    info);
  const empty = h('div', { class: 'note pr-empty' }, 'Select a part (a lane name, or the stage) to edit its notes.');
  el.replaceChildren(bar, h('div', { class: 'pr-wrap' }, cv, empty));
  setTool('select');

  // ------------------------------------------------------------------ geometry
  const clock = () => cb.clock();
  const W = () => cv.clientWidth, H = () => cv.clientHeight;
  const gridH = () => H() - RULER_H - prefs.velH;
  const X = (b) => KEY_W + (b - view.b0) / (view.b1 - view.b0) * (W() - KEY_W);
  const Bx = (x) => view.b0 + (x - KEY_W) / (W() - KEY_W) * (view.b1 - view.b0);
  const rowIdx = (p) => { const i = rows.findIndex((r) => r <= p); return i < 0 ? rows.length : i; };
  const Y = (p) => (rows ? RULER_H + (rowIdx(p) - view.foldTop) * view.rowH : RULER_H + (view.top - p) * view.rowH);
  const Py = (y) => {
    if (!rows) return Math.floor(view.top - (y - RULER_H) / view.rowH) + 1;
    return rows[Math.max(0, Math.min(rows.length - 1, Math.floor((y - RULER_H) / view.rowH) + view.foldTop))];
  };
  // the folded rows: the pitches in use, high to low; frozen while dragging so a moved note steps from row to row
  function refold() {
    if (drag) return;
    rows = prefs.fold && !clip && notes.length ? [...new Set(notes.map((n) => n.p))].sort((a, b) => b - a) : null;
    if (rows) view.foldTop = Math.max(0, Math.min(view.foldTop || 0, rows.length - 1));
  }
  function setPref(key, on) {
    prefs[key] = !!on; savePrefs();
    bar.querySelectorAll(`[data-view="${key}"]`).forEach((b) => b.classList.toggle('on', !!on));
    if (key === 'fold') { view.foldTop = 0; refold(); if (!on) fit(); }
    draw(); return !!on;
  }
  const rowY = (p) => (clip ? RULER_H + 4 : Y(p));
  const rowHt = () => (clip ? gridH() - 8 : view.rowH);
  const step = (b) => stepOf(clock(), b, snap);

  function setTool(k) { tool = k; bar.querySelectorAll('[data-tool]').forEach((b) => b.classList.toggle('on', b.dataset.tool === k)); cv.style.cursor = cursorOf(k); }
  function cursorOf(k) { return k === 'draw' ? 'crosshair' : k === 'erase' ? 'not-allowed' : k === 'slice' ? 'col-resize' : 'default'; }

  // ------------------------------------------------------------------ edits (all through cb.setNotes)
  const copy = (n) => Object.assign({}, n, n.kw ? { kw: Object.assign({}, n.kw) } : {});
  function commit(next, label, keepSel) {
    next = next.map((n) => Object.assign(n, { t: Math.max(0, +n.t.toFixed(4)), d: Math.max(0.01, +n.d.toFixed(4)) }));
    const order = next.map((n, i) => [n, i]).sort((a, b) => a[0].t - b[0].t || a[0].p - b[0].p);
    const selNew = new Set(); order.forEach(([, i], j) => { if (keepSel && keepSel.has(i)) selNew.add(j); });
    notes = order.map(([n]) => n); sel = selNew;
    cb.setNotes(notes.map(copy), label);
    draw();
  }
  const selected = () => [...sel].map((i) => notes[i]);
  function shift(db, dp) {
    if (!sel.size) return;
    const next = notes.map(copy), ks = new Set(sel);
    for (const i of sel) { next[i].t += db; if (!clip) next[i].p = Math.max(0, Math.min(127, next[i].p + dp)); }
    commit(next, dp ? `transpose ${dp > 0 ? '+' : ''}${dp}` : 'move', ks);
    if (dp && sel.size === 1) cb.onAudition(notes[[...sel][0]].p, notes[[...sel][0]].v);
  }
  function remove() { if (!sel.size) return; commit(notes.filter((_, i) => !sel.has(i)).map(copy), `delete ${sel.size}`); }
  function quantize() {
    const ks = sel.size ? new Set(sel) : new Set(notes.map((_, i) => i));
    const next = notes.map(copy);
    for (const i of ks) {
      const n = next[i], a = snapBeat(clock(), n.t, snap || 0.25), e = snapBeat(clock(), n.t + n.d, snap || 0.25);
      n.t = a; n.d = Math.max(step(a), e - a);
    }
    commit(next, 'quantize', ks);
  }
  function duplicate() {
    if (!sel.size) return;
    const s = selected(), a = Math.min(...s.map((n) => n.t)), e = Math.max(...s.map((n) => n.t + n.d));
    const len = snap === 'bar' ? clock().barAt(a).len : Math.ceil((e - a) / (step(a) || 1)) * (step(a) || 1) || (e - a);
    const add = s.map((n) => Object.assign(copy(n), { t: n.t + len, idx: null }));
    const next = [...notes.map(copy), ...add], ks = new Set(add.map((_, i) => notes.length + i));
    commit(next, `duplicate ${add.length}`, ks);
  }
  function paste() {
    if (!clipboard.length) return;
    const at = snapBeat(clock(), clock().beat(cb.now()), snap || 0.25), a = Math.min(...clipboard.map((n) => n.t));
    const add = clipboard.map((n) => Object.assign(copy(n), { t: at + n.t - a, idx: null }));
    commit([...notes.map(copy), ...add], `paste ${add.length}`, new Set(add.map((_, i) => notes.length + i)));
  }
  function transformSel(name, params, label) {
    if (!notes.length || clip) return null;
    const ks = sel.size ? new Set(sel) : new Set(notes.map((_, i) => i));
    const r = runTransform(name, notes, ks, params);
    commit(r.notes, label || TRANSFORMS[name].label.toLowerCase(), r.keep);
    return { notes: notes.length, selected: sel.size };
  }
  function loopSelection() {
    const s = selected(); if (!s.length || !cb.setLoop) return null;
    const a = Math.min(...s.map((n) => n.t)), e = Math.max(...s.map((n) => n.t + n.d)), ck = clock();
    cb.setLoop(ck.sec(a), ck.sec(e)); return { from_beat: a, to_beat: e };
  }
  function sliceNote(i, b) {
    const at = snapBeat(clock(), b, snap || 0.25), ks = sel.has(i) ? new Set(sel) : new Set([i]);
    const r = sliceAt(notes, ks, at);
    if (r.notes.length === notes.length) return;
    commit(r.notes, 'slice', r.keep);
  }
  // ------------------------------------------------------------------ the Notes menu (notetools.js)
  function notesMenu() {
    const body = h('div', { class: 'pr-velbody' });
    const menu = h('details', { class: 'pr-velmenu', title: 'Change the selected notes (or every note)' }, h('summary', {}, 'Notes ▾'), body);
    const vals = {};
    function fill() {
      body.replaceChildren(
        h('div', { class: 'pr-velscope' }, sel.size ? `${sel.size} selected` : `all ${notes.length} notes`),
        h('div', { class: 'pr-quick' },
          h('button', { title: 'Duplicate after the selection (Ctrl+D)', onclick: () => { duplicate(); fill(); } }, 'Duplicate'),
          h('button', { title: 'Cut (Ctrl+X)', onclick: () => { cut(); fill(); } }, 'Cut'),
          h('button', { title: 'Delete the selected notes (Del)', onclick: () => { remove(); fill(); } }, 'Delete')),
        ...Object.entries(TRANSFORMS).map(([k, op]) => {
          const v = vals[k] || (vals[k] = Object.fromEntries(op.params.map((pp) => [pp[0], pp[5]])));
          return h('div', { class: 'pr-velrow' }, h('b', {}, op.label),
            h('span', { class: 'ps' }, ...op.params.map(([name, lbl, lo, hi, stp]) => h('label', {}, lbl,
              Array.isArray(lo) ? h('select', { onchange: (e) => { v[name] = e.target.value; } }, ...lo.map((o) => h('option', { value: o, selected: v[name] === o }, o)))
                : h('input', { type: 'number', class: 'num', min: lo, max: hi, step: stp, value: v[name], onchange: (e) => { v[name] = Math.max(lo, Math.min(hi, +e.target.value)); } })))),
            h('button', { onclick: () => {
              try { transformSel(k, Object.assign({ seed: (Date.now() & 0xffff) || 7 }, v)); } catch (e) { info.textContent = String(e.message || e); }
              fill();
            } }, 'Apply'));
        }));
    }
    menu.addEventListener('toggle', () => { if (menu.open) { fill(); placeMenu(menu, body); } });
    document.addEventListener('pointerdown', (e) => { if (menu.open && !menu.contains(e.target)) menu.open = false; });
    return menu;
  }
  function placeMenu(menu, body) {
    const r = body.getBoundingClientRect();                   // inside the window: open upward when there is no room below
    const below = innerHeight - menu.getBoundingClientRect().bottom - 8, above = menu.getBoundingClientRect().top - 8;
    body.style.top = body.style.bottom = '';
    if (r.height > below && above > below) { body.style.bottom = 'calc(100% + 4px)'; body.style.top = 'auto'; body.style.maxHeight = `${above}px`; }
    else body.style.maxHeight = `${below}px`;
    const right = menu.getBoundingClientRect().left + r.width - innerWidth + 8;
    body.style.left = right > 0 ? `${-right}px` : '0';
  }
  function cut() { if (!sel.size) return; clipboard = selected().map(copy); remove(); }
  // ------------------------------------------------------------------ velocity menu (velocity.js)
  function velMenu() {
    const body = h('div', { class: 'pr-velbody' });
    const menu = h('details', { class: 'pr-velmenu', title: 'Velocity of the selected notes (or of every note)' }, h('summary', {}, 'Velocity ▾'), body);
    const vals = {};
    function fill() {
      const ks = sel.size ? new Set(sel) : new Set(notes.map((_, i) => i)), st = velStats(notes, ks);
      body.replaceChildren(
        h('div', { class: 'pr-velscope' }, sel.size ? `${sel.size} selected` : `all ${notes.length} ${clip ? 'clips' : 'notes'}`,
          st ? h('span', { class: 'sub' }, ` · ${st.min}–${st.max}, mean ${st.mean}`) : ''),
        ...Object.entries(OPS).map(([k, op]) => {
          const v = vals[k] || (vals[k] = Object.fromEntries(op.params.map((pp) => [pp[0], pp[5]])));
          return h('div', { class: 'pr-velrow' }, h('b', {}, op.label),
            h('span', { class: 'ps' }, ...op.params.map(([name, lbl, lo, hi, stp]) => h('label', {}, lbl,
              lo == null ? h('select', { onchange: (e) => { v[name] = e.target.value; } }, ...['bar', 'beat'].map((o) => h('option', { value: o, selected: v[name] === o }, o === 'bar' ? 'downbeat' : 'every beat')))
                : h('input', { type: 'number', class: 'num', min: lo, max: hi, step: stp, value: v[name], onchange: (e) => { v[name] = Math.max(lo, Math.min(hi, +e.target.value)); } })))),
            h('button', { onclick: () => {
              if (!notes.length) return;
              const next = notes.map(copy), keep = new Set(sel);
              op.run(next, ks, Object.assign({ seed: (Date.now() & 0xffff) || 7 }, v), clock());
              commit(next, `velocity ${op.label.toLowerCase()}`, keep); fill();
            } }, 'Apply'));
        }));
    }
    menu.addEventListener('toggle', () => { if (menu.open) { fill(); placeMenu(menu, body); } });
    document.addEventListener('pointerdown', (e) => { if (menu.open && !menu.contains(e.target)) menu.open = false; });
    return menu;
  }
  function setVel(ks, v) {
    const next = notes.map(copy);
    for (const i of ks) next[i].v = Math.max(1, Math.min(127, Math.round(v)));
    commit(next, 'velocity', new Set(sel));
  }

  // ------------------------------------------------------------------ hit tests
  function hit(x, y) {
    for (let i = notes.length - 1; i >= 0; i--) {
      const n = notes[i], x0 = X(n.t), x1 = X(n.t + n.d), y0 = rowY(n.p);
      if (x >= x0 && x <= x1 && y >= y0 && y <= y0 + rowHt()) {
        const zone = x1 - x <= Math.min(EDGE, (x1 - x0) / 3) ? 'end' : clip && x - x0 <= Math.min(EDGE, (x1 - x0) / 3) ? 'start' : 'body';
        return { i, zone };
      }
    }
    return null;
  }

  // ------------------------------------------------------------------ pointer
  cv.addEventListener('pointerdown', (ev) => {
    if (!t) return;
    cv.focus(); cv.setPointerCapture(ev.pointerId);
    const r = cv.getBoundingClientRect(), x = ev.clientX - r.left, y = ev.clientY - r.top;
    if (y < RULER_H) { cb.onSeek(clock().sec(Math.max(0, Bx(x)))); drag = { kind: 'seek' }; return; }
    if (x < KEY_W) {                                  // the keyboard: hear a pitch, Shift selects every note of it
      if (clip) return;
      const p = Py(y); cb.onAudition(p, 100);
      if (ev.shiftKey) { sel = new Set(notes.map((n, i) => (n.p === p ? i : -1)).filter((i) => i >= 0)); draw(); }
      return;
    }
    if (Math.abs(y - (RULER_H + gridH())) <= 3) { drag = { kind: 'velh', y0: y, h0: prefs.velH }; return; }
    if (y > RULER_H + gridH()) {
      if (ev.shiftKey && notes.length && laneMode === 'vel') { const v = velY(y); drag = { kind: 'vline', b0: Bx(x), v0: v, b1: Bx(x), v1: v, orig: notes.map((n) => n.v) }; return; }
      drag = { kind: 'vel' }; velAt(x, y); return;
    }
    const b = Bx(x), hN = hit(x, y);
    if (tool === 'erase') { drag = { kind: 'erase', gone: new Set() }; if (hN) { drag.gone.add(hN.i); draw(); } return; }
    if (tool === 'slice') { if (hN && !clip) sliceNote(hN.i, b); return; }
    if (hN) {
      if (!sel.has(hN.i)) { if (!ev.shiftKey) sel.clear(); sel.add(hN.i); } else if (ev.shiftKey && tool === 'select') { sel.delete(hN.i); draw(); return; }
      const n = notes[hN.i];
      if (!clip && hN.zone === 'body') cb.onAudition(n.p, n.v);
      drag = { kind: hN.zone === 'body' ? 'move' : hN.zone, i: hN.i, b0: b, p0: clip ? n.p : Py(y), orig: notes.map(copy), copyMode: ev.altKey, moved: false };
      draw(); return;
    }
    if (tool === 'draw' && !clip) {
      const a = snapBeat(clock(), b - (snap ? step(b) / 2 : 0), snap), p = Py(y);
      const n = { t: Math.max(0, a), d: step(a), p, v: lastVel(), idx: null, off: 0 };
      notes = [...notes, n]; sel = new Set([notes.length - 1]); cb.onAudition(p, n.v);
      drag = { kind: 'end', i: notes.length - 1, b0: b, orig: notes.map(copy), created: true, moved: true };
      draw(); return;
    }
    if (!ev.shiftKey) sel.clear();
    drag = { kind: 'box', x0: x, y0: y, x1: x, y1: y, base: new Set(sel) };
    draw();
  });
  cv.addEventListener('dblclick', (ev) => {
    if (!t || clip || tool !== 'select') return;
    const r = cv.getBoundingClientRect(), x = ev.clientX - r.left, y = ev.clientY - r.top;
    if (x < KEY_W || y < RULER_H || y > RULER_H + gridH() || hit(x, y)) return;
    const a = snapBeat(clock(), Bx(x) - (snap ? step(Bx(x)) / 2 : 0), snap), p = Py(y);
    commit([...notes.map(copy), { t: Math.max(0, a), d: step(a), p, v: lastVel(), idx: null, off: 0 }], 'add note', new Set([notes.length]));
    cb.onAudition(p, lastVel());
  });
  cv.addEventListener('pointermove', (ev) => {
    const r = cv.getBoundingClientRect(), x = ev.clientX - r.left, y = ev.clientY - r.top;
    if (!drag) {
      const hN = t && x > KEY_W && y > RULER_H && y < RULER_H + gridH() ? hit(x, y) : null;
      cv.style.cursor = t && Math.abs(y - (RULER_H + gridH())) <= 3 ? 'ns-resize' : hN && tool === 'slice' ? 'col-resize'
        : hN && hN.zone !== 'body' && tool === 'select' ? 'ew-resize' : hN && tool === 'select' ? 'move' : cursorOf(tool);
      const hp = x < KEY_W && !clip ? Py(y) : null;
      if (hp !== hoverPitch) { hoverPitch = hp; draw(); }
      return;
    }
    const b = Bx(x);
    if (drag.kind === 'seek') { cb.onSeek(clock().sec(Math.max(0, b))); return; }
    if (drag.kind === 'velh') { prefs.velH = Math.max(36, Math.min(Math.max(36, H() - RULER_H - 60), Math.round(drag.h0 - (y - drag.y0)))); draw(); return; }
    if (drag.kind === 'vel') { velAt(x, y); return; }
    if (drag.kind === 'vline') {
      Object.assign(drag, { b1: b, v1: velY(y) });
      notes.forEach((n, i) => { n.v = drag.orig[i]; });
      velLine(notes, sel.size ? sel : new Set(notes.map((_, i) => i)), drag.b0, drag.v0, drag.b1, drag.v1);
      drag.changed = true; draw(); return;
    }
    if (drag.kind === 'erase') { const hN = hit(x, y); if (hN && !drag.gone.has(hN.i)) { drag.gone.add(hN.i); draw(); } return; }
    if (drag.kind === 'box') {
      Object.assign(drag, { x1: x, y1: y });
      const bx0 = Bx(Math.min(drag.x0, x)), bx1 = Bx(Math.max(drag.x0, x)), pHi = Py(Math.min(drag.y0, y)), pLo = Py(Math.max(drag.y0, y));
      sel = new Set(drag.base);
      notes.forEach((n, i) => { if (n.t < bx1 && n.t + n.d > bx0 && (clip || (n.p >= pLo && n.p <= pHi))) sel.add(i); });
      draw(); return;
    }
    const o = drag.orig, anchor = o[drag.i], k = clock();
    drag.moved = true;
    if (drag.kind === 'move') {
      const want = snapBeat(k, anchor.t + (b - drag.b0), snap), db = want - anchor.t, dp = clip ? 0 : Py(y) - drag.p0;
      const base = o.map(copy);
      if (drag.copyMode) {
        const add = [...sel].map((i) => Object.assign(copy(o[i]), { idx: null }));
        notes = [...base, ...add];
        add.forEach((n) => { n.t = Math.max(0, n.t + db); n.p = Math.max(0, Math.min(127, n.p + dp)); });
      } else {
        notes = base;
        for (const i of sel) { notes[i].t = Math.max(0, o[i].t + db); notes[i].p = Math.max(0, Math.min(127, o[i].p + dp)); }
      }
      if (dp !== drag.lastDp && !clip) { drag.lastDp = dp; if (dp) cb.onAudition(anchor.p + dp, anchor.v); }
    } else if (drag.kind === 'end') {
      const want = snapBeat(k, anchor.t + anchor.d + (b - drag.b0), snap), dd = want - (anchor.t + anchor.d);
      notes = o.map(copy);
      for (const i of sel) {
        let d = Math.max(snap ? Math.min(step(o[i].t), 0.0625) : 0.03, o[i].d + dd);
        if (clip) d = Math.min(d, maxClip(o[i]));
        notes[i].d = d;
      }
    } else if (drag.kind === 'start') {                 // a clip's left edge: later start, later offset into the file
      const want = snapBeat(k, anchor.t + (b - drag.b0), snap);
      notes = o.map(copy);
      for (const i of sel) {
        const n = notes[i], end = o[i].t + o[i].d;
        let ns = Math.min(end - 0.05, o[i].t + (want - anchor.t));
        const off = (o[i].off || 0) + (k.sec(ns) - k.sec(o[i].t));
        if (off < 0) ns = k.beat(k.sec(o[i].t) - (o[i].off || 0));
        n.t = Math.max(0, ns); n.off = Math.max(0, (o[i].off || 0) + (k.sec(n.t) - k.sec(o[i].t))); n.d = end - n.t;
      }
    }
    draw();
  });
  cv.addEventListener('pointerup', () => {
    const d = drag; drag = null;
    if (!d) return;
    if (d.kind === 'box') { draw(); return; }
    if (d.kind === 'velh') { savePrefs(); draw(); return; }
    if (d.kind === 'erase') { if (d.gone.size) commit(notes.filter((_, i) => !d.gone.has(i)).map(copy), `erase ${d.gone.size}`); return; }
    if (d.kind === 'vel' || d.kind === 'vline') { if (d.changed) commit(notes.map(copy), d.kind === 'vline' ? 'velocity line' : 'velocity', new Set(sel)); else draw(); return; }
    if (['move', 'end', 'start'].includes(d.kind) && d.moved) {
      const ks = d.copyMode ? new Set(notes.map((_, i) => (i >= d.orig.length ? i : -1)).filter((i) => i >= 0)) : new Set(sel);
      commit(notes.map(copy), d.created ? 'add note' : d.copyMode ? 'copy' : d.kind === 'move' ? 'move' : 'length', ks);
    }
  });

  const laneVal = (n) => (laneMode === 'vel' ? n.v : laneMode === 'cc11' ? ((n.kw && n.kw.cc11) ?? 100) : ((n.kw && n.kw.bend_cents) ?? 0));
  const laneNorm = (val) => (laneMode === 'bend' ? (val + 200) / 400 : val / 127);
  const velY = (y) => {
    const f = Math.max(0, Math.min(1, (RULER_H + gridH() + prefs.velH - 4 - y) / (prefs.velH - 8)));
    return laneMode === 'bend' ? Math.round(-200 + f * 400) : Math.max(1, Math.min(127, Math.round(f * 127)));
  };
  function velAt(x, y) {
    const v = velY(y);
    const b = Bx(x), tol = (view.b1 - view.b0) * 6 / (W() - KEY_W);
    let any = false;
    notes.forEach((n, i) => {
      if (Math.abs(n.t - b) <= tol && (!sel.size || sel.has(i))) {
        if (laneMode === 'vel') n.v = v;
        else { n.kw = Object.assign({}, n.kw || {}); n.kw[laneMode === 'cc11' ? 'cc11' : 'bend_cents'] = v; }
        any = true;
      }
    });
    if (any) { drag.changed = true; draw(); }
  }
  function lastVel() { const s = selected(); return s.length ? s[s.length - 1].v : 100; }
  function maxClip(n) { const len = cb.clipLength ? cb.clipLength() : 1e9, k = clock(); return k.beat(k.sec(n.t) + Math.max(0.05, len - (n.off || 0))) - n.t; }

  // ------------------------------------------------------------------ keys and wheel
  cv.addEventListener('keydown', (e) => {
    if (!t) return;
    const ctrl = e.ctrlKey || e.metaKey, k = e.key;
    const stop = () => { e.preventDefault(); e.stopPropagation(); };
    if (k === 'Delete' || k === 'Backspace') { stop(); remove(); }
    else if (ctrl && k.toLowerCase() === 'a') { stop(); sel = new Set(notes.map((_, i) => i)); draw(); }
    else if (ctrl && k.toLowerCase() === 'c') { stop(); clipboard = selected().map(copy); }
    else if (ctrl && k.toLowerCase() === 'x') { stop(); cut(); }
    else if (ctrl && k.toLowerCase() === 'v') { stop(); paste(); }
    else if (ctrl && k.toLowerCase() === 'd') { stop(); duplicate(); }
    else if (k === 'ArrowUp' || k === 'ArrowDown') { stop(); shift(0, (k === 'ArrowUp' ? 1 : -1) * (e.shiftKey ? 12 : 1)); }
    else if (k === 'ArrowLeft' || k === 'ArrowRight') {
      stop();
      const s = selected(); if (!s.length) return;
      const a = s[0].t, st = e.shiftKey ? clock().barAt(a).len : step(a);
      shift((k === 'ArrowRight' ? 1 : -1) * st, 0);
    } else if (!ctrl && (k === 'q' || k === 'Q')) { stop(); quantize(); }
    else if (!ctrl && (k === 'v' || k === 'V')) { stop(); setTool('select'); }
    else if (!ctrl && (k === 'b' || k === 'B')) { stop(); setTool('draw'); }
    else if (!ctrl && (k === 'e' || k === 'E')) { stop(); setTool('erase'); }
    else if (!ctrl && (k === 'c' || k === 'C')) { stop(); setTool('slice'); }
    else if (!ctrl && (k === 'l' || k === 'L')) { stop(); loopSelection(); }
    else if (!ctrl && (k === '+' || k === '=' || k === '-')) { stop(); if (sel.size) { const dv = k === '-' ? -8 : 8; const nxt = notes.map((n, i) => sel.has(i) ? Object.assign({}, n, { v: Math.max(1, Math.min(127, n.v + dv)) }) : n); cb.setNotes && cb.setNotes(nxt, 'velocity'); } }
    else if (k === 'Escape') { stop(); sel.clear(); draw(); }
  });
  cv.addEventListener('wheel', (ev) => {
    if (!t) return;
    ev.preventDefault();
    const r = cv.getBoundingClientRect();
    if (ev.ctrlKey || ev.metaKey) zoom(ev.deltaY > 0 ? 1.15 : 1 / 1.15, Bx(ev.clientX - r.left));
    else if (ev.shiftKey || Math.abs(ev.deltaX) > Math.abs(ev.deltaY)) { const sp = view.b1 - view.b0, d = (ev.deltaX || ev.deltaY) / 600 * sp; view.b0 = Math.max(0, view.b0 + d); view.b1 = view.b0 + sp; draw(); }
    else if (ev.altKey) { view.rowH = Math.max(6, Math.min(28, view.rowH + (ev.deltaY > 0 ? -1 : 1))); draw(); }
    else if (rows) { view.foldTop = Math.max(0, Math.min(rows.length - 1, view.foldTop + (ev.deltaY > 0 ? 1 : -1))); draw(); }
    else if (!clip) { view.top = Math.max(12, Math.min(127, view.top + (ev.deltaY > 0 ? -2 : 2))); draw(); }
  }, { passive: false });
  let spanKeep = 16;
  function zoom(z, at) {
    const s = view.b1 - view.b0; at = at ?? (view.b0 + view.b1) / 2;
    const ns = Math.max(1, Math.min(4096, s * z));
    view.b0 = Math.max(0, at - (at - view.b0) * ns / s); view.b1 = view.b0 + ns; spanKeep = ns; draw();
  }
  function fit() {
    if (!notes.length) { const b = clock().beat(cb.now()); view.b0 = Math.max(0, b - 2); view.b1 = view.b0 + 16; spanKeep = 16; view.top = 84; draw(); return; }
    const a = Math.min(...notes.map((n) => n.t)), e = Math.max(...notes.map((n) => n.t + n.d));
    view.b0 = Math.max(0, a - 1); view.b1 = e + 1; spanKeep = view.b1 - view.b0;
    view.foldTop = 0;
    if (!clip) {
      const hi = Math.max(...notes.map((n) => n.p)), lo = Math.min(...notes.map((n) => n.p));
      const rows = Math.floor(gridH() / view.rowH);
      view.top = Math.min(127, Math.max(hi + 2, Math.round((hi + lo) / 2 + rows / 2)));
    }
    draw();
  }

  // ------------------------------------------------------------------ drawing
  function draw() {
    const k = window.devicePixelRatio || 1, w = W(), hh = H();
    if (!w || !hh) return;
    if (cv.width !== Math.round(w * k) || cv.height !== Math.round(hh * k)) { cv.width = Math.round(w * k); cv.height = Math.round(hh * k); }
    const g = cv.getContext('2d'); g.setTransform(k, 0, 0, k, 0, 0);
    P = palette();
    g.fillStyle = P.well; g.fillRect(0, 0, w, hh);
    empty.hidden = !!t;
    info.textContent = '';
    if (!t) return;
    refold();
    const ck = clock(), gh = gridH(), scale = cb.scale ? cb.scale() : null;
    followPlayhead(ck);
    g.save(); g.beginPath(); g.rect(0, RULER_H, w, gh); g.clip();
    // rows and the keyboard
    if (!clip) {
      const shown = rows ? rows.slice(view.foldTop, view.foldTop + Math.ceil(gh / view.rowH) + 1)
        : Array.from({ length: Math.ceil(gh / view.rowH) + 2 }, (_, i) => view.top - i).filter((p) => p >= 0 && p <= 127);
      for (const p of shown) {
        const y = Y(p), black = [1, 3, 6, 8, 10].includes(p % 12), inScale = scale && scale.has(p % 12);
        g.fillStyle = inScale ? (black ? P.panel : P.panel2) : (black ? P.well : P.panel);
        g.fillRect(KEY_W, y, w - KEY_W, view.rowH);
        g.fillStyle = p % 12 === 0 || rows ? P.line : 'transparent'; g.fillRect(KEY_W, y + view.rowH - 1, w - KEY_W, 1);
        g.fillStyle = p === hoverPitch ? P.accent : black ? P.panel3 : P.text2;
        g.fillRect(0, y, KEY_W - (black && !rows ? 16 : 2), view.rowH - 1);
        if (p % 12 === 0 || view.rowH >= 14 || rows) {
          g.fillStyle = black || p === hoverPitch ? P.text2 : P.panel; g.font = `${Math.min(10, view.rowH - 2)}px ${P.font}`; g.textBaseline = 'middle';
          g.fillText(pitchName(p), 3, y + view.rowH / 2);
        }
      }
      // the chord lane: each chord's notes tinted while it holds, its name at the top of the grid
      const spans = cb.chords ? cb.chords() : [];
      for (const sp of spans) {
        if (sp.end <= view.b0 || sp.t >= view.b1) continue;
        const xa = Math.max(KEY_W, X(sp.t)), xb = Math.min(w, X(sp.end));
        if (sp.pcs) {
          g.fillStyle = sp.in_key ? 'rgba(79,140,255,0.10)' : 'rgba(232,163,61,0.12)';
          for (const p of shown) if (sp.pcs.includes(p % 12)) g.fillRect(xa, Y(p), xb - xa, view.rowH);
        }
        g.fillStyle = 'rgba(255,255,255,0.12)'; g.fillRect(X(sp.t), RULER_H, 1, gh);
        g.font = `10px ${P.font}`; g.textBaseline = 'alphabetic'; g.fillStyle = sp.in_key ? P.text2 : '#e8a33d';
        g.fillText(sp.chord, Math.max(KEY_W + 2, X(sp.t) + 3), RULER_H + 11, Math.max(0, xb - xa - 4));
      }
    } else {
      g.fillStyle = P.panel; g.fillRect(KEY_W, RULER_H, w - KEY_W, gh);
      g.fillStyle = P.sub; g.font = `11px ${P.font}`; g.fillText('clips', 6, RULER_H + 14);
    }
    g.restore();
    // bars and beats
    const s = view.b1 - view.b0, px = (w - KEY_W) / s;
    g.fillStyle = P.panel; g.fillRect(0, 0, w, RULER_H); g.fillStyle = P.line; g.fillRect(0, RULER_H - 1, w, 1);
    const stepB = snap === 'bar' ? null : (snap || 0.25);
    if (stepB && stepB * px >= 6) {
      g.fillStyle = 'rgba(255,255,255,0.035)';
      for (let b = Math.ceil(view.b0 / stepB) * stepB; b < view.b1; b += stepB) g.fillRect(X(b), RULER_H, 1, gh + prefs.velH);
    }
    const loop = cb.loopOf && cb.loopOf();
    if (loop) {
      const la = Math.max(KEY_W, X(ck.beat(loop.a))), lb = Math.min(w, X(ck.beat(loop.b)));
      if (lb > la) { g.globalAlpha = 0.35; g.fillStyle = P.accent; g.fillRect(la, 0, lb - la, 4); g.globalAlpha = 1; }
    }
    let b = ck.barAt(view.b0).b, guard = 0;
    while (b < view.b1 && guard++ < 2000) {
      const bar = ck.barAt(b + 1e-6), x = X(bar.b);
      if (x >= KEY_W) {
        g.fillStyle = 'rgba(255,255,255,0.14)'; g.fillRect(x, RULER_H, 1, gh + prefs.velH);
        if (bar.len * px > 28 || bar.n % 4 === 1) { g.fillStyle = P.text2; g.font = `10px ${P.font}`; g.textBaseline = 'middle'; g.fillText(String(bar.n), x + 3, RULER_H / 2); }
      }
      for (let q = 1; q < bar.num; q++) { const xb = X(bar.b + q * 4 / bar.den); if (xb > KEY_W && 4 / bar.den * px > 8) { g.fillStyle = 'rgba(255,255,255,0.06)'; g.fillRect(xb, RULER_H, 1, gh); } }
      b = bar.b + bar.len;
    }
    // the recorded file under its clips
    const col = cb.color ? cb.color() : P.accent;
    if (clip) drawWave(g, gh);
    g.save(); g.beginPath(); g.rect(KEY_W, RULER_H, w - KEY_W, gh); g.clip();
    // the other parts' notes, faint, behind this part's
    if (prefs.ghosts && !clip && cb.ghosts) {
      for (const gp of cb.ghosts() || []) {
        g.strokeStyle = gp.color || P.sub; g.globalAlpha = 0.28; g.lineWidth = 1;
        for (const n of gp.notes) {
          if (n.t > view.b1 || n.t + n.d < view.b0 || (rows && !rows.includes(n.p))) continue;
          const x0 = X(n.t), x1 = X(n.t + n.d), y0 = Y(n.p);
          if (y0 + view.rowH < RULER_H || y0 > RULER_H + gh) continue;
          g.strokeRect(x0 + 0.5, y0 + 1.5, Math.max(2, x1 - x0 - 1), view.rowH - 3);
        }
      }
      g.globalAlpha = 1;
    }
    // notes
    const shownNotes = drag && drag.kind === 'erase' ? notes.map((n, i) => (drag.gone.has(i) ? null : n)) : notes;
    shownNotes.forEach((n, i) => {
      if (!n) return;
      const x0 = X(n.t), x1 = X(n.t + n.d), y0 = rowY(n.p), ht = rowHt();
      if (x1 < KEY_W || x0 > w || y0 + ht < RULER_H || y0 > RULER_H + gh) return;
      const on = sel.has(i), a = 0.4 + 0.6 * n.v / 127, xl = Math.max(KEY_W, x0), wd = Math.max(2, x1 - xl - 1);
      g.globalAlpha = clip ? 0.35 : a; g.fillStyle = on ? P.text : col;
      g.fillRect(xl, y0 + 1, wd, ht - 2);
      g.globalAlpha = 1; g.strokeStyle = on ? P.accent : 'rgba(0,0,0,0.45)'; g.lineWidth = on ? 2 : 1;
      g.strokeRect(xl + 0.5, y0 + 1.5, Math.max(2, wd - 1), ht - 3);
      if (clip) { g.fillStyle = P.text; g.font = `11px ${P.font}`; g.fillText(`${t.name}${n.off ? ` +${n.off.toFixed(2)} s` : ''}`, xl + 4, y0 + 12); }
      else {
        if (n.art) { g.fillStyle = P.warn; g.fillRect(xl, y0 + 1, wd, 2); }
        if (x1 - x0 > 26 && ht >= 10) {
          g.fillStyle = on ? P.panel : 'rgba(10,12,20,0.8)'; g.font = `${Math.min(10, ht - 2)}px ${P.font}`; g.textBaseline = 'middle';
          g.fillText(n.art ? `${pitchName(n.p)}·${n.art.slice(0, 4)}` : pitchName(n.p), x0 + 3, y0 + ht / 2);
        }
      }
    });
    g.restore();
    // the rubber band
    if (drag && drag.kind === 'box') {
      g.strokeStyle = P.accent; g.fillStyle = 'rgba(79,140,255,0.12)';
      const x = Math.min(drag.x0, drag.x1), y = Math.min(drag.y0, drag.y1);
      g.fillRect(x, y, Math.abs(drag.x1 - drag.x0), Math.abs(drag.y1 - drag.y0)); g.strokeRect(x + 0.5, y + 0.5, Math.abs(drag.x1 - drag.x0), Math.abs(drag.y1 - drag.y0));
    }
    // velocity / CC11 / bend (or clip gain)
    const vy = RULER_H + gh, VH = prefs.velH;
    g.fillStyle = P.well; g.fillRect(0, vy, w, VH);
    g.fillStyle = drag && drag.kind === 'velh' ? P.accent : P.line2; g.fillRect(0, vy, w, 2);
    g.fillStyle = P.sub; g.font = `10px ${P.font}`; g.textBaseline = 'alphabetic';
    g.fillText(clip ? 'Gain' : laneMode === 'cc11' ? 'CC11' : laneMode === 'bend' ? 'Bend ct' : 'Velocity', 6, vy + 16);
    g.fillStyle = P.muted; g.fillText(laneMode === 'vel' ? '⇧ line' : 'drag', 6, vy + 30);
    notes.forEach((n, i) => {
      const x = X(n.t); if (x < KEY_W || x > w) return;
      const hv = (VH - 8) * Math.max(0, Math.min(1, laneNorm(laneVal(n))));
      g.fillStyle = sel.has(i) ? P.text : (laneMode === 'vel' ? col : P.ok); g.fillRect(x, vy + VH - 4 - hv, 3, hv);
      g.beginPath(); g.arc(x + 1.5, vy + VH - 4 - hv, 2.5, 0, 7); g.fill();
    });
    g.fillStyle = 'rgba(255,255,255,0.05)';
    for (const q of [32, 64, 96]) g.fillRect(KEY_W, vy + VH - 4 - (VH - 8) * q / 127, w - KEY_W, 1);
    if (drag && drag.kind === 'vline') {
      const yv = (v) => vy + VH - 4 - (VH - 8) * v / 127;
      g.strokeStyle = P.warn; g.lineWidth = 1.5; g.beginPath(); g.moveTo(X(drag.b0), yv(drag.v0)); g.lineTo(X(drag.b1), yv(drag.v1)); g.stroke();
      g.fillStyle = P.warn; g.font = `10px ${P.font}`; g.fillText(`${drag.v0} → ${drag.v1}`, Math.min(X(drag.b1) + 6, w - 60), yv(drag.v1) - 4);
    }
    // the playhead
    const ph = X(ck.beat(cb.now()));
    if (ph >= KEY_W && ph <= w) { g.fillStyle = P.text; g.fillRect(ph, 0, 1.5, hh); }
    renderInfo();
  }
  // while playing, page the view when the playhead runs off its right edge (or is behind its left edge)
  function followPlayhead(ck) {
    if (!prefs.follow || drag || !cb.playing || !cb.playing()) return;
    const b = ck.beat(cb.now()), span = view.b1 - view.b0;
    if (b > view.b1 - span * 0.02 || b < view.b0) { view.b0 = Math.max(0, b - span * 0.05); view.b1 = view.b0 + span; }
  }

  function drawWave(g, gh) {
    const buf = cb.buffer && cb.buffer();
    if (!buf) return;
    const ck = clock(), d0 = buf.getChannelData(0), sr = buf.sampleRate, mid = RULER_H + gh / 2, amp = gh / 2 - 6;
    g.fillStyle = P.text2; g.globalAlpha = 0.55;
    for (const n of notes) {
      const x0 = Math.max(KEY_W, X(n.t)), x1 = Math.min(W(), X(n.t + n.d));
      const s0 = ck.sec(n.t);
      for (let x = Math.floor(x0); x < x1; x++) {
        const ta = ck.sec(Bx(x)) - s0 + (n.off || 0), tb = ck.sec(Bx(x + 1)) - s0 + (n.off || 0);
        const i0 = Math.max(0, Math.floor(ta * sr)), i1 = Math.min(d0.length, Math.ceil(tb * sr));
        let pk = 0; for (let j = i0; j < i1; j += Math.max(1, (i1 - i0) >> 6)) pk = Math.max(pk, Math.abs(d0[j]));
        const hgt = pk * amp * (n.v / 127);
        g.fillRect(x, mid - hgt, 1, Math.max(1, hgt * 2));
      }
    }
    g.globalAlpha = 1;
  }

  function renderInfo() {
    const s = selected(), ck = clock();
    if (!s.length) { info.replaceChildren(h('span', { class: 'sub' }, `${notes.length} ${clip ? 'clips' : 'notes'}`)); return; }
    const one = s.length === 1 ? s[0] : null, ks = new Set(sel);
    const num = (val, min, max, stp, title, apply) => h('input', { type: 'number', class: 'num', value: val, min, max, step: stp, title,
      onchange: (e) => { const next = notes.map(copy); for (const i of ks) apply(next[i], +e.target.value); commit(next, title, ks); } });
    info.replaceChildren(
      h('span', { class: 'sub' }, `${s.length} selected`),
      one ? h('span', { class: 'sub mono', title: 'bar.beat.sixteenth' }, ck.label(one.t)) : '',
      one ? num(+one.t.toFixed(3), 0, 1e5, 0.25, 'start (beats)', (n, v) => { n.t = v; }) : '',
      num(+(one || s[0]).d.toFixed(3), 0.01, 4096, 0.25, 'length (beats)', (n, v) => { n.d = v; }),
      one && !clip ? h('span', { class: 'sub' }, pitchName(one.p)) : '',
      one && !clip ? num(one.p, 0, 127, 1, 'pitch (MIDI)', (n, v) => { n.p = v; }) : '',
      num((one || s[0]).v, 1, 127, 1, clip ? 'gain (1..127)' : 'velocity', (n, v) => { n.v = v; }),
      clip && one ? num(+(one.off || 0).toFixed(3), 0, 1e5, 0.01, 'offset into the file (s)', (n, v) => { n.off = v; }) : '');
  }

  new ResizeObserver(() => draw()).observe(el);

  return {
    setTrack(track, list, opts = {}) {
      const same = t && track && t.name === track.name;
      t = track; clip = !!(track && track.audio); notes = (list || []).map(copy);
      const arts = (track && track.articulations) || ['normal', 'legato', 'staccato', 'spiccato', 'pizz', 'tremolo', 'tenuto', 'marcato'];
      artSel.replaceChildren(h('option', { value: '' }, 'Art: default'), ...arts.map((a) => h('option', { value: a }, `Art: ${a}`)));
      artSel.hidden = clip;
      laneSel.hidden = clip;
      if (!same) { sel = new Set(); if (opts.at != null) { view.b0 = Math.max(0, opts.at - 2); view.b1 = view.b0 + spanKeep; draw(); } else requestAnimationFrame(fit); }
      else draw();
    },
    setNotesQuiet(list) { notes = (list || []).map(copy); sel = new Set([...sel].filter((i) => i < notes.length)); draw(); },
    track: () => t,
    draw,
    focus: () => cv.focus(),
    // for the control API (editor.* and notes.transform)
    state: () => ({ track: t ? t.name : null, clips: clip, tool, snap, notes: notes.length, selected: sel.size, lane: laneMode,
      fold: prefs.fold, ghosts: prefs.ghosts, follow: prefs.follow, velocity_lane_px: prefs.velH,
      from_beat: +view.b0.toFixed(3), to_beat: +view.b1.toFixed(3) }),
    setTool(k) { if (!['select', 'draw', 'slice', 'erase'].includes(k)) throw new Error('a tool is select, draw, slice or erase'); setTool(k); return k; },
    setSnap(v) { const ok = SNAPS.map(([x]) => String(x)); if (!ok.includes(String(v))) throw new Error(`snap is one of ${ok.join(', ')}`); snap = v === 'bar' ? 'bar' : +v; snapSel.value = String(v); return snap; },
    setPref(key, on) { if (!['fold', 'ghosts', 'follow'].includes(key)) throw new Error('fold, ghosts or follow'); return setPref(key, on); },
    setLane(m) { if (!['vel', 'cc11', 'bend'].includes(m)) throw new Error('a lane is vel, cc11 or bend'); laneMode = m; laneSel.value = m; draw(); return m; },
    select({ all, none, from_beat: a, to_beat: e, pitch_lo: lo, pitch_hi: hi } = {}) {
      if (none) sel = new Set();
      else sel = new Set(notes.map((n, i) => (all || ((a == null || n.t + n.d > a) && (e == null || n.t < e) && (lo == null || n.p >= lo) && (hi == null || n.p <= hi))) ? i : -1).filter((i) => i >= 0));
      draw(); return sel.size;
    },
    selection: () => selected().map((n) => ({ t: n.t, d: n.d, p: n.p, v: n.v })),
    transform: (name, params) => transformSel(name, params),
    loopSelection,
    show(a, e) { if (!(e > a)) throw new Error('to_beat must be after from_beat'); view.b0 = Math.max(0, a); view.b1 = e; spanKeep = e - a; draw(); },
    fit,
    noteNames: NOTE_NAMES,
  };
}
