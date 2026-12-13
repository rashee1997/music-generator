// checks_timeline.mjs - the redesigned timeline: one header per part, rows that resize, a part's own automation lane
// that adds its height and closes again, and the clip view switch. All through the control API.
export default async function ({ window, document }) {
  const m = window.mixer, out = { failed: {} };
  const fail = (k, v) => { out.failed[k] = v; };
  const lanes0 = await m.run('timeline.lanes');
  const tracks = await m.run('track.list');
  out.rows = lanes0.length; out.parts = tracks.length;
  out.headers = document.querySelectorAll('.tl-name .tl-hrow').length;
  if (lanes0.length !== tracks.length) fail('rows', `${lanes0.length} rows for ${tracks.length} parts`);
  const t0 = tracks[0].name, r0 = lanes0[0];
  const tall = await m.run('lane.height', { track: t0, px: 90 });
  if (tall.height !== 90) fail('height', JSON.stringify(tall));
  const after = await m.run('timeline.lanes');
  if (lanes0.length > 1 && after[1].top !== lanes0[1].top + (90 - r0.height)) fail('push down', `${after[1].top} vs ${lanes0[1].top}`);
  const reset = await m.run('lane.height', { track: t0 });
  if (reset.height !== r0.height) fail('reset', JSON.stringify(reset));
  const open = await m.run('lane.automation', { track: t0, param: 'pan' });
  if (open.automation !== 'pan') fail('auto open', JSON.stringify(open));
  out.autoHead = document.querySelectorAll('.tl-autohead').length;
  const withLane = await m.run('timeline.lanes');
  if (lanes0.length > 1 && !(withLane[1].top > lanes0[1].top)) fail('auto adds height', `${withLane[1].top}`);
  const shut = await m.run('lane.automation', { track: t0, param: 'off' });
  if (shut.automation) fail('auto close', JSON.stringify(shut));
  for (const v of ['wave', 'notes', 'auto']) {
    const r = await m.run('timeline.view', { view: v });
    if (r.view !== v) fail('view ' + v, JSON.stringify(r));
  }
  try { await m.run('timeline.view', { view: 'nope' }); fail('bad view', 'accepted'); } catch { /* refused, as it should be */ }
  return out;
}
