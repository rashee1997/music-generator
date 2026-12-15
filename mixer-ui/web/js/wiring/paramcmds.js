// wiring/paramcmds.js - the commands of command-schema.json: every setting by one path (param.*), automation of any
// lane on any owner (automation.*), and the effect chain of a part or the master (fx.*). Each handler calls the
// same function the page's own control calls; the arguments come from the schema file, so the schema an agent
// reads and the commands the page runs are one list (tests/test_params_and_commands.py checks they match).

import { command, run } from '../control.js';
import { RANGES, SHAPES, rangeOf } from '../automation.js';
import * as routekit from '../routing.js';

const SCHEMA_URL = new URL('./command-schema.json', import.meta.url);
const FX_RE = /^fx\.(\d+)\.(params\.)?([A-Za-z_][\w]*)$/;
const PART_BASE = { gain_db: [-60, 12, 0, 'dB'], pan: [-1, 1, 0, ''], send: [0, 2, 1, '×'], mute: [0, 1, 0, ''] };
const BUS_BASE = { gain_db: [-60, 12, 0, 'dB'], mute: [0, 1, 0, ''] };
const MASTER_BASE = { gain_db: [-60, 12, 0, 'dB'] };

export async function installParamCommands(x) {
  const schema = await (await fetch(SCHEMA_URL)).json();
  const { st } = x;
  const need = () => { if (!st.S) throw new Error('no project is open (project.open opens one)'); return st.S; };
  const part = (n) => {
    const S = need(), name = n || st.selected;
    if (!name) throw new Error('name a part (track) or select one first');
    const t = S.tracks.find((p) => p.name === name) || S.tracks.find((p) => p.name.toLowerCase() === String(name).toLowerCase());
    if (!t) throw new Error(`no part "${name}" (track.list shows them)`);
    return t;
  };
  const buses = () => (x.busesNow ? x.busesNow() : []) || [];
  const masterChain = () => (st.masterChain || st.origMaster || []).slice();
  const partChain = (t) => [...(t.fx_preset || []), ...((x.valuesOf(t).fx_mix || []).filter((f) => !f._bypass))];
  const lib = () => st.lib || { effects: {} };

  // an owner as the score's automation block keys it: a part's name, "bus:<name>" or "master"
  const ownerOf = (n) => {
    if (n === 'master') return { kind: 'master', key: 'master' };
    if (n && String(n).startsWith('bus:')) {
      const b = buses().find((q) => q.name === String(n).slice(4));
      if (!b) throw new Error(`no bus "${String(n).slice(4)}" (bus.list shows them)`);
      return { kind: 'bus', key: `bus:${b.name}`, bus: b };
    }
    const t = part(n); return { kind: 'part', key: t.name, t };
  };
  const chainOf = (o) => (o.kind === 'part' ? partChain(o.t) : o.kind === 'bus' ? (o.bus.fx || []) : masterChain());
  const auxNames = () => buses().filter((b) => b.kind === 'aux').map((b) => b.name);

  // [low, high, neutral, unit] of `param` on owner `o`, or an error that says what is wrong
  const rangeFor = (o, param) => {
    const base = o.kind === 'part' ? PART_BASE : o.kind === 'bus' ? BUS_BASE : MASTER_BASE;
    if (base[param]) return base[param];
    if (o.kind === 'part' && /^send\./.test(param)) {
      if (!auxNames().includes(param.slice(5))) throw new Error(`"${param}": no aux bus "${param.slice(5)}" (bus.list)`);
      return [-60, 12, 0, 'dB'];
    }
    const m = FX_RE.exec(param);
    if (m) {
      const chain = chainOf(o), step = chain[+m[1]];
      if (!step) throw new Error(`"${param}": the chain has ${chain.length} effect(s) (fx.list)`);
      if (m[2]) return [null, null, (step.params || {})[m[3]] ?? null, ''];
      const r = rangeOf(param, chain, lib());
      if (!r) throw new Error(`"${m[3]}" is not a numeric value of ${step.type}`);
      return r;
    }
    if (o.kind === 'part' && /^inst\./.test(param)) {
      if (!String(o.t.instrument || '').startsWith('synth:')) throw new Error(`"${param}": inst lanes are read by synth: parts only`);
      return [null, null, null, ''];
    }
    throw new Error(`"${param}" is not a setting of ${o.key} (param.list shows them)`);
  };

  // "part.<name>.<param>" | "bus.<name>.<param>" | "master.<param>" -> {o, param}; names may hold dots
  const parsePath = (path) => {
    const p = String(path || '');
    if (p.startsWith('master.')) return { o: ownerOf('master'), param: p.slice(7) };
    const pick = (prefix, names, make) => {
      const hit = names.filter((n) => p.startsWith(`${prefix}${n}.`)).sort((a, b) => b.length - a.length)[0];
      if (hit == null) throw new Error(`"${path}": no such ${prefix.slice(0, -1)} (param.list shows the paths)`);
      return { o: make(hit), param: p.slice(prefix.length + hit.length + 1) };
    };
    if (p.startsWith('part.')) return pick('part.', need().tracks.map((t) => t.name), (n) => ownerOf(n));
    if (p.startsWith('bus.')) return pick('bus.', buses().map((b) => b.name), (n) => ownerOf(`bus:${n}`));
    throw new Error(`"${path}": a path starts with part., bus. or master.`);
  };
  const pathOf = (o, param) => (o.kind === 'part' ? `part.${o.key}.${param}` : o.kind === 'bus' ? `bus.${o.key.slice(4)}.${param}` : `master.${param}`);
  const row = (o, param, r, extra) => Object.assign({ path: pathOf(o, param), owner: o.key, param, low: r[0], high: r[1], neutral: r[2], unit: r[3],
    played: o.kind === 'part' && ['gain_db', 'pan', 'send'].includes(param), lane: !!(x.lanesBeats(o.key) || {})[param] }, extra || {});

  const rowsOf = (o) => {
    const out = [], base = o.kind === 'part' ? PART_BASE : o.kind === 'bus' ? BUS_BASE : MASTER_BASE;
    for (const [p, r] of Object.entries(base)) out.push(row(o, p, r));
    if (o.kind === 'part') for (const b of auxNames()) out.push(row(o, `send.${b}`, [-60, 12, 0, 'dB']));
    chainOf(o).forEach((step, i) => {
      const meta = ((lib().effects || {})[step.type] || {}).params || {};
      for (const [k, m] of Object.entries(meta)) {
        if (!m || m.min == null || m.max == null || typeof (step[k] ?? m.default) === 'string') continue;
        out.push(row(o, `fx.${i}.${k}`, rangeOf(`fx.${i}.${k}`, chainOf(o), lib()), { effect: step.type, smooth: !!lib().effects[step.type].automatable }));
      }
      for (const [k, v] of Object.entries(step.params || {})) if (typeof v === 'number') out.push(row(o, `fx.${i}.params.${k}`, [null, null, v, ''], { effect: step.type, plugin: true }));
    });
    return out;
  };
  const owners = () => [...need().tracks.map((t) => ownerOf(t.name)), ...buses().map((b) => ownerOf(`bus:${b.name}`)), ownerOf('master')];

  // the effect chain a fx.* command edits: a part's mix chain (fx_mix, after its preset's) or the master chain
  const fxTarget = (n) => {
    if (n === 'master') return { name: 'master', offset: 0, chain: masterChain(), put: (c, label) => x.setMasterChain(c, `Master: ${label}`) };
    const t = part(n), v = x.valuesOf(t);
    return { name: t.name, t, offset: (t.fx_preset || []).length, chain: (v.fx_mix || []).slice(),
      put: (c) => { x.edit(t, { fx_mix: c }, { rebuild: true }); x.commit(); } };
  };
  const fxAt = (f, n) => {
    const i = Math.round(Number(n)) - 1;
    if (!(i >= 0 && i < f.chain.length)) throw new Error(`${f.name} has no editable effect ${n} (it has ${f.chain.length}; fx.list shows them)`);
    return i;
  };
  const fxRow = (f) => (step, i) => ({ index: i + 1, chain_index: f.offset + i, type: step.type, bypass: !!step._bypass,
    params: routekit.fxParams(step), mix: step.mix ?? null });
  const fxValues = (a) => {
    const patch = Object.assign({}, a.params || {});
    for (const k of ['mix', 'start_s', 'end_s']) if (k in a) patch[k] = a[k];
    if ('type' in patch) throw new Error('the type of an effect does not change: remove it and add another');
    return patch;
  };
  const fxOut = (f, c) => ({ track: f.name, fx: c.map(fxRow(f)) });

  const H = {
    'schema.get': () => schema,
    'param.list': ({ owner }) => {
      if (!owner) return owners().flatMap(rowsOf);
      return rowsOf(owner === 'master' ? ownerOf('master') : owner.startsWith('bus.') ? ownerOf(`bus:${owner.slice(4)}`)
        : ownerOf(owner.startsWith('part.') ? owner.slice(5) : owner));
    },
    'param.get': ({ path }) => {
      const { o, param } = parsePath(path), r = rangeFor(o, param);
      let value = null;
      if (o.kind === 'part') { const v = x.valuesOf(o.t); value = param === 'mute' ? (o.t._mute ? 1 : 0) : v[param] ?? null; }
      if (o.kind === 'bus') value = param === 'mute' ? (o.bus.mute ? 1 : 0) : o.bus[param] ?? null;
      const m = FX_RE.exec(param);
      if (m) { const step = chainOf(o)[+m[1]]; value = m[2] ? (step.params || {})[m[3]] ?? null : step[m[3]] ?? r[2]; }
      return row(o, param, r, { value, points: (x.lanesBeats(o.key) || {})[param] || null });
    },
    'param.set': async ({ path, value }) => {
      const { o, param } = parsePath(path); rangeFor(o, param);
      if (o.kind === 'part' && ['gain_db', 'pan', 'send'].includes(param)) return run('track.set', { track: o.key, [param]: Number(value) });
      if (o.kind === 'part' && param === 'mute') return run('track.mute', { track: o.key, on: !!(+value > 0.5 || value === true) });
      if (o.kind === 'part' && param.startsWith('send.')) return run('send.set', { track: o.key, bus: param.slice(5), level_db: Number(value) });
      if (o.kind === 'bus' && param === 'gain_db') return run('bus.set', { name: o.bus.name, gain_db: Number(value) });
      if (o.kind === 'bus' && param === 'mute') return run('bus.set', { name: o.bus.name, mute: !!(+value > 0.5 || value === true) });
      const m = FX_RE.exec(param);
      if (m) {
        const i = +m[1], patch = m[2] ? null : { [m[3]]: value };
        if (o.kind === 'bus') {
          const chain = (o.bus.fx || []).slice(), step = Object.assign({}, chain[i]);
          if (m[2]) step.params = Object.assign({}, step.params || {}, { [m[3]]: value }); else Object.assign(step, patch);
          chain[i] = step; return run('bus.set', { name: o.bus.name, fx: chain });
        }
        const f = fxTarget(o.kind === 'master' ? 'master' : o.key), j = i - f.offset;
        if (j < 0) throw new Error(`effect ${i} of ${f.name} comes from its preset: change it in the preset, or automate it (automation.set)`);
        const c = f.chain.slice(); if (!c[j]) throw new Error(`${f.name} has no effect ${i}`);
        c[j] = m[2] ? Object.assign({}, c[j], { params: Object.assign({}, c[j].params || {}, { [m[3]]: value }) }) : routekit.fxPatch(c[j], patch);
        f.put(c, `${c[j].type} changed`); return fxOut(f, c);
      }
      if (o.kind === 'master' && param === 'gain_db') throw new Error('the master level is a lane only: automation.set with track "master", param "gain_db"');
      throw new Error(`"${param}" of ${o.key} is set by its lane (automation.set) or its preset`);
    },
    'automation.lanes': () => {
      need(); const keys = new Set([...Object.keys(st.S.automation || {}), ...Object.keys((st.scoreMeta || {}).automation || {})]);
      return [...keys].map((k) => ({ owner: k, lanes: Object.fromEntries(Object.entries(x.lanesBeats(k) || {}).map(([p, v]) => [p, (v || []).length])) }))
        .filter((r) => Object.keys(r.lanes).length);
    },
    'automation.get': ({ track: n }) => x.lanesBeats(ownerOf(n).key),
    'automation.set': (a) => {
      const o = ownerOf(a.track), param = String(a.param), [lo, hi] = rangeFor(o, param);
      const pts = a.points.map((p, i) => {
        const b = Number(p[0]), v = Number(p[1]), sh = p[2] || 'linear';
        if (!Number.isFinite(b) || b < 0 || !Number.isFinite(v)) throw new Error(`point ${i + 1}: [beat >= 0, value]`);
        if (!SHAPES.includes(sh)) throw new Error(`point ${i + 1}: shape must be one of ${SHAPES.join(', ')}`);
        return [x.clock().sec(b), lo == null ? v : Math.max(lo, Math.min(hi, v)), sh];
      }).sort((p, q) => p[0] - q[0]);
      x.setLane(o.key, param, pts, false); x.timeline().draw();
      return { owner: o.key, param, points: pts.length, played: o.kind === 'part' && !!RANGES[param] && param !== 'mute' };
    },
    'fx.list': ({ track: n }) => {
      if (n === 'master') { const f = fxTarget('master'); return fxOut(f, f.chain); }
      const t = part(n), f = fxTarget(t.name);
      return { track: t.name, preset: (t.fx_preset || []).map((s, i) => ({ chain_index: i, type: s.type, params: routekit.fxParams(s) })), fx: f.chain.map(fxRow(f)) };
    },
    'fx.insert': (a) => {
      const f = fxTarget(a.track); if (!(lib().effects || {})[a.type]) throw new Error(`"${a.type}" is not an effect of the library (bus.fx.types)`);
      const c = f.chain.slice(), at = a.index == null ? c.length : Math.max(0, Math.min(c.length, Math.round(a.index) - 1));
      c.splice(at, 0, routekit.fxPatch({ type: a.type }, fxValues(a))); f.put(c, `${a.type} added`);
      return Object.assign({ added: at + 1 }, fxOut(f, c));
    },
    'fx.set': (a) => {
      const f = fxTarget(a.track), i = fxAt(f, a.index), c = f.chain.slice();
      c[i] = routekit.fxPatch(c[i], fxValues(a)); f.put(c, `${c[i].type} changed`); return fxOut(f, c);
    },
    'fx.remove': (a) => {
      const f = fxTarget(a.track), i = fxAt(f, a.index), c = f.chain.slice(), [gone] = c.splice(i, 1);
      f.put(c, `${gone.type} removed`); return Object.assign({ removed: gone.type }, fxOut(f, c));
    },
    'fx.move': (a) => {
      const f = fxTarget(a.track), i = fxAt(f, a.index), c = routekit.fxMove(f.chain, i, Math.round(a.to) - 1);
      f.put(c, `${f.chain[i].type} moved`); return fxOut(f, c);
    },
    'fx.bypass': (a) => {
      const f = fxTarget(a.track), i = fxAt(f, a.index), c = f.chain.slice(), on = a.on == null ? !c[i]._bypass : !!a.on;
      c[i] = Object.assign({}, c[i]); if (on) c[i]._bypass = true; else delete c[i]._bypass;
      f.put(c, `${c[i].type} ${on ? 'bypassed' : 'back on'}`); return fxOut(f, c);
    },
  };

  for (const [name, spec] of Object.entries(schema.commands)) {
    if (!H[name]) { console.warn(`command-schema.json: no handler for ${name}`); continue; }
    command(name, { title: spec.title, args: spec.args || {}, run: H[name], danger: !!spec.danger });
  }
  return schema;
}
