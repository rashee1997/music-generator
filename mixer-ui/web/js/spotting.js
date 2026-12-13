// spotting.js - the Spotting tab: the film's cue sheet and its reels (mixer-ui/api/spotting.py).
// The reel strip shows every cue in reel time, coloured by what it has (certified, a master, nothing yet), with its
// gaps and overlaps; a click opens that cue. The table edits each cue's in and out (timecode, or seconds), its
// no-music windows and its title; the open cue takes its in or out from the playhead. Times are reel time, on frames.
import { h } from './strip.js';
import { framesToTc, tcToFrames, isDropRate } from './timecode.js';

const STATE_COLOR = { certified: '#4caf7a', master: '#d9a441', spotted: '#5b7fa6', todo: '#555b66' };

export function createSpotting(host, api, cb) {
  let pid = null, data = null, edits = new Map(), busy = false;
  const head = h('div', { class: 'panelhead' }, 'Spotting');
  const strip = h('canvas', { class: 'spot-reel', title: 'The reel: each cue where it sits; click one to open it' });
  const table = h('div', { class: 'spot-table' });
  const note = h('div', { class: 'note' }, 'Open a cue of a film to see its cue sheet.');
  const addRow = h('div', { class: 'spot-add' });
  host.replaceChildren(head, note, strip, table, addRow);
  strip.addEventListener('click', onStripClick);
  new ResizeObserver(() => drawStrip()).observe(strip);

  const fps = () => (data ? data.film.fps : 25);
  const startFrame = () => {
    try { return data ? tcToFrames(data.film.timecode_start, fps()) : 0; } catch { return 0; }
  };
  const drop = () => !!(data && data.film.timecode_start.includes(';') && isDropRate(fps()));
  const tc = (s) => (s == null ? '' : framesToTc(Math.round(s * fps()) + startFrame(), fps(), drop()));
  // "01:00:12:05" (the film's timecode) or "12.2" (seconds of reel time)
  const parseTime = (txt) => {
    const t = String(txt).trim();
    if (/^\d+(\.\d+)?$/.test(t)) return Number(t);
    return (tcToFrames(t, fps(), t.includes(';') ? true : null) - startFrame()) / fps();
  };
  const btn = (txt, title, fn, cls = 'pill') => h('button', { class: cls, title, onclick: fn }, txt);

  async function load(id) {
    pid = id; edits = new Map();
    if (!id) { data = null; return render(); }
    try { data = await api.spotting(id); } catch (e) { data = null; note.textContent = e.message; }
    render();
  }

  function cueOf(id) { return data.cues.find((c) => c.id === id); }
  function edited(c) { return Object.assign({}, c, edits.get(c.id) || {}); }
  function setEdit(id, patch) {
    edits.set(id, Object.assign({}, edits.get(id) || {}, patch));
    render();
  }
  function stateOf(c) {
    return c.status === 'PASSED' ? 'certified' : c.master ? 'master' : c.spotted ? 'spotted' : 'todo';
  }

  function render() {
    note.hidden = !!data;
    strip.hidden = table.hidden = addRow.hidden = !data;
    if (!data) { head.replaceChildren('Spotting'); return; }
    const f = data.film;
    const saveBtn = btn(edits.size ? `Save ${edits.size} change${edits.size > 1 ? 's' : ''}` : 'Saved', 'Write the windows into spotting/cuesheet.json', save);
    saveBtn.disabled = !edits.size || busy;
    head.replaceChildren('Spotting', h('span', { class: 'sub' }, ` ${f.title || f.folder} · ${f.fps} fps · ${f.duration_s ? `${f.duration_s.toFixed(1)} s` : 'length not known yet'} · starts ${f.timecode_start}`),
      h('span', { class: 'grow' }),
      ...data.reels.map((r) => btn(`Build reel ${r.reel}`, `Place the certified masters of reel ${r.reel} (deliver/reel.py)${r.built ? ` · last build: ${r.status || 'built'}` : ''}`, () => buildReel(r.reel))),
      saveBtn);
    const rows = data.cues.map((c0) => {
      const c = edited(c0), dirty = edits.has(c.id);
      const timeIn = (key) => h('input', { class: 'mono spot-tc', value: tc(c[key]), spellcheck: 'false', title: 'Timecode, or seconds of reel time',
        onchange: (e) => { try { setEdit(c.id, { [key]: parseTime(e.target.value) }); } catch (err) { cb.toast && cb.toast(err.message, true); render(); } } });
      const nm = h('input', { class: 'mono spot-nm', value: (c.no_music || []).map(([a, b]) => `${a}-${b}`).join(', '), spellcheck: 'false',
        placeholder: 'none', title: 'No-music windows in reel seconds: 12.0-14.5, 20-22',
        onchange: (e) => {
          const v = e.target.value.trim();
          const wins = v ? v.split(',').map((p) => p.split('-').map((x) => Number(x.trim()))) : [];
          if (wins.some((w) => w.length !== 2 || w.some((x) => !Number.isFinite(x)))) { cb.toast && cb.toast('write no-music windows as start-end, start-end', true); return render(); }
          setEdit(c.id, { no_music: wins });
        } });
      const here = c.open ? [
        btn('In ⇤', 'Set the in point to the playhead', () => setEdit(c.id, { in_s: c0.in_s + cb.time() })),
        btn('Out ⇥', 'Set the out point to the playhead', () => setEdit(c.id, { out_s: c0.in_s + cb.time() })),
        btn('+ no music', 'A no-music window from the playhead, 2 s long (edit it in the field)', () => {
          const a = +(c0.in_s + cb.time()).toFixed(3);
          setEdit(c.id, { no_music: [...(c.no_music || []), [a, +(a + 2).toFixed(3)]] });
        })] : [btn('Open', 'Open this cue', () => c.pid && cb.openCue(c.pid))];
      const st = stateOf(c0);
      return h('div', { class: `spot-row${c.open ? ' open' : ''}${dirty ? ' dirty' : ''}` },
        h('b', { class: 'mono' }, c.id),
        h('input', { class: 'spot-title', value: c.title || '', onchange: (e) => setEdit(c.id, { title: e.target.value }) }),
        h('span', { class: 'sub' }, `R${c.reel}`), timeIn('in_s'), timeIn('out_s'),
        h('span', { class: 'mono sub' }, c.out_s != null ? `${(c.out_s - c.in_s).toFixed(2)} s` : ''),
        nm,
        h('span', { class: 'pill spot-state', style: `background:${STATE_COLOR[st]}`, title: c0.hits != null ? `${c0.hits} hits spotted by hand` : 'hits from the picture' }, st),
        h('span', { class: 'spot-acts' }, ...here));
    });
    table.replaceChildren(h('div', { class: 'spot-row spot-headrow sub' }, 'cue', 'title', 'reel', 'in', 'out', 'length', 'no music', 'state', ''), ...rows);
    const idIn = h('input', { class: 'mono', placeholder: '1m4', size: 6 });
    const tIn = h('input', { placeholder: 'title' });
    const inIn = h('input', { class: 'mono spot-tc', placeholder: 'in' }), outIn = h('input', { class: 'mono spot-tc', placeholder: 'out' });
    addRow.replaceChildren(h('span', { class: 'sub' }, 'New cue '), idIn, tIn, inIn, outIn,
      btn('Add cue', 'Make the cue folder (its own music project) and add it to the cue sheet', async () => {
        try {
          busy = true;
          const r = await api.addCue(pid, { id: idIn.value.trim(), title: tIn.value.trim(), in_s: parseTime(inIn.value || '0'), out_s: parseTime(outIn.value) });
          data = r; cb.toast && cb.toast(`Cue ${r.added.id} added`); cb.onCuesChanged && cb.onCuesChanged();
        } catch (e) { cb.toast && cb.toast(e.message, true); }
        busy = false; render();
      }));
    drawStrip();
  }

  function layout() {
    const w = strip.clientWidth, reels = data.reels.length ? data.reels.map((r) => r.reel) : ['1'];
    const end = Math.max(data.film.duration_s || 0, ...data.cues.map((c) => edited(c).out_s || 0), 1);
    return { w, reels, end, rowH: 26, x: (s) => 40 + (w - 48) * s / end };
  }

  function drawStrip() {
    if (!data || strip.hidden) return;
    const L = layout(), k = window.devicePixelRatio || 1, H = L.reels.length * L.rowH + 14;
    strip.style.height = `${H}px`;
    if (strip.width !== Math.round(L.w * k) || strip.height !== Math.round(H * k)) { strip.width = Math.round(L.w * k); strip.height = Math.round(H * k); }
    const g = strip.getContext('2d'); g.setTransform(k, 0, 0, k, 0, 0); g.clearRect(0, 0, L.w, H);
    g.font = '11px system-ui'; g.textBaseline = 'middle';
    L.reels.forEach((reel, ri) => {
      const y = 4 + ri * L.rowH, r = data.reels.find((x) => x.reel === reel) || { gaps: [], overlaps: [] };
      g.fillStyle = '#888'; g.fillText(`R${reel}`, 6, y + L.rowH / 2);
      g.fillStyle = 'rgba(255,255,255,0.04)'; g.fillRect(L.x(0), y, L.x(L.end) - L.x(0), L.rowH - 4);
      for (const c0 of data.cues.filter((c) => String(c.reel) === reel)) {
        const c = edited(c0);
        if (c.out_s == null) continue;
        const x0 = L.x(c.in_s), x1 = L.x(c.out_s);
        g.fillStyle = STATE_COLOR[stateOf(c0)]; g.globalAlpha = c.open ? 1 : 0.75;
        g.fillRect(x0, y, Math.max(2, x1 - x0), L.rowH - 4);
        g.globalAlpha = 1;
        g.fillStyle = 'rgba(0,0,0,0.35)';
        for (const [a, b] of c.no_music || []) g.fillRect(L.x(a), y + L.rowH - 10, Math.max(1, L.x(b) - L.x(a)), 6);
        if (c.open) { g.strokeStyle = '#fff'; g.lineWidth = 2; g.strokeRect(x0 + 1, y + 1, Math.max(2, x1 - x0) - 2, L.rowH - 6); }
        g.fillStyle = '#fff'; g.fillText(c.id, x0 + 4, y + L.rowH / 2 - 2);
      }
      for (const o of r.overlaps) {             // an overlap is a fact the reel report will show, drawn in red
        const a = edited(cueOf(o.b)).in_s;
        g.fillStyle = 'rgba(230,60,60,0.8)'; g.fillRect(L.x(a), y, Math.max(2, L.x(a + o.s) - L.x(a)), 4);
      }
    });
    const open = data.cues.find((c) => c.open);
    if (open && cb.time) {
      const px = L.x(open.in_s + cb.time()), ri = Math.max(0, L.reels.indexOf(String(open.reel)));
      g.strokeStyle = '#ff5b5b'; g.lineWidth = 1.5; g.beginPath(); g.moveTo(px, 2 + ri * L.rowH); g.lineTo(px, 2 + (ri + 1) * L.rowH); g.stroke();
    }
  }

  function onStripClick(e) {
    if (!data) return;
    const L = layout(), r = strip.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
    const reel = L.reels[Math.floor((y - 4) / L.rowH)];
    const s = (x - 40) / (L.w - 48) * L.end;
    const c = data.cues.find((q) => String(q.reel) === reel && q.out_s != null && s >= edited(q).in_s && s < edited(q).out_s);
    if (c && c.pid && !c.open) cb.openCue(c.pid);
  }

  async function save() {
    if (!edits.size) return;
    busy = true; render();
    try {
      data = await api.saveSpotting(pid, [...edits.entries()].map(([id, e]) => Object.assign({ id }, e)));
      edits = new Map();
      cb.toast && cb.toast('Cue sheet saved: analyse a moved cue again to see its new window');
      cb.onSaved && cb.onSaved();
    } catch (e) { cb.toast && cb.toast(e.message, true); }
    busy = false; render();
  }

  async function buildReel(reel) {
    try {
      let j = await api.buildReel(pid, reel);
      cb.toast && cb.toast(`Building reel ${reel}…`);
      while (j.state === 'running') { await new Promise((r) => setTimeout(r, 1000)); j = await api.job(j.id); }
      const tail = (j.log || []).filter((l) => l.trim()).slice(-2).join(' · ');
      cb.toast && cb.toast(j.state === 'done' ? `Reel ${reel}: ${tail}` : `Reel ${reel} failed: ${tail}`, j.state !== 'done');
      await load(pid);
    } catch (e) { cb.toast && cb.toast(e.message, true); }
  }

  return { load, draw: drawStrip, get data() { return data; } };
}
