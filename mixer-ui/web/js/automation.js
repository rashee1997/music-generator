// automation.js - modular volume/pan automation envelopes (points per track).
// Points: {t, v}. Pure interpolation; audio.js schedules them as value curves.
export function createAutomation() {
  const map = new Map(); // name -> {vol: [], pan: []}
  const get = (name) => { if (!map.has(name)) map.set(name, { vol: [], pan: [] }); return map.get(name); };
  return {
    setPoint(name, param, t, v) {
      const a = get(name)[param]; a.push({ t, v }); a.sort((x, y) => x.t - y.t);
    },
    removeNear(name, param, t, eps = 0.25) {
      const a = get(name)[param]; const i = a.findIndex((p) => Math.abs(p.t - t) < eps); if (i >= 0) a.splice(i, 1);
    },
    points(name, param) { return [...(get(name)[param] || [])]; },
    valueAt(name, param, t, fallback = 0) {
      const a = get(name)[param]; if (!a.length) return fallback;
      if (t <= a[0].t) return a[0].v;
      for (let i = 1; i < a.length; i++) if (t <= a[i].t) {
        const p0 = a[i - 1], p1 = a[i]; const f = (t - p0.t) / Math.max(1e-6, p1.t - p0.t); return p0.v + f * (p1.v - p0.v);
      }
      return a[a.length - 1].v;
    },
    clear(name) { map.delete(name); },
  };
}
