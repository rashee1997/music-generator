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
