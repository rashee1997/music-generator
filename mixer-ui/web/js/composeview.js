// composeview.js - Studio view for Composition, Tension & Arrangement Tools:
//   1. Palette & Meter Suggesters (palette.py, meter.py) with accept/reject rationale tracking
//   2. Motif, Phrase & Idiom Generator (candidates.py, idioms.py, counterpoint.py, harmony_fit.py) + audition & insert
//   3. Notes Plan & Tension Compiler (notes_plan.py check / save / build)
import { api } from './api.js';
import { h } from './strip.js';
import { toast } from './ui.js';

const clone = (x) => JSON.parse(JSON.stringify(x));

export function createComposeView(cb) {
  const el = h('div', { class: 'rd cv' });
  const left = h('div', { class: 'rd-left' });
  const mid = h('div', { class: 'rd-mid' });
  const right = h('div', { class: 'rd-right' });
  el.append(left, mid, right);

  let pid = null;
  let tool = 'suggest'; // suggest | generate | notesplan
  let playing = null;

  // Suggest state
  let briefText = '';
  let sugData = null;
  let palDecisions = new Map(); // backend -> {state: 'accepted'|'rejected'|null, why: string, item}
  let meterChoice = null; // candidate meter string
  let meterWhy = '';
  let applyMeterToScore = true;

  // Generator state
  let idiomsCat = null;
  let genMode = 'motif'; // motif | idiom | counterpoint | harmony_fit
  let genResult = null;
  let genTargetTrack = '';
  let genInsertMode = 'replace';
  let genOffsetBeats = 0;
  let motifDegrees = '1, 3, 5, 4, 2';
  let motifRhythm = '0.5, 0.5, 1.0, 0.5, 1.5';
  let idiomName = '';
  let idiomChords = 'i, VI, iv, V';
  let idiomBars = 4;
  let cpSpecies = 1;

  // Notes plan state
  let npData = null;
  let npSaved = null;
  let npProblems = [];
  let npRaw = false;
  let npRawText = '';

  const view = {
    el,
    label: 'Compose',
    noun: 'Composition',
    hint: 'Palette & meter suggesters, motif/idiom generator, and notes-plan tension compiler',
    title: () => (tool === 'suggest' ? 'palette & meter' : tool === 'generate' ? 'motif & idiom generator' : 'notes plan'),
    dirty: () => tool === 'notesplan' && npData != null && JSON.stringify(npData) !== npSaved,
    isNew: () => false,
    // what the co-pilot and the control API read and write (wiring/studiocmds.js): the design open now, as JSON
    // (the notes plan: the other two tools write nothing until their own Save)
    design: { get: () => (tool === 'notesplan' ? npData : null), set(d) { npData = d; npRawText = JSON.stringify(d, null, 2); draw(); cb.update(); }, problems: () => npProblems },
    status: () => ({
      problems: npProblems.filter((p) => p.level === 'FAIL').length,
      warnings: npProblems.filter((p) => p.level === 'WARN').length,
    }),
    async show(arg) {
      if (arg && arg.tool) tool = arg.tool;
      if (pid !== cb.pid()) {
        pid = cb.pid();
        sugData = null;
        genResult = null;
        npData = null;
        npSaved = null;
        npProblems = [];
      }
      if (!idiomsCat) {
        try { idiomsCat = await api.compose.idioms(pid); } catch { idiomsCat = { idioms: [], tension_devices: [] }; }
        if (!idiomName && idiomsCat.idioms.length) idiomName = idiomsCat.idioms[0].name;
      }
      if (tool === 'suggest' && !sugData) await loadSuggest();
      if (tool === 'notesplan' && !npData) await loadNotesPlan();
      draw();
      cb.update();
    },
    hide() { stopAudio(); },
    revert() {
      if (tool === 'notesplan' && npSaved != null) {
        npData = JSON.parse(npSaved);
        npRawText = JSON.stringify(npData, null, 2);
        draw();
      }
    },
    reset() {
      pid = null; sugData = null; genResult = null; npData = null; npSaved = null; npProblems = [];
      stopAudio();
    },
    save: async () => {
      if (tool === 'notesplan') return await runNotesPlan('save');
      if (tool === 'suggest') return await saveSuggestions();
      return true;
    },
  };

  function stopAudio() {
    if (playing) {
      try { playing.stop(); } catch {}
      playing = null;
    }
  }

  async function playWav(ab) {
    stopAudio();
    cb.stopMain();
    const ctx = cb.ctx();
    if (ctx.state === 'suspended') await ctx.resume();
    const buf = await ctx.decodeAudioData(ab.slice(0));
    const src = ctx.createBufferSource();
    src.buffer = buf;
    src.connect(ctx.monitor || ctx.destination);
    src.onended = () => { if (playing === src) playing = null; };
    src.start();
    playing = src;
  }

  async function loadSuggest() {
    try {
      sugData = await api.compose.suggest(pid, briefText);
      if (!briefText && sugData.brief) briefText = sugData.brief;
      palDecisions.clear();
      const curParts = (sugData.current_instrumentation || {}).parts || [];
      for (const p of curParts) {
        if (p && p.backend) palDecisions.set(p.backend, { state: 'accepted', why: p.why || '', item: p });
      }
      const curM = sugData.current_meter || {};
      if (curM.bar) { meterChoice = curM.bar; meterWhy = curM.why || ''; }
      else if (sugData.meter && sugData.meter.candidates && sugData.meter.candidates.length) {
        meterChoice = sugData.meter.candidates[0].meter;
        meterWhy = sugData.meter.candidates[0].why_listed || '';
      }
    } catch (e) { toast(e.message, true); }
  }

  async function saveSuggestions() {
    if (!sugData) return false;
    const accepted = [];
    const rejected = [];
    for (const [, dec] of palDecisions.entries()) {
      if (dec.state === 'accepted') {
        accepted.push({
          backend: dec.item.backend,
          name: dec.item.name || dec.item.backend,
          why: dec.why || dec.item.why || 'chosen for brief',
        });
      } else if (dec.state === 'rejected') {
        rejected.push({
          backend: dec.item.backend,
          name: dec.item.name || dec.item.backend,
          why: dec.why || 'rejected for this piece',
        });
      }
    }
    const cands = (sugData.meter && sugData.meter.candidates) || [];
    const considered = cands
      .filter((c) => c.meter !== meterChoice)
      .map((c) => ({ bar: c.meter, why: c.why_listed || 'considered' }));
    try {
      const r = await api.compose.saveSuggestions(pid, {
        instrumentation: { parts: accepted, rejected },
        meter: { bar: meterChoice || '4/4', why: meterWhy || 'chosen for brief', considered },
        apply_to_score: applyMeterToScore,
      });
      toast(`Saved ${r.written.join(', ')}`);
      if (applyMeterToScore && cb.onSaved) cb.onSaved('compose');
      return true;
    } catch (e) { toast(e.message, true); return false; }
  }

  async function loadNotesPlan() {
    try {
      const r = await api.compose.notesPlanGet(pid);
      npData = r.plan;
      npSaved = JSON.stringify(npData);
      npRawText = JSON.stringify(npData, null, 2);
      npProblems = r.problems || [];
    } catch (e) { toast(e.message, true); }
  }

  async function runNotesPlan(action) {
    if (!npData) return false;
    if (npRaw) {
      try { npData = JSON.parse(npRawText); } catch (e) { toast(`Invalid JSON: ${e.message}`, true); return false; }
    }
    try {
      const r = await api.compose.notesPlanAction(pid, { action, plan: npData });
      npProblems = r.problems || [];
      if (action !== 'check') {
        npSaved = JSON.stringify(npData);
        if (r.written) toast(`${action === 'build' ? 'Built score' : 'Saved'}: ${r.written.join(', ')}`);
        if (action === 'build' && cb.onSaved) cb.onSaved('compose');
      } else {
        toast(r.ok ? 'Notes plan check passed' : 'Notes plan has problems (see right panel)', !r.ok);
      }
      draw(); cb.update();
      return !!r.ok;
    } catch (e) {
      toast(e.message, true);
      return false;
    }
  }

  function draw() {
    drawLeft();
    drawMid();
    drawRight();
  }

  function drawLeft() {
    const tools = [
      ['suggest', 'Palette & Meter', 'Suggest instruments and meter with rationale'],
      ['generate', 'Motif & Idioms', 'Generate, audition & insert phrases/counterpoint'],
      ['notesplan', 'Notes Plan & Tension', 'Section tension devices & compile to score'],
    ];
    left.replaceChildren(
      h('div', { class: 'lm-head' }, 'Composition tools'),
      ...tools.map(([id, lbl, sub]) => h('button', {
        class: `rd-item${tool === id ? ' on' : ''}`,
        onclick: async () => {
          tool = id;
          if (tool === 'suggest' && !sugData) await loadSuggest();
          if (tool === 'notesplan' && !npData) await loadNotesPlan();
          draw(); cb.update();
        },
      }, h('b', {}, lbl), h('span', { class: 'sub' }, sub))),
    );
  }

  function drawMid() {
    if (tool === 'suggest') return drawSuggestMid();
    if (tool === 'generate') return drawGenMid();
    return drawNotesPlanMid();
  }

  function drawSuggestMid() {
    const inp = h('input', {
      class: 'grow',
      placeholder: 'Describe the cue / mood / ensemble (e.g. tense strings chase, warm acoustic ballad)…',
      value: briefText,
      onchange: (e) => { briefText = e.target.value; },
    });
    const header = h('div', { class: 'row' },
      inp,
      h('button', { class: 'primary', onclick: async () => { briefText = inp.value; await loadSuggest(); draw(); } }, 'Suggest'),
      h('button', { onclick: saveSuggestions }, 'Save to Direction Sheet'),
    );
    const body = [];
    if (sugData) {
      const mCands = (sugData.meter && sugData.meter.candidates) || [];
      body.push(h('div', { class: 'sx-box' },
        h('div', { class: 'pv-head' }, h('b', {}, 'Meter candidates (meter.py)'), h('span', { class: 'grow' }),
          h('label', { class: 'sub' }, h('input', {
            type: 'checkbox', checked: applyMeterToScore,
            onchange: (e) => { applyMeterToScore = e.target.checked; },
          }), ' Apply chosen meter to score')),
        ...mCands.map((c) => h('label', { class: 'sx-row' },
          h('input', {
            type: 'radio', name: 'meter_cand', checked: meterChoice === c.meter,
            onchange: () => { meterChoice = c.meter; meterWhy = c.why_listed || c.feel || ''; drawRight(); },
          }),
          h('b', { class: 'mono' }, c.meter),
          h('span', { class: 'sub' }, `${c.grouping || ''} · ${c.feel || ''}`),
          h('span', { class: 'sub grow right' }, c.why_listed || ''),
        )),
        h('input', {
          placeholder: 'Why this meter?', value: meterWhy,
          oninput: (e) => { meterWhy = e.target.value; },
        }),
      ));

      const groups = [['anchors', 'Anchors'], ['colours', 'Colours'], ['hybrids', 'Hybrids'], ['wildcards', 'Wildcards'], ['gm', 'GM Fallback']];
      for (const [gk, glabel] of groups) {
        const items = (sugData.palette && sugData.palette[gk]) || [];
        if (!items.length) continue;
        body.push(h('div', { class: 'sx-box' },
          h('b', {}, `Palette · ${glabel}`),
          ...items.map((it) => {
            const key = it.backend || it.name;
            const dec = palDecisions.get(key) || { state: null, why: it.why || '', item: it };
            const setState = (st) => {
              const next = dec.state === st ? null : st;
              palDecisions.set(key, { state: next, why: dec.why || it.why || '', item: it });
              draw();
            };
            return h('div', { class: 'sx-card' },
              h('div', { class: 'sx-row' },
                h('b', {}, it.name || key),
                h('span', { class: 'pill mono' }, it.backend || ''),
                h('span', { class: 'sub grow' }, it.why || ''),
                h('button', { class: dec.state === 'accepted' ? 'on' : '', onclick: () => setState('accepted') }, 'Accept'),
                h('button', { class: dec.state === 'rejected' ? 'on' : '', onclick: () => setState('rejected') }, 'Reject'),
              ),
              dec.state ? h('input', {
                placeholder: dec.state === 'accepted' ? 'Why chosen…' : 'Why rejected…',
                value: dec.why || '',
                oninput: (e) => { dec.why = e.target.value; palDecisions.set(key, dec); drawRight(); },
              }) : '',
            );
          }),
        ));
      }
    }
    mid.replaceChildren(header, ...body);
  }

  function drawGenMid() {
    const s = cb.session ? cb.session() : null;
    const tracks = (s && s.tracks) || [];
    if (!genTargetTrack && tracks.length) genTargetTrack = tracks[0].name;

    const tabs = [
      ['motif', 'Motif Variations'],
      ['idiom', 'Accompaniment Idioms'],
      ['counterpoint', 'Counterpoint'],
      ['harmony_fit', 'Harmony Fit'],
    ];
    const tabBar = h('div', { class: 'row' },
      ...tabs.map(([id, lbl]) => h('button', {
        class: genMode === id ? 'on' : '',
        onclick: () => { genMode = id; genResult = null; draw(); },
      }, lbl)),
    );

    const form = h('div', { class: 'sx-box' });
    const trackSel = h('select', { onchange: (e) => { genTargetTrack = e.target.value; } },
      ...tracks.map((t) => h('option', { value: t.name, selected: t.name === genTargetTrack }, `${t.name} (${t.role || '?'})`)));

    if (genMode === 'motif') {
      const deg = h('input', { value: motifDegrees, oninput: (e) => { motifDegrees = e.target.value; } });
      const rhy = h('input', { value: motifRhythm, oninput: (e) => { motifRhythm = e.target.value; } });
      form.append(
        h('div', { class: 'sx-row' }, h('b', {}, 'Degrees'), deg, h('span', { class: 'sub' }, '1=tonic, e.g. 1, 3, 5, 4, 2')),
        h('div', { class: 'sx-row' }, h('b', {}, 'Rhythm'), rhy, h('span', { class: 'sub' }, 'beats, e.g. 0.5, 0.5, 1, 0.5, 1.5')),
      );
    } else if (genMode === 'idiom') {
      const iSel = h('select', { onchange: (e) => { idiomName = e.target.value; } },
        ...((idiomsCat && idiomsCat.idioms) || []).map((x) => h('option', { value: x.name, selected: x.name === idiomName }, `${x.name} (${x.role})`)));
      const ch = h('input', { value: idiomChords, oninput: (e) => { idiomChords = e.target.value; } });
      const br = h('input', { type: 'number', min: 1, max: 32, value: idiomBars, class: 'num', oninput: (e) => { idiomBars = +e.target.value || 4; } });
      form.append(
        h('div', { class: 'sx-row' }, h('b', {}, 'Idiom'), iSel),
        h('div', { class: 'sx-row' }, h('b', {}, 'Chords'), ch, h('b', {}, 'Bars'), br),
      );
    } else if (genMode === 'counterpoint') {
      const spSel = h('select', { onchange: (e) => { cpSpecies = +e.target.value; } },
        [1, 2, 3].map((n) => h('option', { value: n, selected: cpSpecies === n }, `Species ${n}`)));
      form.append(
        h('div', { class: 'sx-row' }, h('b', {}, 'Cantus track'), trackSel, h('b', {}, 'Species'), spSel),
      );
    } else {
      form.append(
        h('div', { class: 'sx-row' }, h('b', {}, 'Track to fit'), trackSel, h('span', { class: 'sub' }, 'Snaps non-chord clashes to score harmony')),
      );
    }

    const genBtn = h('button', {
      class: 'primary',
      onclick: async () => {
        try {
          const payload = { kind: genMode, track: genTargetTrack };
          if (genMode === 'motif') {
            payload.motif = {
              degrees: motifDegrees.split(',').map((x) => Number(x.trim())).filter((x) => !Number.isNaN(x)),
              rhythm: motifRhythm.split(',').map((x) => Number(x.trim())).filter((x) => x > 0),
            };
          } else if (genMode === 'idiom') {
            payload.idiom = idiomName;
            payload.chords = idiomChords;
            payload.bars = idiomBars;
          } else if (genMode === 'counterpoint') {
            payload.species = cpSpecies;
          }
          genResult = await api.compose.generate(pid, payload);
          draw();
        } catch (e) { toast(e.message, true); }
      },
    }, 'Generate');
    form.append(h('div', { class: 'row' }, genBtn));

    const results = [];
    if (genResult && genResult.candidates) {
      const insTrack = h('select', { onchange: (e) => { genTargetTrack = e.target.value; } },
        ...tracks.map((t) => h('option', { value: t.name, selected: t.name === genTargetTrack }, t.name)));
      const insMode = h('select', { onchange: (e) => { genInsertMode = e.target.value; } },
        [['replace', 'Replace track notes'], ['append', 'Append to track'], ['new_track', 'Add as new track']].map(([v, l]) => h('option', { value: v, selected: genInsertMode === v }, l)));
      const offInp = h('input', { type: 'number', step: 0.5, min: 0, value: genOffsetBeats, class: 'num', oninput: (e) => { genOffsetBeats = +e.target.value || 0; } });

      results.push(h('div', { class: 'sx-box' },
        h('div', { class: 'sx-row' }, h('b', {}, 'Insert target'), insTrack, insMode, h('span', { class: 'sub' }, 'Offset (beats)'), offInp)));

      for (const c of genResult.candidates) {
        const trObj = tracks.find((x) => x.name === genTargetTrack);
        results.push(h('div', { class: 'sx-card' },
          h('div', { class: 'sx-row' },
            h('b', {}, c.label),
            c.score != null ? h('span', { class: 'pill mono' }, `score ${c.score}`) : '',
            h('span', { class: 'sub grow' }, `${(c.notes || []).length} notes`),
            h('button', {
              onclick: async () => {
                try {
                  const ab = await api.compose.audition(pid, {
                    notes: c.notes,
                    instrument: (trObj && trObj.instrument) || 'piano',
                    role: (trObj && trObj.role) || 'melody',
                    ...(trObj && trObj.sfz ? { sfz: trObj.sfz } : {}),
                  });
                  await playWav(ab);
                } catch (e) { toast(e.message, true); }
              },
            }, '▶ Audition'),
            h('button', {
              class: 'primary',
              onclick: async () => {
                try {
                  const r = await api.compose.insert(pid, {
                    track: genInsertMode === 'new_track' ? `${genMode}_part` : genTargetTrack,
                    mode: genInsertMode,
                    offset_beats: genOffsetBeats,
                    notes: c.notes,
                    instrument: (trObj && trObj.instrument) || 'acoustic_grand_piano',
                    role: (trObj && trObj.role) || 'melody',
                  });
                  toast(`Inserted ${r.count} notes into ${r.track}`);
                  if (cb.onSaved) cb.onSaved('compose');
                } catch (e) { toast(e.message, true); }
              },
            }, 'Insert'),
          ),
        ));
      }
    }

    mid.replaceChildren(tabBar, form, ...results);
  }

  function drawNotesPlanMid() {
    if (!npData) {
      mid.replaceChildren(h('div', { class: 'note' }, 'Loading notes plan…'));
      return;
    }
    const bar = h('div', { class: 'row' },
      h('button', { onclick: () => { npRaw = !npRaw; if (npRaw) npRawText = JSON.stringify(npData, null, 2); else { try { npData = JSON.parse(npRawText); } catch {} } draw(); } }, npRaw ? 'Structured view' : 'Raw JSON'),
      h('button', { onclick: () => runNotesPlan('check') }, 'Check'),
      h('button', { onclick: () => runNotesPlan('save') }, 'Save'),
      h('button', { class: 'primary', onclick: () => runNotesPlan('build') }, 'Build Score'),
    );

    if (npRaw) {
      const ta = h('textarea', {
        class: 'pv-raw',
        spellcheck: 'false',
        oninput: (e) => {
          npRawText = e.target.value;
          try { npData = JSON.parse(npRawText); ta.classList.remove('bad'); cb.update(); }
          catch { ta.classList.add('bad'); }
        },
      }, npRawText);
      mid.replaceChildren(bar, h('div', { class: 'pv-rawbox' }, ta));
      return;
    }

    const devices = (idiomsCat && idiomsCat.tension_devices) || ['pedal', 'tritone_pedal', 'semitone_cluster', 'minor_ninth_stack', 'octatonic_cell', 'polychord_tritone'];
    const secs = npData.sections || (npData.sections = []);
    const secCards = secs.map((sec, idx) => h('div', { class: 'sx-card' },
      h('div', { class: 'sx-row' },
        h('b', {}, `Section ${idx + 1}`),
        h('input', { value: sec.name || '', placeholder: 'name', oninput: (e) => { sec.name = e.target.value; cb.update(); } }),
        h('span', { class: 'sub' }, 'Bars'),
        h('input', { type: 'number', min: 1, max: 64, class: 'num', value: sec.bars || 4, oninput: (e) => { sec.bars = +e.target.value || 4; cb.update(); } }),
        h('span', { class: 'sub' }, 'Tension (0..1)'),
        h('input', { type: 'number', min: 0, max: 1, step: 0.05, class: 'num', value: Number(sec.tension ?? 0.25), oninput: (e) => { sec.tension = Math.max(0, Math.min(1, +e.target.value || 0)); cb.update(); } }),
        h('span', { class: 'sub' }, 'Device'),
        h('select', { onchange: (e) => { sec.devices = e.target.value ? [e.target.value] : []; cb.update(); } },
          h('option', { value: '' }, '(none)'),
          ...devices.map((d) => h('option', { value: d, selected: Array.isArray(sec.devices) && sec.devices[0] === d }, d)),
        ),
        h('button', { onclick: () => { secs.splice(idx, 1); draw(); cb.update(); } }, '✕'),
      ),
      h('div', { class: 'sx-row' },
        h('span', { class: 'sub' }, 'Chords'),
        h('input', {
          class: 'grow',
          value: Array.isArray(sec.chords) ? sec.chords.join(', ') : (sec.chords || ''),
          oninput: (e) => { sec.chords = e.target.value.split(',').map((x) => x.trim()).filter(Boolean); cb.update(); },
        }),
      ),
    ));

    const addSec = h('button', {
      onclick: () => {
        secs.push({ name: `S${secs.length + 1}`, bars: 4, tension: 0.25, devices: [], chords: ['Cm', 'Ab', 'Fm', 'G'] });
        draw(); cb.update();
      },
    }, '+ Add section');

    mid.replaceChildren(
      bar,
      h('div', { class: 'sx-box' }, h('b', {}, 'Sections & Tension Devices (direction/notes.json)'), ...secCards, addSec),
    );
  }

  function drawRight() {
    if (tool === 'suggest') {
      const acc = [...palDecisions.values()].filter((d) => d.state === 'accepted');
      const rej = [...palDecisions.values()].filter((d) => d.state === 'rejected');
      right.replaceChildren(
        h('b', {}, 'Decision Summary'),
        h('div', { class: 'note' }, `Meter: ${meterChoice || '—'} (${meterWhy || 'no rationale'})`),
        h('div', { class: 'note' }, `Accepted instruments (${acc.length}): ${acc.map((x) => x.item.name || x.item.backend).join(', ') || 'none'}`),
        h('div', { class: 'note' }, `Rejected (${rej.length}): ${rej.map((x) => x.item.name || x.item.backend).join(', ') || 'none'}`),
      );
      return;
    }
    if (tool === 'notesplan') {
      right.replaceChildren(
        h('b', {}, 'Notes Plan Checks (notes_plan.py)'),
        npProblems.length
          ? h('ul', { class: 'pv-checks' }, ...npProblems.map((p) => h('li', { class: p.level === 'FAIL' ? 'bad' : 'warn' }, `[${p.level}] ${p.text}`)))
          : h('div', { class: 'note ok' }, 'No problems reported.'),
      );
      return;
    }
    right.replaceChildren(
      h('b', {}, 'Generator Guide'),
      h('div', { class: 'note' }, 'Generate candidates, click ▶ Audition to hear through the engine, then Insert into your score.'),
    );
  }

  return view;
}
