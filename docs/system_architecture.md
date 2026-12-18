# Music-Generator DAW — System Architecture Spec

## 1. End-to-End System Diagram

```
+-----------------------------------------------------------------------------------+
| Browser UI (mixer-ui/web/ — Vanilla ES Modules + Three.js 0.160.0 + Web Audio)   |
|  app.js (st, audio, timeline, stage, editor, mixerView, fxPanel, designers)       |
|  audio.js (AudioEngine: Web Audio graph, 1-pole AudioWorklet, ConvolverNode, OLA) |
+---------+---------------------------------------+---------------------------------+
          | HTTP/JSON + WAV/MIDI (127.0.0.1:8765) | GET /api/project/<p>/stem/<t>.wav
          v                                       v
+-----------------------------------------------------------------------------------+
| Python API Server (mixer-ui/api/server.py — ThreadingHTTPServer, stdlib only)     |
|  session.py (read/resolve) | edits.py (preset/score writes) | jobs.py (async jobs)|
|  designer.py | fxpanel.py | rooms.py | ambience.py | sfxdesign.py | gatepanel.py  |
+---------+---------------------------------------+---------------------------------+
          | subprocess (pipeline.py)              | lazy import (ENGINE_LOCK)
          v                                       v
+-----------------------------------------------------------------------------------+
| Audio Engine & Quality Pipeline (scripts/)                                        |
|  Preset validation: presets.py -> preset_schema.py (num/unknown/check_value)       |
|              -> each engine's own schema (biome, instrument, sfx, environment...)  |
|  Stage 1-3: pipeline.py -> project_gate.py -> preflight_lint.py -> humanize_engine|
|  Stage 4-4b: render_natural.py (sfizz_render/sfz_py/SF2/synth) -> stem_cache.py   |
|              -> stem_gate.py (.cache/stems/<hash>.wav, .cache/gate/stem_qa.json)  |
|  Stage 5:    mix_engine/bus.py -> chains.py -> placement.py -> spatial_engine/hoa |
|              -> spatial_hrtf/ (binaural, room, decoder) -> mix_engine/mastering.py|
|  Stage 6-7:  quality_gate.py -> spatial_gate.py -> version_manager.py -> out/     |
+---------+---------------------------------------+---------------------------------+
          | PyO3/Maturin (Stage 0 wire; Stage 2-3 kernels/streaming)
          v
+-----------------------------------------------------------------------------------+
| Rust DSP Crate (scripts/rust_engine/ — musicgen_dsp_rs v0.1.0, cdylib + rlib)     |
|  pyo3 0.22 (abi3-py311) + rust-numpy 0.22 + rayon 1.10 + num-complex 0.4          |
|  (No fast-math; Stage 0: version(); planned: ola.rs, iir.rs, hoa.rs, stream.rs)   |
+-----------------------------------------------------------------------------------+
```

### Shared `scripts/` module ownership

User-facing commands and orchestration remain at `scripts/` (notably `pipeline.py`); reusable implementations are
grouped by responsibility. Existing flat imports remain supported by root-level compatibility aliases during this
migration, so current callers can move separately without duplicate implementations.

| Package | Responsibility |
|---|---|
| `scripts/music_analysis/` | `affect`, `auditory`, `expectation`, `realism_cinema` |
| `scripts/composition/` | `mpe`, `patterns`, `theory`, `roles`, `world`, `arrange`, `candidates`, `composer_brief`, `counterpoint`, `form`, `harmony_fit`, `idioms`, `motivic`, `music_critique`, `phrase`, `raga`, `section_feel`, `sketch`, `theory_tables`, `variation` |
| `scripts/media/` | `film_layout`, `film_sections` |
| `scripts/mixing/` | `dsp`, `family_dsp`, `live_fx`, `loudness`, `mix_context`, `part_profile`, `deep_merge`, `jit_compat`, `grid_engine`, `mix_diagnostics` |
| `scripts/quality/` | `features_report`, `humanize_report`, `channel_qa`, `chem_rows`, `cut_windows`, `ear_rows`, gate checks/reports/feedback/guard, `stem_cache`, `preset_schema`, `preset_probe`, `voice_gate`, `preflight_levels`, `ambience_reference`, `low_end_check`, `env_rows`, `gate_constants`, `gate_profiles`, `gate_tiers`, `scene_gate`, `scene_timeline`, `stem_gate` |
| `scripts/rendering/` | `articulation_map`, `bank_performance`, `env_parts`, `sf2_read`, `hybrid`, `clone_instrument` |
| `scripts/sounddesign/` | `airabs`, `mechanics`, `note_fx`, `texture`, `strike_response` |
| `scripts/timeline/` | `audio_clip`, `automation`, `clip_layers`, `comping`, `daw_automation`, `daw_session`, `daw_export`, `daw_import`, `freeze`, `modifiers`, `warp` |
| `scripts/workflow/` | `bwf`, `session_launcher`, `cli_util`, `resources` |

