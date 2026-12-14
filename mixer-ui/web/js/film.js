// film.js - the Film workspace's viewer: the cue's picture, played from the all-intra proxy and slaved to the audio.
// The audio is the master clock. Each frame the page asks sync(t, playing) with the heard time; the video follows:
// within a quarter frame it is left alone, within a frame its rate is nudged (at most 2%), past a frame it is seeked.
// Paused, the frame on screen is replaced by an exact still cut from the original (the proxy is for playback only).
// Picture time = timeline time - offset; the offset is per project, in frames, kept in localStorage.
// The video element is always muted: the film's own sound is a guide, heard through the mixer, never through here.
// With no picture yet (or a cue moved in the cue sheet) the panel offers the way in: a video file sent from the browser
// (Upload video…, or dropped on the panel; it is kept in the film's picture/ folder) or a path on the server's own
// disk, then the analysis job (video_score.py --analyse-only, then the proxy), followed here until it ends.
import { h } from './strip.js';
import { framesToTc, frameAt, tcAt } from './timecode.js';

const STREAMER_S = 2.0;                 // a streamer crosses the frame in the 2 s before its hit (the scoring stage habit)
const STILL_WAIT_MS = 120;              // a paused frame waits this long before its exact still is fetched (scrubbing)
const CLASS_COLOR = { dead_on: '#ffd34d', reaction: '#6fd3ff' };
// the video files the server takes (film.VIDEO_EXTS): anything else is refused before a byte is sent
export const VIDEO_EXTS = ['.mov', '.mp4', '.m4v', '.mxf', '.mkv', '.avi', '.webm', '.mpg', '.mpeg', '.mts', '.m2ts', '.ts'];
const sizeText = (n) => (n >= 1e9 ? `${(n / 1e9).toFixed(2)} GB` : `${Math.max(0.1, n / 1e6).toFixed(1)} MB`);

