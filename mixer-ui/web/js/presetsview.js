// presetsview.js - the Presets view of the studio: every preset kind of the engine in one place, edited in a form and
// heard while it changes. Three columns, nothing else:
//   left    search, the kinds (grouped) and the presets of the chosen kind (● the project's own, ○ shipped)
//   middle  the preset: its name, a few quick controls where a kind has them (a sampled instrument's sound and bank),
//           the whole preset as a form (or JSON)
//   right   the preview (Play, Live: every change re-renders through the engine and plays), a picture of what was heard,
//           GigaMIDI's numbers for a performance, and the engine's check of the preset as it stands
// Saving writes the project's own presets/<kind>/<name>.json (presetlib.py); a shipped preset is never written. Gate and
// chem presets are read-only here (a gate row is relaxed with gate_profiles.py relax), and a kind that has its own
// full designer (a room, an ambience, a hybrid, a voice) offers it as well.
import { api } from './api.js';
// presets kind -> the designer kind whose example (a shipped preset that passes its check) the JSON box can show
const EXK = { instruments: 'model', hybrids: 'hybrid', vocals: 'vocal', sfx: 'sfx', environments: 'environment', spaces: 'space' };
import { h } from './strip.js';
import { jsonBox } from './jsonbox.js';
import { fixRow } from './fixkit.js';
import { choose, startPreview, toast } from './ui.js';
import { treeForm } from './treeform.js';
import { expressiveView } from './expressive.js';
import { seg } from './synthkit.js';

const ORIGIN = { project: 'the project\'s own', library: 'from your library: every project reads it', shipped: 'shipped: saving writes a project copy' };

const PHRASES = [['melody', 'melody'], ['chord', 'chords'], ['low', 'bass line'], ['long', 'one long note'], ['drum', 'drum pattern']];

