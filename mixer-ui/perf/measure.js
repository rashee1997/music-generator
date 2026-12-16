// measure.js - loads a mixer project in headless Chromium, plays it and records audio / thread / memory health.
// usage: node measure.js --base http://127.0.0.1:8801 --project jaguar_vsco [--rig ambix_qa_36] [--secs 40] [--throttle 1] [--workers N]
const { chromium } = require('playwright');
const arg = (k, d) => { const i = process.argv.indexOf('--' + k); return i > 0 ? process.argv[i + 1] : d; };
const base = arg('base', 'http://127.0.0.1:8801'), proj = arg('project', 'redline_apex'), rig = arg('rig', ''), secs = +arg('secs', 40);
const throttle = +arg('throttle', 1), workers = arg('workers', ''), sfzEngine = arg('sfzengine', '0') === '1';

const PROBE = () => {
  const P = window.__P = { long: [], loaf: [], raf: [], mem: [], cap: [], tele: [], helper: [], workers: [], msgs: {}, bytes: {}, ctxs: 0, errors: [], t0: performance.now() };
  try { new PerformanceObserver((l) => l.getEntries().forEach((e) => P.long.push([performance.now(), e.duration]))).observe({ type: 'longtask', buffered: true }); } catch {}
  try { new PerformanceObserver((l) => l.getEntries().forEach((e) => P.loaf.push([performance.now(), e.duration, e.blockingDuration, (e.scripts || []).map((s) => (s.sourceFunctionName || s.invoker || '?') + ' @' + String(s.sourceURL).split('/').slice(-1)[0] + ':' + s.sourceCharPosition + ' ' + Math.round(s.duration) + 'ms ' + s.invokerType).slice(0, 3), Math.round(performance.now() - P.t0)]))).observe({ type: 'long-animation-frame', buffered: true }); } catch {}
  let last = performance.now();
  const frame = (t) => { P.raf.push(t - last); last = t; requestAnimationFrame(frame); }; requestAnimationFrame(frame);
  setInterval(() => { const m = performance.memory; if (m) P.mem.push([performance.now(), m.usedJSHeapSize, m.totalJSHeapSize]); }, 1000);
  window.addEventListener('error', (e) => P.errors.push(String(e.message).slice(0, 160)));
  const AC = window.AudioContext;
  window.AudioContext = class extends AC {
    constructor(...a) { super(...a); P.ctxs++; window.__ctx = this;
      try { const rc = this.renderCapacity; rc.addEventListener('update', (e) => P.cap.push([performance.now(), e.averageLoad, e.peakLoad, e.underrunRatio])); rc.start({ updateInterval: 1 }); } catch (e) { P.errors.push('no renderCapacity ' + e); } }
  };
  const ports = new WeakSet(), PM = MessagePort.prototype.postMessage;
  MessagePort.prototype.postMessage = function (m, t) {
    if (ports.has(this) && m && m.type) { P.msgs[m.type] = (P.msgs[m.type] || 0) + 1; let b = 0; const d = m.data; if (d && d.byteLength) b = d.byteLength; if (b) P.bytes[m.type] = (P.bytes[m.type] || 0) + b; }
    return PM.call(this, m, t);
  };
  const AWN = window.AudioWorkletNode;
  window.AudioWorkletNode = class extends AWN {
    constructor(...a) { super(...a); if (a[1] === 'musicgen-preview-worklet') { ports.add(this.port); P.node = true;
      this.port.addEventListener('message', (ev) => { const d = ev.data; if (d && d.type === 'telemetry') { if (d.__p) P.wk = (P.wk || []).concat([d.__p]); const c = window.__ctx; P.tele.push([performance.now(), d.samplePos, d.ctxTime, c ? c.currentTime : 0, d.underruns, d.running ? 1 : 0]); } });
    } }
  };
  const W = window.Worker;
  window.Worker = class extends W { constructor(u, o) { super(u, o); const rec = { url: String(u), t: performance.now(), err: null, msgs: 0 }; P.workers.push(rec);
    this.addEventListener('error', () => { rec.err = 'error'; }); this.addEventListener('message', () => { rec.msgs++; }); } };
  new BroadcastChannel('perf').onmessage = (e) => P.helper.push(e.data);
};

