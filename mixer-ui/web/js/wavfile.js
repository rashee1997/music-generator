// wavfile.js - save what a designer just played as a WAV file (24-bit PCM, the audition's own rate and channels).
// Every designer page uses it for its Export WAV button, so a take can go to another DAW, a sampler or a game.

export function wavBytes(buf) {
  const n = buf.length, ch = Math.max(1, Math.min(2, buf.numberOfChannels)), sr = buf.sampleRate, bps = 3;
  const data = new DataView(new ArrayBuffer(44 + n * ch * bps));
  const str = (o, t) => [...t].forEach((c, i) => data.setUint8(o + i, c.charCodeAt(0)));
  str(0, 'RIFF'); data.setUint32(4, 36 + n * ch * bps, true); str(8, 'WAVEfmt '); data.setUint32(16, 16, true); data.setUint16(20, 1, true);
  data.setUint16(22, ch, true); data.setUint32(24, sr, true); data.setUint32(28, sr * ch * bps, true); data.setUint16(32, ch * bps, true);
  data.setUint16(34, 24, true); str(36, 'data'); data.setUint32(40, n * ch * bps, true);
  const C = [...Array(ch)].map((_, c) => buf.getChannelData(c));
  for (let i = 0, o = 44; i < n; i++) {
    for (let c = 0; c < ch; c++, o += 3) {
      const v = Math.round(Math.max(-1, Math.min(1, C[c][i])) * 8388607);
      data.setUint8(o, v & 255); data.setUint8(o + 1, (v >> 8) & 255); data.setUint8(o + 2, (v >> 16) & 255);
    }
  }
  return data.buffer;
}

export function safeName(s, fallback = 'sound') {
  return (String(s || '').replace(/[^a-z0-9_-]+/gi, '_').replace(/^_+|_+$/g, '') || fallback);
}

// Download an AudioBuffer as <name>.wav.
export function downloadWav(buf, name) {
  if (!buf) return;
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([wavBytes(buf)], { type: 'audio/wav' }));
  a.download = `${safeName(name)}.wav`;
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 4000);
}

// Several files in one .zip (stored, not compressed: WAV barely compresses), for a set of samples.
const CRC = (() => { const t = new Uint32Array(256); for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; } return t; })();
function crc32(u8) { let c = 0xffffffff; for (let i = 0; i < u8.length; i++) c = CRC[(c ^ u8[i]) & 255] ^ (c >>> 8); return (c ^ 0xffffffff) >>> 0; }

export function downloadZip(files, name) {          // files: [{name, data: ArrayBuffer}]
  const enc = new TextEncoder(), parts = [], dir = [];
  let off = 0;
  for (const f of files) {
    const nm = enc.encode(f.name), data = new Uint8Array(f.data), crc = crc32(data);
    const loc = new DataView(new ArrayBuffer(30));
    loc.setUint32(0, 0x04034b50, true); loc.setUint16(4, 20, true); loc.setUint32(14, crc, true);
    loc.setUint32(18, data.length, true); loc.setUint32(22, data.length, true); loc.setUint16(26, nm.length, true);
    parts.push(loc.buffer, nm, data);
    const cen = new DataView(new ArrayBuffer(46));
    cen.setUint32(0, 0x02014b50, true); cen.setUint16(4, 20, true); cen.setUint16(6, 20, true); cen.setUint32(16, crc, true);
    cen.setUint32(20, data.length, true); cen.setUint32(24, data.length, true); cen.setUint16(28, nm.length, true); cen.setUint32(42, off, true);
    dir.push(cen.buffer, nm);
    off += 30 + nm.length + data.length;
  }
  const size = dir.reduce((s, x) => s + x.byteLength, 0), end = new DataView(new ArrayBuffer(22));
  end.setUint32(0, 0x06054b50, true); end.setUint16(8, files.length, true); end.setUint16(10, files.length, true);
  end.setUint32(12, size, true); end.setUint32(16, off, true);
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([...parts, ...dir, end.buffer], { type: 'application/zip' }));
  a.download = `${safeName(name)}.zip`;
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 4000);
}
