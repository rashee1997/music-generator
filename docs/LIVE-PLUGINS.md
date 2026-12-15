# Live plugins while mixing

How the mixer page lets you hear every effect while you mix, on the CPU, without a paid host. Short version: the page
plays what it can itself (its own effects and plugins with a WebAssembly build), and anything else is **printed** by
the engine once and played back as a file. The render never uses a print.

## What plays where

| Effect | In the page | How |
|---|---|---|
| built-in effects marked live in `fx.js` | yes | Web Audio nodes |
| an MGP plugin with a `.wasm` build | yes | `plugin-worklet.js` |
| an MGP plugin with only a Python twin (`auto_filter`, `auto_pan`, `rhythm_gate`, `transient_shaper`, ...) | printed | `scripts/live_fx.py` |
| a render-only built-in effect (convolution, spectral freeze, pitch correction, ...) | printed | same |
| a VST3 in an `external` entry | printed | Pedalboard, on your machine |

**Print for preview** in a part's Inspector renders that part's whole chain (its instrument preset's `fx`, the shared
chains and the mix's `fx` table) onto its stem and saves `stems/live/<part>.wav` with a key built from the stem, the
chain, the plugin versions and the VST3 files. If any of those change, the print is marked old and **Print again**
makes a new one. While a part plays its print, the page skips its own effects for that part. One difference to know:
the page applies its EQ and compressor before the effects, so with a print they come after the printed chain. The
render is unaffected.

## Automating a plugin

A plugin parameter marked `"automatable": true` moves sample accurately (Python twin with `process_automated`),
every 64 samples (WebAssembly), or by crossfaded slices (anything else); see [PLUGINS.md](PLUGINS.md#automation). A
VST3 moves through `automate_params` in its `external` entry, in 256-sample blocks with `reset=False` so its state
carries across blocks.

## What was researched, and why this way

The aim was a free, open, CPU-only way to host plugins live. The options, with their licences:

| Option | Licence | Verdict |
|---|---|---|
| [Pedalboard](https://pypi.org/project/pedalboard/) (Spotify), already used for `external` | GPL-3.0 | kept: loads VST3 and AU, and `process(..., reset=False)` streams block by block ([reference](https://spotify.github.io/pedalboard/reference/pedalboard.html)), which is what the 256-sample automation uses |
| [VST3 SDK](https://steinbergmedia.github.io/vst3_dev_portal/pages/VST+3+Licensing/VST3+License) | MIT since 3.8 | a native host could be written on it, but a browser cannot load a VST3; printing gives the same sound now |
| [DawDreamer](https://github.com/DBraun/DawDreamer) | GPL-3.0 | a full graph host in Python; more than this needs, and a second copy of what Pedalboard does |
| [CLAP](https://github.com/free-audio/clap) and [clack](https://github.com/prokopyl/clack) (Rust) | MIT, MIT/Apache-2.0 | the right base for a future native streaming host, with the Rust work already in the repo; not started |
| [DAWproject](https://github.com/bitwig/dawproject) | MIT | the exchange format for the Cubase round trip (export and the new import) |

Streaming a VST3 into the browser in real time would need a native audio bridge, a second process and device
settings on your machine. Printing needs none of that, costs one render of one part, and sounds exactly like the
render, so it is the default. A native CLAP or VST3 bridge stays a later option.

## Updates

Plugins and VST3 bundles are checked for changes, not downloaded: [PLUGINS.md](PLUGINS.md#updates).

## Recorded actions

The page's **Actions** menu records what you do as a list of commands (the same ones the co-pilot and agents call)
and plays it back: [MIXER-UI.md](MIXER-UI.md#using-the-page).
