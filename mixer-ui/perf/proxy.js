// proxy.js - fronts the mixer server. MODE=asis passes headers through; MODE=fixed adds COEP/CORP to every non-HTML response.
// Always injects timing probes into render-worker.js (per-block wasm time, ring lead, resyncs) via BroadcastChannel('perf').
const http = require('http');
const UP = { host: '127.0.0.1', port: 8765 };
const MODE = process.env.MODE || 'asis', PORT = +process.env.PORT || 8801;
const PROBE = `
const __pc = new BroadcastChannel('perf'); let __blk = [], __lead = [], __resync = 0, __ticks = 0, __tickMs = [], __last = performance.now();
function __acc(ms){ __blk.push(ms); }
setInterval(() => { if (!__blk.length && !__ticks) return; const s = __blk.slice().sort((a,b)=>a-b), q = p => s.length ? s[Math.min(s.length-1, Math.floor(p*s.length))] : 0;
  const t = __tickMs.slice().sort((a,b)=>a-b);
  __pc.postMessage({ who: 'helper', t: performance.now(), blocks: s.length, mean: s.length ? s.reduce((a,b)=>a+b,0)/s.length : 0, p50: q(.5), p99: q(.99), max: s.length ? s[s.length-1] : 0,
    over: s.filter(x => x > 128/sr*1000).length, lead: __lead.length ? __lead.reduce((a,b)=>a+b,0)/__lead.length : null, leadMin: __lead.length ? Math.min(...__lead) : null, resyncs: __resync, ticks: __ticks, tickMax: t.length ? t[t.length-1] : 0 });
  __blk = []; __lead = []; __ticks = 0; __tickMs = []; }, 1000);
`;
function patchWorklet(src) {
  return src
    .replace('this.wasm.render_128(run ? 1 : 0);', "{ const __a = Date.now(); this.wasm.render_128(run ? 1 : 0); const __d = Date.now() - __a; const p = this.__p || (this.__p = { busy: 0, n: 0, h: [0,0,0,0,0], imp: 0 }); p.busy += __d; p.n++; p.h[Math.min(4, __d)]++; }")
    .replace('if (this.helpers) this._importHelpers(run);', "{ const __a = Date.now(); if (this.helpers) this._importHelpers(run); const p = this.__p || (this.__p = { busy: 0, n: 0, h: [0,0,0,0,0], imp: 0 }); p.imp += Date.now() - __a; }")
    .replace('underruns: this.underruns });', 'underruns: this.underruns, __p: this.__p });  this.__p = null;');
}
function patchWorker(src) {
  if (!/EngineProcessor|MusicgenPreviewWorklet/.test(src) ) {}
  return PROBE + src
    .replace('wasm.render_128(1);', '{ const __t = performance.now(); wasm.render_128(1); __acc(performance.now() - __t); }')
    .replace('function seekTo(p) {', 'function seekTo(p) { __resync++;')
    .replace('if (!wasm) return;\n  // before the worklet starts', 'if (!wasm) return; const __t0 = performance.now(); setTimeout(()=>{},0);\n  // before the worklet starts')
    .replace("if (playing) {\n    if (own < target", "if (playing) { __ticks++; __lead.push((own - target) / 128);\n    if (own < target");
}
http.createServer((req, res) => {
  const _u = req.url.split('?')[0]; const patch = /render-worker\.js$/.test(_u) || /preview-worklet\.js$/.test(_u);
  const headers = { ...req.headers, host: `${UP.host}:${UP.port}` };
  if (patch) { delete headers['accept-encoding']; delete headers['if-none-match']; }
  const u = http.request({ ...UP, path: req.url, method: req.method, headers }, (r) => {
    const h = { ...r.headers };
    const isHtml = (h['content-type'] || '').startsWith('text/html');
    if (MODE === 'fixed' && !isHtml) { h['cross-origin-embedder-policy'] = 'require-corp'; h['cross-origin-resource-policy'] = 'same-origin'; }
    if (patch) {
      const bufs = []; r.on('data', d => bufs.push(d)); r.on('end', () => {
        const txt = Buffer.concat(bufs).toString('utf8'); const body = Buffer.from(/preview-worklet/.test(_u) ? patchWorklet(txt) : patchWorker(txt));
        h['content-length'] = body.length; delete h['content-encoding']; delete h.etag; res.writeHead(r.statusCode, h); res.end(body);
      });
    } else { res.writeHead(r.statusCode, h); r.pipe(res); }
  });
  u.on('error', (e) => { res.writeHead(502); res.end(String(e)); });
  req.pipe(u);
}).listen(PORT, '127.0.0.1', () => console.log('proxy', MODE, PORT));
