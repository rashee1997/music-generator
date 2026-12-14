// projectview.js - the Project view of the studio: what the timeline does not show. Delivery & space (the score's
// deliverables and the mix preset's immersive block: route, ambisonic order, decoder, head set, headphone bass,
// rotation, heights), the performance declaration (presets/performance/*.json) and the direction documents (direction
// sheet, composer brief, notes plan, emotion arc) and the project manifest (project.mgproj.json: a form built from its
// JSON Schema by schemaform.js, checked as you type by the server's validator, with the output licence chooser).
// Every value is the engine's (projectdocs.py sends the
// defaults, ranges and enums); a save writes the file (the old one is backed up) and shows the engine's own check.
// Delivery & space also maps a rendered AmbiX file (soundfield.js): where each band is heard against where each part
// was placed.
import { api } from './api.js';
import { h } from './strip.js';
import { choose, toast } from './ui.js';
import { treeForm } from './treeform.js';
import { num, sel, check, card } from './formkit.js';
import { knob } from './synthkit.js';
import { soundFieldPanel } from './soundfield.js';
import { pluginsPanel } from './plugins.js';
import { schemaForm } from './schemaform.js';
import { chooseLicense, licenses, licenseName } from './licensechooser.js';

const SPATIAL = '__spatial__';
const PLUGINS = '__plugins__';                 // the installed plugins (plugins.js): nothing to save
const clone = (x) => JSON.parse(JSON.stringify(x));
const schemas = {};                            // schema name -> the JSON Schema a form is built from