Keep the Rust/WASM SFZ implementation paths and the A6-A8 CLI contracts stable. Do not add a new package or
general-purpose utility layer without a concrete ownership need. Root compatibility aliases should be removed
only after callers and documentation have migrated, at least one release cycle has elapsed, and a separate change
explicitly ends the compatibility window. Path-sensitive libraries and user-facing CLI commands remain at the
root until they have their own tested migration.

---

## 2. Frontend (HTML/JS) Module & Playback Map

| File (`mixer-ui/web/`) | Responsibility | State Owned | Calls API / Audio |
|---|---|---|---|
| `index.html`, `style.css`, `config.js` | Shell DOM: transport bar (`#play`, `#stop`, `#tbpm`, `#tmeter`, `#tkey`, `#route`), `#stagewrap`, `#issues`, `#strip`, `#timelinewrap`, `#dock` (`editor`/`mixer`/`spectrum`/`fx`), `#logbox`, `#modal` | `window.MIXER_API` (`config.js`) | Loads `js/app.js` (`type="module"`) |
| `js/app.js` | Central controller, undo/redo (`past`/`future`), A/B toggle, `requestAnimationFrame(tick)` meters/playhead, `scrubTo()`, `togglePlay()` | `st` (`pid`, `S`, `lib`, `tel`, `edits`, `sceneEdits`, `mixEdits`, `masterChain`, `noteEdits`, `scoreMeta`, `removeTracks`, `ab`, `rigName`, `install`, `sidecars`) | `api.*`, `audio.play/pause/seek/stop/buildTrack/setLevel/rebuildAll` |
| `js/api.js` | Single HTTP/JSON/WAV client; base from `?api=` or `window.MIXER_API` or same-origin | `base` | `fetch()` to all `/api/*` routes |
| `js/audio.js` | `AudioEngine`: Web Audio live preview graph (stem WAVs or oscillator/noise note sketches, EQ, comp, `fx.js`, `OnePole` `AudioWorkletNode`, `PannerNode` HRTF / VBAP `rig.js`, multi-scene `ConvolverNode` room crossfades, `AnalyserNode` meters) | `ctx`, `chains`, `buffers`, `stemDb`, `sources`, `playing`, `pos0`, `t0`, `mode`, `route`, `noteOverride`, `clipOverride` | Fetches `t.stem.url` & `t.audio.url`; decodes via `ctx.decodeAudioData()` |
| `js/timeline.js`, `js/loop_region.js`, `js/markers.js`, `js/minimap.js` | Timeline canvas: `STRUCTURE`, `ROOM`, `SFX`, `FX` lanes, track rows (`M`/`S`), playhead scrub, loop region (`L.a`/`L.b`), region drag/trim (`laneTransform`) | Zoom/scroll, loop bounds, drag state | `cb.onSeek` -> `scrubTo()`, `setNotes()` |
| `js/strip.js`, `js/mixerview.js`, `js/spectrum.js` | Left inspector (`Notes`, `Level and place`: `gain_db`, `send`, `widen`, `spatial` az/el/dist, keyframes `0° 6.0m`, `Master`), dock `Mixer` strips, `Spectrum` FFT view | Slider/keyframe DOM bindings | `edit()`, `editKey()`, `audio.meter()`, `audio.spectrum()` |
| `js/stage.js`, `js/stagefs.js`, `js/motion.js`, `js/layouts.js`, `js/rig.js` | Three.js 3D stage + top-view fallback, fullscreen stage (`F`), `PchipInterpolator`-like path/scene blending (`pathOf`, `blendScene`, `sceneWeights`), VBAP speaker rig (`buildRig`, `lr4`) | `pathCache`, speaker rig specs | `editKey()`, `audio.setRig()`, `api.hollywoodSeating()` |
| `js/pianoroll.js`, `js/velocity.js`, `js/fxpanel.js`, `js/fx.js`, `js/micpanel.js`, `js/mess.js`, `js/fixes.js` | Dock `Editor` (piano roll + note audition), `FX` panel (stem FX preview + simulated mics), "Is it a mess?" conflict lights (`detect`, `propose`) | Editor selection, audition abort controllers | `audio.audition()`, `api.fx.*`, `api.preset.preview()` |
| `js/designer.js`, `js/roomdesigner.js`, `js/ambdesigner.js`, `js/sfxdesigner.js`, `js/vocaldesigner.js`, `js/composeview.js`, `js/presetsview.js`, `js/projectview.js`, `js/transfer.js`, `js/studio.js`, `js/wiring/exporter.js` | Full-screen designers (`Design`, `Room`, `Ambience`, `SFX`, `Vocal`), `Compose`, `Presets`, `Gate`/`Banks` modals, MIDI/audio upload, `Export` & version manager | Local designer drafts before Save | `api.design.*`, `api.room.*`, `api.ambience.*`, `api.sfx.*`, `api.compose.*`, `api.gate()`, `api.soundbanks()`, `api.versions()` |

