# mixer-ui/perf - measuring the browser preview

- `mkstems.py <project> [secs]` writes synthetic stems named after the score's tracks (use on a COPY of a project that has no rendered stems).
- `proxy.js` fronts the mixer server (MODE=asis|fixed, PORT). It injects timing probes into `render-worker.js` and `preview-worklet.js`;
  `fixed` adds COEP/CORP to every non-HTML response (the candidate fix for the blocked render-ahead workers).
- `measure.js --base URL --project NAME [--rig LAYOUT] [--secs N] [--throttle K] [--sfzengine 1]` loads a project in headless Chromium, plays it and reports
  worklet block cost, telemetry gaps/delivery lag, long tasks/LoAF, frame drops, heap, message traffic, helper timings, a CPU profile.
- `load.js` records the stem load timeline. `vbap_bench.mjs` times layouts.js `vbap` per speaker count.
Run with NODE_PATH=$(npm root -g). Needs wasm built (`python scripts/setup_skill.py`).
