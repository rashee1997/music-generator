// markers.js - modular user markers. Score markers come from the grid; user ones live here.
export function createMarkerStore() {
  const list = [];
  return {
    add(t, name) { const m = { t: Math.max(0, t), name: name || `mark ${list.length + 1}` }; list.push(m); list.sort((a, b) => a.t - b.t); return m; },
    removeAt(t, eps = 0.3) { const i = list.findIndex((m) => Math.abs(m.t - t) < eps); if (i >= 0) return list.splice(i, 1)[0]; return null; },
    all() { return [...list]; },
    clear() { list.length = 0; },
    get length() { return list.length; },
  };
}