**Playback & Audition Flow (`Play`, `Loop`, `Follow`, `Scrub`, `M`/`S`):**
- On `openProject(pid)`, `api.session(pid)` loads resolved tracks/notes/presets, then `audio.load()` builds the Web Audio master/room/track graph, and `audio.loadAll()` fetches & decodes `GET /api/project/<p>/stem/<track>.wav` in batches of 4 into `AudioBuffer`s (`audio.buffers`).
- `Play` (`togglePlay()` -> `audio.play(pos0)`): creates `AudioBufferSourceNode`s for unedited stems/audio clips, schedules `setValueCurveAtTime` (`50 Hz`) on `AudioWorkletNode('one-pole')` / `PannerNode` / `ConvolverNode` room gains, and runs a 60 ms `setInterval` (`scheduleNotes()`) for edited/unrendered note-sketch tracks.
- `Scrub` (`scrubTo(t, {scrub})`): paused -> `audio.seek(t)` + `holdMotion(t)` + `setRoomWeights(t)` (20 ms linear ramp); playing -> throttled seek every `SCRUB_MS = 120`.
- `Loop` (`timeline.js:750`): polls playhead against `L.a`/`L.b` and fires `cb.onSeek(L.a)`.
- `M`/`S`: updates `t._mute`/`t._solo` and calls `audio.refreshMutes()` -> `c.mute.gain.setTargetAtTime(..., 0.01)` client-side (zero server round-trip).

---

## 3. Python API Route Inventory

Entry point: `mixer-ui/api/server.py` (`ThreadingHTTPServer` on `127.0.0.1:8765`, loopback-only CORS `Access-Control-Allow-Origin`).

