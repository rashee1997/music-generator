// agentbridge.js - the thin adapter between the agent panel (copilot.js) and the page's commands (control.js).
//
// The agent never calls control.js directly: it asks this bridge, so the command layer behind it can change without
// touching the panel. Today the bridge serves control.js's named commands plus the generic ui.* controls (ui.click,
// ui.set, ui.read, ui.elements), which reach any button or field that has no command yet. The phase-1 JSON command
// layer (docs/plans/agent-panel.md) adds the missing commands (track.add, fx.insert, param.set ...): once it is merged
// they register in control.js like every other command, `has()` finds them, and the PENDING list below can be emptied.
//
//   describe(name)  {name, title, group, args, danger, writes, ui} for one command, or null
//   list(group)     the commands an agent may use, as control.list() gives them
//   run(name, args) runs it; a pending phase-1 name with no command yet answers how to reach it through ui.*
//   isWrite(name)   true for a command that changes the project or the page (anything that is not a read)
import * as control from './control.js';

// names that only read: they run at once in every autonomy mode and never land in a change set
export const READS = /\.(list|get|state|values|history|names|queue|jobs|where|lanes|layers\.list|catalog|inspect|elements|read|commands|types|info|files|folders)$/;
// the generic page controls: they reach anything, so the panel always shows or asks before they act
export const UI_ACTIONS = new Set(['ui.click', 'ui.set']);
// commands the phase-1 command layer adds (the Cubase-level freedom plan, 1d; docs/plans/agent-panel.md); until it is merged they are
// reached through ui.elements + ui.click / ui.set
// (param.*, automation.lanes/get/set and fx.list/insert/set/remove/move/bypass landed in wiring/paramcmds.js and are
// served like every other command)
export const PENDING = new Set([
  'track.add', 'track.remove', 'track.duplicate', 'track.rename', 'track.move', 'track.color',
  'send.add', 'send.remove', 'automation.add_lane',
]);
const HIDDEN_GROUPS = new Set(['copilot']);     // the panel does not drive itself

export function has(name) { return control.has(name); }

export function isWrite(name) { return !READS.test(String(name || '')); }

export function list(group) {
  return control.list(group).filter((c) => !HIDDEN_GROUPS.has(c.group) && !String(c.name).startsWith('copilot.'));
}

export function groups() {
  const by = {};
  for (const c of list()) (by[c.group] = by[c.group] || []).push(c.name.split('.').slice(1).join('.'));
  const pending = [...PENDING].filter((n) => !has(n));
  return { groups: by, pending };
}

export function describe(name) {
  const c = control.list().find((x) => x.name === name);
  if (!c) return null;
  return { name: c.name, title: c.title, group: c.group, args: c.args, danger: !!c.danger, writes: isWrite(c.name), ui: UI_ACTIONS.has(c.name) };
}

export async function run(name, args) {
  name = String(name || '');
  if (name.startsWith('copilot.')) throw new Error(`${name} drives the panel itself and is not open to the agent`);
  if (!has(name)) {
    if (PENDING.has(name)) {
      throw new Error(`"${name}" is not a command yet (the phase-1 command layer adds it). Reach it through the page: `
        + 'ui.elements lists the controls, then ui.click or ui.set the one that does it.');
    }
    throw new Error(`no command "${name}": list_commands shows them`);
  }
  return control.run(name, args || {});
}
