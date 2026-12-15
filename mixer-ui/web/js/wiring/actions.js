// wiring/actions.js - action lists: record what you do in the mixer as named steps and play them back
// (scripts/actions.py, docs/MIXER-UI.md "Actions"). A step is one of the page's commands (control.js): a command run
// from the palette, a panel or the co-pilot is kept as itself; a click or a change on a control by hand is kept as
// ui.click / ui.set on that control's key. Playing a list runs the same commands with the same checks, so a step that
// reaches outside the page (turning a plugin on, saving a design) still asks you first. The lists are files under
// ~/.config/music-generator/actions, so an agent can write one and the page can play it.
//
// Commands: action.record, action.stop, action.save, action.list, action.show, action.run, action.delete, fx.print.
import { api } from '../api.js';
import { command, keyOf, on, run } from '../control.js';
import { h } from '../strip.js';

const READS = /\.(list|info|state|read|elements|commands|files|folders|get|problems|show|watch)$/;
const MAX_STEPS = 500;

export function installActionCommands({ menu, printChain, tracks, toast } = {}) {
  let rec = null;                    // {steps: []} while recording
  let playing = 0;                   // nested plays: nothing is recorded while a list plays

  const keep = (step) => {
    if (!rec || playing || rec.steps.length >= MAX_STEPS) return;
    const last = rec.steps[rec.steps.length - 1];
    if (last && step.name === 'ui.set' && last.name === 'ui.set' && last.args.key === step.args.key) last.args.value = step.args.value;
    else rec.steps.push(step);
    draw();
  };
  on('ran', ({ name, args }) => {
    if (name.startsWith('action.') || name.startsWith('ui.') || READS.test(name)) return;   // ui.* shows up as DOM events
    keep({ name, args: JSON.parse(JSON.stringify(args || {})) });
  });
  const mine = (el) => menu && menu.contains(el);
  document.addEventListener('click', (e) => {
    const el = e.target.closest && e.target.closest('button, [data-key], summary');
    if (!el || mine(el) || (el.localName === 'input')) return;
    keep({ name: 'ui.click', args: { key: keyOf(el) } });
  }, true);
  document.addEventListener('change', (e) => {
    const el = e.target;
    if (!el || mine(el) || !['input', 'select', 'textarea'].includes(el.localName) || el.type === 'file' || el.type === 'password') return;
    keep({ name: 'ui.set', args: { key: keyOf(el), value: el.type === 'checkbox' || el.type === 'radio' ? el.checked : el.value } });
  }, true);

  async function play(name, from = 0, stopOnError = true) {
    const doc = await api.actionGet(name);
    const results = [];
    playing++;
    try {
      for (let i = from; i < doc.steps.length; i++) {
        const s = doc.steps[i];
        try { results.push({ step: i, name: s.name, ok: true, result: await run(s.name, s.args || {}) }); }
        catch (e) {
          results.push({ step: i, name: s.name, ok: false, error: e.message || String(e) });
          if (stopOnError) break;
        }
      }
    } finally { playing--; }
    return { name, steps: doc.steps.length, ran: results.length, failed: results.filter((r) => !r.ok).length, results };
  }

  command('action.record', { title: 'Start recording what you do in the mixer as a list of steps (commands and control changes)',
    run: () => { rec = { steps: [] }; draw(); return { recording: true }; } });
  command('action.stop', { title: 'Stop recording; answers the steps recorded (save them with action.save)',
    run: () => { const steps = rec ? rec.steps : []; last = steps; rec = null; draw(); return { steps }; } });
  let last = [];
  command('action.save', { title: 'Save the steps just recorded (or the steps given) as an action list',
    args: { name: { type: 'string', required: true }, title: { type: 'string' }, steps: { type: 'array' }, overwrite: { type: 'boolean' } },
    run: async (a) => { const r = await api.actionSave({ name: a.name, title: a.title || '', steps: a.steps || last, overwrite: !!a.overwrite }); draw(); return r; } });
  command('action.list', { title: 'The saved action lists', run: async () => (await api.actions()).actions });
  command('action.show', { title: 'The steps of one action list', args: { name: { type: 'string', required: true } }, run: ({ name }) => api.actionGet(name) });
  command('action.run', { title: 'Play an action list: each step runs as its command, with the same checks',
    args: { name: { type: 'string', required: true }, from: { type: 'number', default: 0 }, stop_on_error: { type: 'boolean', default: true } },
    run: (a) => { if (playing > 4) throw new Error('action lists nest at most 4 deep'); return play(a.name, a.from, a.stop_on_error); } });
  command('action.delete', { title: 'Delete a saved action list', danger: true, args: { name: { type: 'string', required: true } },
    run: async ({ name }) => { const r = await api.actionDelete(name); draw(); return r; } });
  if (printChain) {
    command('fx.print', { title: 'Print a part\'s effect chain for the preview: the engine plays VST3s and render-only effects once into a file the page plays (docs/LIVE-PLUGINS.md)',
      args: { track: { type: 'string', required: true }, action: { type: 'string', enum: ['print', 'clear', 'toggle'], default: 'print' } },
      run: async ({ track, action }) => {
        const t = tracks().find((x) => x.name === track);
        if (!t) throw new Error(`no part "${track}"`);
        await printChain(t, action);
        return t.fx_print || null;
      } });
  }

  // the Actions menu in the top bar
  const body = menu ? menu.querySelector('.menubody') : null;
  async function draw() {
    if (!body) return;
    const recBtn = h('button', { class: rec ? 'on' : '', title: rec ? 'Stop recording' : 'Record what you do from now on' },
      rec ? `■ Stop (${rec.steps.length} step${rec.steps.length === 1 ? '' : 's'})` : '● Record');
    recBtn.addEventListener('click', async () => {
      if (!rec) { await run('action.record'); return; }
      const r = await run('action.stop');
      if (!r.steps.length) { toast && toast('Nothing was recorded'); return; }
      const name = window.prompt(`Save ${r.steps.length} step(s) as (lower case, digits, _):`, 'my_action');
      if (!name) return;
      try { await run('action.save', { name, title: '' }); toast && toast(`Saved the action list "${name}"`); }
      catch (e) { toast && toast(e.message, true); }
    });
    let list = [];
    try { list = (await api.actions()).actions; } catch { /* an older server */ }
    body.replaceChildren(recBtn, ...list.map((a) => {
      const go = h('button', { title: `Play its ${a.steps} step(s)` }, `▶ ${a.title || a.name}`);
      go.addEventListener('click', async () => {
        try { const r = await run('action.run', { name: a.name }); toast && toast(`${a.name}: ${r.ran - r.failed} of ${r.steps} step(s) ran${r.failed ? `; stopped at step ${r.results[r.results.length - 1].step + 1}: ${r.results[r.results.length - 1].error}` : ''}`, !!r.failed); }
        catch (e) { toast && toast(e.message, true); }
      });
      const del = h('button', { title: 'Delete this action list' }, '×');
      del.addEventListener('click', async () => { if (window.confirm(`Delete the action list "${a.name}"?`)) await run('action.delete', { name: a.name }); });
      return h('div', { class: 'row' }, go, del);
    }), list.length ? '' : h('div', { class: 'note' }, 'No action lists yet. Record one, or put a JSON file in ~/.config/music-generator/actions.'));
  }
  if (menu) menu.addEventListener('toggle', () => { if (menu.open) draw(); });
  return { draw, recording: () => !!rec };
}
