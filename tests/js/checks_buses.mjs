// checks_buses.mjs - buses, groups, VCAs, sends and sidechains: added by command and from the console, folded into
// the preview's level (mod.values on gain_db), refused when wrong, shown in a save plan, and all undone at the end so
// the project is left as it was.
export default async function ({ window, document }) {
  const m = window.mixer, out = { failed: {} };
  const fail = (k, v) => { out.failed[k] = v; };
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  for (const n of ['bus.list', 'bus.add', 'bus.set', 'bus.remove', 'route.set', 'send.set'])
    if (!m.list().some((c) => c.name === n)) fail('command', n);
  await m.run('edit.clear_history');
  const parts = await m.run('track.list'), t0 = parts[0], t1 = parts[1] || parts[0];
  const level = async (t) => (await m.run('mod.values', { track: t, param: 'gain_db', from_s: 1, to_s: 2, points: 2 })).values[0][1] ?? 0;
  const before = await level(t0.name);
  // a group at -6 dB and a VCA at -3 dB: the part plays 9 dB down in the preview
  const g = await m.run('bus.add', { kind: 'submix', gain_db: -6 });
  out.group = g.added;
  await m.run('bus.add', { kind: 'vca', name: 'Strings', gain_db: -3 });
  await m.run('route.set', { track: t0.name, out: g.added, vca: 'Strings' });
  out.level = { before, after: await level(t0.name) };
  if (Math.abs(out.level.after - (before - 9)) > 0.01) fail('fold', JSON.stringify(out.level));
  const L = await m.run('bus.list');
  out.fold = L.fold_db;
  if (Math.abs((L.fold_db[t0.name] || 0) + 9) > 0.01) fail('bus.list fold', JSON.stringify(L.fold_db));
  // an aux with a send before the fader, and a sidechain
  const aux = await m.run('bus.add', { kind: 'aux', room: 'plate' });
  await m.run('send.set', { track: t0.name, bus: aux.added, level_db: -12, pre: true });
  if (t1.name !== t0.name) await m.run('route.set', { track: t0.name, duck: { by: t1.name, db: -8 } });
  const r = (await m.run('bus.list')).routing[t0.name];
  out.route = r;
  if (r.out !== g.added || r.vca !== 'Strings' || !r.sends || r.sends[0].level_db !== -12 || !r.sends[0].pre) fail('route', JSON.stringify(r));
  // a rename follows into every route; a mute silences the group's parts in the preview
  await m.run('bus.set', { name: g.added, rename: 'Drums' });
  if ((await m.run('bus.list')).routing[t0.name].out !== 'Drums') fail('rename', 'route did not follow');
  await m.run('bus.set', { name: 'Drums', mute: true });
  out.muted = await level(t0.name);
  if (out.muted > -59) fail('mute', String(out.muted));
  // wrong ones are refused and change nothing
  const H0 = (await m.run('edit.history')).undo.length;
  for (const [cmd, args] of [['route.set', { track: t0.name, out: aux.added }], ['send.set', { track: t0.name, bus: 'Drums', level_db: 0 }],
    ['bus.set', { name: 'Drums', out: 'Drums' }], ['bus.add', { kind: 'submix', name: 'master' }]]) {
    let refused = false;
    try { await m.run(cmd, args); } catch { refused = true; }
    if (!refused) fail('refuse', `${cmd} ${JSON.stringify(args)}`);
  }
  if ((await m.run('edit.history')).undo.length !== H0) fail('refused changed history', '');
  // the console: a strip per bus, and the routing panel of a part
  await m.run('panel.open', { panel: 'mixer' });
  const dock = document.getElementById('dock-mixer');
  out.busStrips = dock.querySelectorAll('.mx-strip.bus').length;
  if (out.busStrips !== 3) fail('bus strips', String(out.busStrips));
  const btn = dock.querySelector(`.mx-strip[data-part="${CSS.escape ? CSS.escape(t0.name) : t0.name}"] .mx-route-btn`) || dock.querySelector('.mx-route-btn');
  if (btn) btn.click(); else fail('route button', 'none');
  const panel = dock.querySelector('.mx-routebox');
  out.panel = panel ? panel.querySelectorAll('.mx-rrow').length : 0;
  if (!panel || out.panel < 4) fail('route panel', String(out.panel));
  const addAux = [...dock.querySelectorAll('.mx-add button')].find((b) => /Aux/.test(b.textContent));
  if (addAux) addAux.click(); else fail('add button', 'none');
  out.afterClick = (await m.run('bus.list')).buses.length;
  if (out.afterClick !== 4) fail('add click', String(out.afterClick));
  // the save plan writes buses and routing into the score
  const plan = await m.run('project.plan');
  out.plan = { ok: plan.ok, keys: plan.changes.map((c) => c.key), problems: plan.problems };
  if (!out.plan.keys.includes('buses') || !out.plan.keys.includes('routing')) fail('plan', JSON.stringify(out.plan));
  if (!plan.ok && !(plan.problems || []).every((p) => /fx engine unavailable/.test(p))) fail('plan ok', JSON.stringify(plan.problems));
  // undo everything: nothing left
  const H = await m.run('edit.history');
  await m.run('edit.jump', { steps: -H.undo.length });
  const left = await m.run('bus.list');
  out.left = { buses: left.buses.length, routes: Object.keys(left.routing).length, unsaved: m.state().project.unsaved, level: await level(t0.name) };
  if (out.left.buses || out.left.routes || out.left.unsaved || Math.abs(out.left.level - before) > 0.01) fail('left', JSON.stringify(out.left));
  if (dock.querySelectorAll('.mx-strip.bus').length) fail('strips after undo', String(dock.querySelectorAll('.mx-strip.bus').length));
  await m.run('edit.clear_history');
  await wait(100);
  return out;
}
