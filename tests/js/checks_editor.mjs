// checks_editor.mjs - the note editor through the control API: tools, snap, fold/ghosts/follow, selection, a transform
// on the selection and one by beat range, each one undo step, and the loop over the selection.
export default async function ({ window, document }) {
  const m = window.mixer, out = { failed: {} };
  const fail = (k, v) => { out.failed[k] = v; };
  const tracks = await m.run('track.list');
  const part = tracks.find((t) => !t.audio);
  if (!part) { out.skipped = 'no note part'; return out; }
  const name = part.name;
  await m.run('track.edit_notes', { track: name });
  const s0 = await m.run('editor.state');
  if (s0.track !== name) fail('open', JSON.stringify(s0));
  out.toolbar = { slice: !!document.querySelector('.pr-bar [data-tool="slice"]'), views: document.querySelectorAll('.pr-bar .pr-tog').length };
  for (const tool of ['draw', 'slice', 'erase', 'select']) { const r = await m.run('editor.tool', { tool }); if (r.tool !== tool) fail('tool ' + tool, r.tool); }
  const sn = await m.run('editor.snap', { snap: 0.5 }); if (sn.snap !== 0.5) fail('snap', sn.snap);
  await m.run('editor.snap', { snap: 0.25 });
  const v = await m.run('editor.view', { fold: true, ghosts: true, follow: false });
  if (!v.fold || !v.ghosts || v.follow) fail('view', JSON.stringify(v));
  await m.run('editor.view', { fold: false, follow: true });
  const lane = await m.run('editor.lane', { lane: 'cc11' }); if (lane.lane !== 'cc11') fail('lane', lane.lane);
  await m.run('editor.lane', { lane: 'vel' });
  out.transforms = Object.keys(await m.run('editor.transforms')).length;

  const before = await m.run('notes.get', { track: name });
  out.before = before.length;
  const all = await m.run('editor.select', { all: true });
  if (all.selected !== before.length) fail('select all', all.selected);
  const first = before[0];
  const some = await m.run('editor.select', { from_beat: first.t, to_beat: first.t + 0.001 });
  if (!(some.selected >= 1)) fail('select range', JSON.stringify(some));
  const loop = await m.run('editor.loop_selection');
  const ls = await m.run('ui.state');
  if (!(loop.to_beat > loop.from_beat) || !ls.transport.loop) fail('loop', JSON.stringify({ loop, t: ls.transport }));
  await m.run('loop.clear');

  // a transform on the editor's selection: chop the first note in quarters of a beat, then undo it
  const chopped = await m.run('notes.transform', { track: name, op: 'chop', params: { step: 0.25 }, selected: true });
  const afterChop = await m.run('notes.get', { track: name });
  out.chop = { before: before.length, after: afterChop.length, reported: chopped.notes };
  if (first.d > 0.26 && !(afterChop.length > before.length)) fail('chop', JSON.stringify(out.chop));
  await m.run('edit.undo');
  if ((await m.run('notes.get', { track: name })).length !== before.length) fail('chop undo', 'count differs');

  // a transform by beat range without the editor: set length, then undo
  const lt = await m.run('notes.transform', { track: name, op: 'length', params: { beats: 0.5 }, from_beat: first.t, to_beat: first.t + 4 });
  if (!(lt.changed >= 1)) fail('length', JSON.stringify(lt));
  await m.run('edit.undo');
  const back = await m.run('notes.get', { track: name });
  if (JSON.stringify(back.map((n) => [n.t, n.d, n.p])) !== JSON.stringify(before.map((n) => [n.t, n.d, n.p]))) fail('length undo', 'notes differ');
  try { await m.run('notes.transform', { track: name, op: 'nope' }); fail('bad op', 'accepted'); } catch { /* refused */ }
  await m.run('editor.select', { none: true });
  out.unsaved = (await m.run('ui.state')).project.unsaved;
  return out;
}
