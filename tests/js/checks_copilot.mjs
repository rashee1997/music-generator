// checks_copilot.mjs - the AI co-pilot panel (copilot.js) against a stand-in model service (tests/test_mixer_copilot.py):
// its button and settings, one reply that reads the project and changes a part through the commands, the refused
// ui.click, the reply's undo, the designer commands (wiring/studiocmds.js) and the chat kept per project.
export default async function ({ window, document, wait, until }) {
  const out = {};
  const m = window.mixer;
  out.button = !!document.getElementById('copilotbtn');
  await m.run('copilot.toggle', { open: true });
  await until(() => document.getElementById('copilot') && !document.getElementById('copilot').hidden, 2000);
  let st = null;
  for (let i = 0; i < 100 && !(st && st.model); i++) { st = await m.run('copilot.state'); await wait(50); }
  out.settings = st.model;

  const first = (await m.run('track.list'))[0];
  out.gain_before = first.gain_db;
  const r = await m.run('copilot.ask', { text: 'turn the first part down' });
  out.answer = r.answer;
  out.gain_after = (await m.run('track.get', { track: first.name })).gain_db;

  st = await m.run('copilot.state');
  const tools = st.messages.filter((x) => x.role === 'tool');
  out.refused_ui_click = tools.some((x) => x.is_error && /not open to the co-pilot/.test(x.content));
  const studioRes = tools.find((x) => /"views"/.test(x.content || ''));
  out.studio_state = studioRes ? JSON.parse(studioRes.content) : null;

  const undo = document.querySelector('#copilot .cp-undo');
  out.steps = undo ? Number((/\((\d+) step/.exec(undo.textContent) || [])[1]) : 0;
  if (undo) undo.click();
  await wait(200);
  out.gain_undone = (await m.run('track.get', { track: first.name })).gain_db;

  try { await m.run('studio.get', {}); out.studio_get_closed = 'answered'; } catch { out.studio_get_closed = 'refused'; }

  // a designer through the commands: open a preset in the Presets designer, read its design, change one value, read it back, revert
  try {
    await m.run('studio.open', { view: 'presets', with: { kind: 'cultures', name: 'afro_cuban' } });
    let g = null;
    for (let i = 0; i < 60 && !(g && g.design); i++) { g = await m.run('studio.get', {}); if (!g.design) { await wait(100); } }
    out.studio_room = { editing: g.editing, has_design: !!g.design };
    if (g.design) {
      const keys = Object.keys(g.design);
      await m.run('studio.set', { path: 'copilot_probe', value: 7 });
      out.studio_room.set = (await m.run('studio.get', { path: 'copilot_probe' })).design;
      out.studio_room.dirty = (await m.run('studio.state')).views.find((v) => v.view === 'presets').dirty;
      await m.run('studio.set', { patch: { copilot_probe: null } });
      out.studio_room.back = Object.keys((await m.run('studio.get', {})).design).length === keys.length;
      await m.run('studio.revert', {});
    }
    await m.run('studio.close');
  } catch (e) { out.studio_room = { error: String(e.message || e) }; }
  const ls = window.localStorage;
  const keys = [...Array(ls.length).keys()].map((i) => ls.key(i)).filter((k) => k && k.startsWith('copilot.chat.'));
  const raw = keys.map((k) => ls.getItem(k)).find((v) => v && v.includes('turn the first part down'));
  out.chat_kept = !!raw && raw.includes('turn the first part down') && !raw.includes('sk-');
  return out;
}
