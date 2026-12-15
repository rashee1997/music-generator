// unit_routing_graph.mjs - the page's copy of the routing graph rules and the graph the WASM preview runs (routing.js),
// checked without a page. Prints @@REPORT@@{...}.
import { problems, previewGraph, foldDb, cleanBus } from '../../mixer-ui/web/js/routing.js';
const out = { ok: [], bad: {} };
const eq = (name, got, want) => { const g = JSON.stringify(got), w = JSON.stringify(want); if (g === w) out.ok.push(name); else out.bad[name] = `got ${g} want ${w}`; };

const B = [
  { name: 'Grp', kind: 'submix', gain_db: -6, fx: [{ type: 'compressor', sidechain: 'kick' }, { type: 'chorus' }] },
  { name: 'Fx', kind: 'aux', room: 'hall', out: 'Grp', sends: [{ bus: 'Grp', level_db: -12, pre: true }] },
  { name: 'V', kind: 'vca', gain_db: -3 },
];
const R = { pad: { out: 'Grp', vca: 'V', sends: [{ bus: 'Fx', level_db: -6 }] }, kick: {} };
eq('a send into a group and a bus send are fine', problems(B, R, ['pad', 'kick']), []);
eq('bus sends survive cleaning', cleanBus(B[1]).sends, [{ bus: 'Grp', level_db: -12, pre: true }]);
eq('loop', problems([{ name: 'A', kind: 'submix', out: 'B' }, { name: 'B', kind: 'submix', sends: [{ bus: 'A' }] }], {}, []),
  ['a loop through A -> B -> A (a bus would hear itself)']);
eq('key loop', problems([{ name: 'A', kind: 'submix', out: 'B' }, { name: 'B', kind: 'submix', fx: [{ type: 'gate', sidechain: 'A' }] }], {}, []), []);
eq('key names', problems([{ name: 'A', kind: 'submix', fx: [{ type: 'gate', sidechain: 'A' }, { type: 'delay', sidechain: 'nobody' }] }], {}, []),
  ['bus "A": an effect cannot key from its own bus', 'bus "A": sidechain "nobody" is not a part or a bus with sound']);
eq('send to own out', problems(B, { pad: { out: 'Grp', sends: [{ bus: 'Grp' }] } }, ['pad', 'kick']), ['pad: sends to "Grp", which is already its out (it would play twice)']);
eq('send to a vca', problems(B, { pad: { sends: [{ bus: 'V' }] } }, ['pad', 'kick']), ['pad: "V" is not an aux or a group']);

const g = previewGraph(B, R, new Map([['pad', 0], ['kick', 1]]));
eq('buses (no vca)', g.buses.length, 2);
eq('group level', +g.buses[0].gain.toFixed(4), 0.5012);
eq('aux into the group, its pre send', [g.buses[1].out, g.buses[1].sends], [0, [{ to: 0, level: 0.251188643150958, pre: true }]]);
eq('aux room first', g.buses[1].fx[0].kind, 4);
eq('compressor keyed by the kick', [g.buses[0].fx[0].kind, g.buses[0].fx[0].key], [1, 1]);
eq('chorus left to the render', g.skipped, ['Grp: chorus']);
eq('pad into the group with its send', g.parts, [{ idx: 0, out: 0, sends: [{ bus: 1, level: 0.5011872336272722, pre: false }] }]);
eq('a part keyed but not routed stays out', [...g.inGraph], ['pad']);
eq('a key the engine does not play is left out', previewGraph(B, R, new Map([['pad', 0]])).skipped, ['Grp: compressor keyed by kick', 'Grp: chorus']);
eq('bus keyed by a bus', previewGraph([{ name: 'A', kind: 'submix', fx: [{ type: 'gate', sidechain: 'B' }] }, { name: 'B', kind: 'submix' }], {}, new Map()).buses[0].fx[0].key, -3);
eq('no bus, no graph', previewGraph([], {}, new Map()), null);
eq('fold: group and vca outside the graph', +foldDb(B, R, 'pad').toFixed(2), -9);
eq('fold: only the vca inside it', +foldDb(B, R, 'pad', true).toFixed(2), -3);

console.log('@@REPORT@@' + JSON.stringify(out));
