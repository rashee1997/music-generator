// checks_modifiers.mjs - track modifiers and mix macros: added by command and from the Modifiers tab, heard in the
// part's effective lanes (mod.values), labelled undo steps, shown in a save plan, and all undone at the end so the
// project is left as it was.
export default async function ({ window, document }) {
  const m = window.mixer, out = { failed: {} };
  const fail = (k, v) => { out.failed[k] = v; };
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  for (const n of ['mod.list', 'mod.add', 'mod.set', 'mod.remove', 'mod.values', 'macro.list', 'macro.add', 'macro.set', 'macro.remove', 'project.plan'])
    if (!m.list().some((c) => c.name === n)) fail('command', n);
  await m.run('edit.clear_history');
  const t0 = (await m.run('track.list'))[0];
  // an LFO on pan, one cycle a beat, half the way each side
  const a = await m.run('mod.add', { track: t0.name, type: 'lfo', fields: { rate: '1', targets: [{ param: 'pan', amount: 0.5 }] } });
  out.added = a.id;
  if (a.modifiers.length !== 1) fail('add', JSON.stringify(a));
  const v = await m.run('mod.values', { track: t0.name, param: 'pan', from_s: 0, to_s: 4, points: 81 });
  const pans = v.values.map((p) => p[1]);
  out.pan = { moving: v.moving, lo: Math.min(...pans), hi: Math.max(...pans) };
  if (!v.moving || out.pan.hi < 0.45 || out.pan.lo > -0.45 || out.pan.hi > 0.5001 || out.pan.lo < -0.5001) fail('lfo pan', JSON.stringify(out.pan));
  let H = await m.run('edit.history');
  if (!/add lfo/.test(H.undo[0].label) || !H.undo[0].label.startsWith(t0.name)) fail('label', H.undo[0].label);
  // the Modifiers tab shows it, and its own button adds a second one
  await m.run('panel.open', { panel: 'mods' });
  await m.run('track.select', { track: t0.name }).catch(() => {});
  const dock = document.getElementById('dock-mods');
  out.cards = dock.querySelectorAll('.mod-card').length;
  if (dock.hidden || out.cards !== 1) fail('tab', `${dock.hidden} ${out.cards}`);
  if (!dock.querySelector('.mod-card .mod-line') || !dock.querySelector('.mod-card .mod-line').getAttribute('d')) fail('graph', 'no curve');
  const stepBtn = [...dock.querySelectorAll('.mod-addmenu button')].find((b) => /Step/.test(b.textContent));
  stepBtn.click();
  out.afterClick = { cards: dock.querySelectorAll('.mod-card').length, list: (await m.run('mod.list', { track: t0.name })).modifiers.map((x) => x.id) };
  if (out.afterClick.cards !== 2 || out.afterClick.list.length !== 2) fail('tab add', JSON.stringify(out.afterClick));
  const set = await m.run('mod.set', { track: t0.name, id: 'step1', patch: { depth: 0.5 } });
  if (set.modifiers[1].depth !== 0.5) fail('set', JSON.stringify(set.modifiers[1]));
  await m.run('mod.remove', { track: t0.name, id: 'step1' });
  // a macro at half moves the level by half its amount
  await m.run('macro.add', { name: 'Lift', value: 0.5, targets: [{ track: t0.name, param: 'gain_db', amount: -6 }] });
  const g = await m.run('mod.values', { track: t0.name, param: 'gain_db', from_s: 1, to_s: 2, points: 3 });
  out.gain = g.values.map((p) => p[1]);
  if (!g.moving || out.gain.some((x) => Math.abs(x - -3) > 1e-3)) fail('macro gain', JSON.stringify(g.values));
  const mc = await m.run('macro.set', { name: 'Lift', value: 1 });
  if (mc.macros[0].value !== 1) fail('macro set', JSON.stringify(mc));
  if (dock.querySelectorAll('.mod-macro').length !== 1) fail('macro tab', String(dock.querySelectorAll('.mod-macro').length));
  // the save plan writes them into the score and the engine takes them
  const plan = await m.run('project.plan');
  out.plan = { ok: plan.ok, keys: plan.changes.map((c) => c.key), problems: plan.problems };
  if (!plan.ok || !out.plan.keys.some((k) => /modifiers/.test(k)) || !out.plan.keys.some((k) => /macros/.test(k))) fail('plan', JSON.stringify(out.plan));
  // a bad modifier is refused by the plan
  await m.run('mod.add', { track: t0.name, type: 'lfo', fields: { rate: 'often' } });
  const bad = await m.run('project.plan');
  out.badRefused = !bad.ok;
  if (bad.ok) fail('bad modifier', JSON.stringify(bad.changes.slice(0, 3)));
  // undo everything: nothing left
  H = await m.run('edit.history');
  await m.run('edit.jump', { steps: -H.undo.length });
  out.left = { mods: (await m.run('mod.list', { track: t0.name })).modifiers.length, macros: (await m.run('macro.list')).macros.length, unsaved: m.state().project.unsaved };
  if (out.left.mods || out.left.macros || out.left.unsaved) fail('left', JSON.stringify(out.left));
  if (dock.querySelectorAll('.mod-card').length) fail('tab after undo', String(dock.querySelectorAll('.mod-card').length));
  await m.run('edit.clear_history');
  await wait(100);
  return out;
}