export function createPresetsView(cb) {
  const el = h('div', { class: 'rd pz' });
  const left = h('div', { class: 'rd-left' }), mid = h('div', { class: 'rd-mid' }), right = h('div', { class: 'rd-right' });
  el.append(left, mid, right);
  let cat = null, pid = null, kind = 'instruments', q = '', cur = null, P = null, saved = null, name = '', raw = false;
  let look = localStorage.getItem('presets.look') || 'knobs';   // how the preset is drawn: a rack of knobs or a form
  let problems = [], live = true, phrase = 'melody', room = '', send = 0.3, playing = null, lastBuf = null, lastMeta = null;
  let busy = false, err = '', tCheck = null, tLive = null, abort = null, seq = 0;

  const view = {
    el, label: 'Presets', noun: 'Preset', hint: 'Every preset kind of the engine: edit it and hear it change',
    title: () => (cur ? `${cur.kind}/${name || cur.name}` : ''),
    dirty: () => P != null && (JSON.stringify(P) !== saved || (cur && name !== cur.name)),
    isNew: () => false,
    status: () => ({ problems: problems.length }),
    // what the co-pilot and the control API read and write (wiring/studiocmds.js): the design open now, as JSON
    design: { get: () => P, set(d) { P = d; changed(true); }, problems: () => problems },
    async show(arg) {
      await ensure();
      if (arg && arg.kind) {
        if (arg.name) await pick(arg.kind, arg.name);
        else { kind = arg.kind; draw(); }
      } else draw();
    },
    hide() { stop(); },
    revert() { if (saved != null) { P = JSON.parse(saved); name = cur.name; changed(true); } },
    reset() { cat = null; pid = null; cur = null; P = null; saved = null; problems = []; lastBuf = null; },
    save,
    onKey(e) { if (e.code === 'Space') { e.preventDefault(); playing ? stop() : play(); } },
  };

  async function ensure() {
    if (cat && pid === cb.pid()) return;
    pid = cb.pid(); cat = await api.presets.catalog(pid);
  }

  async function pick(k, n) {
    if (view.dirty()) {
      const r = await choose('Unsaved changes', h('p', {}, `Preset "${view.title()}" has changes that are not saved.`), [
        { label: 'Stay', value: 'stay' }, { label: 'Discard changes', value: 'discard', danger: true }, { label: 'Save', value: 'save', primary: true }]);
      if (r === 'stay' || r == null) return;
      if (r === 'save' && !(await save())) return;
    }
    if (abort) { abort.abort(); abort = null; }
    busy = false;
    stop(); lastBuf = null; lastMeta = null; err = ''; raw = false;
    try {
      cur = await api.presets.open(pid, k, n);
      P = cur.preset; saved = JSON.stringify(P); name = cur.name; problems = cur.problems; kind = k;
    } catch (e) { toast(e.message, true); }
    draw(); cb.update();
    if (live && cur && cur.preview) hear();
  }

  async function save(opts = {}) {
    if (!cur || cur.read_only) return false;
    try {
      const r = await api.presets.save(pid, { kind: cur.kind, name, preset: P, from: cur.name, ...opts });
      problems = r.problems; toast(`Saved ${r.file}${r.backup ? ` (old file in ${r.backup})` : ''}${r.problems && r.problems.length ? ` with ${r.problems.length} engine problem(s)` : ''}`, !!(r.problems && r.problems.length));
      cat = await api.presets.catalog(pid);
      cur = Object.assign(cur, { name, origin: r.origin || 'project', source: r.file });
      saved = JSON.stringify(P); draw(); cb.update();
      if (cb.onSaved) cb.onSaved(cur.kind, name);
      return true;
    } catch (e) {
      const d = e.data || {};
      if (d.can_force) {                             // the engine refuses this preset: saving it anyway is a choice, not a default
        problems = d.problems || []; draw();
        const go = await choose('The engine refuses this preset', h('div', {}, h('ul', {}, ...problems.map((p) => h('li', {}, p))),
          h('p', {}, 'A preset with these problems can break the next render. Save it anyway?')),
        [{ label: 'Keep editing', value: false }, { label: 'Save anyway', value: true, danger: true }]);
        return go ? save(Object.assign({}, opts, { force: true })) : false;
      }
      if (d.exists) {
        const go = await choose(d.shadows ? 'Override a shipped preset?' : 'Replace the preset?', h('p', {}, `${(d.problems || [e.message]).join(' ')}${d.shadows ? '' : ' The old file is backed up to the project\'s .ui_backups/.'}`),
          [{ label: 'Cancel', value: false }, { label: d.shadows ? 'Make the override' : 'Replace', value: true, primary: true }]);
        return go ? save(Object.assign({}, opts, { overwrite: true })) : false;
      }
      toast(e.message, true); return false;
    }
  }

  // every change: check soon, and (Live) hear it soon after
  function changed(redraw) {
    cb.update(); drawLeft();
    if (redraw) drawMid();
    clearTimeout(tCheck); tCheck = setTimeout(recheck, 350);
    if (live && cur && cur.preview) { clearTimeout(tLive); tLive = setTimeout(hear, 650); }
  }
  async function recheck() {
    if (!cur) return;
    const my = ++seq;
    try { const r = await api.presets.check(pid, { kind: cur.kind, name: name || cur.name, preset: P }); if (my === seq) { problems = r.problems; drawRight(); cb.update(); } } catch { /* a check that fails says so on save */ }
  }

  // ---------------------------------------------------------------------------------------------- sound
  async function hear() {
    if (!cur || !cur.preview) return;
    if (abort) abort.abort();
    abort = new AbortController();
    busy = true; err = ''; drawRight();
    try {
      const wav = await api.presets.preview(pid, { kind: cur.kind, name: name || cur.name, preset: P, phrase, room: room || undefined, send }, abort.signal);
      lastMeta = wav.expressive;
      lastBuf = await cb.ctx().decodeAudioData(wav);
      busy = false; drawRight(); play();
    } catch (e) {
      if (e.name === 'AbortError') return;
      busy = false; err = e.message; drawRight();
    }
  }
  async function play() {
    if (!lastBuf) { hear(); return; }
    stop(); cb.stopMain();
    const ctx = cb.ctx();
    if (ctx.state === 'suspended') await ctx.resume();
    const s = ctx.createBufferSource();
    s.buffer = lastBuf; s.connect(ctx.monitor || ctx.destination);
    s.onended = () => { if (playing === s) { playing = null; drawPlay(); } };
    startPreview(s);
    playing = s; drawPlay();
  }
  function stop() { if (playing) { try { playing.stop(); } catch { /* */ } playing = null; } drawPlay(); }

  // ---------------------------------------------------------------------------------------------- drawing
  function draw() { drawLeft(); drawMid(); drawRight(); }

  function drawLeft() {
    if (!cat) { left.replaceChildren(); return; }
    const search = h('input', { class: 'pz-search', placeholder: 'Search every preset…', value: q, spellcheck: 'false' });
    search.addEventListener('input', () => { q = search.value.trim().toLowerCase(); drawList(); });
    search.addEventListener('keydown', (e) => e.stopPropagation());
    const kinds = h('div', { class: 'pz-kinds' }, ...cat.groups.map((g) => h('div', { class: 'pz-group' }, h('span', { class: 'pz-gl' }, g.label),
      ...g.kinds.map((k) => h('button', { class: `pz-k${k === kind && !q ? ' on' : ''}`, title: `${cat.kinds[k].items.length} preset(s)`, onclick: () => { kind = k; q = ''; drawLeft(); } },
        k, h('i', {}, cat.kinds[k].items.length))))));
    const list = h('div', { class: 'pz-list' });
    function drawList() {
      const rows = [];
      const kinds2 = q ? Object.keys(cat.kinds) : [kind];
      for (const k of kinds2) {
        for (const it of cat.kinds[k].items) {
          if (q && !(`${k} ${it.name} ${it.summary}`.toLowerCase().includes(q))) continue;
          const on = cur && cur.kind === k && cur.name === it.name;
          rows.push(h('button', { class: `rd-item${on ? ' on' : ''}`, title: it.summary, onclick: () => pick(k, it.name) },
            h('b', {}, h('span', { class: `pz-o ${it.origin}`, title: ORIGIN[it.origin] || ORIGIN.shipped }, it.origin === 'project' ? '●' : it.origin === 'library' ? '◆' : '○'), ' ', it.name,
              on && view.dirty() ? h('span', { class: 'rd-star' }, ' ●') : '', q ? h('span', { class: 'sub' }, `  ${k}`) : ''),
            it.summary ? h('span', { class: 'sub' }, it.summary) : ''));
        }
      }
      if (!rows.length) rows.push(h('div', { class: 'note' }, q ? 'Nothing matches.' : 'No presets of this kind.'));
      list.replaceChildren(...rows);
    }
    drawList();
    const k = cat.kinds[kind];
    const hadFocus = document.activeElement === search;
    left.replaceChildren(search, kinds, k && k.read_only && !q ? h('div', { class: 'note' }, k.read_only) : '', list);
    if (hadFocus && q) { search.focus(); search.setSelectionRange(q.length, q.length); }
    const on = list.querySelector('.rd-item.on'); if (on) on.scrollIntoView({ block: 'nearest' });
  }

  function drawMid() {
    if (!cur || !P) { mid.replaceChildren(h('div', { class: 'note' }, 'Choose a preset on the left: every kind of the engine is here.')); return; }
    const ro = !!cur.read_only;
    const nm = h('input', { class: 'pz-name', value: name, spellcheck: 'false', disabled: ro || undefined, title: 'Save under this name (a new name makes a new preset)' });
    nm.addEventListener('input', () => { name = nm.value.trim(); changed(false); });
    nm.addEventListener('keydown', (e) => e.stopPropagation());
    const head = h('div', { class: 'pz-head' },
      h('span', { class: 'pz-kind' }, cur.kind), nm,
      h('span', { class: `pz-orig ${cur.origin}`, title: ORIGIN[cur.origin] || ORIGIN.shipped }, cur.origin === 'project' ? 'project' : cur.origin === 'library' ? 'my library' : 'shipped · saving makes a project copy'),
      h('span', { class: 'grow' }),
      ro ? '' : h('button', { class: 'ds-x', title: 'Save this preset to your own library (~/.config/music-generator/presets/), read by every project. A shipped name is never taken.', onclick: () => save({ to: 'library' }) }, 'Save to my library'),
      cur.designer && cb.openDesigner ? h('button', { class: 'ds-x', title: 'The full designer of this kind', onclick: () => cb.openDesigner(cur.designer, cur.name) }, 'Open in designer') : '',
      seg([['knobs', '◎ Rack'], ['form', '☰ Form'], ['json', '{ } JSON']], raw ? 'json' : look, (v) => { raw = v === 'json'; if (!raw) { look = v; localStorage.setItem('presets.look', v); } drawMid(); },
        'Rack: every number a knob (the engine\'s range where it documents one). Form: every value as a field. JSON: the file'));
    const docs = cur.docs || {};
    const body = raw ? rawEditor() : treeForm(P, { onChange: () => changed(false), openDepth: 1, noAdd: ro, knobs: look === 'knobs' && !ro, doc: (p) => docs[p] });
    if (ro) body.querySelectorAll('input, textarea, select, button').forEach((x) => { x.disabled = true; });
    mid.replaceChildren(head, h('div', { class: 'sub pz-src' }, cur.source || ''), ro ? h('div', { class: 'note warn' }, cur.read_only) : '', quick(), materialsChart(), body);
  }

  // a sampled instrument: its sound and bank in two selects (the rest of the preset is the form below)
  function quick() {
    if (cur.kind !== 'instruments' || P.engine || cur.read_only) return '';
    const gm = h('select', {}, ...['', ...cat.gm].map((x) => h('option', { value: x }, x || '(as the part names it)')));
    gm.value = P.instrument || P.gm || '';
    gm.addEventListener('change', () => { delete P.gm; if (gm.value) P.instrument = gm.value; else delete P.instrument; changed(true); });
    const bank = h('select', {}, ...['', ...cat.banks].map((x) => h('option', { value: x }, x || '(the default bank)')));
    bank.value = P.soundfont || '';
    bank.addEventListener('change', () => { if (bank.value) P.soundfont = bank.value; else delete P.soundfont; changed(true); });
    return h('div', { class: 'pz-quick' }, h('label', {}, 'Sound ', gm), h('label', {}, 'Bank ', bank));
  }

  function materialsChart() {
    if (cur.kind !== 'materials' || !Array.isArray(P.bands_hz) || !P.surfaces) return '';
    const W = 640, H = 170, c = h('canvas', { class: 'pz-chart', width: W, height: H });
    const g = c.getContext('2d'), bands = P.bands_hz, names = Object.keys(P.surfaces);
    g.strokeStyle = '#2e3238'; g.fillStyle = '#969aa4'; g.font = '10px sans-serif';
    for (let i = 0; i <= 4; i++) { const y = 10 + (H - 30) * i / 4; g.beginPath(); g.moveTo(30, y); g.lineTo(W - 8, y); g.stroke(); g.fillText((1 - i / 4).toFixed(2), 2, y + 3); }
    bands.forEach((b, i) => g.fillText(b >= 1000 ? `${b / 1000}k` : b, 30 + i * (W - 50) / Math.max(1, bands.length - 1) - 6, H - 6));
    names.forEach((n, j) => {
      const a = P.surfaces[n]; if (!Array.isArray(a)) return;
      g.strokeStyle = `hsl(${(j * 47) % 360} 70% 65%)`; g.lineWidth = 1.5; g.beginPath();
      a.forEach((v, i) => { const x = 30 + i * (W - 50) / Math.max(1, bands.length - 1), y = 10 + (H - 30) * (1 - Math.min(1, v)); i ? g.lineTo(x, y) : g.moveTo(x, y); });
      g.stroke();
    });
    const legend = h('div', { class: 'rd-legend' }, ...names.map((n, j) => h('span', {}, h('i', { style: `background:hsl(${(j * 47) % 360} 70% 65%)` }), n)));
    return h('div', { class: 'rd-vw' }, h('div', { class: 'rd-vt' }, 'Absorption by band ', h('span', { class: 'sub' }, '(0 = a mirror, 1 = all absorbed; edit the numbers below)')), c, legend);
  }

  function rawEditor() {
    const kindOf = () => (EXK[cur.kind] ? (cur.kind === 'instruments' && P && P.layers ? 'hybrid' : EXK[cur.kind]) : null);
    return jsonBox({ get: () => P, set: (d) => { P = d; changed(true); }, toast,
      example: kindOf() ? () => api.design.example(cb.pid(), kindOf()) : null,
      templates: kindOf() ? () => api.design.templates(cb.pid(), kindOf()).then((r) => r.templates) : null,
      template: (name) => api.design.templates(cb.pid(), kindOf()).then((r) => ({ preset: r.presets[name], name })) });
  }


  const playBtn = h('button', { class: 'primary', onclick: () => (playing ? stop() : play()) }, '▶ Play');
  function drawPlay() { playBtn.textContent = playing ? '■ Stop' : busy ? '… rendering' : '▶ Play'; }

  function drawRight() {
    const kids = [];
    if (cur && cur.preview) {
      const lv = h('input', { type: 'checkbox', checked: live });
      lv.addEventListener('change', () => { live = lv.checked; if (live) hear(); });
      const ph = h('select', {}, ...PHRASES.map(([v, l]) => h('option', { value: v }, l))); ph.value = phrase;
      ph.addEventListener('change', () => { phrase = ph.value; hear(); });
      const rm = h('select', {}, h('option', { value: '' }, 'dry'), h('option', { value: 'project' }, "the score's space")); rm.value = room;
      rm.addEventListener('change', () => { room = rm.value; hear(); });
      const showPhrase = ['phrase', 'room', 'chain'].includes(cur.preview);
      kids.push(h('div', { class: 'panelhead' }, 'Preview'),
        h('div', { class: 'pz-ctl' }, playBtn, h('label', { title: 'Every change renders through the engine and plays' }, lv, ' Live'),
          h('button', { class: 'ds-x', onclick: hear, title: 'Render again' }, '↻')),
        showPhrase ? h('div', { class: 'pz-ctl' }, h('label', {}, 'Play ', ph), cur.preview === 'phrase' ? h('label', {}, ' in ', rm) : '') : '',
        wave(), err ? h('div', { class: 'note bad' }, err) : '', lastMeta && Object.keys(lastMeta.performed || {}).length ? expressiveView(lastMeta) : '',
        h('div', { class: 'note' }, { phrase: 'A short phrase on this instrument, rendered by the engine with the humanizer, as a part would be.',
          hit: 'One hit of this effect, as a part\'s note would trigger it.', call: 'The call as an ambience layer would place it (a few bouts).',
          groove: 'A kit pattern played with this pocket: its timing and velocity offsets per limb.', room: 'A piano phrase heard in this space through the engine\'s impulse response of it.',
          chain: 'A piano phrase played through this effect chain, rendered by the engine.' }[cur.preview]));
      drawPlay();
    } else if (cur) {
      kids.push(h('div', { class: 'panelhead' }, 'Preview'), h('div', { class: 'note' }, cur.kind === 'environments' ? 'An ambience is heard in its designer: Open in designer.' : `A ${cur.kind} preset has no sound of its own; it changes what the render does. Its check is below.`));
    }
    kids.push(h('div', { class: 'panelhead' }, 'Engine check'),
      !cur ? '' : problems.length ? h('ul', { class: 'pv-checks' }, ...problems.map((p) => h('li', { class: 'bad' }, p.replace(/^[a-z_]+\/[a-z0-9_]+: /, ''), fixRow(p.replace(/^[a-z_]+\/[a-z0-9_]+: /, ''), () => P, (c) => { P = c; changed(true); }))))
        : h('div', { class: 'note ok' }, '✓ presets.py validate finds nothing wrong with it.'));
    right.replaceChildren(...kids);
  }

  function wave() {
    const W = 300, H = 70, c = h('canvas', { class: 'pz-wave', width: W, height: H });
    const g = c.getContext('2d');
    g.fillStyle = '#141518'; g.fillRect(0, 0, W, H);
    if (!lastBuf) { g.fillStyle = '#6b6f78'; g.font = '11px sans-serif'; g.fillText(busy ? 'rendering…' : 'not rendered yet', 10, H / 2 + 4); return c; }
    const d = lastBuf.getChannelData(0), step = Math.max(1, Math.floor(d.length / W)), env = new Float32Array(W);
    for (let x = 0; x < W; x++) { let mx = 0; for (let i = x * step; i < Math.min(d.length, (x + 1) * step); i++) mx = Math.max(mx, Math.abs(d[i])); env[x] = mx; }
    const peak = Math.max(1e-6, ...env);                      // drawn to its own peak; the peak is written in dBFS
    g.fillStyle = busy ? '#3d4670' : '#7aa2ff';
    env.forEach((mx, x) => { const y = Math.max(1, mx / peak * (H - 8)); g.fillRect(x, (H - y) / 2, 1, y); });
    g.fillStyle = '#969aa4'; g.font = '10px sans-serif';
    g.fillText(`${lastBuf.duration.toFixed(1)} s · peak ${(20 * Math.log10(peak)).toFixed(1)} dBFS`, 6, H - 4);
    return c;
  }

  return view;
}
