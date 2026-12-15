// checks_agentpanel.mjs - the agent panel's newer parts (copilot.js, agentbridge.js) against a stand-in model service
// (tests/test_agent_panel.py): the autonomy dial, the project's files read whole, the steps checklist, Review mode
// staging a change set that changes nothing until it is applied, applying it with one step left out, and its undo.
export default async function ({ window, document, wait, until }) {
  const out = {};
  const m = window.mixer;
  await m.run('copilot.toggle', { open: true });
  await until(() => document.getElementById('copilot') && !document.getElementById('copilot').hidden, 2000);
  let st = null;
  for (let i = 0; i < 100 && !(st && st.model && st.model.ready); i++) { st = await m.run('copilot.state'); await wait(50); }
  out.dial = !!document.getElementById('copilot-mode');
  out.mode_default = (await m.run('copilot.mode')).mode;
  out.mode_set = (await m.run('copilot.mode', { mode: 'review' })).mode;

  const first = (await m.run('track.list'))[0];
  out.gain_before = first.gain_db;
  const r = await m.run('copilot.ask', { text: 'bring the first part down and check the plan' });
  out.answer = r.answer;
  out.gain_staged = (await m.run('track.get', { track: first.name })).gain_db;

  st = await m.run('copilot.state');
  const tools = st.messages.filter((x) => x.role === 'tool');
  const files = tools.find((x) => /"research"/.test(x.content || ''));
  out.files = files ? Object.keys(JSON.parse(files.content)) : null;
  out.checklist = document.querySelectorAll('#copilot .cp-checklist li').length;
  out.why_shown = [...document.querySelectorAll('#copilot .cp-why')].some((e) => /quieter/.test(e.textContent));
  out.card = !!document.querySelector('#copilot .cp-changeset.pending .cp-apply');
  out.pending = (await m.run('copilot.changes')).steps.map((x) => x.name);

  out.applied = await m.run('copilot.apply', { skip: [2] });
  out.gain_applied = (await m.run('track.get', { track: first.name })).gain_db;
  out.card_after = !!document.querySelector('#copilot .cp-changeset.applied');

  const undo = document.querySelector('#copilot .cp-changeset .cp-undo');
  if (undo) undo.click();
  await wait(200);
  out.gain_undone = (await m.run('track.get', { track: first.name })).gain_db;

  await m.run('copilot.mode', { mode: 'ask' });
  return out;
}
