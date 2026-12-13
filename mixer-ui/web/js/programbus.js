// programbus.js - "Listen as the program" for a film cue: the mix heard as the dialogue program will be, live.
// The curves come from the server (mixer-ui/api/program.py, the render's own duck, band split and swell); the audio
// runs through the program bus of preview_dsp.wasm (audio.js setProgram, program-worklet.js). The strip shows the
// BS.1770 meter of what is heard (momentary, short-term, integrated, sample peak) and the short-term loudness over
// the cue against the delivery profile's target. What the live path leaves out is listed under the strip.
import { h } from './strip.js';

export function createProgramStrip(audio, api, cb) {
  let pid = null, on = false, duck = true, bedTrim = 0, guideTrim = 0, curves = null, hist = [], drawQueued = false;
  const btn = (txt, title, fn) => h('button', { class: 'pill', title, onclick: fn }, txt);
  const onBtn = btn('Listen as the program', 'Hear the mix ducked under the film\'s dialogue, as the render will mix it (live, in the browser)', toggle);
  const duckBtn = btn('Duck', 'The duck and the speech-band carve on or off (A/B)', () => { duck = !duck; levels(); });
  const range = (title, fn) => h('input', { type: 'range', min: -12, max: 12, step: 0.5, value: 0, title, oninput: (e) => { fn(Number(e.target.value)); levels(); } });
  const bedIn = range('Bed level trim (dB), on top of the level the render gives the bed', (v) => { bedTrim = v; });
  const guideIn = range('Guide voice trim (dB)', (v) => { guideTrim = v; });
  const val = (title) => h('b', { class: 'mono prog-val', title }, '–');
  const mEl = val('Momentary loudness (400 ms), LUFS'), sEl = val('Short-term loudness (3 s), LUFS'),
    iEl = val('Integrated loudness since play or seek, gated (BS.1770), LUFS'), pEl = val('Sample peak, dBFS (not a true peak)'),
    gEl = val('Duck now: full band / speech band, dB');
  const tgtEl = h('span', { class: 'sub' });
  const graph = h('canvas', { class: 'prog-graph', title: 'Short-term loudness over the cue (line) against the target (dashed)' });
  const diff = h('div', { class: 'note prog-diff' });
  const el = h('div', { class: 'prog-strip' },
    h('div', { class: 'panelhead' }, 'Program', onBtn, duckBtn,
      h('label', { class: 'sub' }, 'bed ', bedIn), h('label', { class: 'sub' }, 'guide ', guideIn), h('span', { class: 'grow' }), tgtEl),
    h('div', { class: 'prog-meters' }, h('span', { class: 'sub' }, 'M'), mEl, h('span', { class: 'sub' }, 'S'), sEl,
      h('span', { class: 'sub' }, 'I'), iEl, h('span', { class: 'sub' }, 'peak'), pEl, h('span', { class: 'sub' }, 'duck'), gEl),
    graph, diff);
  new ResizeObserver(() => draw()).observe(graph);

  function render() {
    onBtn.classList.toggle('on', on);
    duckBtn.classList.toggle('on', duck); duckBtn.disabled = !on;
    bedIn.disabled = guideIn.disabled = !on;
    el.hidden = !pid;
    tgtEl.textContent = curves ? `target ${curves.target.lufs} LUFS (${curves.target.mode.replace('_', ' ')}), ${curves.target.true_peak_db} dBTP` : '';
    diff.replaceChildren(...(on && curves ? curves.differences.map((d) => h('div', {}, d)) : []));
  }
  function levels() { if (on && curves) audio.setProgramLevels(duck, curves.bed_db + bedTrim, guideTrim); render(); }

  async function load(id) {
    if (id === pid) return;                // the same cue's picture again (an analysis): keep listening
    if (on) await audio.setProgram(null);
    pid = id; on = false; curves = null; hist = []; render(); draw();
  }

  async function toggle() {
    if (on) { await audio.setProgram(null); on = false; return render(); }
    onBtn.disabled = true; onBtn.textContent = 'Preparing…';
    try {
      const ctx = audio.ensure();
      curves = await api.program(pid, ctx.sampleRate);
      const res = await fetch(api.url(`/api/project/${pid}/picture/${curves.guide}`));
      if (!res.ok) throw new Error('the guide voice could not be fetched');
      const guide = await ctx.decodeAudioData(await res.arrayBuffer());
      await audio.setProgram(curves, guide, onMeters);
      on = true; hist = []; levels();
    } catch (e) { cb.toast && cb.toast(`Program bus: ${e.message}`, true); on = false; }
    onBtn.disabled = false; onBtn.textContent = 'Listen as the program'; render();
  }

  function onMeters(m, running) {
    const f = (x) => (x <= -119 ? '–' : x.toFixed(1));
    mEl.textContent = f(m[0]); sEl.textContent = f(m[1]); iEl.textContent = f(m[2]); pEl.textContent = f(m[3]);
    gEl.textContent = `${f(m[4])} / ${f(m[5])}`;
    if (curves) iEl.classList.toggle('warn', m[2] > -119 && Math.abs(m[2] - curves.target.lufs) > 2);
    if (running && m[1] > -119) {
      if (hist.length && m[7] < hist[hist.length - 1][0]) hist = [];      // a seek back starts a new pass
      hist.push([m[7], m[1], m[0]]);
      if (hist.length > 20000) hist.splice(0, 5000);
      if (!drawQueued) { drawQueued = true; requestAnimationFrame(() => { drawQueued = false; draw(); }); }
    }
  }

  function draw() {
    const w = graph.clientWidth, H = graph.clientHeight, k = window.devicePixelRatio || 1;
    if (!w || !H) return;
    if (graph.width !== Math.round(w * k) || graph.height !== Math.round(H * k)) { graph.width = Math.round(w * k); graph.height = Math.round(H * k); }
    const g = graph.getContext('2d'); g.setTransform(k, 0, 0, k, 0, 0); g.clearRect(0, 0, w, H);
    if (!curves) return;
    const lo = -48, hi = -6, dur = Math.max(1, curves.duration_s);
    const x = (t) => 28 + (w - 32) * t / dur, y = (l) => 4 + (H - 8) * (hi - Math.max(lo, Math.min(hi, l))) / (hi - lo);
    g.font = '10px system-ui'; g.fillStyle = '#888';
    for (const l of [-12, -24, -36]) { g.fillText(String(l), 2, y(l) + 3); g.fillStyle = 'rgba(255,255,255,0.06)'; g.fillRect(28, y(l), w - 32, 1); g.fillStyle = '#888'; }
    g.setLineDash([4, 4]); g.strokeStyle = '#d9a441'; g.beginPath(); g.moveTo(28, y(curves.target.lufs)); g.lineTo(w - 4, y(curves.target.lufs)); g.stroke(); g.setLineDash([]);
    for (const [col, j] of [['rgba(111,211,255,0.35)', 2], ['#6fd3ff', 1]]) {
      g.strokeStyle = col; g.lineWidth = j === 1 ? 1.5 : 1; g.beginPath();
      hist.forEach((p, i) => (i ? g.lineTo(x(p[0]), y(p[j])) : g.moveTo(x(p[0]), y(p[j]))));
      g.stroke();
    }
  }

  render();
  return { el, load };
}
