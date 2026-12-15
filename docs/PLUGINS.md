# Plugins: the MGP format

A plugin adds an effect, an analysis or a panel to the engine without editing the engine. One folder holds a manifest
and the plugin's code; the render runs it from Python, the mixer page runs its WebAssembly build live in the preview,
and both read the same parameters from the same manifest.

MGP ("music-generator plugin") is this project's own format. Its shape borrows ideas that work elsewhere: a
declarative descriptor that a host reads before it loads any code (as Web Audio Modules 2.0 does), a small fixed
lifecycle of init, set parameter, process and reset, with the host owning the audio buffers (as CLAP does), and a
WebAssembly module with no imports, so the same binary runs in a browser worklet and in a native host (the idea behind
WebCLAP). No code, header or binary from those projects is used.

| | |
|---|---|
| Host | `scripts/plugin_host.py` (render, command line), `mixer-ui/api/plugins.py` (API), `mixer-ui/web/js/plugins.js` and `plugin-worklet.js` (page) |
| Format version | `format_version: 1` |
| WASM ABI | 1 |
| Examples | `plugins/tilt/` (a processor: Rust → WebAssembly, with a Python twin), `plugins/meter/` (an analyzer with a panel); the shipped pack is listed under [The shipped plugins](#the-shipped-plugins) |
| Manager | the mixer's **Plugins** tab (`mixer-ui/web/js/pluginmgr.js`), the `plugin.*` commands, `plugin_host.py on/off/folders` |

**A plugin is code that runs with your permissions.** Nothing in the project downloads, installs or uploads a plugin,
and the API has no route that writes one. Put a plugin in place by hand, or add the folder it is in with the plugin
manager (nothing is copied), and only one whose source you trust. A plugin in an added folder starts turned off; the
page asks before it turns one on or adds a folder, whoever asked for it (a click, a panel or the co-pilot).

## Where plugins are found

In this order, the first folder that has a given id wins:

1. every folder in `MUSICGEN_PLUGIN_PATH` (separated like `PATH`);
2. every folder added in the plugin manager: a folder of plugin folders, or one plugin's own folder;
3. `plugins/` of each open project (the most recently added project first);
4. `plugins/` of this repository.

A plugin's folder is named by its id: `plugins/<id>/plugin.json`.

## The plugin manager

The mixer's **Plugins** tab (in the bottom panel, beside Render) lists every plugin found: its name, version, kind, how
it runs (live in the preview, render only, a report, a page), where it came from and its problems. Each row has:

- a switch that turns the plugin **on or off**. A plugin that is off is still listed, but it is not an effect (a chain
  that names it is reported as using an unknown effect), it runs no report, its files are not served and its panel does
  not open; the preview passes it dry from the next graph on. Shipped, project and `MUSICGEN_PLUGIN_PATH` plugins start
  on; a plugin from an added folder starts off;
- **Settings**: the description, id, vendor, licence, folder, latency, the corrective law it stands for and every
  parameter with its range, default and meaning;
- **Open panel** and **Analyze** where the plugin has them.

**Add folder** takes an absolute path: one plugin's folder, or a folder that holds plugin folders. It is read where it
is, and **Remove** takes it off the search path without touching the disk. **Rescan** reads every folder again.

The switches and the added folders live in a small state file: `MUSICGEN_PLUGIN_STATE`, by default
`~/.config/music-generator/plugins.json`. The same actions are commands, so a panel or the co-pilot can drive them:
`plugin.manager` (open the tab), `plugin.list`, `plugin.info`, `plugin.enable` (asks the person first when it turns a
plugin on), `plugin.folders`, `plugin.add_folder` (asks first), `plugin.remove_folder`, `plugin.rescan`, `plugin.files`
(the renders an analyzer can read, with their version and kind, and the stems), `plugin.analyze` and `plugin.panel`.

## The manifest: `plugin.json`

```json
{
  "format": "mgp",
  "format_version": 1,
  "id": "tilt",
  "name": "Tilt",
  "version": "1.0.0",
  "vendor": "music-generator",
  "licence": "AGPL-3.0-or-later",
  "kind": "processor",
  "description": "Tips the spectrum about a pivot.",
  "params": [
    {"id": "tilt_db", "name": "Tilt", "type": "float", "default": 0.0, "min": -12.0, "max": 12.0, "unit": "dB",
     "text": "positive brightens, negative darkens"}
  ],
  "python": "plugin.py",
  "wasm": "plugin.wasm",
  "panel": "panel.html"
}
```

| Key | Required | Meaning |
|---|---|---|
| `format`, `format_version` | yes | `"mgp"` and `1` |
| `id` | yes | lowercase letters, digits, `_` and `-`, 2 to 48 characters, starting with a letter; the folder's name |
| `name`, `version`, `licence`, `description` | yes | shown on the page; `licence` is an SPDX expression |
| `vendor` | no | who made it |
| `kind` | yes | `processor` (audio in, the same channels out), `analyzer` (audio in, a JSON report out) or `panel` (a page only, no code) |
| `params` | no | the parameters, in order (see below). The order is the WASM parameter index |
| `python` | one of `python`/`wasm` | a Python file in the folder; an analyzer needs it |
| `wasm` | one of `python`/`wasm` | the WebAssembly file in the folder, built or shipped |
| `panel` | no (yes for kind `panel`) | an HTML page in the folder that the mixer opens in a frame |
| `channels` | no | informational: a processor must work on any channel count it accepts in `mgp_init` |
| `latency_samples` | no | a processor's delay in samples (see [Latency](#latency)); 0 when left out |
| `input` | no | an analyzer only: `mix` (the default; one WAV) or `stems` (the project's `stems/*.wav`, as `{name: audio}`) |
| `corrective_law` | no | a processor only: `brightness`, `saturation` or `attack`, when the plugin is that corrective law for the part it is on (see [Corrective laws](#corrective-laws)) |
| `changelog` | no | `[{"version": "1.1.0", "text": "what changed"}]`, newest first; the plugin manager's Updates list shows the entries newer than the version you last accepted (see [Updates](#updates)) |

### Parameters

| Key | Meaning |
|---|---|
| `id` | lowercase letters, digits and `_`. Not one of fx_engine's common keys: `mix`, `start_s`, `end_s`, `edge_ms`, `seed`, `automate`, `steps`, `type` |
| `name`, `text` | a label, and a sentence on what it does |
| `type` | `float`, `int`, `bool` or `choice` |
| `default` | required; inside the range or one of the choices |
| `min`, `max` | for `float` and `int` |
| `unit` | for `float` and `int`, shown beside the value |
| `choices` | for `choice`: a list of text |
| `automatable` | `true` on a `float` or `int` parameter that may move while the plugin plays (see [Automation](#automation)) |

A WebAssembly build receives every parameter as an f32: a number as itself, a `bool` as 0 or 1, a `choice` as the index
of the chosen text.

`python scripts/plugin_host.py check` lists every problem of every installed manifest. A plugin with problems is listed
(so you can see why) but never loaded.

## Python entry points

```python
def process(x, sr, params):      # processor: x is (frames, channels) float32, a copy; return the same shape
    ...
def analyze(x, sr, params):      # analyzer: return a dict that json.dumps can write
    ...
```

`params` holds every parameter by id, the given value over the default. A result of another shape, or with a NaN or an
infinity, is refused with the plugin's name. The file is imported once per process and may import numpy and scipy.
An analyzer with `"input": "stems"` gets `x` as `{stem name: (frames, channels) float32}`, all at one sample rate.

### Automation

A parameter marked `"automatable": true` can move inside a chain's `automate` block and on a score lane `fx.<i>.<param>`,
exactly as a built-in effect's can; any other parameter is refused there, by name. The move is sample accurate where
the plugin can be:

```python
def process_automated(x, sr, params, curves):   # optional: curves is {param id: (frames,) float64}, already clipped
    ...                                          # to the parameter's range; params holds the rest
```

A Python twin with `process_automated` gets the curves whole. A WebAssembly build gets `mgp_set_param` every 64 samples
(`plugin_host.AUTO_BLOCK`). A plugin with neither is cut into slices and crossfaded, like a built-in effect. The four
shipped automatable plugins (`auto_filter`, `auto_pan`, `rhythm_gate`, `transient_shaper`) are written that way.

A real VST3 in an `external` entry moves too: `"automate_params": {"Cutoff": {"from": 200, "to": 4000}}` (or
`[[fraction of the stem, value], ...]`, in the plugin's own units) runs the stem through it in 256-sample blocks with
Pedalboard's `reset=False`, so the plugin keeps its state between blocks and each block starts with its parameters set.

### Latency

A processor that looks ahead (an STFT, a look-ahead limiter) declares `latency_samples`. Its Python twin returns output
already lined up with its input; the host lines up a WebAssembly-only plugin's output the same way in the render. The
page cannot look ahead, so the preview plays such a plugin `latency_samples` late. A parity test compares the page and
the render shifted by the latency (`plugins/spectral` declares 1024).

### Corrective laws

AGENTS.md allows one corrective law per part: one brightness law, one saturation law, one attack law. A processor that
is one of them says so with `corrective_law`. In `scripts/treatment.py`, such a plugin in a part's chain takes the
place of the stem-wide stand-in of that law (the stage reads `off`, with the plugin named as the reason), and
`treatment.law_conflicts` names every clash: two plugins for one law, a brightness plugin beside a `velocity_timbre`
block or a family brightness law, a saturation plugin on a family that saturates, an attack plugin beside a
`velocity_attack` law. `scripts/preflight_lint.py` fails the part's fx row on any of them.

## The WebAssembly ABI, version 1

The module imports nothing. It exports its memory and six functions:

| Export | Signature | Meaning |
|---|---|---|
| `memory` | memory | the linear memory |
| `mgp_abi_version` | `() -> i32` | `1` |
| `mgp_init` | `(sample_rate: f32, max_block: i32, channels: i32) -> i32` | prepare for blocks of at most `max_block` frames of `channels` channels; 0 on success, anything else refuses |
| `mgp_buffer` | `() -> i32` | the address of the audio buffer: `channels × max_block` f32, planar (channel `c`, frame `i` at `c × max_block + i`) |
| `mgp_set_param` | `(index: i32, value: f32)` | set parameter `index` (manifest order) |
| `mgp_process` | `(frames: i32) -> i32` | process `frames` (≤ `max_block`) frames of the buffer in place; 0 on success |
| `mgp_reset` | `()` | clear the plugin's state (a seek, a new render) |

The host calls `mgp_init` once, then every parameter, then for each block: write the input into the buffer, call
`mgp_process`, read the output from the buffer. The host reads `mgp_buffer` again after every call, so a plugin may
grow its memory. The page uses `max_block = 128` and 2 channels; the render uses 1024 and the stem's channels.

The page instantiates the module inside the audio worklet; a module that traps, refuses `mgp_init` or reports the wrong
ABI passes its input through and says why once in the console. The render runs a WebAssembly-only plugin through the
optional `wasmtime` package (`pip install wasmtime`); without it, the render says so and names the plugin. Shipping a
Python twin, as `plugins/tilt` does, keeps the render free of that dependency.

### Building one from Rust

`plugins/tilt/` is a complete example: a `cdylib` crate with its own `[workspace]`, no dependencies, and static
buffers, so the module stays small and needs no allocator. `python scripts/plugin_host.py build [id]` builds every
plugin with a `Cargo.toml` for `wasm32-unknown-unknown` and copies the result to the name in `"wasm"`;
`python scripts/setup_skill.py` runs it for you. Built `.wasm` files are not committed.

## Where a plugin shows up

| Kind | Render | Mixer page |
|---|---|---|
| processor | a chain entry `{"type": "plugin:<id>", <params>, "mix", "start_s", "end_s", "edge_ms"}` in any `fx` chain; checked like a built-in effect (`fx_engine.spec`) | in the effect library with the other effects; **live** in the preview when it has a WebAssembly build, otherwise **engine only** (passed dry, applied by the render) |
| analyzer | `python scripts/plugin_host.py run <id> file.wav` | Plugins tab or Project → Plugins → **Analyze** (the newest WAV in `out/`, or the stems for `"input": "stems"`), or the `plugin.analyze` command |
| panel (any plugin with a `panel`, and kind `panel`) | – | Plugins tab or Project → Plugins → **Open panel**, or the `plugin.panel` command |

A panel is an ordinary HTML page served from the plugin's folder (`GET /api/plugins/<id>/file/<name>`; `.html`, `.js`,
`.css`, `.json`, `.svg`, `.png` and `.wasm` only). It drives the mixer through the control API's frame door:

```js
window.parent.postMessage({ type: 'mixer.run', id: 'req-1', name: 'plugin.analyze', args: { id: 'meter' } }, '*');
// answer: { type: 'mixer.result', id: 'req-1', ok: true, result } or { ok: false, error }
```

Every command the page offers is open to it (`ui.commands` lists them); `plugins/meter/panel.html` measures the newest
render and starts and stops the transport.

## API

| Route | Meaning |
|---|---|
| `GET /api/plugins` | `{format, format_version, wasm_abi, plugins: [{id, name, version, vendor, licence, kind, description, params, python, wasm, wasm_file, panel, problems, enabled, source, folder, input, corrective_law, latency_samples}], folders: [{path, exists, plugins}], state_file}` |
| `GET /api/plugins/<id>/file/<name>` | one file of the plugin's folder (types above); refused while the plugin is off |
| `POST /api/plugins/<id>/enable` | `{on: true \| false}` → the listing |
| `POST /api/plugins/folders` | `{add: "/abs/path"}` or `{remove: "/abs/path"}` → the listing |
| `POST /api/plugins/rescan` | read the folders again → the listing |
| `GET /api/project/<p>/plugins/files` | `{project, files: [{file, render, version, kind, stem, range, mtime}], stems}`: the WAVs in `out/` and `out/renders/*/`, newest first, with what `render.json` says of each, and the names in `stems/` |
| `POST /api/project/<p>/plugins/<id>/analyze` | `{file?, params?}` → `{plugin, file, files, seconds, report}` for a WAV from the list above (the newest by default; at most 30 minutes are read); for `"input": "stems"`, `{plugin, file: "stems", stems, seconds, report}` |
| `GET /api/fx-library` | the effect library, with every processor plugin as `plugin:<id>` |
| `POST /api/plugins/updates` | `{baseline, changes: [{id, kind: plugin \| vst3, name, status: new \| updated \| changed \| removed, from, to, changelog, held}], stale: [ids], snapshot}` (see [Updates](#updates)) |
| `POST /api/plugins/updates/accept` | `{ids?: [...]}`: take those changes (all when left out) as seen; a held plugin is turned back on → the update report |

## Command line

```
python scripts/plugin_host.py list
python scripts/plugin_host.py check [id]
python scripts/plugin_host.py build [id]
python scripts/plugin_host.py run <id> in.wav [out.wav] [--param name=value ...]
python scripts/plugin_host.py on|off <id>
python scripts/plugin_host.py folders [--add DIR | --remove DIR]
python scripts/plugin_updates.py [accept [id ...]]
```

## Updates

Nothing downloads a plugin. They arrive the way they always have (a `git pull`, a folder you copy, a build), and
`scripts/plugin_updates.py` compares what is on disk with the snapshot you last accepted, kept beside the manager's state
file (`plugin-updates.json`). The Plugins tab shows the result as an **Updates** list and looks again every two minutes
while it is open:

| Status | Meaning |
|---|---|
| new | a plugin that was not there before |
| updated | its manifest `version` moved; the `changelog` entries since your version are shown |
| changed | its manifest or code changed but the version did not (a local edit, or an author who forgot to bump it) |
| removed | it was there and is gone |
| stale | a WebAssembly build older than its Rust source: the page hears old code until `plugin_host.py build <id>` |

A plugin from a folder you added whose code changed is **turned off until you accept the change**: it is code that runs
with your permissions, so a changed one waits for your look. VST3 bundles in the usual folders (`C:\Program Files\Common
Files\VST3`, `/Library/Audio/Plug-Ins/VST3`, `~/.vst3`, and `MUSICGEN_VST3_PATH`) are listed the same way, by the version
their bundle states. The first check only takes the snapshot.

The page plays a chain it cannot play itself (a VST3, an offline effect, a plugin with no WebAssembly) by printing it:
see [LIVE-PLUGINS.md](LIVE-PLUGINS.md).

## Writing one

1. Copy `plugins/meter/` (an analyzer) or `plugins/tilt/` (a processor) to a folder named by your id and change the
   manifest's `id`, `name` and `params`.
2. `python scripts/plugin_host.py check <id>` until it says no problems.
3. A processor: `python scripts/plugin_host.py run <id> in.wav out.wav --param ...`, then put
   `{"type": "plugin:<id>", ...}` in a part's chain. With Rust source, `python scripts/plugin_host.py build <id>` and
   reload the page: the effect plays live.
4. Test it the way `tests/test_plugin_host.py` tests the examples: the Python twin and the WebAssembly build run on the
   same noise (`tests/js/run_plugin_worklet.mjs` runs the page's own worklet in Node) and must agree to 1e-4.

## The shipped plugins

| Id | Kind | Live in the preview | What it does |
|---|---|---|---|
| `tilt` | processor | yes | tips the spectrum about a pivot (the WebAssembly example) |
| `dyn_eq` | processor | yes | a dynamic EQ band: a bell that cuts only while its band is loud; `listen` solos the band |
| `haas_widen` | processor | yes | delays one side by a few milliseconds above a crossover, so a mono part widens while its low end stays together (unlike `stereo_width`, which scales the side) |
| `harmonic_enhancer` | processor | yes | adds upper harmonics above a corner, for a sampled part that sounds dull; `corrective_law: brightness`, so it replaces the stem tilt and refuses to sit beside another brightness law |
| `slew_clip` | processor | yes | a soft clipper with a ceiling, a slew limiter, or both (a second WebAssembly example) |
| `texture_noise` | processor | yes | tape hiss, vinyl crackle or both on a part, following the part's level; only when a brief or the user asks for that texture, never a bed |
| `spectral` | processor | yes, 1024 samples late | an FFT gate (bins under a threshold are turned down) or a freeze (holds the spectrum of the last loud frame); the module has its own FFT, since it imports nothing |
| `formant_shift` | processor | no (render only) | moves the vowels (the spectral envelope) up or down without moving the pitch, for the vocal engine |
| `voice_denoise` | processor | no (render only) | takes steady noise out of a recorded voice by spectral subtraction against the quietest frames (Boll 1979, Martin 2001); the per-frame gain runs in Rust when the extension is built |
| `voice_eq` | processor | no (render only) | a voice EQ: high-pass, a mud cut, presence and air, and an optional band-pass for a telephone or megaphone voice |
| `voice_de_breath` | processor | no (render only) | turns breaths between phrases down by a set depth (Ruinskiy and Lavner 2007) |
| `voice_de_plosive` | processor | no (render only) | softens p and b pops by cutting the low band only while a pop lasts |
| `voice_de_click` | processor | no (render only) | repairs short mouth clicks by interpolating across them |
| `voice_de_reverb` | processor | no (render only) | takes some room out of a voice by subtracting the late reverb tail (Lebart 2001); Rust when built |
| `voice_check` | analyzer | – | a voice in words: loudness against its preset, true peak, clipping, noise floor, sibilance, pops, breaths, clicks, speaking rate, and with the music how far it stands over it and its intelligibility index (references/instruments-and-vocals/voice-tracks.md) |
| `loudness_report` | analyzer | – | integrated loudness, loudness range, the loudest 3 s, true peak and where it falls, judged against the master default or a delivery standard the way the gate does |
| `spectral_balance` | analyzer | – | the octave balance against a reference slope; advisory |
| `phase_mono` | analyzer | – | stereo correlation over time and in the low end, side to mid, what folding to mono loses per band, a flipped polarity |
| `masking` | analyzer (stems) | – | which pairs of stems crowd the same third-octave bands at the same time, and where |
| `loop_seam` | analyzer | – | whether a loop's end runs into its start without a click, a level jump or a change of tone, and a better end when it does not |
| `auto_filter` | processor | no (render only; print it for the preview) | a resonant low, band or high-pass (TPT state-variable filter) whose cutoff an LFO and an envelope follower move; cutoff, resonance, LFO and drive are automatable |
| `auto_pan` | processor | no (render only; print it) | an equal-power balance an LFO moves, in Hz or synced to beats; centre, depth and rate are automatable |
| `rhythm_gate` | processor | no (render only; print it) | a 16-step pattern at the tempo turns the part down on its off steps (trance gate); depth and smoothing are automatable |
| `transient_shaper` | processor | no (render only; print it) | more or less attack and sustain from two envelope followers, the image left alone; both amounts are automatable |
| `meter` | analyzer with a panel | – | peak, RMS, crest factor and DC per channel (the analyzer example) |
| `qc` | analyzer with a panel | – | runs `loudness_report`, `phase_mono`, `spectral_balance` and, for a loop, `loop_seam`; its panel shows one pass/fail list, plays the mix from the time a check points at, runs `masking` on the stems and solos a clashing pair |
| `compare` | panel | – | two renders side by side (by default the newest mix and the one before it): loudness, range, peak, correlation, mono fold and the octave balance with what changed, and a player for each |

Every analyzer's report has `checks: [{id, label, value, unit, limit, passed, advisory, at_s, why}]` and `passed`; a
failed advisory check is something to look at, not a failure. None of them is the quality gate: the gate still decides
a render.

## Open-source VST3 and CLAP plugins

Besides MGP plugins, a score can play and process real **VST3** and **CLAP** plugins. Two hosts do it, both offline
(no window, no audio device), both driven only by JSON:

| Format | Host | Values | Install |
|---|---|---|---|
| VST3 | [DawDreamer](https://github.com/DBraun/DawDreamer) 0.9 (GPLv3), `scripts/vst3_host.py` | normalised 0..1, by name or `#<index>` | `pip install dawdreamer` |
| CLAP | [clack-host](https://github.com/prokopyl/clack) 0.2 (MIT/Apache-2.0) in the Rust engine, `scripts/rust_engine/src/clap_host.rs`, wrapped by `scripts/clap_host.py` | the plugin's own units, by name, `module/name` or `#<id>` | rebuild `scripts/rust_engine` (the `clap` feature is on by default) |

Why DawDreamer for VST3 and not Pedalboard: DawDreamer automates any parameter sample by sample from an array,
plays MIDI notes into instruments, and saves and loads plugin state; Pedalboard can only set a value between blocks.
Pedalboard keeps its built-in effects (`pedalboard`) and old projects' `external` entries, unchanged. A browser
(WebAssembly) build cannot load a compiled VST3 or CLAP binary, so both hosts run in the render, not in the page.

### The catalog: downloaded only when a project uses it

`references/plugins/open-source-plugins.json` lists open-source plugins by name, version, licence, homepage, formats,
the official release file for each OS and its SHA-256. Nothing is bundled. `scripts/plugin_fetch.py` downloads a
plugin the first time a render (or the Plugins tab's Download button) needs it, checks the checksum, unpacks it with
path checks into a per-user cache (`%LOCALAPPDATA%\music-generator\plugin-cache` on Windows,
`~/Library/Caches/music-generator/plugins` on macOS, `~/.cache/music-generator/plugins` on Linux; override with
`MUSICGEN_PLUGIN_CACHE`), and never runs an installer: a package that only ships an installer is saved for you to run.
`MUSICGEN_PLUGIN_OFFLINE=1` stops every download.

| id | Plugin | Kind | Formats | Licence |
|---|---|---|---|---|
| `surge-xt` | Surge XT 1.3.4 (and Surge XT Effects) | instrument + effects | VST3, CLAP | GPL-3.0-or-later |
| `dexed` | Dexed 1.0.1 (DX7 FM) | instrument | VST3, CLAP | GPL-3.0-or-later |
| `ob-xf` | OB-Xf 1.0.3 (Oberheim-style poly) | instrument | VST3, CLAP | GPL-3.0-or-later |
| `six-sines` | Six Sines 1.2.1 (FM, per-note modulation) | instrument | VST3, CLAP | MIT |
| `dragonfly-reverb` | Dragonfly Hall / Room / Plate / Early Reflections 3.2.10 | effect | VST3, CLAP | GPL-3.0-or-later |
| `airwindows-consolidated` | Airwindows Consolidated (rolling release) | effects | VST3, CLAP | MIT |
| `chow-tape-model` | CHOW Tape Model 2.11.4 (installer only) | effect | VST3, CLAP | BSD-3-Clause |

```
python scripts/plugin_fetch.py list                      # the catalog, licences, what is already here
python scripts/plugin_fetch.py fetch surge-xt dexed      # download and check now
python scripts/plugin_fetch.py path surge-xt --format clap
python scripts/vst3_host.py params dragonfly-reverb/DragonflyHallReverb
python scripts/clap_host.py params surge-xt
```

A reference is `<id>` (the first bundle) or `<id>/<bundle>` (`dragonfly-reverb/DragonflyPlateReverb`). A file on this
machine works too (`"path"`). Plugins already in the system VST3 / CLAP folders, or in `MUSICGEN_VST3_PATH` /
`MUSICGEN_CLAP_PATH`, are found before anything is downloaded.

### As an effect

```json
{"type": "clap", "plugin": "dragonfly-reverb/DragonflyHallReverb",
 "params": {"Size": 30, "Late Level": 25},
 "automate_params": {"Late Level": [[0, 10], [0.8, 40], [1, 20]]},
 "state": "plugin_states/hall.bin", "start_s": 12, "end_s": 40}
```

`vst3` takes the same keys with 0..1 values. `automate_params` lanes are fractions of the stem (like `external`) and
sample-accurate; the chain's ordinary `automate` with `params.<name>` works too. `clap_id` picks one plugin of a CLAP
bundle that holds several.

### As an instrument

```json
{"name": "lead", "role": "melody", "instrument": "clap:surge-xt",
 "plugin": {"params": {"#12": 0.4}, "automate": {"Filter 1 Cutoff": [[0, 40], [16, 90]]},
            "state": "plugin_states/lead.bin", "tail_s": 3},
 "notes": [{"t": 0, "d": 2, "p": 60, "v": 90, "mod": {"Filter 1 Cutoff": [[0, 0], [1.5, 24]]}}]}
```

Notes are humanised like any track and played as MIDI (`vst3:`) or CLAP note events (`clap:`). Instrument lanes are
in seconds. `mod` on a note is CLAP per-note modulation (offsets in the plugin's units, seconds from the note's start);
plugins without it ignore it. Cents (`c`) are not sent to plugins.

### Repeatable renders

`state` is a file in the project. The first render writes the plugin's state there; every later render loads it before
the JSON's `params`, so the same score gives the same sound. Delete the file to take a new state. The render report
records each plugin instrument's catalog id, version, licence and checksum (`plugin` field).

## Sources of the ideas

- Web Audio Modules 2.0, its descriptor and parameter info: https://www.github.com/webaudiomodules/api
- CLAP, its plugin lifecycle and parameter model: https://github.com/free-audio/clap
- clack, the Rust CLAP host and plugin crates: https://github.com/prokopyl/clack
- DawDreamer, offline VST3 hosting with sample-accurate automation: https://github.com/DBraun/DawDreamer
- WebCLAP, CLAP compiled to WebAssembly for browser and native hosts: https://github.com/WebCLAP
