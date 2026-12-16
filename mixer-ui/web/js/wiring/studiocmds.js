// wiring/studiocmds.js - the full-screen designers (studio.js) through the control API, so a panel that drives the page
// (the AI co-pilot, copilot.js) can design the way the person does: open a designer (studio.open), read the design it
// holds as JSON, change it, read the engine's problems and save it. Every change goes through the view's own hooks,
// so the page draws it, checks it and previews it exactly as after an edit by hand; nothing is written until
// studio.save (marked danger: the panel asks first) or the designer's own Save button.
import { command } from '../control.js';

const clone = (v) => (v == null ? v : JSON.parse(JSON.stringify(v)));

// a dotted path: "layers.0.gain_db" (numbers index lists)
function walk(doc, path, make) {
  const keys = String(path).split('.').filter((k) => k !== '');
  if (!keys.length) throw new Error('studio: an empty path');
  let o = doc;
  for (let i = 0; i < keys.length - 1; i++) {
    const k = Array.isArray(o) ? Number(keys[i]) : keys[i];
    if (o[k] == null || typeof o[k] !== 'object') {
      if (!make) throw new Error(`studio: nothing at "${keys.slice(0, i + 1).join('.')}"`);
      o[k] = /^\d+$/.test(keys[i + 1]) ? [] : {};
    }
    o = o[k];
  }
  const last = keys[keys.length - 1];
  return [o, Array.isArray(o) ? Number(last) : last];
}

// a patch: objects merge key by key, null deletes a key, anything else (lists too) replaces
function merge(into, patch) {
  for (const [k, v] of Object.entries(patch)) {
    if (v === null) delete into[k];
    else if (v && typeof v === 'object' && !Array.isArray(v) && into[k] && typeof into[k] === 'object' && !Array.isArray(into[k])) merge(into[k], v);
    else into[k] = clone(v);
  }
  return into;
}

export function installStudioCommands(studio) {
  const st = () => {
    const s = studio();
    if (!s) throw new Error('the designers are not ready yet');
    return s;
  };
  const shown = (view) => {
    const s = st();
    if (!s.isOpen()) throw new Error('no designer is open: studio.open {view} first');
    if (view && view !== s.current()) throw new Error(`the ${s.current()} designer is open, not ${view}: studio.open {view: "${view}"} first`);
    const v = s.view();
    if (!v.design) throw new Error(`the ${s.current()} designer has no design to read or write`);
    return { s, v };
  };
  const VIEW = { view: { type: 'string', desc: 'the designer you expect to be open (a check; leave out for the one open)' } };

  command('studio.state', { title: 'Which designer is open and, for each, what it edits, whether it is saved and its problem counts', group: 'studio', run: () => {
    const s = st();
    return { open: s.current(), views: s.views().map((id) => s.describe(id)) };
  } });

  command('studio.get', { title: 'The design open in the designer, as JSON (or the part at a dotted path), with its problems', group: 'studio',
    args: Object.assign({ path: { type: 'string', desc: 'a dotted path inside the design, e.g. "layers.0" (leave out for all of it)' } }, VIEW),
    run: ({ view, path }) => {
      const { s, v } = shown(view);
      const doc = v.design.get();
      if (doc == null) return Object.assign(s.describe(), { design: null, note: 'nothing is open in this designer yet: pick or start a design (studio.open with from, or its own buttons)' });
      let part = doc;
      if (path) { const [o, k] = walk(doc, path, false); part = o[k]; }
      return Object.assign(s.describe(), { path: path || null, design: clone(part), problems: clone(v.design.problems()) });
    } });

  command('studio.set', { title: 'Change the design open in the designer: the whole design, a patch merged into it, or one value at a dotted path. Drawn, checked and previewed like an edit by hand; written only by studio.save', group: 'studio',
    args: Object.assign({
      design: { type: 'object', desc: 'the whole design, replacing what is open' },
      patch: { type: 'object', desc: 'merged into the design: objects merge, null deletes a key, lists and values replace' },
      path: { type: 'string', desc: 'with value: a dotted path to set, e.g. "layers.0.gain_db"' },
      value: { type: 'any', desc: 'with path: the new value (null deletes it)' },
    }, VIEW),
    run: ({ view, design, patch, path, value }) => {
      const { s, v } = shown(view);
      const ways = [design != null, patch != null, path != null].filter(Boolean).length;
      if (ways !== 1) throw new Error('studio.set takes one of design, patch, or path with value');
      const now = v.design.get();
      if (now == null && !design) throw new Error('nothing is open in this designer yet: give the whole design, or open one first');
      let next;
      if (design) next = clone(design);
      else if (patch) next = merge(clone(now), patch);
      else {
        next = clone(now);
        const [o, k] = walk(next, path, true);
        if (value === null || value === undefined) { if (Array.isArray(o)) o.splice(k, 1); else delete o[k]; } else o[k] = clone(value);
      }
      v.design.set(next);
      s.update();
      return Object.assign(s.describe(), { note: 'the engine checks the change in the background: studio.get shows its problems in a moment' });
    } });

  const tbView = () => { const { v } = shown('instrument'); if (!v.testbed) throw new Error('the instrument designer has no test setup'); return v.testbed; };
  command('studio.testbed.get', { title: 'The instrument designer\'s test setup as JSON (testbed/1): its rack (EQ, effects, room), placement (azimuth, elevation, distance, width) and arrangement parts', group: 'studio',
    run: () => clone(tbView().get()) });
  command('studio.testbed.set', { title: 'Replace the instrument designer\'s test setup (testbed/1). Checked first: a refused setup changes nothing and its problems are the error. Not saved in the instrument', group: 'studio',
    args: { testbed: { type: 'object', desc: '{format: "testbed/1", name, bpm, instruments: {<name>: whole instrument/2 or hybrid preset}, rack: {on, eq: {low_db, mid_db, mid_hz, high_db}, fx: [{type, mix, ...params}], room: {preset, amount}}, place: {azimuth, elevation, distance, width}, parts: [{name, instrument ("@design" | "inst:<name>" | "sfz:<library>/<instrument>" | a GM name), notes: [[beat, beats, midi, vel 0..1]], dynamics: [[beat, 0..1.5]], gain_db, rack, place}]}. Read studio.testbed.guide first for every key, range and effect' } },
    run: async ({ testbed }) => clone(await tbView().set(clone(testbed))) });
  command('studio.testbed.guide', { title: 'The plain instructions for writing a test setup: allowed keys and ranges, inline invented instruments and how to cite sources, SFZ and SF2 parts, every effect with its parameters, EQ bands, rooms, placement, limits, saving and exports. Read it before studio.testbed.set', group: 'studio',
    args: {}, run: async () => ({ guide: await tbView().guide() }) });
  command('studio.testbed.play', { title: 'Render and play the test setup\'s arrangement (each part through its own rack and placement, then the test rack)', group: 'studio',
    run: async () => { await tbView().play(); return { playing: true }; } });

  command('studio.save', { title: 'Save the design open in the designer into the project (its Save button)', group: 'studio', danger: true, args: VIEW,
    run: async ({ view }) => {
      const { s } = shown(view);
      const ok = await s.save();
      return Object.assign(s.describe(), { saved: !!ok });
    } });

  command('studio.revert', { title: 'Throw away the open design\'s unsaved changes (back to its last saved state)', group: 'studio', args: VIEW,
    run: ({ view }) => { const { s } = shown(view); s.revert(); return s.describe(); } });
}