const q = (a, p) => { if (!a.length) return 0; const s = a.slice().sort((x, y) => x - y); return s[Math.min(s.length - 1, Math.floor(p * s.length))]; };
const f = (x, n = 2) => (x == null ? 'n/a' : (+x).toFixed(n));

(async () => {
  const b = await chromium.launch({ args: ['--autoplay-policy=no-user-gesture-required', '--enable-features=AudioWorkletRealtimeThread', '--disable-background-timer-throttling', '--disable-renderer-backgrounding', '--enable-precise-memory-info'] });
  const ctx = await b.newContext({ viewport: { width: 1600, height: 900 } });
  const page = await ctx.newPage();
  const pid = (await (await fetch(base + '/api/projects')).json()).find((p) => p.name === proj).id;
  await page.addInitScript(PROBE);
  await page.addInitScript(({ pid, rig, workers, sfzEngine }) => { if (sfzEngine) localStorage.setItem('SFZ_PREVIEW', 'engine'); localStorage.setItem('mixer.pid', pid); if (rig) localStorage.setItem('mixer.rig', rig); else localStorage.removeItem('mixer.rig'); if (workers !== '') localStorage.setItem('PREVIEW_WORKERS', workers); }, { pid, rig, workers, sfzEngine });
  const cons = [];
  page.on('console', (m) => { const t = m.text(); if (/warn|error|unavailable|fail|block/i.test(m.type() + t)) cons.push(m.type() + ': ' + t.slice(0, 200)); });
  page.on('response', (r) => { if (r.status() >= 400) cons.push('HTTP ' + r.status() + ' ' + r.url().replace(base, '').slice(0, 90)); });
  page.on('requestfailed', (r) => cons.push('REQFAIL ' + r.url().replace(base, '') + ' ' + (r.failure() || {}).errorText));
  const cdp = await ctx.newCDPSession(page);
  if (throttle > 1) await cdp.send('Emulation.setCPUThrottlingRate', { rate: throttle });
  const tNav = Date.now();
  await page.goto(base + '/?project=' + pid, { waitUntil: 'domcontentloaded' });
  await page.waitForFunction(() => window.__mixer && window.__mixer.st && window.__mixer.st.S && window.__mixer.audio, null, { timeout: 120000 });
  const tLoaded = Date.now();
  // wait for the wasm engine + stems to be copied in
  await page.waitForFunction(() => { const a = window.__mixer.audio; return a.wasm && a.wasm.node && a._wasmCopying && a._wasmCopying.size === 0 && a.wasmStems && a.wasmStems.size > 0; }, null, { timeout: 120000 }).catch(() => cons.push('wasm engine did not become ready in 120 s'));
  const tp0 = Date.now();
  const pend = () => page.evaluate(() => { const a = window.__mixer.audio, st = window.__mixer.st; const rigOn = !!a.rig; const need = a.rig ? [] : (st.S.tracks || []).filter((t) => a._needsPrint && a._needsPrint(t)).map((t) => t.name); return { need: need.length, done: need.filter((n) => a.prints.has(n)).length, failed: need.filter((n) => (a.prints.get(n) || {}).failed).length, rig: rigOn, copying: a._wasmCopying.size, wasm: a.wasmStems.size, tracks: (st.S.tracks || []).length, hasFx: (st.S.tracks || []).length }; });
  let pr = await pend(); while ((pr.done < pr.need || pr.copying || (!pr.rig && pr.wasm < pr.tracks - 1)) && Date.now() - tp0 < 150000) { await page.waitForTimeout(1000); pr = await pend(); }
  const printWait = ((Date.now() - tp0) / 1000).toFixed(1);
  const info = await page.evaluate(() => { const a = window.__mixer.audio, st = window.__mixer.st; return { iso: crossOriginIsolated, sab: typeof SharedArrayBuffer, cores: navigator.hardwareConcurrency, tracks: (st.S.tracks || []).length, wasm: !!a.wasm, wasmStems: a.wasmStems ? a.wasmStems.size : 0, helpers: a.wasm && a.wasm.helpers ? a.wasm.helpers.length : 0, sr: a.ctx && a.ctx.sampleRate, rig: st.rigName, sfzBrowser: a._sfzBrowser && a._sfzBrowser() }; });
  const tReady = Date.now();
  const LP = await page.evaluate(() => { const P = window.__P, q = (a, p) => { const s = a.slice().sort((x, y) => x - y); return s.length ? s[Math.min(s.length - 1, Math.floor(p * s.length))] : 0; };
    const fr = P.raf.slice(5); const mem = P.mem.map((m) => m[1] / 1e6); return { long: P.long.length, longSum: P.long.reduce((s, x) => s + x[1], 0), longMax: Math.max(0, ...P.long.map((x) => x[1])), loaf: P.loaf.length, loafMax: Math.max(0, ...P.loaf.map((x) => x[1])), loafBlock: P.loaf.reduce((s, x) => s + x[2], 0), frames: fr.length, dropped: fr.filter((x) => x > 25).length, p99: q(fr, .99), maxFrame: Math.max(0, ...fr), heapMax: Math.max(0, ...mem) }; });
  console.log(`LOAD PHASE (nav→ready): long tasks ${LP.long} (sum ${f(LP.longSum, 0)} ms, max ${f(LP.longMax, 0)}), LoAF ${LP.loaf} (max ${f(LP.loafMax, 0)} ms, blocking ${f(LP.loafBlock, 0)} ms), frames ${LP.frames}: dropped(>25ms) ${LP.dropped} = ${f(100 * LP.dropped / (LP.frames || 1), 1)}%, p99 ${f(LP.p99, 0)} ms, worst ${f(LP.maxFrame, 0)} ms; JS heap peak ${f(LP.heapMax, 0)} MB`);
  await page.evaluate(() => { window.__P.t0 = performance.now(); window.__P.long.length = 0; window.__P.raf.length = 0; window.__P.loaf.length = 0; });
  await cdp.send('Profiler.enable'); await cdp.send('Profiler.setSamplingInterval', { interval: 500 }); await cdp.send('Profiler.start');
  await page.click('#play');
  const t0 = Date.now();
  // phase 1: idle playback 45 %; phase 2: pointer + wheel traffic
  const idle = secs * 0.5 * 1000;
  await page.waitForTimeout(idle);
  const tInter = Date.now();
  while (Date.now() - tInter < secs * 0.5 * 1000) {
    const t = (Date.now() - tInter) / 1000;
    await page.mouse.move(800 + 600 * Math.sin(t * 3), 450 + 350 * Math.cos(t * 2.3));
    if (Math.floor(t * 4) % 5 === 0) await page.mouse.wheel(0, Math.sin(t) * 200);
    await page.waitForTimeout(16);
  }
  const prof = (await cdp.send('Profiler.stop')).profile;
  const heap1 = await page.evaluate(async () => { try { const m = await performance.measureUserAgentSpecificMemory(); return m.bytes; } catch (e) { return null; } });
  const res = await page.evaluate(() => { const a = window.__mixer.audio; const P = window.__P; return { P: { loafFull: P.loaf.filter((x) => x[1] > 150).map((x) => ({ dur: Math.round(x[1]), block: Math.round(x[2]), at: x[4], scripts: x[3] })), wk: P.wk || [], long: P.long, loaf: P.loaf, raf: P.raf, mem: P.mem, cap: P.cap, tele: P.tele, helper: P.helper, workers: P.workers, msgs: P.msgs, bytes: P.bytes, errors: P.errors, ctxs: P.ctxs }, end: { helpers: a.wasm && a.wasm.helpers ? a.wasm.helpers.length : 0, ctxState: a.ctx && a.ctx.state, ctxTime: a.ctx && a.ctx.currentTime, perfNow: performance.now() } }; });
  await b.close();
  { const nodes = new Map(prof.nodes.map((n) => [n.id, n])), self = new Map(); const dt = prof.timeDeltas; let tot = 0;
    prof.samples.forEach((id, i) => { const d = dt[i] || 0; tot += d; const cf = nodes.get(id).callFrame; const k = `${cf.functionName || '(anon)'} ${cf.url.split('/').slice(-2).join('/')}:${cf.lineNumber}`; self.set(k, (self.get(k) || 0) + d); });
    const parent = new Map(); prof.nodes.forEach((n) => (n.children || []).forEach((c) => parent.set(c, n.id))); const incl = new Map();
    prof.samples.forEach((id, i) => { const d = dt[i] || 0; const seen = new Set(); let cur = id; while (cur != null) { const cf = nodes.get(cur).callFrame; const k = `${cf.functionName || '(anon)'} ${cf.url.split('/').slice(-2).join('/')}:${cf.lineNumber}`; if (cf.url && !seen.has(k)) { seen.add(k); incl.set(k, (incl.get(k) || 0) + d); } cur = parent.get(cur); } });
    var INCL = [...incl.entries()].sort((a, b) => b[1] - a[1]).slice(0, 14).map(([k, v]) => `    ${f(v / 1000, 0).padStart(6)} ms  ${k}`).join('\n');
    const top = [...self.entries()].sort((a, b) => b[1] - a[1]).slice(0, 12);
    var PROF = `main-thread CPU profile (${f(tot / 1000, 0)} ms sampled over ${f((prof.endTime - prof.startTime) / 1e6, 1)}s):\n` + top.map(([k, v]) => `    ${f(v / 1000, 0).padStart(6)} ms  ${k}`).join('\n'); }
  const P = res.P; if (P.loafFull.length) console.log('slow frames (LoAF >150ms) in play window:', JSON.stringify(P.loafFull.slice(0, 6))); const dur = (Date.now() - t0) / 1000;
  const split = (arr, tmid) => [arr.filter((x) => x[0] < tmid), arr.filter((x) => x[0] >= tmid)];
  const tmid = P.tele.length ? P.tele[0][0] + idle : 0;
  console.log(`\n=== ${proj}${rig ? ' @ ' + rig : ''}  (throttle ${throttle}x, ${secs}s, via ${base}) ===`);
  console.log('prints:', JSON.stringify(pr), `waited ${printWait}s`); console.log('page:', JSON.stringify(info), ` load→ready ${((tReady - tLoaded) / 1000).toFixed(1)}s (nav→domready ${((tLoaded - tNav) / 1000).toFixed(1)}s)`);
  console.log('workers created:', P.workers.map((w) => `${w.url.split('/').pop()}${w.err ? ' [' + w.err + ']' : ''}(msgs ${w.msgs})`).join(', ') || 'none', '| helpers alive at end:', res.end.helpers);
  const WK = P.wk; if (WK.length) { const tot = (k) => WK.reduce((s, x) => s + x[k], 0), n = tot('n'), h = [0, 1, 2, 3, 4].map((i) => WK.reduce((s, x) => s + x.h[i], 0));
    const budget = 128 / info.sr * 1000, mean = tot('busy') / n;
    console.log(`worklet render_128 (Date.now, ms-quantised, ${n} blocks): mean ${f(mean, 3)} ms = ${f(100 * mean / budget, 1)}% of the ${f(budget, 2)} ms budget; blocks by ms spent: 0:${h[0]} 1:${h[1]} 2:${h[2]} 3:${h[3]} >=4:${h[4]} (>=3 ms means over budget); helper import ${f(tot('imp') / n, 4)} ms/block`);
    const per = WK.map((x) => x.busy / x.n); console.log(`  per-window mean ms: p50 ${f(q(per, .5), 3)} p99 ${f(q(per, .99), 3)} max ${f(Math.max(...per), 3)}`); }
  // audio thread
  const cap = P.cap;
  if (cap.length) { const capIdle = cap.filter((c) => c[0] < tmid), capInt = cap.filter((c) => c[0] >= tmid);
    const row = (c) => `avgLoad ${f(100 * (c.reduce((s, x) => s + x[1], 0) / (c.length || 1)), 1)}%  peakLoad max ${f(100 * Math.max(0, ...c.map((x) => x[2])), 1)}%  underrunRatio max ${f(Math.max(0, ...c.map((x) => x[3])), 4)}  (n=${c.length})`;
    console.log('audio thread (renderCapacity) idle :', row(capIdle)); console.log('audio thread (renderCapacity) interact:', row(capInt)); }
  else console.log('renderCapacity: no samples');
  const T = P.tele.filter((t) => t[5] === 1);
  if (T.length > 2) {
    const wall = (T[T.length - 1][0] - T[0][0]) / 1000, ctxDt = T[T.length - 1][2] - T[0][2], samples = (T[T.length - 1][1] - T[0][1]);
    const gaps = []; for (let i = 1; i < T.length; i++) gaps.push(T[i][2] - T[i - 1][2]);   // ctx time between telemetry posts (expected 8*128/sr)
    const lat = T.map((t) => (t[3] - t[2]) * 1000);                                           // how long a telemetry message sat before the page read it
    const half = Math.floor(lat.length / 2);
    console.log(`telemetry: ${T.length} msgs in ${f(wall, 1)}s = ${f(T.length / wall, 1)}/s; ctx advanced ${f(ctxDt, 2)}s for ${f(wall, 2)}s wall (ratio ${f(ctxDt / wall, 4)}); engine playhead advanced ${f(samples / info.sr, 2)}s (ratio to ctx ${f(samples / info.sr / ctxDt, 4)})`);
    console.log(`  inter-telemetry ctx gap ms: p50 ${f(q(gaps, .5) * 1000)} p99 ${f(q(gaps, .99) * 1000)} max ${f(Math.max(...gaps) * 1000)} (nominal ${f(1024 / info.sr * 1000)})`);
    console.log(`  message delivery lag (ctx.now - msg time) ms: p50 ${f(q(lat, .5))} p99 ${f(q(lat, .99))} max ${f(Math.max(...lat))}; first half p50 ${f(q(lat.slice(0, half), .5))} → second half p50 ${f(q(lat.slice(half), .5))}`);
    console.log(`  helper-ring misses reported by worklet (cumulative 'underruns'): ${T[T.length - 1][4]}`);
  } else console.log('telemetry: none received (worklet not running?)');
  // main thread
  const L = P.long.map((x) => x[1]), loaf = P.loaf.map((x) => x[1]), raf = P.raf.slice(5);
  console.log(`main thread: long tasks ${L.length} (>50ms), total ${f(L.reduce((a, b) => a + b, 0), 0)} ms, max ${f(Math.max(0, ...L), 0)} ms | LoAF ${loaf.length}, max ${f(Math.max(0, ...loaf), 0)} ms, blocking sum ${f(P.loaf.reduce((a, x) => a + x[2], 0), 0)} ms`);
  console.log(`  frames: n=${raf.length} p50 ${f(q(raf, .5), 1)} ms  p95 ${f(q(raf, .95), 1)}  p99 ${f(q(raf, .99), 1)}  max ${f(Math.max(0, ...raf), 0)}; dropped(>25ms) ${raf.filter((x) => x > 25).length} = ${f(100 * raf.filter((x) => x > 25).length / (raf.length || 1), 1)}%`);
  const [mi, mp] = [P.mem.filter((m) => m[0] < tmid), P.mem.filter((m) => m[0] >= tmid)];
  if (P.mem.length > 3) console.log(`js heap: start ${f(P.mem[0][1] / 1e6, 1)} MB → mid ${f((mi[mi.length - 1] || P.mem[0])[1] / 1e6, 1)} → end ${f(P.mem[P.mem.length - 1][1] / 1e6, 1)} MB (total ${f(P.mem[P.mem.length - 1][2] / 1e6, 1)}); whole-page UA memory at end ${heap1 ? f(heap1 / 1e6, 0) + ' MB' : 'n/a'}`);
  const rate = Object.entries(P.msgs).sort((a, b) => b[1] - a[1]).slice(0, 8).map(([k, v]) => `${k}:${v}${P.bytes[k] ? '(' + f(P.bytes[k] / 1e6, 1) + 'MB)' : ''}`).join(' ');
  console.log('main→worklet messages:', rate || 'none');
  if (P.helper.length) { const H = P.helper.filter((h) => h.blocks); const bl = H.reduce((s, h) => s + h.blocks, 0);
    console.log(`render-ahead helper: ${H.length} reports; block ms mean ${f(H.reduce((s, h) => s + h.mean * h.blocks, 0) / (bl || 1), 3)} p99 ${f(Math.max(0, ...H.map((h) => h.p99)), 3)} max ${f(Math.max(0, ...H.map((h) => h.max)), 2)} (budget 2.667); blocks over budget ${H.reduce((s, h) => s + h.over, 0)}/${bl}; ring lead blocks mean ${f(H.reduce((s, h) => s + (h.lead || 0), 0) / (H.length || 1), 1)} min ${f(Math.min(...H.map((h) => h.leadMin ?? 99)), 0)}; resyncs ${Math.max(0, ...H.map((h) => h.resyncs))}`); }
  else console.log('render-ahead helper: no reports (no helper worker is running)');
  console.log(PROF); console.log('  inclusive (app + browser callbacks, ms):\n' + INCL);
  if (P.errors.length || cons.length) console.log('console/errors:', [...new Set([...P.errors, ...cons])].slice(0, 8));
})().catch((e) => { console.error('HARNESS FAIL', e); process.exit(1); });