| Method + Path | Python Handler | Input / Output | Latency / Job Type |
|---|---|---|---|
| `GET /<file>` | `Handler._file` | Static files from `mixer-ui/web/` (`ETag` + `304`) | Sync / Fast |
| `GET /api/projects`, `GET /api/startup`, `POST /api/open`, `POST /api/project/<p>/forget`, `POST /api/projects/new` | `projects.*`, `transfer.new_project` | JSON project list, recent state, or scaffolded project | Sync / Fast (scaffold runs `setup_project.py`) |
| `GET /api/project/<p>[?score=]` | `session.session` | Full UI session JSON (tracks, notes in sec & beats, resolved presets, space/scenes, mix) | Sync / Medium (imports engine under `ENGINE_LOCK`) |
| `GET /api/project/<p>/stem/<track>.wav` | `Handler._file` | Stage-4 dry stem WAV (`stems/<track>.wav`, `ETag` cached) | Sync / File stream |
| `GET /api/project/<p>/component/<file>` | `Handler._file` | Stage-4 ambience/SFX component WAV (`stems/components/<file>`, `ETag` cached) | Sync / File stream |
| `GET /api/project/<p>/custom/<file>` | `Handler._file` | Uploaded audio clip (`stems/custom/<file>`) | Sync / File stream |
| `POST /api/project/<p>/upload?name=&role=&start=&source=&licence=` | `uploads.add_recording` | Raw audio body -> JSON `{ok, ...}` | Sync / Disk write |
| `GET,POST /api/project/<p>/telemetry` | `Handler._file` / `jobs.compute_telemetry` | `stems/telemetry.json` (`stem_telemetry.py`) | Sync / Medium |
| `POST /api/project/<p>/save` | `edits.save` | `{edits, sceneEdits, mixEdits, masterChain, noteEdits, scoreMeta, removeTracks, dry_run}` -> writes presets & score | Sync / Fast |
| `POST /api/project/<p>/render` | `jobs.start_render` | `{score, draft, targets}` -> `202` `{id, state:'running'}` (spawns `pipeline.py` + `stem_telemetry.py`) | **Async Job** (`JOBS[id]`) |
| `GET /api/jobs/<id>` | `jobs.JOBS.get` | `{id, state, returncode, log[-400:]}` (polled by UI) | Sync / Fast |
| `GET /api/fx-library`, `GET /api/layouts` | `session._fx_library`, `layouts.list_layouts` | Shipped `effects.json` plus processor plugins as `plugin:<id>`, FX chains, loudspeaker layouts | Sync / Fast |
| `GET /api/plugins`, `GET /api/plugins/<id>/file/<name>`, `POST /api/project/<p>/plugins/<id>/analyze` | `plugins.listing`, `plugins.file_path`, `plugins.analyze` | Installed MGP plugins, a plugin's own files, an analyzer's JSON report on `out/*.wav` | Sync / Fast to Medium |
| `GET /api/project/<p>/gate`, `.../hollywood-seating`, `.../soundbanks`, `POST .../soundbanks/assign` | `gatepanel.*` | `ci_report.json` + `rca.*`, seating template, SFZ/hybrid catalog & score assignment | Sync / Fast |
| `GET,POST /api/project/<p>/versions`, `POST .../versions/tag\|rollback`, `GET .../versions/audio?file=` | `jobs.*`, `Handler._file` | `out/versions.json` management + mastered WAV stream | Sync / Fast |
| `POST /api/project/<p>/dawproject`, `POST .../sidecar` | `jobs.export_dawproject`, `jobs.save_sidecar` | Runs `daw_export.py` or saves UI sidecar JSON | Sync / Subprocess |
| `GET,POST /api/project/<p>/design/{catalog,rooms,start,check,audition,save}` | `designer.*` | Instrument/hybrid builder; `audition` returns WAV + `X-Expressive` header | Sync / Medium (renders short phrase) |
| `GET,POST /api/project/<p>/fx/{chains,check,preview,save,mics,mics-preview,mics-save}` | `fxpanel.*` | Stem FX chain & simulated mic-array editor; `preview` returns processed stem WAV | Sync / Medium |
| `GET,POST /api/project/<p>/room/{catalog,start,analyze,audition,stage-preview,save}` | `rooms.*` | 3D space/scene builder; Eyring/image-tap analysis & IR/stem WAV audition | Sync / Medium |
| `GET,POST /api/project/<p>/ambience/{catalog,start,check,render,save,upload,sound,part/...}` | `ambience.*` | Ambience/biome designer; renders parts to WAVs | Sync / Medium |
| `GET,POST /api/project/<p>/sfx/{catalog,render,place,upload}` | `sfxdesign.*` | One-hit SFX designer; `render` returns WAV + `X-Sfx` header | Sync / Medium |
| `GET,POST /api/project/<p>/compose/{suggest,save-suggestions,idioms,generate,audition,insert,notes-plan}` | `compose_tools.*` | Palette/meter suggestions, phrase/notes-plan editing, WAV audition | Sync / Fast–Medium |
| `GET,POST /api/project/<p>/presets`, `.../preset`, `.../preset/{check,save,preview}` | `presetlib.*` | Merged preset read/validate/save + WAV preview (`X-Expressive`) | Sync / Fast–Medium |
| `GET,POST /api/project/<p>/spatial`, `.../docs`, `.../doc` | `projectdocs.*` | `output_targets`, `immersive` block, direction/performance/metadata docs | Sync / Fast |
| `POST /api/project/<p>/midi/inspect\|apply`, `GET .../export/{files,midi,stems.zip,file}` | `transfer.*` | MIDI import/export, stems zip, `out/`/`midi/`/`stems/`/`reports/` file download | Sync / Fast–Medium |

---

## 4. Audio Engine & Data Pipeline

