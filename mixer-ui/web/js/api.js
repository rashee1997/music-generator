// api.js - the only file that knows the API's URLs. Base: ?api=<url>, else window.MIXER_API (config.js), else same origin.
const base = (new URLSearchParams(location.search).get('api') || window.MIXER_API || '').replace(/\/$/, '');

// POST actions that only read a project (mirrors server.READ_ACTIONS); every other POST under /api/project/<id>/
// changes files, and the page is told so it can take the new disk version
const READ_ACTIONS = new Set(['forget', 'start', 'check', 'audition', 'analyze', 'preview', 'mics-preview', 'stage-preview', 'inspect', 'render',
  'telemetry', 'versions', 'suggest', 'idioms', 'dawproject', 'save',   // 'save' (the mixer's) reloads the session itself
  'history',   // the undo history is the page's own memory: it changes no file a save or the version covers
  'map',       // spatial/map only caches its analysis under analysis/spatial/
  'fit',       // picture/fit answers tempo points; the page stages them and the ordinary save writes them
  'example',   // design/example only reads a shipped preset
  'lyrics', 'harmonize', 'singer']);   // the vocal arranger's helpers and renders
function announceWrite(method, path) {
  const m = method === 'POST' && /^\/api\/project\/([^/?]+)\/(.+?)(\?|$)/.exec(path);
  if (!m) return;
  const action = m[2].split('/').pop();
  if (READ_ACTIONS.has(action) && !(action === 'save' && m[2] !== 'save')) return;
  window.dispatchEvent(new CustomEvent('mixer:project-written', { detail: { pid: m[1], action: m[2] } }));
}

