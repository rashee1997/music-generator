// checks_busfx.mjs - a bus's effect chain edited by command and from its rack under the console, refused when the
// render could not run it; a group's header on the timeline that folds its parts away and opens again. Everything is
// undone at the end so the project is left as it was.
export default async function ({ window, document }) {
  const m = window.mixer, out = { failed: {} };
  const fail = (k, v) => { out.failed[k] = v; };
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  for (const n of ['bus.fx.types', 'bus.fx.list', 'bus.fx.add', 'bus.fx.set', 'bus.fx.remove', 'bus.fx.move', 'bus.fx.open', 'timeline.groups', 'timeline.fold'])
    if (!m.list().some((c) => c.name === n)) fail('command', n);
  await m.run('edit.clear_history');
  const parts = await m.run('track.list');
  const lanes0 = await m.run('timeline.lanes');
  // a group of the first two parts, an aux, a VCA
  const g = (await m.run('bus.add', { kind: 'submix', name: 'Band' })).added;
  await m.run('bus.add', { kind: 'aux', name: 'Verb', room: 'plate' });
  await m.run('bus.add', { kind: 'vca', name: 'Lead' });
  const members = parts.slice(0, Math.min(2, parts.length)).map((t) => t.name);
  for (const n of members) await m.run('route.set', { track: n, out: g });

  // ---------------------------------------------------------------- bus effects by command
  const types = await m.run('bus.fx.types');
  out.types = types.length;
  const pickType = (want) => types.find((t) => t.type === want) || types[0];
  const comp = pickType('compressor').type, del = pickType('delay').type;
  const spec = await m.run('bus.fx.types', { type: comp });
  const [pk, pm] = Object.entries(spec.params).find(([, v]) => typeof v.min === 'number' && typeof v.max === 'number' && v.max > v.min) || [];
  await m.run('bus.fx.add', { name: g, type: comp });
  await m.run('bus.fx.add', { name: g, type: del, mix: 0.3 });
  if (pk) {
    const mid = +(pm.min + (pm.max - pm.min) / 2).toFixed(3);
    const r = await m.run('bus.fx.set', { name: g, index: 1, params: { [pk]: mid } });
    if (r.fx[0].params[pk] !== mid) fail('set param', JSON.stringify(r.fx[0]));
  }
  const moved = await m.run('bus.fx.move', { name: g, index: 2, to: 1 });
  out.order = moved.fx.map((x) => x.type);
  if (moved.fx[0].type !== del || moved.fx[0].mix !== 0.3) fail('move', JSON.stringify(moved.fx));
  const L = await m.run('bus.fx.list', { name: g });
  if (L.fx.length !== 2) fail('list', JSON.stringify(L));
  // refused: an effect the library lacks, a value out of range, a VCA, a missing index; none of them changes history
  const H0 = (await m.run('edit.history')).undo.length;
  const bad = [['bus.fx.add', { name: g, type: 'no_such_effect' }], ['bus.fx.add', { name: 'Lead', type: comp }],
    ['bus.fx.remove', { name: g, index: 9 }], ['bus.fx.set', { name: g, index: 1, type: comp }]];
  if (pk) bad.push(['bus.fx.set', { name: g, index: 2, params: { [pk]: pm.max + Math.abs(pm.max - pm.min) + 1 } }]);
  for (const [cmd, args] of bad) {
    let refused = false;
    try { await m.run(cmd, args); } catch { refused = true; }
    if (!refused) fail('refuse', `${cmd} ${JSON.stringify(args)}`);
  }
  if ((await m.run('edit.history')).undo.length !== H0) fail('refused changed history', '');
  // the chain is in the score's buses, so a save writes it
  const B = (await m.run('bus.list')).buses.find((b) => b.name === g);
  if (!B || !B.fx || B.fx.length !== 2) fail('in buses', JSON.stringify(B));
  // the server's save check runs the chain through the fx engine's own check
  const plan = await m.run('project.plan');
  out.plan = { ok: plan.ok, problems: plan.problems };
  if (!plan.ok && !(plan.problems || []).every((p) => /fx engine unavailable/.test(p))) fail('plan', JSON.stringify(plan.problems));
  // a rename keeps the chain
  await m.run('bus.set', { name: g, rename: 'Band2' });
  if ((await m.run('bus.fx.list', { name: 'Band2' })).fx.length !== 2) fail('rename keeps fx', '');
  await m.run('bus.set', { name: 'Band2', rename: g });

  // ---------------------------------------------------------------- the rack under the console
  await m.run('panel.open', { panel: 'mixer' });
  const dock = document.getElementById('dock-mixer');
  const fxBtns = [...dock.querySelectorAll('.mx-strip.bus .mx-busfx')];
  out.fxButtons = fxBtns.length;                              // the group and the aux, not the VCA
  if (fxBtns.length !== 2) fail('fx buttons', String(fxBtns.length));
  const gBtn = dock.querySelector(`.mx-strip.bus[data-bus="${g}"] .mx-busfx`);
  if (gBtn) gBtn.click(); else fail('group fx button', 'none');
  let rack = dock.querySelector('.bfx');
  out.cards = rack ? rack.querySelectorAll('.bfx-card').length : 0;
  if (out.cards !== 2) fail('rack cards', String(out.cards));
  if ((await m.run('console.state')).fx_panel !== g) fail('state fx_panel', '');
  const add = rack && rack.querySelector('.bfx-add');
  if (add) { add.value = comp; add.dispatchEvent(new window.Event('change', { bubbles: true })); } else fail('add select', 'none');
  rack = dock.querySelector('.bfx');
  out.afterAdd = rack ? rack.querySelectorAll('.bfx-card').length : 0;
  if (out.afterAdd !== 3 || (await m.run('bus.fx.list', { name: g })).fx.length !== 3) fail('add from rack', String(out.afterAdd));
  const rm = rack && [...rack.querySelectorAll('.bfx-card')][2].querySelector('button[aria-label^="Remove"]');
  if (rm) rm.click(); else fail('remove button', 'none');
  if ((await m.run('bus.fx.list', { name: g })).fx.length !== 2) fail('remove from rack', '');
  const opened = await m.run('bus.fx.open', { name: 'Verb' });
  if (opened.fx_panel !== 'Verb' || !dock.querySelector('.bfx[data-bus="Verb"]')) fail('open by command', JSON.stringify(opened));
  await m.run('bus.fx.open', {});
  if (dock.querySelector('.bfx')) fail('close by command', '');

  // ---------------------------------------------------------------- the group on the timeline
  const groups = await m.run('timeline.groups');
  out.groups = groups;
  const G = groups.find((x) => x.group === g);
  if (!G || G.parts.length !== members.length || G.folded) fail('groups', JSON.stringify(groups));
  out.headers = document.querySelectorAll(`.tl-group[data-group="${g}"]`).length;
  if (out.headers !== 1) fail('header', String(out.headers));
  const inGroup = (await m.run('timeline.lanes')).filter((r) => r.group === g).map((r) => r.track);
  if (inGroup.length !== members.length) fail('lanes in group', JSON.stringify(inGroup));
  const folded = await m.run('timeline.fold', { group: g, folded: true });
  if (!folded.folded) fail('fold', JSON.stringify(folded));
  const lanesF = await m.run('timeline.lanes');
  out.foldedRows = lanesF.length;
  if (lanesF.length !== lanes0.length - members.length || lanesF.some((r) => members.includes(r.track))) fail('folded rows', JSON.stringify(lanesF.map((r) => r.track)));
  if (document.querySelectorAll('.tl-name').length !== lanesF.length) fail('folded headers', String(document.querySelectorAll('.tl-name').length));
  const foldBtn = document.querySelector(`.tl-group[data-group="${g}"] .tl-fold`);
  if (foldBtn) foldBtn.click(); else fail('fold button', 'none');
  if ((await m.run('timeline.groups')).find((x) => x.group === g).folded) fail('unfold click', '');
  if ((await m.run('timeline.lanes')).length !== lanes0.length) fail('unfolded rows', '');
  await m.run('timeline.fold', { group: 'all', folded: true });
  await m.run('timeline.fold', { group: 'all', folded: false });
  const muteBtn = document.querySelector(`.tl-group[data-group="${g}"] button[title^="Mute"]`);
  if (muteBtn) muteBtn.click(); else fail('group mute button', 'none');
  if (!(await m.run('bus.list')).buses.find((b) => b.name === g).mute) fail('group mute', '');

  // ---------------------------------------------------------------- undo everything
  const H = await m.run('edit.history');
  await m.run('edit.jump', { steps: -H.undo.length });
  const left = await m.run('bus.list');
  out.left = { buses: left.buses.length, routes: Object.keys(left.routing).length, unsaved: m.state().project.unsaved,
    groups: (await m.run('timeline.groups')).length, rows: (await m.run('timeline.lanes')).length };
  if (out.left.buses || out.left.routes || out.left.unsaved || out.left.groups || out.left.rows !== lanes0.length) fail('left', JSON.stringify(out.left));
  if (document.querySelectorAll('.tl-group').length) fail('headers after undo', String(document.querySelectorAll('.tl-group').length));
  await m.run('edit.clear_history');
  await wait(100);
  return out;
}