1. **Stage 1–1b (`pipeline.py:stage1_ingest` + `project_gate.py`)**: Reads `<project>/scores/<score>.json`, resolves `presets/` (`instruments/`, `hybrids/`, `spaces/`, `mix/`, `fx/`, `gate/`), validates `composer_brief.json`, `direction/*.json`, `emotion_arc.json`, `STATUS.md` `fx_plan`, and SFZ library availability.
2. **Stage 2–3 (`preflight_lint.py` + `humanize_engine`)**: Checks note ranges, tension plan (`notes_plan.py`), cognitive/expressive laws, and orchestral voice-leading (`orch_rows.py`); applies role-based KTH timing/velocity humanization and builds the tempo map.
3. **Stage 4–4b (`render_natural.py` + `stem_cache.py` + `stem_gate.py`) — FAST TODAY**:
   - Dispatches each track by backend: SFZ (`sfizz_render.exe --use-eot` or `sfz_py.py`), SF2 (`FluidSynth`), physical models (`instrument_engine/`), or `hybrid:` (layered `sfz`/`sf2`/`model`).
   - **Cache boundary (`stem_cache.py`)**: Dry stems are cached at `.cache/stems/<blake2b>.wav` keyed **only** on track notes, tempo map, non-mix presets (`MIX_KEYS` excluded), renderer hash, and SoundFont. Stage-5 mix/spatial edits never invalidate dry stems. Stage-4b (`stem_gate.py`) caches QA rows at `.cache/gate/stem_qa.json`.
   - Writes `stems/<track>.wav` + `stems/stems.json` (plus `stems/components/` for ambience/SFX).
4. **Stage 5 (`mix_engine/bus.py` -> `spatial_engine/hoa.py` -> `spatial_hrtf/` -> `mastering.py`) — SLOW TODAY**:
   - No `mix_cache` exists; every Stage-5 run processes all stems from scratch.
   - `mix_stems()`: adaptive role gain staging, `recorded_wet` envelope tail-gating, `treatment.py` family/stem laws, `chains.py` EQ/comp/FX (`fx_engine`), and `lead_carve`.
   - **Bottleneck (`hoa_bus`)**: `HoaBus` encodes all stems + early reflection taps into **36-channel 5th-order Ambisonics (ACN/SN3D)**, evaluates `trajectory.path` (PCHIP/sway), crossfades multi-scene Eyring late rooms (`room.py`), and decodes via `spatial_hrtf/decoder.py` / `binaural.py` (`fabian` HRTF + `bass_head.py` LR4 crossover) / `spatial_engine/render.py` (`7.1.4` VBAP + `decorrelate.py`). On 3-minute 10-stem cues, pure Python/NumPy 36-ch array allocation and OLA/convolver loops take 7–12+ minutes.
   - `mastering.py`: high-pass (`24 Hz`), `theatrical` tone curve, glue comp, `pyloudnorm` loudness normalization, and brickwall true-peak limiter (`-1.5` dBTP stereo / `-3.0` dBTP multichannel).
5. **Stage 6–7 (`quality_gate.py` + `spatial_gate.py` + `version_manager.py`)**: Certifies audio against `<project>/presets/gate/<profile>.json`, writes `reports/ci_report.json`, `out/<project>_vNN.wav`, `out/<project>.wav`, `out/versions.json`, and sidecar tags.

---

## 5. Rust Offline Engine Seam

