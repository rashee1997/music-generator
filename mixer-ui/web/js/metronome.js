// metronome.js - modular metronome + count-in. One oscillator click per beat;
// count-in adds 1-2 bars of clicks before playback starts.
export function createMetronome(audio) {
  let on = false, lastBeat = -1, countInBars = 0, countCb = null;
  const click = (accent) => {
    const c = audio.ctx; if (!c) return;
    const o = c.createOscillator(), g = c.createGain();
    o.frequency.value = accent ? 1568 : 1046; o.type = 'square';
    g.gain.setValueAtTime(accent ? 0.15 : 0.08, c.currentTime);
    g.gain.exponentialRampToValueAtTime(0.001, c.currentTime + 0.05);
    o.connect(g); const dest = (audio.master && audio.master.vol) || c.destination;
    g.connect(dest); o.start(); o.stop(c.currentTime + 0.06);
  };
  return {
    get on() { return on; },
    set on(v) { on = v; lastBeat = -1; },
    toggle() { on = !on; lastBeat = -1; return on; },
    setCountIn(n) { countInBars = Math.max(0, Math.min(4, n || 0)); },
    get countIn() { return countInBars; },
    // call each tick; returns true while in count-in (playback held)
    tick(beatFloat) {
      const b = Math.floor(beatFloat);
      if (countInBars > 0) {
        // count-in is handled by app.js: it delays audio.play by countInBars bars of clicks
        if (b !== lastBeat) { lastBeat = b; click(b % 1 === 0); }
        return true;
      }
      if (on && b !== lastBeat) { lastBeat = b; click(beatFloat % 1 === 0); }
      return false;
    },
    reset() { lastBeat = -1; },
  };
}
