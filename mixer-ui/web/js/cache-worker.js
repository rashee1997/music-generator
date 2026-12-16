// cache-worker.js - the render cache's files (OPFS), read and written with synchronous access handles (workers only).
//
// A render the page paid seconds for (an SFZ part rendered by sfz-worker.js) is kept as two planar float32 channels, so a reload
// or a stem released from memory reads it back instead of rendering it again. The cache is derived data: any entry may be
// missing, half-written or taken away by the browser, and the page then renders as it always did.
//
//   get {pid, key}              -> {hit, l, r}   (the arrays are transferred)
//   put {pid, key, l, r}        -> {ok}
//   sweep {keep, capBytes, maxAgeMs} -> {removed, bytes}   every project but `keep` is deleted, then the oldest entries past the cap
//
// File: 16-byte header (magic, version, frames, done flag) + L + R. The flag is written last, so a half-written file is a miss.
const MAGIC = 0x52434d47, VERSION = 1, HEAD = 16, ROOT = 'render-cache';

async function dir(...names) {
  let d = await navigator.storage.getDirectory();
  for (const n of names) d = await d.getDirectoryHandle(n, { create: true });
  return d;
}

const safe = (s) => String(s).replace(/[^A-Za-z0-9_.-]/g, '_').slice(0, 120);

async function get({ pid, key }) {
  let h = null;
  try {
    const d = await dir(ROOT, safe(pid));
    const f = await d.getFileHandle(safe(key) + '.f32');
    h = await f.createSyncAccessHandle();
    const size = h.getSize();
    if (size < HEAD) return { hit: false };
    const head = new Uint32Array(4); h.read(head, { at: 0 });
    const frames = head[2];
    if (head[0] !== MAGIC || head[1] !== VERSION || head[3] !== 1 || size !== HEAD + frames * 8) return { hit: false };
    const l = new Float32Array(frames), r = new Float32Array(frames);
    h.read(l, { at: HEAD }); h.read(r, { at: HEAD + frames * 4 });
    return { hit: true, l, r };
  } catch { return { hit: false }; }
  finally { try { h && h.close(); } catch { /* */ } }
}

async function put({ pid, key, l, r }) {
  let h = null;
  try {
    const d = await dir(ROOT, safe(pid));
    const f = await d.getFileHandle(safe(key) + '.f32', { create: true });
    h = await f.createSyncAccessHandle();         // another tab writing the same entry holds the lock: this write is dropped
    h.truncate(0);
    h.write(new Uint32Array([MAGIC, VERSION, l.length, 0]), { at: 0 });
    h.write(l, { at: HEAD }); h.write(r, { at: HEAD + l.length * 4 });
    h.flush();
    h.write(new Uint32Array([1]), { at: 12 });    // complete
    h.flush();
    return { ok: true };
  } catch { return { ok: false }; }
  finally { try { h && h.close(); } catch { /* */ } }
}

async function sweep({ keep, capBytes, maxAgeMs }) {
  let removed = 0, bytes = 0;
  try {
    const root = await dir(ROOT);
    const keepName = safe(keep);
    const files = [];
    for await (const [name, entry] of root.entries()) {
      if (entry.kind !== 'directory' || name !== keepName) { await root.removeEntry(name, { recursive: true }); removed++; continue; }
      for await (const [fname, fe] of entry.entries()) {
        if (fe.kind !== 'file') continue;
        const info = await fe.getFile();
        files.push({ dir: entry, name: fname, size: info.size, t: info.lastModified });
      }
    }
    const now = Date.now();
    files.sort((a, b) => a.t - b.t);
    let total = files.reduce((s, f) => s + f.size, 0);
    for (const f of files) {
      if (total > capBytes || now - f.t > maxAgeMs) { try { await f.dir.removeEntry(f.name); total -= f.size; removed++; } catch { /* in use */ } }
    }
    bytes = total;
  } catch { /* no OPFS, or nothing there yet */ }
  return { removed, bytes };
}

self.onmessage = async (ev) => {
  const { id, op } = ev.data;
  const res = op === 'get' ? await get(ev.data) : op === 'put' ? await put(ev.data) : op === 'sweep' ? await sweep(ev.data) : {};
  const tr = res.l ? [res.l.buffer, res.r.buffer] : [];
  self.postMessage({ id, ...res }, tr);
};
