// clipview.js - the clip editor: one recorded clip's fades, its ordered layers (gain envelope, reverse, normalise,
// varispeed, polarity; scripts/clip_layers.py) and the cut at the playhead. Every change is an undoable edit, heard at
// once on the page; the render applies the same list in the same order.
import { h } from './strip.js';
import { LABELS, TYPES, describe, freshLayer, problems } from './cliplayers.js';
import { choose, toast } from './ui.js';
import { fileSec, problems as warpProblems } from './warpmarkers.js';

const SHAPES = ['linear', 'exp', 'log', 's'];

// c: {clip(t, idx) -> {t, d, off, kw}, setLayers(name, idx, layers, label), fadeOf(t, idx), setFade(name, idx, patchSec),
//     split(name, idx, atBeat) -> bool, playheadBeat(), clock(), frozen(name), moveLane(t, lane) (a recording only),
//     setWarp(name, idx, warp | null, label) -> bool}
export function createClipEditor(c) {
  let cur = null;                    // {t, idx}
  const body = h('div', { class: 'clip-ed' });

  const num = (val, attrs, onSet) => {
    const el = h('input', Object.assign({ type: 'number', value: val }, attrs));
    el.addEventListener('change', () => { const x = parseFloat(el.value); if (Number.isFinite(x)) onSet(x); else el.value = val; });
    return el;
  };
  const layersNow = () => { const n = c.clip(cur.t, cur.idx); return ((n && n.kw && n.kw.layers) || []).map((x) => JSON.parse(JSON.stringify(x))); };
  const put = (layers, label) => {
    const bad = problems(layers);
    if (bad.length) { toast(bad.join('; '), true); paint(); return; }
    c.setLayers(cur.t.name, cur.idx, layers, label);
    paint();
  };

  function layerRow(ly, i, all) {
    const move = (to) => { const l = all.slice(); const [x] = l.splice(i, 1); l.splice(to, 0, x); put(l, `move ${LABELS[ly.type].toLowerCase()}`); };
    const set = (patch, label) => { const l = all.slice(); l[i] = Object.assign({}, ly, patch); put(l, label); };
    const head = h('div', { class: 'clip-ly-head' },
      h('span', { class: 'clip-ly-n mono' }, String(i + 1)), h('span', { class: 'clip-ly-name' }, describe(ly)),
      h('button', { class: 'clip-small', title: 'Earlier in the list', disabled: i === 0, onclick: () => move(i - 1) }, '↑'),
      h('button', { class: 'clip-small', title: 'Later in the list', disabled: i === all.length - 1, onclick: () => move(i + 1) }, '↓'),
      h('button', { class: 'clip-small', title: 'Remove this layer', 'aria-label': `Remove ${LABELS[ly.type]}`, onclick: () => { const l = all.slice(); l.splice(i, 1); put(l, `remove ${LABELS[ly.type].toLowerCase()}`); } }, '×'));
    const row = h('div', { class: 'clip-ly' }, head);
    if (ly.type === 'normalise') {
      row.append(h('label', { class: 'clip-field' }, h('span', { class: 'lbl' }, 'Peak (dB)'),
        num(ly.peak_db ?? -1, { min: -30, max: 0, step: 0.5 }, (x) => set({ peak_db: Math.max(-30, Math.min(0, x)) }, 'normalise peak'))));
    } else if (ly.type === 'varispeed') {
      row.append(h('label', { class: 'clip-field' }, h('span', { class: 'lbl' }, 'Semitones'),
        num(ly.semitones || 0, { min: -24, max: 24, step: 0.1 }, (x) => set({ semitones: Math.max(-24, Math.min(24, x)) }, 'varispeed'))),
      h('div', { class: 'note' }, 'Tape speed: pitch and speed move together, so the clip reads more or less of the file.'));
    } else if (ly.type === 'gain') {
      const pts = ly.points || [];
      const setPts = (next, label) => set({ points: next.slice().sort((a, b) => a[0] - b[0]) }, label);
      const grid = h('div', { class: 'clip-pts' }, h('span', { class: 'lbl' }, 'At (%)'), h('span', { class: 'lbl' }, 'Gain (dB)'), h('span', {}));
      pts.forEach((p, j) => grid.append(
        num(+(p[0] * 100).toFixed(1), { min: 0, max: 100, step: 1, 'aria-label': `Point ${j + 1} position` }, (x) => { const n = pts.map((q) => q.slice()); n[j][0] = Math.max(0, Math.min(1, x / 100)); setPts(n, 'gain point'); }),
        num(p[1], { min: -60, max: 24, step: 0.5, 'aria-label': `Point ${j + 1} gain` }, (x) => { const n = pts.map((q) => q.slice()); n[j][1] = Math.max(-60, Math.min(24, x)); setPts(n, 'gain point'); }),
        h('button', { class: 'clip-small', disabled: pts.length <= 1, 'aria-label': `Remove point ${j + 1}`, onclick: () => setPts(pts.filter((_, k) => k !== j), 'remove gain point') }, '×')));
      row.append(grid, h('button', { class: 'clip-small', disabled: pts.length >= 64, onclick: () => {
        const at = Math.max(0, Math.min(1, (c.playheadBeat() - c.clip(cur.t, cur.idx).t) / c.clip(cur.t, cur.idx).d));
        setPts([...pts.map((q) => q.slice()), [+(at > 0 && at < 1 ? at : 0.5).toFixed(4), 0]], 'add gain point');
      } }, '+ Point at the playhead'));
    }
    return row;
  }

  // warp markers (scripts/warp.py): pin moments of the file to beats; the render stretches between them, pitch kept
  function warpPart(n, k) {
    const w = (n.kw && n.kw.warp) || null, mk = ((w && w.markers) || []).map((p) => p.slice());
    const put = (next, label) => {
      const ww = {}; if (next.markers && next.markers.length) ww.markers = next.markers; if (next.source_bpm) ww.source_bpm = next.source_bpm;
      const val = Object.keys(ww).length ? ww : null, bad = warpProblems(val, n.d);
      if (bad.length) { toast(bad.join('; '), true); paint(); return; }
      if (c.setWarp) c.setWarp(cur.t.name, cur.idx, val, label);
      paint();
    };
    const secRel = (b) => k.sec(n.t + b) - k.sec(n.t);
    const grid = h('div', { class: 'clip-pts' }, h('span', { class: 'lbl' }, 'File (s)'), h('span', { class: 'lbl' }, 'Beat'), h('span', {}));
    mk.forEach((p, j) => grid.append(
      num(+p[0].toFixed(4), { min: 0, step: 0.001, 'aria-label': `Marker ${j + 1} file seconds` }, (x) => { const m = mk.map((q) => q.slice()); m[j][0] = x; put({ markers: m, source_bpm: w && w.source_bpm }, 'warp marker'); }),
      num(+p[1].toFixed(4), { min: 0, max: n.d, step: 0.0625, 'aria-label': `Marker ${j + 1} beat` }, (x) => { const m = mk.map((q) => q.slice()); m[j][1] = x; put({ markers: m, source_bpm: w && w.source_bpm }, 'warp marker'); }),
      h('button', { class: 'clip-small', 'aria-label': `Remove marker ${j + 1}`, onclick: () => put({ markers: mk.filter((_, i) => i !== j), source_bpm: w && w.source_bpm }, 'remove warp marker') }, '×')));
    const rel = c.playheadBeat() - n.t, inside = rel > 0 && rel < n.d;
    return h('div', { class: 'clip-warp' },
      h('div', { class: 'clip-sec' }, 'Warp markers (stretch between them, pitch kept; heard after a render)'),
      h('label', { class: 'clip-field', title: 'The file\'s own tempo: with it the clip follows the score\'s tempo map (musical mode)' }, h('span', { class: 'lbl' }, 'File tempo (BPM)'),
        num(w && w.source_bpm ? w.source_bpm : '', { min: 20, max: 400, step: 0.1, placeholder: 'off' }, (x) => put({ markers: mk, source_bpm: x >= 20 ? x : null }, 'file tempo'))),
      mk.length ? grid : h('div', { class: 'note' }, 'No markers.'),
      h('button', { class: 'clip-small', disabled: !inside, title: inside ? 'Pin what plays at the playhead to its beat; then change the beat to move it' : 'Put the playhead inside the clip',
        onclick: () => {
          const f = fileSec(w, rel, secRel), next = [...mk, [+f.toFixed(4), +rel.toFixed(4)]].sort((a, b) => a[1] - b[1]);
          put({ markers: next, source_bpm: w && w.source_bpm }, 'add warp marker');
        } }, '+ Marker at the playhead'),
      w ? h('button', { class: 'clip-small', onclick: () => put({}, 'clear warp') }, 'Clear warp') : '');
  }

  function paint() {
    if (!cur) return;
    const n = c.clip(cur.t, cur.idx);
    if (!n) { body.replaceChildren(h('div', { class: 'note' }, 'This clip is no longer there.')); return; }
    const k = c.clock(), fd = c.fadeOf(cur.t, cur.idx) || {}, all = layersNow();
    const len = k.sec(n.t + n.d) - k.sec(n.t);
    const fades = h('div', { class: 'clip-fades' },
      h('label', { class: 'clip-field' }, h('span', { class: 'lbl' }, 'Fade in (s)'),
        num(+(fd.fade_in_s || 0).toFixed(3), { min: 0, max: +(len / 2).toFixed(3), step: 0.01 }, (x) => { c.setFade(cur.t.name, cur.idx, { fade_in_s: Math.max(0, Math.min(len / 2, x)) }); paint(); })),
      h('label', { class: 'clip-field' }, h('span', { class: 'lbl' }, 'Fade out (s)'),
        num(+(fd.fade_out_s || 0).toFixed(3), { min: 0, max: +(len / 2).toFixed(3), step: 0.01 }, (x) => { c.setFade(cur.t.name, cur.idx, { fade_out_s: Math.max(0, Math.min(len / 2, x)) }); paint(); })),
      (() => {
        const sel = h('select', { 'aria-label': 'Fade shape' }, ...SHAPES.map((s) => h('option', { value: s }, s)));
        sel.value = fd.shape || 'linear';
        sel.addEventListener('change', () => { c.setFade(cur.t.name, cur.idx, { shape: sel.value }); paint(); });
        return h('label', { class: 'clip-field' }, h('span', { class: 'lbl' }, 'Shape'), sel);
      })());
    const add = h('select', { 'aria-label': 'Layer to add' }, ...TYPES.map((x) => h('option', { value: x, disabled: x === 'varispeed' && all.some((l) => l.type === 'varispeed') }, LABELS[x])));
    const inside = c.playheadBeat() > n.t && c.playheadBeat() < n.t + n.d;
    // the lane a recording sits in (voice, music, sfx, ambience): picked on drop, the person's move is kept
    const inst = String(cur.t.instrument || '');
    const laneNow = cur.t.lane || (inst.startsWith('voice:') ? 'voice' : 'music');
    const lanes = (cur.t.audio || /^(audio|voice):/.test(inst)) && c.moveLane ? (() => {
      const sel = h('select', { 'aria-label': 'Lane' }, ...['voice', 'music', 'sfx', 'ambience'].map((x) => h('option', { value: x }, x === 'sfx' ? 'SFX' : x[0].toUpperCase() + x.slice(1))));
      sel.value = laneNow;
      sel.addEventListener('change', () => { if (sel.value !== laneNow) c.moveLane(cur.t, sel.value); });
      return h('label', { class: 'clip-field', title: cur.t.lane_by === 'person' ? 'You chose this lane' : 'Picked when the file was dropped; change it if it is wrong' },
        h('span', { class: 'lbl' }, 'Lane'), sel);
    })() : '';
    body.replaceChildren(
      h('div', { class: 'note' }, `${cur.t.name} · starts ${k.label(n.t)} · ${len.toFixed(2)} s · from ${(n.off || 0).toFixed(2)} s into the file`),
      fades,
      h('div', { class: 'clip-sec' }, 'Layers, applied in this order before the fades'),
      all.length ? h('div', { class: 'clip-lys' }, ...all.map((ly, i) => layerRow(ly, i, all))) : h('div', { class: 'note' }, 'No layers: the clip plays the file as it is.'),
      h('div', { class: 'clip-add' }, add, h('button', { onclick: () => put([...all, freshLayer(add.value)], `add ${LABELS[add.value].toLowerCase()}`) }, 'Add layer')),
      warpPart(n, k),
      h('div', { class: 'clip-actions' },
        h('button', { disabled: !inside, title: inside ? 'Cut the clip in two at the playhead' : 'Put the playhead inside the clip to split it',
          onclick: () => { if (c.split(cur.t.name, cur.idx, c.playheadBeat())) paint(); } }, 'Split at the playhead')),
      c.frozen(cur.t.name) ? h('div', { class: 'note' }, 'This part is frozen: these edits are heard here now, and in a render after it is unfrozen.') : '');
  }

  return {
    async open(t, idx) {
      cur = { t, idx };
      paint();
      await choose(`Clip · ${t.name}`, body, [{ label: 'Close', value: true, primary: true }]);
      cur = null;
    },
    refresh() { paint(); },
    current() { return cur ? { name: cur.t.name, idx: cur.idx } : null; },
  };
}
