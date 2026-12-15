# The routing graph: buses, sends and sidechains

The score's `buses` and `routing` blocks are one graph (`scripts/render_plan.py`). The render runs it
(`mix_engine/bus.py` through `render_plan.run`), the mixer page checks it the same way (`mixer-ui/web/js/routing.js`),
and the WASM preview plays it (`spatial_core::graph`, `preview_dsp.wasm` ABI 10).

## What a score can write

```json
"buses": [
  {"name": "Drums", "kind": "submix", "gain_db": -2, "fx": [{"type": "compressor", "ratio": 4}]},
  {"name": "Pads", "kind": "submix", "fx": [{"type": "compressor", "threshold_db": -30, "sidechain": "kick"}]},
  {"name": "Verb", "kind": "aux", "room": "hall", "out": "Pads",
   "fx": [{"type": "delay", "sidechain": "vox", "sidechain_db": -9}],
   "sends": [{"bus": "Drums", "level_db": -18, "pre": true}]},
  {"name": "Strings", "kind": "vca", "gain_db": -3}
],
"routing": {
  "kick": {"out": "Drums"},
  "pad":  {"out": "Pads", "vca": "Strings", "sends": [{"bus": "Verb", "level_db": -8}, {"bus": "Drums", "level_db": -20}]}
}
```

- **Parts.** `out` is the master or a group (`submix`). `sends` go to any aux or group, each at its own level, after the
  part's fader, or before it with `"pre": true`. A part cannot also send to its own out (it would play twice).
- **Buses.** An aux or a group has a level, a mute, an `out` (the master or a group), an effect chain `fx`, and its own
  `sends` to other auxes and groups: `"pre": true` takes the bus after its effects and before its level. A muted bus
  sends nothing. An aux may run a `room` before its effects (wet only). A VCA carries no sound: it moves its members'
  faders (and so their post-fader sends).
- **Keys.** Any effect on a bus (or in a part's chain) can name a `sidechain`: a part or a bus. A compressor, gate,
  parallel or upward compressor hears the key instead of its own input. Any other effect keeps its dry signal and dips
  its wet under the key by `sidechain_db` (-40..0, default -12): a peak follower (5 ms up, 150 ms down) maps -40..-10
  dBFS of key onto 0..100 % of that depth. On a bus, a part key is that part after its fader and VCA; a bus key is the
  bus's output. An effect cannot key from its own bus.
- **No loops.** Outs, sends and keys are all edges; anything that would make a bus hear itself is refused with the
  path ("a loop through A -> B -> A"). Buses run in that order; a score with outs only orders and sounds exactly as
  before the graph (same order, same samples).
- **How many.** No limit: each bus with effects is one more pass over the piece, which the render-budget rows count and warn about.

The older `routing[part].duck` (one part turning another down) still works as before.

## What the preview plays

The WASM engine runs the graph for the parts it plays: each bus's level and mute, its out, its sends (pre and post),
an aux's room (the engine's FDN at that room's decay), and these effects with their keys: `compressor`,
`parallel_comp` (at half mix), `gate`, `delay`, `ping_delay`, `reverb`, `stereo_width`, `tilt_eq`. Other effects and
any effect's time range are heard in a render; the browser console lists what was left out, and each bus effect card
says **live** or **render**. A part the engine does not play (it has its own effects, or the preview runs on a speaker
layout) keeps the old behaviour: its VCAs and groups fold into its level, and its sends are heard in a render. On
headphones a part routed to a bus reaches it as the speaker pan; parts on the master stay in the binaural field.

The render's delay and reverb level their wet against the whole stem; a stream cannot, so the preview plays them at
their nominal `wet_db`. The render is the reference.

Speed (native, one core, `cargo test --release graph_speed -- --nocapture` in `scripts/rust_engine/wasm_preview`):
64 parts into 17 buses, each bus with an EQ band, a compressor and a reverb, every part sending to a delay aux, runs
about 26x real time (about 0.1 ms per 128-sample block, against a 2.7 ms budget at 48 kHz).