export function createFilm(host, api, cb) {
  let pid = null, pic = null, fps = 25, off = 0, flash = false, streamers = true;
  let stillFrame = -1, stillTimer = 0, lastFrame = -1, media = null;
  const video = h('video', { muted: true, playsInline: true, preload: 'auto', disablePictureInPicture: true });
  video.muted = true;
  const still = h('img', { class: 'film-still', alt: '', hidden: true });
  const over = h('canvas', { class: 'film-over' });
  const slate = h('div', { class: 'film-slate' });
  const screen = h('div', { class: 'film-screen' }, video, still, over, slate);
  const tcEl = h('b', { class: 'mono film-tc', title: 'Timecode of the frame on screen (the film\'s own start timecode added)' }, '--:--:--:--');
  const frEl = h('span', { class: 'sub mono', title: 'Frame number from the first frame of the picture' }, '');
  const offIn = h('input', { type: 'number', step: 1, value: 0, class: 'film-off', title: 'Picture offset in frames: where the picture starts on the timeline (+ = later)',
    onchange: () => setOffset(Number(offIn.value) || 0) });
  const btn = (txt, title, fn) => h('button', { class: 'pill', title, onclick: fn }, txt);
  const prepBtn = btn('Prepare picture', 'Make the playback proxy, filmstrip and guide envelope (ffmpeg, once per picture)', prepare);
  const flashBtn = btn('Sync check', 'Flash the frame white on every accepted cut: watch the flashes against what you hear', () => { flash = !flash; flashBtn.classList.toggle('on', flash); });
  const strBtn = btn('Streamers', 'Streamers and punches before each hit', () => { streamers = !streamers; strBtn.classList.toggle('on', streamers); });
  strBtn.classList.add('on');
  const gate = h('details', { class: 'film-gate' }, h('summary', {}, 'Picture checks'), h('div', {}));
  const msg = h('div', { class: 'note film-msg' }, 'Open a film cue to see its picture.');
  const cueEl = h('span', { class: 'sub film-cue', title: 'This cue\'s window of the film, from the cue sheet (reel time)' });
  const pathIn = h('input', { class: 'film-path', spellcheck: 'false', placeholder: 'Video file on this computer, e.g. D:\\film\\reel1.mov',
    onkeydown: (e) => { if (e.key === 'Enter') addVideo(); } });
  const addBtn = btn('Add video', 'Use this file, already on the server\'s disk, as the picture (the film\'s, for a cue), then analyse it', addVideo);
  const anaBtn = btn('Analyse picture', 'Read the picture: cuts, motion, speech, hits, then make the playback copy', analyse);
  const fileIn = h('input', { type: 'file', accept: ['video/*', ...VIDEO_EXTS].join(','), hidden: true,
    onchange: () => { const f = fileIn.files && fileIn.files[0]; fileIn.value = ''; if (f) uploadVideo(f); } });
  const upBtn = btn('Upload video…', 'Send a video file from this computer: it is kept in the film\'s picture folder and analysed (or drop the file on this panel)', () => fileIn.click());
  upBtn.classList.add('primary');
  const stopBtn = btn('Cancel upload', 'Stop sending the video: nothing is kept', () => api.cancelUpload(pid));
  stopBtn.hidden = true;
  const addBar = h('div', { class: 'film-add' }, upBtn, fileIn, h('span', { class: 'sub' }, 'or a path on the server:'), pathIn, addBtn, anaBtn);
  const vidBtn = btn('Video…', 'Add or change the picture', () => { addBar.hidden = !addBar.hidden; if (!addBar.hidden) upBtn.focus(); });
  let busy = false;
  host.replaceChildren(
    h('div', { class: 'panelhead' }, 'Picture', cueEl, tcEl, frEl,
      btn('◀', 'Back one frame (,)', () => step(-1)), btn('▶', 'Forward one frame (.)', () => step(1)),
      h('label', { class: 'sub', title: offIn.title }, 'offset ', offIn, ' fr'),
      flashBtn, strBtn, prepBtn, vidBtn, h('span', { class: 'grow' }),
      btn('⛶', 'Picture fullscreen', () => (document.fullscreenElement ? document.exitFullscreen() : screen.requestFullscreen?.()))),
    msg, stopBtn, addBar, screen, gate);
  // a video file dropped anywhere on the panel is uploaded, as Upload video… does
  host.addEventListener('dragover', (e) => {
    if (!canUpload() || !e.dataTransfer || ![...e.dataTransfer.types].includes('Files')) return;
    e.preventDefault(); e.dataTransfer.dropEffect = 'copy'; host.classList.add('film-drop');
  });
  host.addEventListener('dragleave', (e) => { if (!host.contains(e.relatedTarget)) host.classList.remove('film-drop'); });
  host.addEventListener('drop', (e) => {
    host.classList.remove('film-drop');
    const f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
    if (!f || !canUpload()) return;
    e.preventDefault(); uploadVideo(f);
  });

  // the frame the video element is presenting, from requestVideoFrameCallback where the browser has it
  const onFrame = (_now, meta) => { media = { t: meta.mediaTime, at: performance.now() }; video.requestVideoFrameCallback(onFrame); };
  if (video.requestVideoFrameCallback) video.requestVideoFrameCallback(onFrame);
  const shown = () => (media && !video.paused ? media.t + (performance.now() - media.at) / 1000 * video.playbackRate : video.currentTime);

  async function load(id) {
    pid = id; pic = null; stillFrame = lastFrame = -1; video.removeAttribute('src'); video.load();
    if (!id) return render();
    try { pic = await api.picture(id); } catch (e) { pic = { ok: false, problems: [e.message] }; }
    fps = (pic.source && pic.source.fps) || 25;
    off = Number(localStorage.getItem(`film.off.${id}`) || 0) / fps; offIn.value = Math.round(off * fps);
    if (pic.prepared && pic.prepared.proxy) video.src = api.url(`/api/project/${id}/picture/proxy.mp4`);
    render(); cb.onPicture && cb.onPicture(pic);
  }
  function render() {
    const has = !!(pic && pic.source), can = (pic && pic.can) || {}, f = pic && pic.film;
    screen.hidden = !(has && pic.prepared && pic.prepared.proxy);
    prepBtn.hidden = !has || !pic.ok || (pic.prepared && pic.prepared.proxy);
    if (!busy) {
      msg.hidden = !!(has && pic.ok && pic.prepared && pic.prepared.proxy && !pic.stale);
      msg.textContent = !pic ? 'Open a project to see its picture.'
        : (pic.problems || []).length ? pic.problems.join(' · ')
          : 'This picture has not been prepared for playback yet: Prepare picture makes a seekable copy (once).';
    }
    cueEl.textContent = f ? `${f.title || f.folder} · cue ${f.cue} · reel ${f.reel} · ${f.whole ? 'whole picture'
      : `${f.in_s.toFixed(3)}–${f.out_s == null ? 'end' : f.out_s.toFixed(3)} s`}` : '';
    vidBtn.hidden = !pid || !can.add;
    anaBtn.hidden = !can.analyse;
    anaBtn.textContent = pic && pic.stale ? 'Analyse again' : 'Analyse picture';
    addBar.hidden = !pid || !(can.add || can.analyse) || (has && !pic.stale);
    addBtn.disabled = anaBtn.disabled = pathIn.disabled = upBtn.disabled = busy;
    upBtn.hidden = !can.add;
    const rows = (pic && pic.gate || []).filter((r) => String(r.check || '').startsWith('video'));
    gate.hidden = !rows.length;
    gate.querySelector('summary').textContent = `Picture checks (${rows.filter((r) => r.level !== 'PASS').length} to look at)`;
    gate.lastChild.replaceChildren(...rows.map((r) => h('div', { class: `film-row ${String(r.level).toLowerCase()}` },
      h('b', {}, r.level), ` ${r.check}: ${r.detail || ''}`)));
  }
  async function prepare() {
    prepBtn.disabled = true; prepBtn.textContent = 'Preparing…';
    try { await api.preparePicture(pid); await load(pid); } catch (e) { cb.toast && cb.toast(e.message, true); }
    prepBtn.disabled = false; prepBtn.textContent = 'Prepare picture';
  }
  // the analysis runs as a job on the server; its last log line is the progress, its end reloads the picture
  async function follow(start) {
    if (busy) return;
    busy = true; render();
    msg.hidden = false; msg.textContent = 'Starting…';
    const id = pid;
    try {
      let j = await start();
      for (const n of j.notes || []) cb.toast && cb.toast(n);
      while (j.state === 'running') {
        await new Promise((r) => setTimeout(r, 1000));
        try { j = await api.job(j.id); } catch { continue; }
        const last = (j.log || []).filter((l) => l.trim()).slice(-1)[0];
        if (last && pid === id) msg.textContent = last.trim();
      }
      if (j.state !== 'done') throw new Error(((j.log || []).filter((l) => l.trim()).slice(-3).join(' · ')) || 'the analysis failed');
      busy = false;
      if (pid === id) { await load(id); cb.onPictureChanged && cb.onPictureChanged(id); }
    } catch (e) {
      busy = false; render(); msg.hidden = false; msg.textContent = e.message;
      cb.toast && cb.toast(e.message, true);
    }
    busy = false; render();
  }
  function addVideo() {
    const path = pathIn.value.trim();
    if (!path) { pathIn.focus(); return; }
    follow(() => api.addVideo(pid, path));
  }
  const canUpload = () => !!(pid && !busy && pic && pic.can && pic.can.add);
  // the file goes up as the request body, with its progress on the panel; the server keeps it in the film's picture/
  // folder (an identical file already there is reused) and starts the same analysis Add video starts
  function uploadVideo(file) {
    if (!canUpload()) return null;
    const dot = file.name.lastIndexOf('.'), ext = dot >= 0 ? file.name.slice(dot).toLowerCase() : '';
    if (!VIDEO_EXTS.includes(ext)) {
      cb.toast && cb.toast(`"${file.name}" is not a video file this page takes (${VIDEO_EXTS.join(' ')})`, true);
      return null;
    }
    const id = pid;
    return follow(async () => {
      stopBtn.hidden = false;
      try {
        return await api.uploadVideo(id, file, (sent, total) => {
          if (pid !== id) return;
          const pct = total ? Math.floor(sent / total * 100) : 0;
          msg.textContent = sent >= total ? `Sent ${file.name}: the server is checking it…`
            : `Uploading ${file.name}: ${sizeText(sent)} of ${sizeText(total)} (${pct}%)`;
        });
      } finally { stopBtn.hidden = true; }
    });
  }
  function analyse() { follow(() => api.analysePicture(pid)); }
  function setOffset(frames) {
    off = frames / fps; offIn.value = frames;
    if (pid) localStorage.setItem(`film.off.${pid}`, String(frames));
    stillFrame = -1; cb.onOffset && cb.onOffset(off);
  }
  function step(n) { const t = cb.time() - off, f = frameAt(t, fps) + n; cb.seek(Math.max(0, (f + 0.5) / fps + off)); }

  // called every animation frame with the heard time
  function sync(t, playing) {
    if (!pic || !pic.source || screen.hidden) return;
    const pt = t - off, dur = pic.source.duration_s || 0, f = frameAt(pt, fps);
    const inside = pt >= 0 && pt < dur;
    tcEl.textContent = inside ? tcAt(pt, fps, pic.timecode) : '--:--:--:--';
    frEl.textContent = inside ? `fr ${f}` : '';
    slate.hidden = inside; slate.textContent = pt < 0 ? `picture starts in ${(-pt).toFixed(1)} s` : 'end of picture';
    video.hidden = !inside;
    if (!inside) { if (!video.paused) video.pause(); still.hidden = true; return drawOver(pt); }
    if (playing) {
      still.hidden = true; stillFrame = -1;
      if (video.paused) { video.currentTime = pt; video.playbackRate = 1; video.play().catch(() => {}); }
      const drift = shown() - pt, frame = 1 / fps;
      if (Math.abs(drift) > frame) { video.currentTime = pt; video.playbackRate = 1; }
      else if (Math.abs(drift) > frame / 4) video.playbackRate = 1 - Math.max(-0.02, Math.min(0.02, drift));
      else video.playbackRate = 1;
    } else {
      if (!video.paused) video.pause();
      if (f !== lastFrame) {
        video.currentTime = (f + 0.5) / fps;                        // the middle of the frame: no rounding onto a neighbour
        clearTimeout(stillTimer);
        stillTimer = setTimeout(() => showStill(f), STILL_WAIT_MS);
      }
    }
    lastFrame = f;
    drawOver(pt);
  }
  function showStill(f) {
    if (f === stillFrame || !pid) return;
    stillFrame = f;
    const url = api.url(`/api/project/${pid}/picture/frame?n=${f}`);
    still.onload = () => { if (stillFrame === f && video.paused) still.hidden = false; };
    still.src = url;
  }
  function drawOver(pt) {
    const w = screen.clientWidth, hh = screen.clientHeight, k = window.devicePixelRatio || 1;
    if (over.width !== Math.round(w * k) || over.height !== Math.round(hh * k)) { over.width = Math.round(w * k); over.height = Math.round(hh * k); }
    const g = over.getContext('2d'); g.setTransform(k, 0, 0, k, 0, 0); g.clearRect(0, 0, w, hh);
    if (!pic) return;
    const frame = 1 / fps;
    if (streamers) for (const x of pic.hits || []) {
      const at = x.event_t, col = CLASS_COLOR[x.cls] || '#ffd34d';
      if (pt >= at - STREAMER_S && pt < at) {               // the streamer: a bar crossing the frame, arriving on the hit
        const px = (pt - (at - STREAMER_S)) / STREAMER_S * w;
        g.fillStyle = col; g.globalAlpha = 0.85; g.fillRect(px - 3, 0, 6, hh);
      } else if (pt >= at && pt < at + 2 * frame) {          // the punch: a flash of light on the hit's own frames
        g.globalAlpha = 0.7; g.fillStyle = col; g.beginPath(); g.arc(w / 2, hh / 2, Math.min(w, hh) * 0.18, 0, Math.PI * 2); g.fill();
      }
    }
    if (flash) for (const c of cuts()) if (pt >= c && pt < c + frame) { g.globalAlpha = 0.6; g.fillStyle = '#fff'; g.fillRect(0, 0, w, hh); }
    g.globalAlpha = 1;
  }
  const cuts = () => (cb.cuts ? cb.cuts() : (pic && pic.accepted ? pic.accepted.cuts : (pic?.cuts || []).map((c) => c.t)));

  return {
    load, sync, step, uploadVideo, chooseFile: () => { if (!canUpload()) throw new Error('this project cannot take a video now'); fileIn.click(); }, addVideo: (path) => { pathIn.value = path; addVideo(); }, analyse,
    get busy() { return busy; },
    get picture() { return pic; }, get offset() { return off; }, get fps() { return fps; },
    tc: (pt) => (pic ? framesToTc(frameAt(pt, fps) + (pic.timecode?.start_frame || 0), fps, !!pic.timecode?.drop_frame) : ''),
  };
}
