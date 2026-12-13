// unit_notetools.mjs - the note editor's transforms (notetools.js), checked without a page. Prints @@REPORT@@{...}.
import { transform, sliceAt, TRANSFORMS } from '../../mixer-ui/web/js/notetools.js';
const out = { ok: [], bad: {} };
const eq = (name, got, want) => { const g = JSON.stringify(got), w = JSON.stringify(want); if (g === w) out.ok.push(name); else out.bad[name] = `got ${g} want ${w}`; };
const N = (t, d, p, v = 90, idx = 0) => ({ t, d, p, v, idx });
const by = (r) => r.notes.slice().sort((a, b) => a.t - b.t || a.p - b.p).map((n) => [n.t, n.d, n.p]);

eq('legato', by(transform('legato', [N(0, 0.25, 60), N(1, 0.25, 62), N(2, 0.5, 64)])), [[0, 1, 60], [1, 1, 62], [2, 0.5, 64]]);
eq('legato gap', by(transform('legato', [N(0, 0.25, 60), N(1, 0.25, 62)], null, { gap: 0.1 })), [[0, 0.9, 60], [1, 0.25, 62]]);
eq('reverse', by(transform('reverse', [N(0, 1, 60), N(1, 0.5, 62), N(3, 1, 64)])), [[0, 1, 64], [2.5, 0.5, 62], [3, 1, 60]]);
eq('invert', by(transform('invert', [N(0, 1, 60), N(1, 1, 64), N(2, 1, 67)])).map((x) => x[2]), [67, 63, 60]);
const hz = transform('humanize', [N(0, 1, 60), N(1, 1, 62)], null, { seed: 3 });
eq('humanize same seed', hz.notes.map((n) => n.t), transform('humanize', [N(0, 1, 60), N(1, 1, 62)], null, { seed: 3 }).notes.map((n) => n.t));
eq('humanize small', hz.notes.every((n, i) => Math.abs(n.t - i) <= 0.02 + 1e-9), true);
eq('strum up', by(transform('strum', [N(0, 1, 64), N(0, 1, 60), N(0, 1, 67)], null, { step: 0.05 })), [[0, 1, 60], [0.05, 0.95, 64], [0.1, 0.9, 67]]);
const ch = transform('chop', [Object.assign(N(0, 1, 60), { idx: 5 })], null, { step: 0.25 });
eq('chop', by(ch), [[0, 0.25, 60], [0.25, 0.25, 60], [0.5, 0.25, 60], [0.75, 0.25, 60]]);
eq('chop keeps link once', ch.notes.map((n) => n.idx), [5, null, null, null]);
eq('chop keeps selection', ch.keep.size, 4);
eq('glue', by(transform('glue', [N(0, 0.5, 60), N(0.5, 0.5, 60), N(2, 1, 60), N(0.5, 1, 62)])), [[0, 1, 60], [0.5, 1, 62], [2, 1, 60]]);
eq('swing', by(transform('swing', [N(0, 0.5, 60), N(0.5, 0.5, 60), N(1, 0.5, 60)], null, { amount: 75, grid: 0.5 })).map((x) => x[0]), [0, 0.75, 1]);
eq('length', transform('length', [N(0, 1, 60), N(1, 3, 60)], null, { beats: 0.5 }).notes.map((n) => n.d), [0.5, 0.5]);
eq('stretch', by(transform('stretch', [N(4, 1, 60), N(5, 1, 62)], null, { factor: 2 })), [[4, 2, 60], [6, 2, 62]]);
eq('dedupe', by(transform('dedupe', [N(0, 1, 60), N(0, 2, 60), N(0, 1, 62)])), [[0, 2, 60], [0, 1, 62]]);
eq('only selection', by(transform('length', [N(0, 1, 60), N(1, 1, 62)], new Set([1]), { beats: 0.5 })), [[0, 1, 60], [1, 0.5, 62]]);
const sl = sliceAt([Object.assign(N(0, 2, 60), { idx: 9 }), N(3, 1, 62)], new Set([0, 1]), 1);
eq('slice', by(sl), [[0, 1, 60], [1, 1, 60], [3, 1, 62]]);
eq('slice link', sl.notes.map((n) => n.idx), [9, null, 0]);
try { transform('nope', []); out.bad.unknown = 'accepted'; } catch (e) { eq('unknown refused', /no note transform/.test(e.message), true); }
out.count = Object.keys(TRANSFORMS).length;
console.log('@@REPORT@@' + JSON.stringify(out));