Located at `scripts/rust_engine/` (`Cargo.toml`, `pyproject.toml`, `src/lib.rs`, `tests/version.rs`):
- **Current snapshot (Stage 0)**: Crate `musicgen_dsp_rs` (`0.1.0`, `cdylib` + `rlib`) built with `pyo3 0.22` (`abi3-py311`), `numpy 0.22`, `rayon 1.10`, `num-complex 0.4` (`opt-level = 3`, `lto = true`, `codegen-units = 1`, **no fast-math**). Currently exposes only `version()`; `scripts/` Python modules do not yet call it in production.
- **Planned seam (`lib.rs` doc)**:
  - **Python owns**: All decisions, preset loading/merging, gate thresholds (`quality_gate.py`, `spatial_gate.py`), deterministic RNG seeds, filter coefficient design, MagLS decoder tables, `pyloudnorm`, and mastering orchestration.
  - **Rust owns**: Pure arithmetic DSP kernels (Stage 2: `ola.rs`, `iir.rs`, `hoa.rs`, `stats.rs`) and chunked streaming `hoa_bus` (Stage 3: `stream.rs` + `realfft = "3"`), maintaining bit-identical / deterministic accumulation order (matching `binaural_jit.py`'s `MUSICGEN_NO_JIT=1` parity pattern).
- **Plugins (MGP)** (`scripts/plugin_host.py`, `plugins/`): a manifest plus Python and/or a WebAssembly module with six exports and no imports. The render runs a processor as an `fx_engine` effect (`plugin:<id>`, Python, or the WebAssembly through optional `wasmtime`); the page runs the same WebAssembly in `mixer-ui/web/js/plugin-worklet.js`, loaded by `plugins.js` before `AudioEngine` builds its graph and registered into `fx.js` with `registerEffect`. See [PLUGINS.md](PLUGINS.md).
- **Shared spatial core** (`scripts/rust_engine/spatial_core`, no dependencies): SH rotation, partitioned convolution, decorrelation, field dynamics, near-field DVF, HRTF interpolation and power-map analysis. `musicgen_dsp_rs` binds it in `src/spatial.rs`; the browser preview compiles the same crate to `wasm32` for its headphone monitor (an order-3 field decoded with the piece's own MagLS filters). See [SPATIAL-CORE.md](SPATIAL-CORE.md). The engine uses it for AmbiX rotation, cascade decorrelation, whole-field dynamics and direct-path HRTF objects, and `scripts/spatial_map.py` uses its power map to compare where a source was placed with where it is heard; each kernel has a numpy fallback behind `spatial_hrtf/_rust_ops.py`.

---

## 6. WASM `AudioWorklet` Preview Hook Points

**Exact JS Hook Points:**
- `mixer-ui/web/js/audio.js`:
  - `AudioEngine._load()` (`audio.js:174-179`): Currently registers inline `ONE_POLE` `AudioWorkletProcessor` via `Blob` URL. Hook point to register a `wasm32` (`extern "C"`) `AudioWorkletProcessor` (e.g. `musicgen-preview-worklet`) alongside or replacing the JS `BiquadFilterNode` + `ConvolverNode` + `PannerNode` chain.
  - `AudioEngine.loadStems()` (`audio.js:200-215`): Already fetches raw WAVs from `GET /api/project/<p>/stem/<track>.wav` and decodes to `Float32Array` PCM (`AudioBuffer`).
  - `AudioEngine.play()` / `seek()` / `refreshMutes()` / `setLevel()` / `scheduleMotion()` / `scheduleRooms()`: Already compute and push per-track `gain_db`, `mute`/`solo`, `azimuth`/`elevation`/`distance` curves (`50 Hz`), and `sceneWeights(sc, t)` — can post these parameter frames directly via `workletNode.port.postMessage(...)` for instant client-side `M`/`S`, scrub, and `Left/Right/Distance` preview.

**Python Feed & Concrete Gaps:**
- **Already served**: `GET /api/project/<p>` returns full track metadata, `spatial`, `motion` keyframes, `space.scenes`, and `mix` parameters; `GET /api/project/<p>/stem/<track>.wav` serves stage-4 dry stems with `ETag` caching.
- **Concrete gaps / blockers for WASM `AudioWorklet` preview**:
  1. **Missing `COOP`/`COEP` headers in `server.py`**: `Handler._send` / `_file` (`server.py:129-174`) does not set `Cross-Origin-Opener-Policy: same-origin` or `Cross-Origin-Embedder-Policy: require-corp`, which blocks `SharedArrayBuffer` ring-buffers if needed for zero-copy WASM streaming (and note `index.html:11` loads Three.js from `unpkg.com` without `crossorigin`, which `COEP` would block unless vendored locally).
  2. **Sample-rate mismatch**: `stems/<track>.wav` are rendered at the project/engine rate (e.g. `44100` or `48000` Hz) while `AudioContext` uses the OS hardware rate; `decodeAudioData()` resamples on load, whereas raw WAV bytes fed directly to WASM would require a resampler or matching `AudioContext({sampleRate})`.
  3. **No `stems/` auto-generation route for unrendered tracks**: If a project has no `stems/<track>.wav` yet, `audio.js` falls back to oscillator/noise sketches (`voice()`). There is no lightweight "render dry stems only (skip Stage 5)" endpoint — `POST /api/project/<p>/render` runs full `pipeline.py`.
  4. **Binary WASM serving**: `server.py` `mimetypes.guess_type()` serves `.wasm`, which on some Windows Python registries maps to `application/octet-stream` instead of `application/wasm` (required by `WebAssembly.instantiateStreaming`), so `Handler._file` (`server.py:152-154`) would need an explicit `.wasm` -> `application/wasm` override.
