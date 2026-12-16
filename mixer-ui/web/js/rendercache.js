// rendercache.js - the page's side of cache-worker.js: a render kept on disk (OPFS) under a key of everything it depends on.
//
// Off with localStorage MIXER_RENDER_CACHE=0, or where there is no OPFS or no worker: every call then answers "miss" and the
// page renders as it did. Entries of other projects are deleted when a project's first render asks (sweepOnce), and the
// folder is capped in size and age: closing a tab cannot be relied on to clean up, the next start does.
const CAP_BYTES = 3 * 1024 * 1024 * 1024, MAX_AGE_MS = 7 * 24 * 3600 * 1000;
let worker = null, seq = 0, dead = false;
const waiting = new Map(), swept = new Set();

export const enabled = () => !dead && typeof Worker !== 'undefined' && typeof navigator !== 'undefined' && !!(navigator.storage && navigator.storage.getDirectory)
  && !(typeof localStorage !== 'undefined' && localStorage.getItem('MIXER_RENDER_CACHE') === '0');

function ask(msg, transfer = []) {
  if (!enabled()) return Promise.resolve({});
  if (!worker) {
    try {
      worker = new Worker(new URL('./cache-worker.js', import.meta.url));
      worker.onmessage = (ev) => { const w = waiting.get(ev.data.id); if (w) { waiting.delete(ev.data.id); w(ev.data); } };
      worker.onerror = () => { dead = true; for (const w of waiting.values()) w({}); waiting.clear(); };
    } catch { dead = true; return Promise.resolve({}); }
  }
  return new Promise((res) => { const id = ++seq; waiting.set(id, res); worker.postMessage({ id, ...msg }, transfer); });
}

// sha-256 of the parts of a render that decide its samples
export async function keyOf(...parts) {
  const bytes = new TextEncoder().encode(parts.join('\u0001'));
  const d = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
  return [...d.slice(0, 16)].map((b) => b.toString(16).padStart(2, '0')).join('');
}

export function sweepOnce(pid) {
  if (swept.has(pid) || !enabled()) return Promise.resolve();
  swept.add(pid);
  return ask({ op: 'sweep', keep: pid, capBytes: CAP_BYTES, maxAgeMs: MAX_AGE_MS });
}

export async function get(pid, key) {
  const r = await ask({ op: 'get', pid, key });
  return r.hit ? { l: r.l, r: r.r } : null;
}

// takes the arrays (they are transferred: pass what the page no longer needs)
export function put(pid, key, l, r) {
  return ask({ op: 'put', pid, key, l, r }, [l.buffer, r.buffer]);
}
