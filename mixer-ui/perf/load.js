const { chromium } = require('playwright');
const arg = (k, d) => { const i = process.argv.indexOf('--' + k); return i > 0 ? process.argv[i + 1] : d; };
const base = arg('base', 'http://127.0.0.1:8802'), proj = arg('project', 'jaguar_vsco');
(async () => {
  const b = await chromium.launch({ args: ['--autoplay-policy=no-user-gesture-required'] });
  const page = await (await b.newContext({ viewport: { width: 1600, height: 900 } })).newPage();
  const pid = (await (await fetch(base + '/api/projects')).json()).find((p) => p.name === proj).id;
  await page.addInitScript((pid) => { localStorage.setItem('mixer.pid', pid); localStorage.setItem('SFZ_PREVIEW', 'engine'); window.__lt = []; new PerformanceObserver((l) => l.getEntries().forEach((e) => window.__lt.push([e.startTime, e.duration]))).observe({ type: 'longtask', buffered: true }); }, pid);
  const t0 = Date.now(); await page.goto(base + '/?project=' + pid, { waitUntil: 'domcontentloaded' });
  const tl = []; let last = -1;
  for (let i = 0; i < 400; i++) {
    const s = await page.evaluate(() => { const a = window.__mixer && window.__mixer.audio, st = window.__mixer && window.__mixer.st; if (!a || !st || !st.S) return null; const m = performance.memory; return { tracks: st.S.tracks.length, buffers: a.buffers ? a.buffers.size : 0, wasm: a.wasmStems ? a.wasmStems.size : 0, copying: a._wasmCopying ? a._wasmCopying.size : 0, heap: m ? m.usedJSHeapSize / 1e6 : 0 }; });
    if (s) { const k = JSON.stringify([s.buffers, s.wasm, s.copying]); if (k !== last) { tl.push(`${((Date.now() - t0) / 1000).toFixed(1)}s decoded=${s.buffers}/${s.tracks} inWasm=${s.wasm} copying=${s.copying} heap=${s.heap.toFixed(0)}MB`); last = k; }
      if (s.buffers >= s.tracks && s.copying === 0 && s.wasm >= s.tracks - 2) break; }
    await page.waitForTimeout(250);
  }
  const r = await page.evaluate(() => { const res = performance.getEntriesByType('resource').filter((e) => /\/stem\//.test(e.name)); const lt = window.__lt; return { stems: res.length, bytes: res.reduce((s, e) => s + e.transferSize, 0), fetchMs: res.map((e) => e.responseEnd - e.startTime), firstStart: Math.min(...res.map((e) => e.startTime)), lastEnd: Math.max(...res.map((e) => e.responseEnd)), ltN: lt.length, ltSum: lt.reduce((s, x) => s + x[1], 0), ltMax: Math.max(0, ...lt.map((x) => x[1])) }; });
  console.log(`== load timeline ${proj} via ${base}`); console.log(tl.slice(0, 40).join('\n'));
  const fm = r.fetchMs.sort((a, b) => a - b); console.log(`stem fetches: ${r.stems}, ${(r.bytes / 1e6).toFixed(0)} MB, per-stem fetch ms p50 ${fm[fm.length >> 1]?.toFixed(0)} max ${fm[fm.length - 1]?.toFixed(0)}; first request at ${(r.firstStart / 1000).toFixed(1)}s, last finished ${(r.lastEnd / 1000).toFixed(1)}s; long tasks during load: ${r.ltN}, sum ${r.ltSum.toFixed(0)} ms, max ${r.ltMax.toFixed(0)} ms`);
  await b.close();
})();
