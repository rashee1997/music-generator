// checks_history.mjs - the undo history: labelled steps, the History menu, the file kept with the project, the edits
// and steps put back when the project is opened again, a jump through several steps, and clearing it. The check undoes
// its own edits and clears the history, so nothing is left in the project.
export default async function ({ window, document }) {
  const m = window.mixer, out = { failed: {} };
  const fail = (k, v) => { out.failed[k] = v; };
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const kept = async (id) => (await window.fetch(`/api/project/${id}/history`)).json();
  for (const n of ['edit.history', 'edit.jump', 'edit.clear_history']) if (!m.list().some((c) => c.name === n)) fail('command', n);
  const id = m.state().project.id;
  await m.run('edit.clear_history');
  const t0 = (await m.run('track.list'))[0];
  await m.run('track.set', { track: t0.name, gain_db: (t0.gain_db || 0) - 3 });
  await m.run('marker.add', { name: 'hist-probe', time_s: 1 });
  let H = await m.run('edit.history');
  out.labels = H.undo.map((s) => s.label);
  if (H.undo.length < 2) fail('steps', JSON.stringify(H));
  if (!/marker/i.test(H.undo[0].label)) fail('label newest', H.undo[0].label);
  if (!H.undo[1].label.startsWith(t0.name) || !/level/.test(H.undo[1].label)) fail('label part', H.undo[1].label);
  if (!/^Undo /.test(document.getElementById('undo').title)) fail('undo title', document.getElementById('undo').title);
  // the menu lists the steps
  const menu = document.getElementById('histmenu');
  menu.querySelector('summary').click(); menu.open = true;
  out.menuRows = menu.querySelectorAll('.hm-step').length;
  if (out.menuRows !== H.undo.length) fail('menu', String(out.menuRows));
  menu.open = false;
  // written to the project a moment later
  await wait(1800);
  let f = await kept(id);
  out.file = { found: f.found, past: f.past && f.past.length, labels: f.past_meta && f.past_meta.map((x) => x.label) };
  if (!f.found || f.past.length !== H.undo.length) fail('file', JSON.stringify(out.file));
  // opened again: the edits and the steps are back
  await m.run('project.open', { id });
  for (let i = 0; i < 40 && !m.state().project.can_undo; i++) await wait(100);
  const p = m.state().project;
  out.reopened = { unsaved: p.unsaved, can_undo: p.can_undo };
  if (p.can_undo !== H.undo.length || !p.unsaved) fail('put back', JSON.stringify(out.reopened));
  if (!(await m.run('marker.list')).some((x) => x.name === 'hist-probe')) fail('put back marker', 'missing');
  // one jump back through both, one forward
  let j = await m.run('edit.jump', { steps: -H.undo.length });
  out.jumpBack = j;
  if (j.can_undo !== 0 || j.can_redo !== H.undo.length || m.state().project.unsaved) fail('jump back', JSON.stringify(j));
  j = await m.run('edit.jump', { steps: 1 });
  if (j.can_undo !== 1) fail('jump forward', JSON.stringify(j));
  H = await m.run('edit.history');
  if (H.redo.length !== out.labels.length - 1) fail('redo list', JSON.stringify(H.redo));
  await m.run('edit.jump', { steps: -1 });
  // clear: no steps and no edits, so the kept file goes
  const c = await m.run('edit.clear_history');
  out.cleared = c.forgot;
  await wait(300);
  f = await kept(id);
  if (f.found) fail('file left', JSON.stringify(f).slice(0, 200));
  if (m.state().project.unsaved) fail('unsaved left', String(m.state().project.unsaved));
  return out;
}
