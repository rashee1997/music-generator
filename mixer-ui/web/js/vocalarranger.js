// vocalarranger.js - the Singers view (a full-screen studio view): several singers on one timeline, each a vocals preset
// singing its own line and its own words (vocalarr.py, format vocal_arrangement/1).
//
//   timeline   one lane per singer (tlkit.js): each note a block labelled with its word; drag to move, pull an edge to
//              lengthen, double-click empty space to add a note, Delete removes; under it the selected singer's dynamics
//   roll       the selected singer's pitches (drag a note up or down; the other singers are drawn faint behind it, so a
//              harmony is seen against its lead); the key's notes are shaded
//   right      the arrangement (name, tempo, key), the singer (voice, role, why, level and pan heard here, mute, solo),
//              the words (fit a lyric to the notes: lyric is what a reader sees, syl what the engine sings), a harmony of
//              this singer as a new singer, the selected note, save and send to score
// Every singer is rendered by the engine through the Vocal designer's own path; the browser only places the renders in
// time, at the level and pan set here. Send to score writes the notes and voices; the mix preset places the parts.
import { api } from './api.js';
import { h } from './strip.js';
import { jsonBox } from './jsonbox.js';
import { card, num, sel, text } from './formkit.js';
import { choose, startPreview } from './ui.js';
import { createTimeline, laneColor } from './tlkit.js';
import { askName, ensureName } from './naming.js';

const NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
const pname = (m) => `${NAMES[((m % 12) + 12) % 12]}${Math.floor(m / 12) - 1}`;
const clone = (x) => JSON.parse(JSON.stringify(x));
const ROLES = ['lead', 'melody', 'counter', 'chord', 'pad', 'texture', 'drone'];

