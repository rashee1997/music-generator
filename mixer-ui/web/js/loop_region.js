// loop_region.js - modular loop region state (draw + hit-test helpers).
export function createLoopRegion() {
  let loop = null, on = false;
  return {
    set(a, b) { const lo = Math.min(a, b), hi = Math.max(a, b); loop = hi > lo ? { a: lo, b: hi } : { a: lo, b: lo + 0.1 }; },
    clear() { loop = null; on = false; },
    get loop() { return loop; },
    get on() { return on; },
    setOn(v) { on = !!v; },
    toggle() { on = !on; return on; },
    shouldWrap(t) { return on && loop && t >= loop.b - 0.02; },
  };
}
