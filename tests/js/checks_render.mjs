// checks_render.mjs - the Render tab: its form, the file names it shows, the render.* commands, and a request that
// cannot be written (this project has no stems or mix on disk) failing on its own row with the reason, nothing written.
export default async function ({ window, document }) {
  const m = window.mixer, out = { failed: {} };
  const fail = (k, v) => { out.failed[k] = v; };
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  await m.run('panel.open', { panel: 'render' });
  const root = document.getElementById('dock-render');
  if (!root || root.hidden) fail('tab', 'the Render tab did not open');
  out.fields = root.querySelectorAll('.rv-field').length;
  if (out.fields < 7) fail('fields', String(out.fields));
  out.toggle = !!document.querySelector('#viewbtns button[data-view="dock:render"]');
  const names = ['render.state', 'render.set', 'render.names', 'render.add', 'render.queue', 'render.cancel'];
  const listed = new Set(m.list().map((c) => c.name));
  const missing = names.filter((n) => !listed.has(n));
  if (missing.length) fail('commands', missing.join(','));
  const tracks = await m.run('track.list');
  let s = await m.run('render.set', { range: 'custom', a: 1, b: 3.5, mix: true, tracks: [tracks[0].name], roles: 'all', pattern: '{project}_{stem}_{range}', bits: 16, target_lufs: -16 });
  out.state = { range: s.range, tracks: s.tracks, roles: s.roles.length, bits: s.bits, loud: s.loudness };
  if (s.range !== 'custom' || s.bits !== 16 || !s.loudness || s.tracks[0] !== tracks[0].name) fail('set', JSON.stringify(s));
  const r = await m.run('render.names');
  out.names = r.files.length;
  out.first = r.files[0] && r.files[0].name;
  if (!r.files.length || !/_mix_1s-3\.5s\.wav$/.test(r.files[0].name)) fail('names', JSON.stringify(r.files.slice(0, 2)));
  await wait(300);
  out.shownNames = root.querySelectorAll('.rv-names > div').length;
  if (!out.shownNames) fail('names shown', 'none');
  try { await m.run('render.set', { bits: 20 }); fail('bits check', 'accepted 20'); } catch { /* expected */ }
  try { await m.run('render.set', { tracks: ['no such part'] }); fail('part check', 'accepted'); } catch { /* expected */ }
  // nothing on disk here: the request is queued, then fails on its own row with the reason
  const add = await m.run('render.add', { range: 'whole', roles: [], tracks: 'none' });
  out.added = add.state;
  let q;
  for (let i = 0; i < 40; i++) {
    q = await m.run('render.queue');
    const row = q.queue.find((x) => x.id === add.id);
    if (row && row.state !== 'queued' && row.state !== 'running') break;
    await wait(150);
  }
  const row = q.queue.find((x) => x.id === add.id);
  out.row = row && { state: row.state, error: row.error };
  if (!row || row.state !== 'failed' || !/render first/.test(row.error || '')) fail('failed row', JSON.stringify(row));
  await wait(1700);
  out.errShown = !!root.querySelector('.rv-job.failed .rv-err');
  if (!out.errShown) fail('error shown', 'no');
  out.renders = q.renders.length;
  return out;
}