export function createProjectView(cb) {
  const el = h('div', { class: 'rd pv' });
  const left = h('div', { class: 'rd-left' }), mid = h('div', { class: 'rd-mid' }), right = h('div', { class: 'rd-right' });
  el.append(left, mid, right);
  let list = null, pid = null, cur = null, data = null, saved = null, problems = [], meta = null, raw = false;
  // cur: {kind: SPATIAL} or {kind, file, label}; data: what is edited; saved: its JSON when opened or saved

  const view = {
    el, label: 'Project', noun: 'Project setting', hint: 'Deliverables, spatial delivery, performance and the direction documents',
    title: () => (cur ? ({ [SPATIAL]: 'delivery & space', [PLUGINS]: 'plugins' }[cur.kind] || cur.file || cur.label) : ''),
    dirty: () => data != null && JSON.stringify(data) !== saved,
    isNew: () => false,
    status: () => ({ problems: problems.filter((p) => p.level !== 'WARN' && p.level !== 'INFO').length, warnings: problems.filter((p) => p.level === 'WARN').length }),
    // what the co-pilot and the control API read and write (wiring/studiocmds.js): the design open now, as JSON
    design: { get: () => data, set(d) { data = d; changed(true); }, problems: () => problems },
    async show(arg) {
      await ensure();
      if (arg && arg.kind && (!cur || cur.kind !== arg.kind || (arg.file && arg.file !== cur.file))) {
        const k = list.kinds.find((x) => x.kind === arg.kind);
        if (arg.kind !== SPATIAL && arg.kind !== PLUGINS && k && !k.files.length) { cur = { kind: arg.kind, file: null }; data = null; saved = null; draw(); return; }
        await pick(arg);
      } else if (!cur) await pick({ kind: SPATIAL });
      else draw();
    },
    hide() {},
    revert() { if (saved != null) { data = JSON.parse(saved); draw(); } },
    reset() { list = null; pid = null; cur = null; data = null; saved = null; problems = []; meta = null; },
    save,
  };

  async function ensure() {
    if (list && pid === cb.pid()) return;
    pid = cb.pid(); cur = null;
    list = await api.docs(pid);
  }

  async function pick(target) {
    if (view.dirty()) {
      const r = await choose('Unsaved changes', h('p', {}, `"${view.title()}" has changes that are not saved.`), [
        { label: 'Stay', value: 'stay' }, { label: 'Discard changes', value: 'discard', danger: true }, { label: 'Save', value: 'save', primary: true }]);
      if (r === 'stay' || r == null) return;
      if (r === 'save' && !(await save())) return;
    }
    cur = target; raw = false; problems = []; meta = null;
    try {
      if (target.kind === PLUGINS) {
        data = null;
      } else if (target.kind === SPATIAL) {
        meta = await api.spatial(pid);
        data = { targets: meta.requested == null ? null : [].concat(meta.requested), immersive: clone(meta.immersive) };
        problems = meta.problems.map((t) => ({ level: 'FAIL', text: t }));
      } else {
        const r = await api.doc(pid, target.kind, target.file);
        const k = list.kinds.find((x) => x.kind === target.kind) || {};
        if (k.schema && !schemas[k.schema]) schemas[k.schema] = await api.schema(k.schema);
        if (target.kind === 'manifest') await licenses();
        cur.file = r.file; meta = r;
        data = r.data; problems = r.problems || [];
      }
    } catch (e) { toast(e.message, true); data = null; }
    saved = data == null ? null : JSON.stringify(data);
    draw(); cb.update();
  }

  async function save() {
    if (!cur || data == null) return false;
    try {
      if (cur.kind === SPATIAL) {
        const body = {};
        if (meta && meta.mix_preset) body.immersive = data.immersive;
        if (JSON.stringify(data.targets) !== JSON.stringify(meta.requested ?? null)) body.targets = data.targets;
        const r = await api.spatialSave(pid, body);
        problems = r.problems.map((t) => ({ level: /check could not run/.test(t) ? 'FAIL' : 'WARN', text: t }));
        meta.requested = data.targets;
        toast(`Saved: ${r.written.join(', ')}${r.backup ? ` (old files in ${r.backup})` : ''}`);
      } else {
        const r = await api.docSave(pid, { kind: cur.kind, file: cur.file, data });
        if (cur.kind === 'manifest' && r.data) data = r.data;
        problems = r.problems; toast(`Saved ${r.file}${r.backup ? ` (old file in ${r.backup})` : ''}`);
      }
      saved = JSON.stringify(data); draw(); cb.update();
      if (cb.onSaved) cb.onSaved(cur.kind);
      return true;
    } catch (e) {
      problems = e.message.split('; ').map((t) => ({ level: 'FAIL', text: t }));
      draw(); cb.update(); toast('Not saved: the engine refused it (see the checks)', true);
      return false;
    }
  }

  async function create(k) {
    let name = k.kind;
    if (k.many) {
      const inp = h('input', { value: 'performance_alt', spellcheck: 'false' });
      const r = await choose(`New ${k.label} file`, h('div', {}, h('p', {}, 'A file name (letters, digits, _). It starts from the declaration the engine resolves now.'), inp),
        [{ label: 'Cancel', value: null }, { label: 'Create', value: 'ok', primary: true }]);
      if (r !== 'ok') return;
      name = inp.value.trim();
    }
    try {
      const r = await api.docSave(pid, { kind: k.kind, create: name });
      list = await api.docs(pid); toast(`Created ${r.file}`);
      await pick({ kind: k.kind, file: r.file, label: k.label });
    } catch (e) { toast(e.message, true); }
  }

  // ---------------------------------------------------------------------------------------------- drawing
  function draw() { drawLeft(); drawMid(); drawRight(); }

  function drawLeft() {
    const item = (label, sub, on, fn, star) => h('button', { class: `rd-item${on ? ' on' : ''}`, onclick: fn }, h('b', {}, label, star ? h('span', { class: 'rd-star' }, ' ●') : ''), h('span', { class: 'sub' }, sub));
    const dirtyHere = (k, f) => view.dirty() && cur && cur.kind === k && (!f || cur.file === f);
    const kids = [h('div', { class: 'lm-head' }, 'Render'),
      item('Delivery & space', 'deliverables, binaural / ambisonic / speakers, head set, heights', cur && cur.kind === SPATIAL, () => pick({ kind: SPATIAL }), dirtyHere(SPATIAL)),
      item('Plugins', 'installed effects, analyzers and panels', cur && cur.kind === PLUGINS, () => pick({ kind: PLUGINS }))];
    for (const k of (list ? list.kinds : [])) {
      if (k.kind === 'direction_sheet') kids.push(h('div', { class: 'lm-head' }, 'Direction'));
      if (k.kind === 'performance') kids.push(h('div', { class: 'lm-head' }, 'Performance & project'));
      if (!k.files.length) {
        kids.push(h('div', { class: 'rd-item pv-missing', title: k.hint }, h('b', {}, k.label), h('span', { class: 'sub' }, `no ${k.path}`),
          k.can_create ? h('button', { class: 'ds-x', onclick: () => create(k) }, '+ create') : ''));
        continue;
      }
      for (const f of k.files) kids.push(item(k.many ? f.split('/').pop() : k.label, k.many ? k.label : f, cur && cur.kind === k.kind && cur.file === f, () => pick({ kind: k.kind, file: f, label: k.label }), dirtyHere(k.kind, f)));
      if (k.many) kids.push(h('button', { class: 'ds-x', onclick: () => create(k), title: `Another ${k.label} file` }, `+ ${k.label} file`));
    }
    left.replaceChildren(...kids);
  }

  function drawRight() {
    const fail = problems.filter((p) => p.level !== 'WARN' && p.level !== 'INFO'), warn = problems.filter((p) => p.level === 'WARN'),
      info = problems.filter((p) => p.level === 'INFO');
    const li = (p) => h('li', { class: { WARN: 'warn', INFO: 'info' }[p.level] || 'bad' }, p.text);
    right.replaceChildren(
      h('div', { class: 'panelhead' }, 'Engine check'),
      !cur ? '' : problems.length ? h('ul', { class: 'pv-checks' }, ...fail.map(li), ...warn.map(li), ...info.map(li))
        : h('div', { class: 'note ok' }, saved == null ? '' : '✓ No problems from the engine\'s check of this file.'),
      h('div', { class: 'note' }, cur && cur.kind === PLUGINS
        ? 'Each manifest is checked by scripts/plugin_host.py (python scripts/plugin_host.py check); a plugin with problems is listed but not loaded.'
        : cur && cur.kind === SPATIAL
        ? 'Checked by render_targets (what the score asks for), mix_schema (every immersive key, range and enum) and, after the save, project_gate.immersive_problems (heights, head data, lifted tracks).'
        : 'Checked after the save by the same function the pipeline calls. A draft with problems is still written: the pipeline will refuse it until they are answered.'));
  }

  function drawMid() {
    if (!cur) { mid.replaceChildren(h('div', { class: 'note' }, 'Choose a setting on the left.')); return; }
    if (cur.kind === PLUGINS) { mid.replaceChildren(pluginsPanel(pid)); return; }
    if (data == null) {
      mid.replaceChildren(h('div', { class: 'note' }, meta && meta.text != null ? 'This file is not valid JSON; fix it as text below and save.' : 'Nothing to edit.'),
        meta && meta.text != null ? rawEditor(meta.text) : '');
      return;
    }
    if (cur.kind === SPATIAL) { mid.replaceChildren(...spatialForm()); return; }
    const k = list.kinds.find((x) => x.kind === cur.kind) || {};
    const toggle = h('button', { class: 'ds-x', onclick: () => { raw = !raw; drawMid(); } }, raw ? 'Form' : 'JSON');
    const form = raw ? rawEditor(JSON.stringify(data, null, 2))
      : k.schema && schemas[k.schema] ? schemaForm(schemas[k.schema], data, { onChange: () => changed(false), schemaName: k.schema,
        custom: cur.kind === 'manifest' ? { 'output.license': licenseField } : {} })
        : treeForm(data, { onChange: changed, openDepth: 1 });
    mid.replaceChildren(h('div', { class: 'pv-head' }, h('b', {}, k.label), h('span', { class: 'sub grow' }, ` ${cur.file} — ${k.hint || ''}`), toggle), form);
  }

  // the output licence is the person's own choice: shown here, changed only by the chooser (never by a form save)
  function licenseField(out) {
    const lic = out.license;
    const chosen = out.chosen ? ` · chosen ${out.chosen.via === 'plan' ? 'when the plan was approved' : out.chosen.via === 'cli' ? 'on the command line' : 'in the mixer'}${out.chosen.words ? `: "${out.chosen.words}"` : ''}` : '';
    return h('div', { class: 'fk fk-wide sf-f', title: 'Under what terms the delivered audio goes out (references/data/licenses/output_licenses.json)' },
      h('span', { class: 'fk-l' }, 'Licence'),
      h('span', { class: 'fk-c' }, h('b', { class: lic ? '' : 'warn' }, lic ? licenseName(lic) : 'Not chosen yet: the plan step asks before the next render'),
        h('span', { class: 'sub' }, chosen), ' ',
        h('button', { onclick: async () => {
          if (view.dirty() && !(await save())) return;
          const res = await chooseLicense(pid, lic);
          if (!res) return;
          data = res.data; saved = JSON.stringify(data);
          problems = (res.problems || []).concat((res.credits || []).map((t) => ({ level: 'INFO', text: `credit: ${t}` })));
          draw(); cb.update();
        } }, lic ? 'Change…' : 'Choose…')));
  }

  function rawEditor(text) {
    const ta = h('textarea', { class: 'pv-raw', spellcheck: 'false' }, text);
    const msg = h('span', { class: 'sub' });
    ta.addEventListener('keydown', (e) => e.stopPropagation());
    ta.addEventListener('input', () => {
      try { const v = JSON.parse(ta.value); if (!v || typeof v !== 'object' || Array.isArray(v)) throw new Error('a document is a JSON object'); data = v; msg.textContent = ''; ta.classList.remove('bad'); changed(false); }
      catch (e) { msg.textContent = e.message; ta.classList.add('bad'); }
    });
    return h('div', { class: 'pv-rawbox' }, ta, msg);
  }

  function changed(redraw) { cb.update(); drawLeft(); if (redraw) drawMid(); }

  // ---------------------------------------------------------------------------------------------- delivery & space
  function spatialForm() {
    const I = data.immersive, D = meta.defaults, doc = (p) => meta.docs[p] || {};
    const at = (path) => path.split('.').reduce((o, k) => (o == null ? o : o[k]), I);
    const dflt = (path) => path.split('.').reduce((o, k) => (o == null ? o : o[k]), D);
    const put = (path, v) => { const ks = path.split('.'); let o = I; ks.slice(0, -1).forEach((k) => { o = o[k] || (o[k] = {}); }); o[ks[ks.length - 1]] = v; changed(false); badges(); };
    const tip = (path) => [doc(path).doc, dflt(path) != null && `engine default: ${JSON.stringify(dflt(path))}`].filter(Boolean).join('\n\n');
    const marks = [];
    const mark = (node, path) => { const b = h('span', { class: 'pv-own', title: 'Differs from the engine default: written into this project\'s mix preset' }, '●'); marks.push([b, path]); (node.querySelector('.fk-l') || node.querySelector('span')).append(b); return node; };
    const badges = () => marks.forEach(([b, p]) => { b.hidden = JSON.stringify(at(p)) === JSON.stringify(dflt(p)); });
    // a number with a range (the engine's, or the field's own) is a knob; one without a range stays a field
    const N = (label, path, o = {}) => {
      const lo = o.min ?? doc(path).low, hi = o.max ?? doc(path).high;
      if (lo == null || hi == null) return mark(num(label, () => at(path), (v) => put(path, v), { title: tip(path), ...o }), path);
      return mark(h('div', { class: 'pv-kn' }, knob({ label, value: at(path), def: dflt(path), min: lo, max: hi, unit: o.unit || (doc(path).unit !== '-' ? doc(path).unit : ''), step: o.step, help: tip(path), size: 40,
        onChange: (v) => put(path, v) })), path);
    };
    const S = (label, path, opts) => mark(sel(label, () => at(path), (v) => put(path, v), opts || doc(path).options || [], { title: tip(path) }), path);
    const C = (label, path) => mark(check(label, () => at(path), (v) => put(path, v), { title: tip(path) }), path);

    // deliverables
    const useDefault = data.targets == null;
    const chosen = new Set(useDefault ? meta.default_targets : data.targets);
    const tgt = meta.targets.map((t) => {
      const cbx = h('input', { type: 'checkbox', checked: chosen.has(t.name), disabled: useDefault || !t.buildable });
      cbx.addEventListener('change', () => { const s = new Set(data.targets); cbx.checked ? s.add(t.name) : s.delete(t.name); data.targets = meta.targets.map((x) => x.name).filter((n) => s.has(n)); changed(false); });
      return h('label', { class: `pv-tgt${t.buildable ? '' : ' off'}`, title: t.reason || t.summary }, cbx, h('b', {}, t.name), h('span', { class: 'sub' }, `${t.channels ? `${t.channels} ch · ` : ''}${t.summary}`));
    });
    const def = h('input', { type: 'checkbox', checked: useDefault });
    def.addEventListener('change', () => { data.targets = def.checked ? null : [...meta.default_targets]; changed(true); });
    const heads = ['', ...meta.headsets.filter((x) => x !== '')].map((x) => [x, x || '(engine default: the bundled set)']);
    const handled = ['enabled', 'engine', 'order', 'stereo_decode', 'stereo_layout', 'decoder', 'hrtf', 'bass_head', 'rotation', 'nfc', 'decoder_bands', 'height_by_role', 'max_elevation', 'min_height_tracks'];
    const rest = {}; Object.keys(I).filter((k) => !handled.includes(k)).forEach((k) => { rest[k] = I[k]; });
    const out = [
      h('div', { class: 'pv-head' }, h('b', {}, 'Delivery & space'), h('span', { class: 'sub grow' }, ` the score's output_targets and ${meta.mix_preset || '(no mix preset of its own)'} → immersive`)),
      meta.about ? h('div', { class: 'note' }, meta.about) : '',
      card('Deliverables (what a render writes)', [
        h('label', { class: 'fk fk-check', title: 'Leave output_targets out of the score: the shipped default list is built' }, def, h('span', {}, `Use the default (${meta.default_targets.join(', ')})`)),
        h('div', { class: 'pv-tgts' }, ...tgt)]),
      card('Placement engine', [
        C('Immersive placement (height, ambisonic bus)', 'enabled'),
        S('Engine', 'engine'), S('Stereo decode', 'stereo_decode'), S('Stereo layout', 'stereo_layout'), S('Speaker decoder', 'decoder'),
        C('Two-band speaker decoder (basic below the split, max-rE above)', 'decoder_bands.enabled'), N('Decoder band split', 'decoder_bands.crossover_hz', { unit: 'Hz' }),
        N('Ambisonic order', 'order', { step: 1 }), N('Max elevation', 'max_elevation', { unit: '°' }), N('Lifted tracks at least', 'min_height_tracks', { step: 1 })]),
      card('Headphones (binaural)', [
        S('Head set (HRTF)', 'hrtf.dataset', heads), C('Symmetrise the head set (a centre stays centred)', 'hrtf.symmetrise'),
        S('Without head data', 'hrtf.fallback'), C('Diffuse-field EQ', 'hrtf.diffuse_eq'),
        C("Match the head set's interaural coherence", 'hrtf.covariance_constraint'), C('Keep the bass out of the head filter', 'bass_head.enabled'),
        N('HRTF transition', 'hrtf.f_trans_hz', { unit: 'Hz' }), N('Bass crossover', 'bass_head.crossover_hz', { unit: 'Hz' }), N('Bass gain', 'bass_head.gain_db', { unit: 'dB' })]),
      card('Ambisonic deliverable (AmbiX)', [
        C('Rotate the delivered field', 'rotation.enabled'), C('Near-field compensation', 'nfc.enabled'),
        N('Yaw', 'rotation.yaw_deg', { unit: '°', min: -180, max: 180 }), N('Pitch', 'rotation.pitch_deg', { unit: '°', min: -90, max: 90 }), N('Roll', 'rotation.roll_deg', { unit: '°', min: -180, max: 180 }),
        N('NFC reference', 'nfc.ref_m', { unit: 'm' }), N('NFC max distance', 'nfc.max_m', { unit: 'm' }), N('NFC max gain', 'nfc.max_gain_db', { unit: 'dB' })], { closed: !I.enabled }),
      card('Where the sound is (an AmbiX deliverable, mapped)', [soundFieldPanel(pid, () => (cb.placements ? cb.placements() : []))], { closed: true }),
      card('Height by role (degrees)', [treeForm(I.height_by_role || (I.height_by_role = {}), { onChange: () => changed(false), noAdd: false })], { closed: true }),
      card('Everything else in the block', [treeForm(rest, { onChange: () => { Object.assign(I, rest); changed(false); }, doc: (p) => doc(p), openDepth: 0, noAdd: true, knobs: true })], { closed: true }),
    ];
    badges();
    return out;
  }

  return view;
}
