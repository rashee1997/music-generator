// warpmarkers.js - a recorded clip's warp markers as the page reads them (scripts/warp.py). A clip's kw.warp is
// {markers: [[file_s, beat], ...], source_bpm}: each marker pins a moment of the file (seconds from the clip's offset)
// to a beat of the clip (from its start); the render stretches the audio between them, keeping its pitch.
// source_bpm alone is musical mode: the clip follows the tempo map at that tempo. The page plays a warped clip at the
// file's own speed until a render.
export const MAX_MARKERS = 512;

// what the render will refuse (warp.problems), so the page says it before a save
export function problems(w, d) {
  if (w == null) return [];
  if (typeof w !== 'object' || Array.isArray(w)) return ['warp: an object {markers: [[file_s, beat], ...], source_bpm}'];
  const bad = Object.keys(w).filter((k) => !['markers', 'source_bpm'].includes(k));
  if (bad.length) return [`warp: unknown key(s) ${bad.join(', ')}; known: markers, source_bpm`];
  const out = [];
  if (w.source_bpm != null && !(w.source_bpm >= 20 && w.source_bpm <= 400)) out.push(`warp: source_bpm ${w.source_bpm} is outside 20..400`);
  const m = w.markers || [];
  if (!Array.isArray(m) || m.length > MAX_MARKERS) return [...out, `warp: markers is a list of at most ${MAX_MARKERS} [file_s, beat] pairs`];
  if (!m.length && !w.source_bpm) out.push('warp: give markers, source_bpm, or both');
  let lf = 0, lb = 0;
  m.forEach((p, i) => {
    const f = +p[0], b = +p[1];
    if (!Number.isFinite(f) || !Number.isFinite(b)) { out.push(`warp.markers[${i}]: [file_s, beat] numbers`); return; }
    if (f <= lf || b <= lb) { out.push(`warp.markers[${i}]: file_s and beat both rise (after [${lf}, ${lb}])`); return; }
    if (d != null && b > d + 1e-6) out.push(`warp.markers[${i}]: beat ${b} is past the clip's end (${d})`);
    lf = f; lb = b;
  });
  return out;
}

// seconds into the clip's audio at beat `rel` of the clip; secRel(b) is the score's seconds from the clip's start to b
export function fileSec(w, rel, secRel) {
  const mk = [[0, 0], ...((w && w.markers) || []).map((p) => [+p[0], +p[1]])];
  for (let i = 1; i < mk.length; i++) {
    if (rel <= mk[i][1]) { const [f0, b0] = mk[i - 1], [f1, b1] = mk[i]; return f0 + (f1 - f0) * (rel - b0) / (b1 - b0); }
  }
  const [fl, bl] = mk[mk.length - 1];
  return w && w.source_bpm ? fl + (rel - bl) * 60 / w.source_bpm : fl + (secRel(rel) - secRel(bl));
}

// the markers each half keeps when a warped clip is cut at `rel` beats into it, and where the right half starts
// reading the file (mirrors clip_layers._split_warped)
export function cut(w, rel, secRel) {
  const fCut = fileSec(w, rel, secRel), mk = (w.markers || []).map((p) => [+p[0], +p[1]]);
  const keep = (markers) => { const o = {}; if (markers.length) o.markers = markers; if (w.source_bpm) o.source_bpm = w.source_bpm; return Object.keys(o).length ? o : null; };
  return {
    fCut,
    left: keep(mk.filter((p) => p[1] < rel - 1e-6)),
    right: keep(mk.filter((p) => p[1] > rel + 1e-6 && p[0] > fCut).map(([f, b]) => [+(f - fCut).toFixed(5), +(b - rel).toFixed(5)])),
  };
}