export function createVocalArranger(cb) {
  const el = h('div', { class: 'rd vd va' });
  const left = h('div', { class: 'rd-left' }), mid = h('div', { class: 'rd-mid' }), right = h('div', { class: 'rd-right' });
  el.append(left, mid, right);
  let A = null, saved = null, openedAs = null, keys = null, voices = null, list = [], selS = 0, selN = null, solo = null, chk = null;
  let tl = null, playing = [], playT0 = 0, raf = 0, busy = false, timer = 0, isNewA = false;
  const cache = new Map();
  const info = h('span', { class: 'sub' });
  const roll = h('canvas', { class: 'va-roll', tabindex: '0', title: 'Drag a note up or down to change its pitch; ↑/↓ move the selected note a semitone (Shift: an octave)' });
  const tlBox = h('div', { class: 'va-tl' }), probBox = h('div', { class: 'va-prob' });

  const spb = () => 60 / ((A && A.bpm) || 96);
  const S = () => (A && A.singers[selS]) || null;
  const endBeat = () => Math.max(8, ...((A && A.singers) || []).flatMap((s) => s.notes.map((n) => n[0] + n[1]))) + 2;

  const view = {
    el, label: 'Singers', noun: 'Arrangement', hint: 'Several singers on one timeline: each a vocal preset with its own line and words, heard together through the engine',
    title: () => (A ? A.name || 'new arrangement' : ''),
    dirty: () => !!A && JSON.stringify(A) !== saved,
    isNew: () => !!A && isNewA,
    status: () => ({ problems: chk ? chk.length : 0 }),
    design: { get: () => A, set(d) { A = d; selS = 0; selN = null; drawAll(); changed(); }, problems: () => chk },
    async show(arg) { await ensure(); if (arg && arg.from && arg.from !== openedAs) await openSaved(arg.from); drawAll(); },
    hide() { stop(); },
    revert() { if (saved) { A = JSON.parse(saved); drawAll(); recheck(); } },
    reset() { stop(); A = null; saved = null; openedAs = null; voices = null; keys = null; cache.clear(); if (!el.hidden) this.show(); },
    save: () => save(false),
    onKey(e) {
      if (e.code === 'Space') { e.preventDefault(); playing.length ? stop() : playAll(); return; }
      if ((e.key === 'Delete' || e.key === 'Backspace') && selN != null && S()) { S().notes.splice(selN, 1); selN = null; changed({ right: true }); return; }
      if ((e.key === 'ArrowUp' || e.key === 'ArrowDown') && selN != null && S()) {
        e.preventDefault(); const n = S().notes[selN]; n[2] = Math.max(0, Math.min(127, n[2] + (e.key === 'ArrowUp' ? 1 : -1) * (e.shiftKey ? 12 : 1))); changed();
      }
    },
  };

  async function ensure() {
    if (!voices) {
      const c = await api.design.catalog(cb.pid());
      voices = ((c.vocal && c.vocal.presets) || []).map((v) => ({ name: v.name, character: v.character || '', role: v.role }));
    }
    if (!keys) keys = (await api.vocals.example(cb.pid())).keys;
    list = (await api.vocals.list(cb.pid())).arrangements || [];
  }

  // ------------------------------------------------------------------ left: start, saved arrangements
  function drawLeft() {
    const item = (label, sub, on, fn) => h('button', { class: `rd-item${on ? ' on' : ''}`, onclick: fn }, h('b', {}, label), h('span', { class: 'sub' }, sub));
    left.replaceChildren(
      h('button', { class: 'primary', onclick: () => begin('example') }, '+ New from an example trio'),
      h('button', { onclick: () => begin('blank') }, '+ New, one singer'),
      h('div', { class: 'lbl' }, "This project's arrangements"),
      ...(list.length ? list.map((n) => item(n, 'presets/vocal_arrangements', n === openedAs, () => openSaved(n))) : [h('div', { class: 'sub' }, 'None saved yet.')]),
      h('div', { class: 'note' }, `Voices to cast (${(voices || []).length}): the vocals presets of this project, your library and the shipped set. Design a new one in the Vocal view.`));
  }
  async function begin(how) {
    if (A && !(await cb.guard('Start another arrangement anyway?'))) return;
    stop(); cache.clear();
    if (how === 'example') A = clone((await api.vocals.example(cb.pid())).arrangement);
    else {
      const v = (voices || [])[0];
      const nm = await askName('Who sings first?', 'A part name that says who sings what (lead_soprano, call_tenor, low_drone_bass):', 'lead_voice', []);
      if (!nm) return;
      A = { format: 'vocal_arrangement/1', name: '', about: '', bpm: 84, key: { tonic: 'A', scale: 'minor' },
        singers: [{ name: nm, voice: v ? v.name : '', role: 'lead', why: '', notes: [[0, 1, 64, 0.7], [1, 1, 67, 0.7], [2, 2, 69, 0.75]] }] };
    }
    delete A.for_an_ai;
    if (how === 'example') A.name = '';
    openedAs = null; isNewA = true; selS = 0; selN = null; saved = null;
    drawAll(); recheck(); cb.update();
  }
  async function openSaved(name) {
    if (A && name !== openedAs && !(await cb.guard('Open another arrangement anyway?'))) return;
    try {
      A = (await api.vocals.load(cb.pid(), name)).arrangement;
      openedAs = name; isNewA = false; saved = JSON.stringify(A); selS = 0; selN = null; cache.clear();
      drawAll(); recheck(); cb.update();
    } catch (e) { cb.toast(e.message, true); }
  }

  // ------------------------------------------------------------------ middle: transport, timeline, roll
  function drawMid() {
    if (!A) {
      mid.replaceChildren(h('div', { class: 'ds-empty' }, h('b', {}, 'Arrange singers'),
        h('p', {}, 'Each singer is a voice (a vocals preset) singing its own line with its own words. Lay the lines out on the timeline, see a harmony against its lead in the roll, fit words to the notes and hear everyone together, sung by the engine.'),
        h('p', { class: 'sub' }, 'Start from the example trio or one singer on the left. Nothing is written until you Save or Send to score.')));
      return;
    }
    const bar = h('div', { class: 'rd-hear' },
      h('button', { class: 'primary', title: 'Every singer (or the soloed one) rendered by the engine and played together (Space)', onclick: () => (playing.length ? stop() : playAll()) }, playing.length ? '■ Stop' : '▶ Play all'),
      h('button', { title: 'Only the selected singer', onclick: () => playAll(selS) }, '▶ This singer'),
      h('button', { title: 'Add a singer', onclick: addSinger }, '+ Singer'),
      info);
    mid.replaceChildren(bar, tlBox, h('div', { class: 'va-rollwrap' }, roll), probBox);
    drawTimeline(); drawRoll(); drawProblems();
  }
  function lanes() {
    const out = A.singers.map((s, i) => ({
      id: `s${i}`, label: s.name, sub: `${s.voice}${s.mute ? ' · muted' : ''}${solo === i ? ' · solo' : ''}`, color: laneColor(i), muted: !!s.mute || (solo != null && solo !== i),
      blocks: s.notes.map((n, j) => ({ id: j, start: n[0] * spb(), len: n[1] * spb(), label: (n[4] && (n[4].lyric || n[4].syl)) || (n[4] && n[4].vowel === 'm' ? 'hum' : ''), sub: pname(n[2]), level: n[3] })),
    }));
    const s = S();
    if (s) out.push({ id: 'dyn', label: `${s.name} dynamics`, sub: 'a swell under the notes', height: 46, color: laneColor(selS),
      curve: { min: 0, max: 1.5, zero: 1, empty: 1, minPoints: 2, points: (s.dynamics && s.dynamics.length ? s.dynamics : [[0, 1], [endBeat(), 1]]).map(([b, v]) => [b * spb(), v]) } });
    return out;
  }
  function drawTimeline() {
    tl = createTimeline({
      seconds: endBeat() * spb(), lanes: lanes(), selected: { lane: `s${selS}`, block: selN }, snap: spb() / 4,
      onSelect(lane, block) {
        if (!/^s\d+$/.test(lane)) return;
        const i = Number(lane.slice(1));
        const again = i === selS;
        selS = i; selN = block ?? null;
        if (again) { drawRoll(); drawRight(); tl.select({ lane, block }); } else { drawTimeline(); drawRoll(); drawRight(); }
      },
      onBlock(lane, b, v, moving) {
        const s = A.singers[Number(lane.slice(1))]; const n = s && s.notes[b]; if (!n) return;
        n[0] = Math.max(0, Math.round((v.start / spb()) * 1000) / 1000); n[1] = Math.max(0.0625, Math.round((v.len / spb()) * 1000) / 1000);
        if (!moving) { s.notes.sort((x, y) => x[0] - y[0]); selN = s.notes.indexOf(n); changed({ right: true }); } else drawRoll();
      },
      onCurve(lane, pts, moving) {
        if (lane !== 'dyn' || !S()) return;
        S().dynamics = pts.map(([t, v]) => [Math.round((t / spb()) * 100) / 100, Math.round(v * 100) / 100]);
        if (!moving) changed();
      },
      onDouble(lane, block, t) {
        if (!/^s\d+$/.test(lane) || block != null) return;
        const i = Number(lane.slice(1)), s = A.singers[i], b = Math.round((t / spb()) * 4) / 4;
        const near = s.notes.length ? s.notes.reduce((a, n) => (Math.abs(n[0] - b) < Math.abs(a[0] - b) ? n : a)) : null;
        s.notes.push([b, 1, near ? near[2] : 64, 0.7]); s.notes.sort((x, y) => x[0] - y[0]);
        selS = i; selN = s.notes.findIndex((n) => n[0] === b); changed({ right: true });
      },
      onDelete(lane, block) { const s = A.singers[Number(String(lane).slice(1))]; if (s && block != null) { s.notes.splice(block, 1); selN = null; changed({ right: true }); } },
    });
    tlBox.replaceChildren(tl.el); requestAnimationFrame(() => tl && tl.draw());
  }

  // the roll: pitch against beat for the selected singer, the others faint behind it
  let rollDrag = null;
  function rollGeom() {
    const all = A.singers.flatMap((s) => s.notes.map((n) => n[2]));
    const lo = Math.min(...all, 60) - 3, hi = Math.max(...all, 72) + 3;
    const W = Math.max(320, roll.parentNode ? roll.parentNode.clientWidth : 640), H = Math.min(420, Math.max(180, (hi - lo + 1) * 9));
    return { lo, hi, W, H, x: (b) => 40 + (b / endBeat()) * (W - 48), y: (p) => H - 6 - ((p - lo + 0.5) / (hi - lo + 1)) * (H - 12), row: (H - 12) / (hi - lo + 1) };
  }
  function drawRoll() {
    if (!A) return;
    const G = rollGeom(), dpr = window.devicePixelRatio || 1;
    roll.width = G.W * dpr; roll.height = G.H * dpr; roll.style.width = `${G.W}px`; roll.style.height = `${G.H}px`;
    const g = roll.getContext('2d'); g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.fillStyle = '#12151b'; g.fillRect(0, 0, G.W, G.H);
    const scale = keys && A.key ? keyPcs(A.key) : null;
    for (let p = G.lo; p <= G.hi; p++) {
      const y = G.y(p);
      if (scale && scale.has(((p % 12) + 12) % 12)) { g.fillStyle = 'rgba(255,255,255,0.045)'; g.fillRect(40, y - G.row / 2, G.W - 40, G.row); }
      if (p % 12 === 0) { g.fillStyle = '#7d8696'; g.font = '10px system-ui'; g.fillText(pname(p), 4, y + 3); g.fillStyle = 'rgba(255,255,255,0.12)'; g.fillRect(40, y + G.row / 2, G.W - 40, 1); }
    }
    for (let b = 0; b <= endBeat(); b++) { g.fillStyle = b % 4 ? 'rgba(255,255,255,0.04)' : 'rgba(255,255,255,0.1)'; g.fillRect(G.x(b), 0, 1, G.H); }
    A.singers.forEach((s, i) => {
      if (i === selS) return;
      g.fillStyle = laneColor(i); g.globalAlpha = 0.25;
      for (const n of s.notes) g.fillRect(G.x(n[0]), G.y(n[2]) - G.row / 2 + 1, Math.max(2, G.x(n[0] + n[1]) - G.x(n[0]) - 1), G.row - 2);
    });
    g.globalAlpha = 1;
    const s = S(); if (!s) return;
    s.notes.forEach((n, j) => {
      const x = G.x(n[0]), w = Math.max(3, G.x(n[0] + n[1]) - x - 1), y = G.y(n[2]) - G.row / 2 + 1;
      g.fillStyle = laneColor(selS); g.globalAlpha = 0.45 + 0.55 * n[3]; g.fillRect(x, y, w, G.row - 2); g.globalAlpha = 1;
      if (j === selN) { g.strokeStyle = '#fff'; g.lineWidth = 1.5; g.strokeRect(x - 0.5, y - 0.5, w + 1, G.row - 1); }
      const word = n[4] && (n[4].lyric || n[4].syl);
      if (word && w > 14) { g.fillStyle = '#0b0d10'; g.font = '10px system-ui'; g.fillText(word, x + 2, y + G.row - 4, w - 3); }
    });
  }
  function keyPcs(key) {
    const t = { C: 0, 'C#': 1, Db: 1, D: 2, 'D#': 3, Eb: 3, E: 4, F: 5, 'F#': 6, Gb: 6, G: 7, 'G#': 8, Ab: 8, A: 9, 'A#': 10, Bb: 10, B: 11 }[key.tonic];
    const SC = { major: [0, 2, 4, 5, 7, 9, 11], minor: [0, 2, 3, 5, 7, 8, 10], harmonic_minor: [0, 2, 3, 5, 7, 8, 11], dorian: [0, 2, 3, 5, 7, 9, 10], phrygian: [0, 1, 3, 5, 7, 8, 10],
      lydian: [0, 2, 4, 6, 7, 9, 11], mixolydian: [0, 2, 4, 5, 7, 9, 10], pentatonic_major: [0, 2, 4, 7, 9], pentatonic_minor: [0, 3, 5, 7, 10] }[key.scale];
    return t == null || !SC ? null : new Set(SC.map((x) => (x + t) % 12));
  }
  const rollHit = (e) => {
    const G = rollGeom(), r = roll.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top, s = S();
    if (!s) return { G, j: -1, x, y };
    const j = s.notes.findIndex((n) => x >= G.x(n[0]) && x <= G.x(n[0] + n[1]) && Math.abs(y - G.y(n[2])) <= G.row / 2 + 1);
    return { G, j, x, y };
  };
  roll.addEventListener('pointerdown', (e) => {
    if (!A) return;
    const { G, j, y } = rollHit(e);
    if (j < 0) { selN = null; drawRoll(); drawRight(); return; }
    selN = j; rollDrag = { j, y0: y, p0: S().notes[j][2], G };
    if (roll.isConnected) try { roll.setPointerCapture(e.pointerId); } catch { /* */ }
    drawRoll(); drawRight(); roll.focus();
  });
  roll.addEventListener('pointermove', (e) => {
    if (!rollDrag) return;
    const r = roll.getBoundingClientRect(), dy = e.clientY - r.top - rollDrag.y0;
    const p = Math.max(0, Math.min(127, Math.round(rollDrag.p0 - dy / rollDrag.G.row)));
    const n = S().notes[rollDrag.j]; if (n[2] !== p) { n[2] = p; drawRoll(); }
  });
  roll.addEventListener('pointerup', () => { if (rollDrag) { rollDrag = null; changed({ right: true }); } });

  function drawProblems() {
    probBox.replaceChildren(...(chk && chk.length ? [h('div', { class: 'sx-miss' }, h('b', {}, `The engine would refuse ${chk.length}:`), h('ul', {}, ...chk.slice(0, 12).map((p) => h('li', {}, p))))] : []));
  }

  // ------------------------------------------------------------------ right: arrangement, singer, words, harmony, note
  function drawRight() {
    if (!A) { right.replaceChildren(); return; }
    const s = S();
    const kids = [card('Arrangement', [
      text('Name', () => A.name, (v) => { A.name = v.trim(); changed(true); }, { placeholder: 'what it is: dawn_chant_trio', title: 'presets/vocal_arrangements/<name>.json' }),
      text('About', () => A.about, (v) => { A.about = v; changed(true); }, { rows: 2, placeholder: 'One sentence: who sings what, and why these voices for this piece' }),
      num('Tempo (bpm)', () => A.bpm, (v) => { A.bpm = v; cache.clear(); changed(); }, { min: 30, max: 260, step: 1 }),
      sel('Key', () => (A.key || {}).tonic || 'A', (v) => { A.key = { ...(A.key || {}), tonic: v }; changed(); }, (keys && keys.tonics) || []),
      sel('Scale', () => (A.key || {}).scale || 'minor', (v) => { A.key = { ...(A.key || {}), scale: v }; changed(); }, (keys && keys.scales) || []),
    ])];
    if (s) {
      kids.push(card(`Singer: ${s.name}`, [
        text('Part name', () => s.name, (v) => { s.name = v.trim(); changed(); }, { title: 'The score part this singer becomes: a real name that says who sings what' }),
        sel('Voice', () => s.voice, (v) => { s.voice = v; changed({ right: true }); }, (voices || []).map((x) => [x.name, x.name])),
        h('div', { class: 'sub' }, ((voices || []).find((x) => x.name === s.voice) || {}).character || ''),
        sel('Role', () => s.role || 'melody', (v) => { s.role = v; changed(true); }, ROLES),
        text('Why', () => s.why, (v) => { s.why = v; changed(true); }, { rows: 2, placeholder: 'why this voice sings this line' }),
        num('Level (dB, heard here)', () => s.gain_db ?? 0, (v) => { if (v) s.gain_db = v; else delete s.gain_db; changed(true); }, { min: -24, max: 12, step: 0.5 }),
        num('Pan (heard here)', () => s.pan ?? 0, (v) => { if (v) s.pan = v; else delete s.pan; changed(true); }, { min: -1, max: 1, step: 0.05 }),
        h('div', { class: 'row' },
          h('button', { class: s.mute ? 'on' : '', onclick: () => { s.mute = !s.mute || undefined; if (!s.mute) delete s.mute; changed({ right: true }); } }, s.mute ? 'Muted' : 'Mute'),
          h('button', { class: solo === selS ? 'on' : '', title: 'Heard alone in Play all (not saved)', onclick: () => { solo = solo === selS ? null : selS; drawTimeline(); drawRight(); } }, solo === selS ? 'Soloed' : 'Solo'),
          h('button', { onclick: duplicate }, 'Double it'),
          h('button', { class: 'ds-x', disabled: A.singers.length < 2 || undefined, onclick: removeSinger }, 'Remove')),
      ]));
      kids.push(wordsCard(s), harmonyCard(s));
      if (selN != null && s.notes[selN]) kids.push(noteCard(s, s.notes[selN]));
    }
    kids.push(card('Save', [
      h('div', { class: 'note' }, `presets/vocal_arrangements/${A.name || '<name>'}.json. Send to score writes each unmuted singer as a part (its voice, role, notes and words); level and pan here are for listening, the mix preset places the parts.`),
      h('div', { class: 'row' }, h('button', { class: 'primary', onclick: () => save(false) }, 'Save'), h('button', { onclick: () => toScore(false) }, 'Send to score')),
    ]));
    const jb = jsonBox({ kind: 'singers', pid: cb.pid, templates: null, get: () => A, set: (d) => { A = d; selS = 0; selN = null; drawAll(); changed(); }, toast: cb.toast,
      example: async () => { const r = await api.vocals.example(cb.pid()); return { preset: r.arrangement, name: r.arrangement.name }; } });
    const raw = h('details', { class: 'fk-card' }, h('summary', {}, 'Raw JSON (with the AI guide in the example)'), jb);
    right.replaceChildren(raw, ...kids);
  }
  function wordsCard(s) {
    const ta = h('textarea', { rows: 3, placeholder: 'a-maz-ing grace how sweet _ the sound', spellcheck: 'false',
      title: 'One syllable per note in order: a hyphen splits a word (a-maz-ing), _ holds the vowel before over the next note (a melisma). Words of several syllables are split for you.' });
    ta.value = s.notes.map((n) => (n[4] && n[4].lyric) || '').filter(Boolean).join(' ');
    ta.addEventListener('keydown', (e) => e.stopPropagation());
    const out = h('div', { class: 'sub' });
    const fit = async () => {
      try {
        const r = await api.vocals.lyrics(cb.pid(), ta.value, s.notes);
        s.notes = r.notes; changed();
        out.textContent = `${r.syllables.length} syllables on ${s.notes.length} notes${r.unused ? `; ${r.unused} words have no note (add notes)` : ''}${r.silent_notes ? `; ${r.silent_notes} notes have no word` : ''}. Check each "sung as" by ear.`;
      } catch (e) { out.textContent = e.message; }
    };
    return card('Words', [ta, h('div', { class: 'row' }, h('button', { class: 'primary', onclick: fit }, 'Fit words to notes')), out,
      h('div', { class: 'note' }, 'lyric is what a reader sees; syl is what the engine sings, a syllable of its own sounds ([consonant] + vowel [+ vowel] [+ coda]). It is proposed from the spelling and you correct it per note.')]);
  }
  function harmonyCard(s) {
    let iv = 'third_below', voice = s.voice;
    return card('Harmony', [
      sel('Interval', () => iv, (v) => { iv = v; }, (keys && keys.intervals) || []),
      sel('Sung by', () => voice, (v) => { voice = v; }, (voices || []).map((x) => [x.name, x.name])),
      h('div', { class: 'row' }, h('button', { title: `A new singer on ${s.name}'s words, moved along ${A.key ? `${A.key.tonic} ${A.key.scale}` : 'the key'}`, onclick: async () => {
        try {
          const r = await api.vocals.harmonize(cb.pid(), { notes: s.notes, interval: iv, key: A.key || { tonic: 'C', scale: 'major' } });
          const nm = await askName('Name the harmony', `A part name for the line ${iv.replace('_', ' ')} ${s.name}:`, `${s.name.replace(/^(lead|solo)_/, '')}_${iv}`, A.singers.map((x) => x.name));
          if (!nm) return;
          A.singers.push({ name: nm, voice, role: 'counter', why: `${iv.replace('_', ' ')} ${s.name}`, gain_db: -4, notes: r.notes });
          selS = A.singers.length - 1; selN = null; changed({ right: true });
        } catch (e) { cb.toast(e.message, true); }
      } }, '+ Add this harmony')),
    ]);
  }
  function noteCard(s, n) {
    const x = () => { if (!n[4]) n[4] = {}; return n[4]; };
    const tidy = () => { if (n[4] && !Object.keys(n[4]).length) n.length = 4; };
    const setX = (k, v) => { if (v === '' || v == null) { if (n[4]) delete n[4][k]; } else x()[k] = v; tidy(); changed(); };
    return card(`Note ${selN + 1} of ${s.name}`, [
      num('Beat', () => n[0], (v) => { n[0] = Math.max(0, v); s.notes.sort((a, b) => a[0] - b[0]); selN = s.notes.indexOf(n); changed(); }, { min: 0, max: 512, step: 0.25 }),
      num('Beats', () => n[1], (v) => { n[1] = Math.max(0.0625, v); changed(); }, { min: 0.0625, max: 64, step: 0.25 }),
      num(`Pitch (${pname(n[2])})`, () => n[2], (v) => { n[2] = Math.round(v); changed(); }, { min: 0, max: 127, step: 1 }),
      num('Velocity', () => n[3], (v) => { n[3] = Math.max(0.01, Math.min(1, v)); changed(); }, { min: 0.01, max: 1, step: 0.01 }),
      text('Lyric (read)', () => (n[4] || {}).lyric, (v) => setX('lyric', v.trim())),
      text('Sung as (syl)', () => (n[4] || {}).syl, (v) => setX('syl', v.trim()), { title: 'What the engine sings: [consonant] + vowel [+ vowel] [+ coda]' }),
      sel('Hum', () => ((n[4] || {}).vowel === 'm' ? 'yes' : 'no'), (v) => setX('vowel', v === 'yes' ? 'm' : ''), [['no', 'sung'], ['yes', 'hummed (mouth closed)']]),
      num('Breath before', () => (n[4] || {}).breath ?? 0, (v) => setX('breath', v || ''), { min: 0, max: 1, step: 0.05 }),
    ]);
  }

  // ------------------------------------------------------------------ singers
  async function addSinger() {
    const nm = await askName('Add a singer', 'A part name that says who sings what (alto_answer, call_tenor, low_drone_bass):', 'answer_voice', A.singers.map((x) => x.name));
    if (!nm) return;
    const v = (voices || []).find((x) => x.name !== (S() || {}).voice) || (voices || [])[0];
    A.singers.push({ name: nm, voice: v ? v.name : '', role: 'counter', why: '', notes: [] });
    selS = A.singers.length - 1; selN = null; changed({ right: true });
    cb.toast('Double-click the new lane to add notes, or use Harmony on another singer.');
  }
  async function duplicate() {
    const s = S(); const nm = await askName('Double this singer', 'A part name for the doubled line (a second voice on the same notes):', `${s.name}_double`, A.singers.map((x) => x.name));
    if (!nm) return;
    A.singers.push({ ...clone(s), name: nm, gain_db: (s.gain_db || 0) - 3 }); selS = A.singers.length - 1; changed({ right: true });
  }
  async function removeSinger() {
    const s = S();
    if (!(await choose('Remove the singer?', `${s.name} and its ${s.notes.length} notes.`, [{ label: 'Cancel', value: false }, { label: 'Remove', value: true, primary: true }]))) return;
    A.singers.splice(selS, 1); selS = Math.max(0, selS - 1); selN = null; if (solo != null) solo = null; changed({ right: true });
  }

  // ------------------------------------------------------------------ hear: each singer by the engine, placed here
  function stop() {
    cancelAnimationFrame(raf);
    for (const p of playing) { try { p.src.stop(); } catch { /* */ } }
    playing = []; busy = false;
    if (tl) tl.setPlayhead(null);
    if (A && !el.hidden) { const b = mid.querySelector('.rd-hear .primary'); if (b) b.textContent = '▶ Play all'; }
  }
  async function render(s) {
    const key = JSON.stringify([s.voice, s.notes, s.dynamics || null, s.role || null, A.bpm]);
    if (cache.has(key)) return cache.get(key);
    const ctx = await cb.ctx();
    const buf = await ctx.decodeAudioData(await api.vocals.singer(cb.pid(), { ...s, gain_db: undefined, pan: undefined, mute: undefined }, A.bpm));
    if (cache.size > 48) cache.delete(cache.keys().next().value);
    cache.set(key, buf); return buf;
  }
  async function playAll(only) {
    if (!A || busy) return;
    stop(); cb.stopMain(); busy = true;
    const pick = A.singers.map((s, i) => [s, i]).filter(([s, i]) => s.notes.length && (only != null ? i === only : solo != null ? i === solo : !s.mute));
    if (!pick.length) { busy = false; cb.toast('No singer with notes to play', true); return; }
    info.textContent = `singing ${pick.length} part${pick.length > 1 ? 's' : ''} through the engine…`;
    try {
      const t0 = performance.now();
      let done = 0;
      const bufs = await Promise.all(pick.map(([s]) => render(s).then((x) => { done++; if (busy) info.textContent = `sung ${done} of ${pick.length} parts…`; return x; })));
      if (!busy) return;
      const ctx = await cb.ctx(); if (ctx.state === 'suspended') await ctx.resume();
      const at = ctx.currentTime + 0.08, out = ctx.monitor || ctx.destination;
      playing = pick.map(([s], k) => {
        const src = ctx.createBufferSource(); src.buffer = bufs[k];
        const g = ctx.createGain(); g.gain.value = Math.pow(10, (s.gain_db || 0) / 20);
        const pn = ctx.createStereoPanner(); pn.pan.value = s.pan || 0;
        src.connect(g).connect(pn).connect(out);
        startPreview(src, at + Math.min(...s.notes.map((n) => n[0])) * spb());   // stops at the render's audible end
        return { src };
      });
      playT0 = at; busy = false;
      const total = Math.max(...pick.map(([s], k) => Math.min(...s.notes.map((n) => n[0])) * spb() + bufs[k].duration));
      info.textContent = `${pick.map(([s]) => s.name).join(' + ')} · ${total.toFixed(1)} s${performance.now() - t0 > 80 ? ` · rendered in ${((performance.now() - t0) / 1000).toFixed(1)} s` : ''}`;
      const b = mid.querySelector('.rd-hear .primary'); if (b) b.textContent = '■ Stop';
      const tick = () => {
        const t = ctx.currentTime - playT0;
        if (t > total || !playing.length) { stop(); return; }
        if (tl) tl.setPlayhead(Math.max(0, t)); raf = requestAnimationFrame(tick);
      };
      raf = requestAnimationFrame(tick);
    } catch (e) { busy = false; info.textContent = `Not played: ${e.message}`; cb.toast(e.message, true); }
  }

  // ------------------------------------------------------------------ check, save, send to score
  // after an edit: the timeline and the roll redraw unless quiet; the right panel only when asked (a field being typed
  // in must keep its focus), and the engine's check runs a moment later
  function changed(o = {}) {
    if (!A) return;
    if (o === true) o = { quiet: true };
    if (!o.quiet) { drawTimeline(); drawRoll(); }
    if (o.right) drawRight();
    cb.update();
    clearTimeout(timer); timer = setTimeout(recheck, 350);
  }
  async function recheck() {
    if (!A) return;
    try { chk = (await api.vocals.check(cb.pid(), A)).problems || []; } catch (e) { chk = [e.message]; }
    drawProblems(); cb.update();
  }
  async function save(overwrite) {
    if (!A) return false;
    const nm = await ensureName(A.name, { character: A.about, summary: A.singers.map((s) => s.name).join(' ') }, 'arrangement', list.filter((x) => x !== openedAs));
    if (!nm) return false;
    if (nm !== A.name) { A.name = nm; drawRight(); }
    try {
      const r = await api.vocals.save(cb.pid(), { arrangement: A, overwrite: overwrite || openedAs === A.name });
      saved = JSON.stringify(A); openedAs = A.name; isNewA = false;
      cb.toast(`Saved ${r.written.join(', ')}`);
      list = (await api.vocals.list(cb.pid())).arrangements || []; drawLeft(); cb.update();
      return true;
    } catch (e) {
      if ((e.data && e.data.exists) || /exists in this project/.test(e.message)) {
        const ok = await choose('Replace the arrangement?', `${e.message}. Replace it? The old file is backed up to .ui_backups/.`, [{ label: 'Cancel', value: false }, { label: 'Replace', value: true, primary: true }]);
        return ok ? save(true) : false;
      }
      cb.toast(e.message, true); return false;
    }
  }
  async function toScore(replace) {
    if (!A) return;
    try {
      const r = await api.vocals.toScore(cb.pid(), { arrangement: A, replace });
      cb.toast(`${r.score}: ${r.written.join(', ')} written. ${r.note}`);
      await cb.onSaved(r);
    } catch (e) {
      if ((e.data && e.data.exists) || /already has/.test(e.message)) {
        const ok = await choose('Replace the parts?', `${e.message} The old score is backed up to .ui_backups/.`, [{ label: 'Cancel', value: false }, { label: 'Replace', value: true, primary: true }]);
        if (ok) toScore(true);
        return;
      }
      cb.toast(e.message, true);
    }
  }

  function drawAll() { drawLeft(); drawMid(); drawRight(); }
  window.addEventListener('resize', () => { if (!el.hidden && A) { drawRoll(); if (tl) tl.draw(); } });
  return view;
}