async function call(method, path, body) {
  const res = await fetch(base + path, {
    method,
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  let data = null;
  try { data = await res.json(); } catch { /* binary or empty */ }
  if (!res.ok) {                                   // the parsed body rides along: e.data.exists, e.data.conflict, e.data.problems
    const err = new Error((data && data.error) || `${res.status} ${res.statusText}`);
    err.status = res.status; err.data = data || {};
    throw err;
  }
  announceWrite(method, path);
  return data;
}

async function wav(path, body) {
  const res = await fetch(base + path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  if (!res.ok) { let e = res.statusText; try { e = (await res.json()).error || e; } catch { /* */ } throw new Error(e); }
  return res.arrayBuffer();
}

const uploads = new Map();      // project id -> the XMLHttpRequest sending its video

export const api = {
  base,
  url: (path) => base + path,
  projects: () => call('GET', '/api/projects'),
  startup: () => call('GET', '/api/startup'),
  open: (path, adopt) => call('POST', '/api/open', adopt ? { path, adopt: true } : { path }),
  adopt: (path) => call('POST', '/api/adopt', { path }),
  browse: (path, hidden) => call('GET', `/api/browse?${new URLSearchParams(Object.assign(path ? { path } : {}, hidden ? { hidden: '1' } : {}))}`),
  schema: (name) => call('GET', `/api/schema/${encodeURIComponent(name)}`),
  validate: (schema, data) => call('POST', '/api/validate', { schema, data }),
  licenses: () => call('GET', '/api/licenses'),
  setLicense: (id, license, words) => call('POST', `/api/project/${id}/license`, { license, words }),
  forget: (id) => call('POST', `/api/project/${id}/forget`, {}),
  session: (id, score) => call('GET', `/api/project/${id}${score ? `?score=${encodeURIComponent(score)}` : ''}`),
  picture: (id) => call('GET', `/api/project/${id}/picture`),
  preparePicture: (id, body = {}) => call('POST', `/api/project/${id}/picture/prepare`, body),
  savePictureCuts: (id, body) => call('POST', `/api/project/${id}/picture/cuts`, body),
  addVideo: (id, path) => call('POST', `/api/project/${id}/picture/add`, { path }),
  analysePicture: (id) => call('POST', `/api/project/${id}/picture/analyse`, {}),
  savePictureHits: (id, hits) => call('POST', `/api/project/${id}/picture/hits`, { hits }),
  spotting: (id) => call('GET', `/api/project/${id}/spotting`),
  saveSpotting: (id, cues, film) => call('POST', `/api/project/${id}/spotting`, film ? { cues, film } : { cues }),
  removeCue: (id, cue) => call('POST', `/api/project/${id}/spotting/remove`, { id: cue }),
  fitBar: (id, body) => call('POST', `/api/project/${id}/picture/fit`, body),
  // a video file from the browser, streamed as the request body (no form encoding: a film is gigabytes);
  // onProgress(sent, total) while it goes; resolves with the analysis job the server started on it
  uploadVideo: (id, file, onProgress) => new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', base + `/api/project/${id}/picture/upload?${new URLSearchParams({ filename: file.name })}`);
    xhr.setRequestHeader('Content-Type', 'application/octet-stream');
    xhr.upload.onprogress = (e) => { if (onProgress) onProgress(e.loaded, e.lengthComputable ? e.total : file.size); };
    xhr.onerror = () => reject(new Error('the upload was cut off: nothing was kept, send the file again'));
    xhr.onabort = () => reject(Object.assign(new Error('upload cancelled'), { cancelled: true }));
    xhr.onload = () => {
      let data = {};
      try { data = JSON.parse(xhr.responseText); } catch { /* */ }
      if (xhr.status >= 400) return reject(Object.assign(new Error(data.error || `${xhr.status} ${xhr.statusText}`), { status: xhr.status, data }));
      window.dispatchEvent(new CustomEvent('mixer:project-written', { detail: { pid: id, action: 'picture/upload' } }));
      resolve(data);
    };
    xhr.send(file);
    if (onProgress) onProgress(0, file.size);
    uploads.set(id, xhr);
  }),
  cancelUpload: (id) => { const x = uploads.get(id); if (x) x.abort(); uploads.delete(id); },
  addCue: (id, body) => call('POST', `/api/project/${id}/spotting/add`, body),
  buildReel: (id, reel) => call('POST', `/api/project/${id}/spotting/reel`, { reel }),
  program: (id, sr) => call('GET', `/api/project/${id}/program?sr=${sr}`),
  layouts: (id) => call('GET', `/api/layouts${id ? `?project=${id}` : ''}`),
  fxLibrary: () => call('GET', '/api/fx-library'),
  plugins: () => call('GET', '/api/plugins'),                                       // installed MGP plugins (plugins.js)
  pluginAnalyze: (id, plugin, body) => call('POST', `/api/project/${id}/plugins/${encodeURIComponent(plugin)}/analyze`, body || {}),
  pluginFiles: (id) => call('GET', `/api/project/${id}/plugins/files`),               // WAVs an analyzer can read, and the stems
  pluginEnable: (plugin, on) => call('POST', `/api/plugins/${encodeURIComponent(plugin)}/enable`, { on }),  // the manager
  pluginFolders: (body) => call('POST', '/api/plugins/folders', body),                // {add | remove}: a search folder
  pluginRescan: () => call('POST', '/api/plugins/rescan', {}),
  pluginCatalog: () => call('POST', '/api/plugins/catalog', {}),                      // open-source VST3 / CLAP (plugin_fetch.py)
  pluginCatalogAct: (id, act) => call('POST', `/api/plugins/catalog/${encodeURIComponent(id)}/${act}`, {}),
  actions: () => call('GET', '/api/actions'),                                         // recorded action lists (actions.js)
  actionGet: (name) => call('GET', `/api/actions/${encodeURIComponent(name)}`),
  actionSave: (doc) => call('POST', '/api/actions/save', doc),
  actionDelete: (name) => call('POST', '/api/actions/delete', { name }),
  pluginUpdates: () => call('POST', '/api/plugins/updates', {}),                      // what changed (plugin_updates.py)
  pluginAccept: (ids) => call('POST', '/api/plugins/updates/accept', ids ? { ids } : {}),
  telemetry: (id) => call('GET', `/api/project/${id}/telemetry`),
  computeTelemetry: (id) => call('POST', `/api/project/${id}/telemetry`, {}),
  save: (id, payload) => call('POST', `/api/project/${id}/save`, payload),
  version: (id) => call('GET', `/api/project/${id}/version`),
  render: (id, opts) => call('POST', `/api/project/${id}/render`, opts || {}),
  renders: {                                       // the render window's queue (mixer-ui/api/renderq.py)
    list: (id) => call('GET', `/api/project/${id}/renders`),
    add: (id, req) => call('POST', `/api/project/${id}/renders/add`, req),
    names: (id, req) => call('POST', `/api/project/${id}/renders/names`, req),
    cancel: (id, rid) => call('POST', `/api/project/${id}/renders/cancel`, { id: rid }),
    fileUrl: (id, folder, name) => `${base}/api/project/${id}/renders/file?folder=${encodeURIComponent(folder)}&name=${encodeURIComponent(name)}`,
  },
  dawExport: (id, opts) => call('POST', `/api/project/${id}/dawproject`, opts || {}),
  livePrint: (id, track, chain) => call('POST', `/api/project/${id}/live/print`, { track, chain }),
  liveClear: (id, track) => call('POST', `/api/project/${id}/live/clear`, { track }),
  // an SFZ part rendered in the browser (sfzpreview.py): the page posts {track, score, sr}, sfz-worker.js fetches the samples
  livePrintPageUrl: (id) => base + `/api/project/${id}/live/print-page`,
  componentsMixUrl: (id) => base + `/api/project/${id}/components/mix`,
  sfzPreviewUrl: (id) => base + `/api/project/${id}/sfz/preview`,
  sfzSampleUrl: (id) => base + `/api/project/${id}/sfz/sample`,
  newProject: (body) => call('POST', '/api/projects/new', body),
  newFilm: (body) => call('POST', '/api/films/new', body),
  exportFiles: (id) => call('GET', `/api/project/${id}/export/files`),
  presets: {
    catalog: (id) => call('GET', `/api/project/${id}/presets`),
    open: (id, kind, name) => call('GET', `/api/project/${id}/preset?kind=${encodeURIComponent(kind)}&name=${encodeURIComponent(name)}`),
    check: (id, body) => call('POST', `/api/project/${id}/preset/check`, body),
    save: (id, body) => call('POST', `/api/project/${id}/preset/save`, body),
    async preview(id, body, signal) {              // a WAV of the preset heard through the engine (presetlib.py)
      const res = await fetch(base + `/api/project/${id}/preset/preview`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal });
      if (!res.ok) { let e = res.statusText; try { e = (await res.json()).error || e; } catch { /* */ } throw new Error(e); }
      const ab = await res.arrayBuffer();
      try { ab.expressive = JSON.parse(res.headers.get('X-Expressive') || 'null'); } catch { ab.expressive = null; }
      return ab;
    },
  },
  voice: {                                         // voice presets: listed, dropped on a recorded part, checked (voicepanel.py)
    presets: (id) => call('GET', `/api/project/${id}/voice/presets`),
    apply: (id, body) => call('POST', `/api/project/${id}/voice/apply`, body),
    check: (id, body) => call('POST', `/api/project/${id}/voice/check`, body),
    lane: (id, body) => call('POST', `/api/project/${id}/voice/lane`, body),
  },
  sfx: {
    catalog: (id) => call('GET', `/api/project/${id}/sfx/catalog`),
    place: (id, body) => call('POST', `/api/project/${id}/sfx/place`, body),
    async upload(id, file, q) {                    // a sound for a recorded effect, as the raw body (sfxdesign.upload)
      const qs = new URLSearchParams({ ...q, filename: file.name }).toString();
      const res = await fetch(base + `/api/project/${id}/sfx/upload?${qs}`, { method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: file });
      const j = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(j.error || res.statusText);
      return j;
    },
    async render(id, body, signal) {               // one hit as a WAV; ab.meta is the hit check and its levels (sfxdesign.py)
      const res = await fetch(base + `/api/project/${id}/sfx/render`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal });
      if (!res.ok) { let e = res.statusText; try { e = (await res.json()).error || e; } catch { /* */ } throw new Error(e); }
      const ab = await res.arrayBuffer();
      try { ab.meta = JSON.parse(res.headers.get('X-Sfx') || 'null'); } catch { ab.meta = null; }
      return ab;
    },
  },
  sounds: {                                        // the Browser's Sounds: the project's WAVs, heard and placed (sounds.py)
    list: (id) => call('GET', `/api/project/${id}/sounds`),
    url: (id, file) => base + `/api/project/${id}/sounds/audio?${new URLSearchParams({ file })}`,
    place: (id, body) => call('POST', `/api/project/${id}/sounds/place`, body),
    async keep(id, blob, q) {                      // a take made on the page, kept at sounds/generated/ (raw WAV body)
      const qs = new URLSearchParams(q).toString();
      const res = await fetch(base + `/api/project/${id}/sounds/keep?${qs}`, { method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: blob });
      const j = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(j.error || res.statusText);
      return j;
    },
  },
  spatial: (id) => call('GET', `/api/project/${id}/spatial`),
  spatialSave: (id, body) => call('POST', `/api/project/${id}/spatial`, body),
  spatialMap: (id, body) => call('POST', `/api/project/${id}/spatial/map`, body),   // {file?, expect?} -> band maps (soundfield.js)
  docs: (id) => call('GET', `/api/project/${id}/docs`),
  doc: (id, kind, file) => call('GET', `/api/project/${id}/doc?kind=${encodeURIComponent(kind)}${file ? `&file=${encodeURIComponent(file)}` : ''}`),
  docSave: (id, body) => call('POST', `/api/project/${id}/doc`, body),
  planAct: (id, body) => call('POST', `/api/project/${id}/plan`, body),
  midiApply: (id, body) => call('POST', `/api/project/${id}/midi/apply`, body),
  async dawImport(id, file) {                      // a .dawproject from a DAW as the raw body (dawimport.py): a plan only
    const res = await fetch(base + `/api/project/${id}/dawproject/import?filename=${encodeURIComponent(file.name)}`, { method: 'POST', headers: { 'Content-Type': 'application/zip' }, body: file });
    let data = null; try { data = await res.json(); } catch { /* */ }
    if (!res.ok) throw new Error((data && data.error) || `${res.status} ${res.statusText}`);
    return data;
  },
  dawApply: (id, body) => call('POST', `/api/project/${id}/dawproject/apply`, body),
  async midiInspect(id, file) {                    // a MIDI file as the raw body (transfer.py)
    const res = await fetch(base + `/api/project/${id}/midi/inspect?filename=${encodeURIComponent(file.name)}`, { method: 'POST', headers: { 'Content-Type': 'audio/midi' }, body: file });
    const j = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(j.error || res.statusText);
    return j;
  },
  versions: (id) => call('GET', `/api/project/${id}/versions`),
  history: {                                       // the undo history kept with the project (mixer-ui/api/undohistory.py)
    get: (id) => call('GET', `/api/project/${id}/history`),
    put: (id, body) => call('POST', `/api/project/${id}/history`, body),
  },
  gate: (id) => call('GET', `/api/project/${id}/gate`),
  copilot: {                                       // the AI co-pilot's model side (mixer-ui/api/copilot.py); keys never come back
    settings: () => call('GET', '/api/copilot/settings'),
    saveSettings: (body) => call('POST', '/api/copilot/settings', body),
    models: (body) => call('POST', '/api/copilot/models', body),
    rules: (query) => call('GET', `/api/copilot/rules${query ? `?${query}` : ''}`),
    project: (pid, query) => call('GET', `/api/copilot/project/${encodeURIComponent(pid)}${query ? `?${query}` : ''}`),
    chatPath: '/api/copilot/chat',                 // copilot.js posts it itself, to be able to stop a long call
  },
  hollywoodSeating: (id) => call('GET', `/api/project/${id}/hollywood-seating`),
  soundbanks: (id) => call('GET', `/api/project/${id}/soundbanks`),
  instruments: {                                   // the Browser's Instruments: presets, SFZ patches, free libraries (instlib.py)
    list: (id) => call('GET', `/api/project/${id}/instruments`),
    fetch: (id, body) => call('POST', `/api/project/${id}/instruments/fetch`, body),
  },
  assignInstrument: (id, body) => call('POST', `/api/project/${id}/soundbanks/assign`, body),
  tagVersion: (id, body) => call('POST', `/api/project/${id}/versions/tag`, body),
  rollbackVersion: (id, body) => call('POST', `/api/project/${id}/versions/rollback`, body),
  versionAudioUrl: (id, file) => `${base}/api/project/${id}/versions/audio?file=${encodeURIComponent(file)}`,
  saveSidecar: (id, kind, data, seq) => call('POST', `/api/project/${id}/sidecar`, { kind, data, seq }),
  compose: {
    suggest: (id, brief) => call('GET', `/api/project/${id}/compose/suggest${brief ? `?brief=${encodeURIComponent(brief)}` : ''}`),
    saveSuggestions: (id, body) => call('POST', `/api/project/${id}/compose/save-suggestions`, body),
    idioms: (id) => call('GET', `/api/project/${id}/compose/idioms`),
    generate: (id, body) => call('POST', `/api/project/${id}/compose/generate`, body),
    audition: (id, body) => wav(`/api/project/${id}/compose/audition`, body),
    insert: (id, body) => call('POST', `/api/project/${id}/compose/insert`, body),
    pattern: (id, body) => call('POST', `/api/project/${id}/compose/pattern`, body),
    chords: (id, body) => call('POST', `/api/project/${id}/compose/chords`, body),
    freeze: (id, body) => call('POST', `/api/project/${id}/compose/freeze`, body),
    notesPlanGet: (id) => call('GET', `/api/project/${id}/compose/notes-plan`),
    notesPlanAction: (id, body) => call('POST', `/api/project/${id}/compose/notes-plan`, body),
  },
  job: (jobId) => call('GET', `/api/jobs/${jobId}`),
  fx: {
    chains: (id) => call('GET', `/api/project/${id}/fx/chains`),
    check: (id, body) => call('POST', `/api/project/${id}/fx/check`, body),
    save: (id, body) => call('POST', `/api/project/${id}/fx/save`, body),
    mics: (id, track) => call('GET', `/api/project/${id}/fx/mics?track=${encodeURIComponent(track)}`),
    micSave: (id, body) => call('POST', `/api/project/${id}/fx/mics-save`, body),
    preview: (id, body) => wav(`/api/project/${id}/fx/preview`, body),          // the engine's render of a stem segment
    micPreview: (id, body) => wav(`/api/project/${id}/fx/mics-preview`, body),
  },
  vocals: {                                        // the vocal arranger (vocalarr.py): singers on one timeline
    example: (id) => call('POST', `/api/project/${id}/vocals/example`, {}),
    check: (id, arrangement) => call('POST', `/api/project/${id}/vocals/check`, { arrangement }),
    lyrics: (id, text, notes) => call('POST', `/api/project/${id}/vocals/lyrics`, { text, notes }),
    harmonize: (id, body) => call('POST', `/api/project/${id}/vocals/harmonize`, body),
    singer: (id, singer, bpm) => wav(`/api/project/${id}/vocals/singer`, { singer, bpm }),
    list: (id) => call('POST', `/api/project/${id}/vocals/list`, {}),
    load: (id, name) => call('POST', `/api/project/${id}/vocals/load`, { name }),
    save: (id, body) => call('POST', `/api/project/${id}/vocals/save`, body),
    toScore: (id, body) => call('POST', `/api/project/${id}/vocals/to_score`, body),
  },
  room: {
    catalog: (id) => call('GET', `/api/project/${id}/room/catalog`),
    start: (id, body) => call('POST', `/api/project/${id}/room/start`, body),
    analyze: (id, body) => call('POST', `/api/project/${id}/room/analyze`, body),
    save: (id, body) => call('POST', `/api/project/${id}/room/save`, body),
    audition: (id, body) => wav(`/api/project/${id}/room/audition`, body),
    stagePreview: (id, body) => wav(`/api/project/${id}/room/stage-preview`, body),
    material: (id, body) => call('POST', `/api/project/${id}/room/material`, body),
    impulse: (id, body) => wav(`/api/project/${id}/room/impulse`, body),
    outdoor: (id, body) => call('POST', `/api/project/${id}/room/outdoor`, body),
    outdoorAudition: (id, body) => wav(`/api/project/${id}/room/outdoor`, body),
  },
  ambience: {
    catalog: (id) => call('GET', `/api/project/${id}/ambience/catalog`),
    start: (id, body) => call('POST', `/api/project/${id}/ambience/start`, body),
    check: (id, body) => call('POST', `/api/project/${id}/ambience/check`, body),
    render: (id, body) => call('POST', `/api/project/${id}/ambience/render`, body),
    save: (id, body) => call('POST', `/api/project/${id}/ambience/save`, body),
    async upload(id, file, q) {                    // a recording for an ambience or a biome, as the raw body (ambience.upload)
      const qs = new URLSearchParams({ ...q, filename: file.name }).toString();
      const res = await fetch(base + `/api/project/${id}/ambience/upload?${qs}`, { method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: file });
      const j = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(j.error || res.statusText);
      return j;
    },
    async sound(id, file) {                        // a recording of the project, as bytes to decode
      const res = await fetch(base + `/api/project/${id}/ambience/sound?${new URLSearchParams({ file })}`);
      if (!res.ok) throw new Error(`${file}: ${res.statusText}`);
      return res.arrayBuffer();
    },
    async part(id, rid, i) {
      const res = await fetch(base + `/api/project/${id}/ambience/part/${rid}/${i}.wav`);
      if (!res.ok) throw new Error(`part ${i}: ${res.statusText}`);
      return res.arrayBuffer();
    },
  },
  design: {
    catalog: (id) => call('GET', `/api/project/${id}/design/catalog`),
    rooms: (id) => call('GET', `/api/project/${id}/design/rooms`),
    start: (id, body) => call('POST', `/api/project/${id}/design/start`, body),
    check: (id, body) => call('POST', `/api/project/${id}/design/check`, body),
    example: (id, kind) => call('POST', `/api/project/${id}/design/example`, { kind }),   // a preset its designer's check accepts
    templates: (id, kind) => call('POST', `/api/project/${id}/design/templates`, { kind }),   // the shipped presets of a kind, smallest first
    guide: (id, kind) => call('POST', `/api/project/${id}/design/guide`, { kind }),   // a kind's AI guide and its strictness
    save: (id, body) => call('POST', `/api/project/${id}/design/save`, body),
    addSfzLibrary: (id, body) => call('POST', `/api/project/${id}/design/add-sfz-library`, body),
    // the test setup (testbed.py, "testbed/1"): the rack, the placement and an arrangement of parts, as JSON
    testbed: {
      check: (id, testbed) => call('POST', `/api/project/${id}/design/testbed/check`, { testbed }),
      example: (id) => call('POST', `/api/project/${id}/design/testbed/example`, {}),
      list: (id) => call('POST', `/api/project/${id}/design/testbed/list`, {}),
      load: (id, name) => call('POST', `/api/project/${id}/design/testbed/load`, { name }),
      save: (id, testbed) => call('POST', `/api/project/${id}/design/testbed/save`, { testbed }),
      guide: (id) => call('POST', `/api/project/${id}/design/testbed/guide`, {}),
      async part(id, part, bpm, instruments) {     // one part rendered dry by the engine, as a score track
        const res = await fetch(base + `/api/project/${id}/design/testbed/part`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ part, bpm, instruments }) });
        if (!res.ok) { let e = res.statusText; try { e = (await res.json()).error || e; } catch { /* */ } throw new Error(e); }
        return res.arrayBuffer();
      },
    },   // copy, scan and register a library folder
    async audition(id, body) {                     // a WAV of the engine's render
      const res = await fetch(base + `/api/project/${id}/design/audition`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
      if (!res.ok) { let e = res.statusText; try { e = (await res.json()).error || e; } catch { /* */ } throw new Error(e); }
      const ab = await res.arrayBuffer();
      try { ab.expressive = JSON.parse(res.headers.get('X-Expressive') || 'null'); } catch { ab.expressive = null; }   // GigaMIDI detectors of this take
      return ab;
    },
  },
};
