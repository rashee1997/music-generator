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
| Examples | `plugins/tilt/` (a processor: Rust → WebAssembly, with a Python twin), `plugins/meter/` (an analyzer with a panel) |

**A plugin is code that runs with your permissions.** Nothing in the project downloads, installs or uploads a plugin,
and the API has no route that writes one. Put a plugin in place by hand, and only one whose source you trust.

## Where plugins are found

In this order, the first folder that has a given id wins:

1. every folder in `MUSICGEN_PLUGIN_PATH` (separated like `PATH`);
2. `plugins/` of each open project (the most recently added project first);
3. `plugins/` of this repository.

A plugin's folder is named by its id: `plugins/<id>/plugin.json`.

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
| `kind` | yes | `processor` (audio in, the same channels out) or `analyzer` (audio in, a JSON report out) |
| `params` | no | the parameters, in order (see below). The order is the WASM parameter index |
| `python` | one of `python`/`wasm` | a Python file in the folder; an analyzer needs it |
| `wasm` | one of `python`/`wasm` | the WebAssembly file in the folder, built or shipped |
| `panel` | no | an HTML page in the folder that the mixer opens in a frame |
| `channels`, `latency_samples` | no | informational in version 1: a processor must work on any channel count it accepts in `mgp_init`, and report no latency |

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
| analyzer | `python scripts/plugin_host.py run <id> file.wav` | Project → Plugins → **Analyze** (the newest WAV in `out/`), or the `plugin.analyze` command |
| panel | – | Project → Plugins → **Open panel**, or the `plugin.panel` command |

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
| `GET /api/plugins` | `{format, format_version, wasm_abi, plugins: [{id, name, version, vendor, licence, kind, description, params, python, wasm, wasm_file, panel, problems}]}` |
| `GET /api/plugins/<id>/file/<name>` | one file of the plugin's folder (types above) |
| `POST /api/project/<p>/plugins/<id>/analyze` | `{file?, params?}` → `{plugin, file, files, seconds, report}` for a WAV in `out/` (the newest by default; at most 30 minutes are read) |
| `GET /api/fx-library` | the effect library, with every processor plugin as `plugin:<id>` |

## Command line

```
python scripts/plugin_host.py list
python scripts/plugin_host.py check [id]
python scripts/plugin_host.py build [id]
python scripts/plugin_host.py run <id> in.wav [out.wav] [--param name=value ...]
```

## Writing one

1. Copy `plugins/meter/` (an analyzer) or `plugins/tilt/` (a processor) to a folder named by your id and change the
   manifest's `id`, `name` and `params`.
2. `python scripts/plugin_host.py check <id>` until it says no problems.
3. A processor: `python scripts/plugin_host.py run <id> in.wav out.wav --param ...`, then put
   `{"type": "plugin:<id>", ...}` in a part's chain. With Rust source, `python scripts/plugin_host.py build <id>` and
   reload the page: the effect plays live.
4. Test it the way `tests/test_plugin_host.py` tests the examples: the Python twin and the WebAssembly build run on the
   same noise (`tests/js/run_plugin_worklet.mjs` runs the page's own worklet in Node) and must agree to 1e-4.

## Sources of the ideas

- Web Audio Modules 2.0, its descriptor and parameter info: https://www.github.com/webaudiomodules/api
- CLAP, its plugin lifecycle and parameter model: https://github.com/free-audio/clap
- WebCLAP, CLAP compiled to WebAssembly for browser and native hosts: https://github.com/WebCLAP
