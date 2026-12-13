// timecode.js - SMPTE timecode for the Film workspace, the same arithmetic as mixer-ui/api/film.py (a test runs both
// and compares them). Frame 0 is the picture's first frame; the film's start timecode is added by the caller.
// Drop-frame exists only at 29.97 and 59.94: it skips frame labels, never frames, so 29.97 DF stays on the clock.

export const isDropRate = (fps) => [30000 / 1001, 60000 / 1001].some((r) => Math.abs(fps - r) < 0.01);
export const nominalRate = (fps) => Math.max(1, Math.round(fps));
const p2 = (n) => String(n).padStart(2, '0');

export function framesToTc(frame, fps, drop = false) {
  const nom = nominalRate(fps), df = drop && isDropRate(fps);
  let f = Math.trunc(frame);
  if (df) {
    const d = 2 * Math.floor(nom / 30), per10 = nom * 600 - d * 9, per1 = nom * 60 - d;
    const tens = Math.floor(f / per10), rem = f - tens * per10;
    f += d * 9 * tens + (rem > d ? d * Math.floor((rem - d) / per1) : 0);
  }
  const hh = Math.floor(f / (nom * 3600)); let rest = f - hh * nom * 3600;
  const mm = Math.floor(rest / (nom * 60)); rest -= mm * nom * 60;
  const ss = Math.floor(rest / nom), ff = rest - ss * nom;
  return `${p2(hh % 24)}:${p2(mm)}:${p2(ss)}${df ? ';' : ':'}${p2(ff)}`;
}

export function tcToFrames(tc, fps, drop = null) {
  const s = String(tc).trim(), parts = s.replace(/;/g, ':').split(':');
  if (parts.length !== 4 || !parts.every((p) => /^\d+$/.test(p))) throw new Error(`timecode "${tc}" is not HH:MM:SS:FF`);
  const [hh, mm, ss, ff] = parts.map(Number), nom = nominalRate(fps);
  if (ff >= nom || ss >= 60 || mm >= 60) throw new Error(`timecode "${tc}" is out of range at ${nom} frames a second`);
  const df = (drop == null ? s.includes(';') : drop) && isDropRate(fps);
  let n = (hh * 3600 + mm * 60 + ss) * nom + ff;
  if (df) {
    const d = 2 * Math.floor(nom / 30), mins = hh * 60 + mm;
    if (ss === 0 && ff < d && mm % 10) throw new Error(`timecode "${tc}" is a label drop-frame skips (no frame carries it)`);
    n -= d * (mins - Math.floor(mins / 10));
  }
  return n;
}

// The frame on screen at picture time t (seconds): the last frame that has started. The epsilon keeps t = n/fps on n.
export const frameAt = (t, fps) => Math.max(0, Math.floor(t * fps + 1e-6));

// A timecode label for picture time t, counted from the film's start timecode ({start_frame, drop_frame} from
// /picture). `off` is the picture offset in seconds (picture time = timeline time - off).
export const tcAt = (t, fps, tc) => framesToTc(frameAt(t, fps) + (tc?.start_frame || 0), fps, !!tc?.drop_frame);
