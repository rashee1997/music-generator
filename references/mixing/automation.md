---
title: Automation - how a part moves through the piece
summary: The score's automation block (level, pan, reverb send, effect parameters, clip fades) written in beats, bars and sections, the moves a composer writes with it, their sizes, and what it must not be used for.
tags: [automation, swell, ride, throw, send, pan, fade, clip fade, build, crescendo, mix moves, sections, bars, curve shape]
load_when:
  - a part should swell into a section, sit under the lead only while the lead plays, or open the room at a phrase end
  - a build, a drop, a breakdown or an outro needs the mix to move with the form
  - a fade on an audio clip, or a lane drawn on the mixer page, has to be understood or changed
  - preflight.automation fails or warns
---

# Automation: how a part moves through the piece

The notes carry the performance: velocity, articulation and CC dynamics are the player. The mix preset carries the
static balance: where each part sits when nothing moves. Automation is the third hand, the engineer riding the
faders during the take. It moves a part's level, pan, reverb send or an effect parameter at the moments the form
asks for, and it is written in the score because it belongs to bars and sections, not to the sound.

Use it when the piece needs a part to change its place in the mix, not its playing:

- a pad that is a bed in the verse and a wall in the last chorus;
- strings that sit 2 dB under the flute only while the flute speaks;
- a vocal line whose last word opens into the hall;
- a build whose shimmer and air rise with it, and fall away on the drop.

It is never the fix for a failing balance row. A part that is too loud everywhere is too loud in its mix preset
(`gain_db`), and a written velocity that never moves is an arranging fault the mixer cannot restore
(CHECKLIST.md §7 rules 8 and 17f).

## 1. The block

One top-level key in the score, beside `tracks` and `plan`. Each owner (a part, `"bus:<name>"` or `"master"`) may have
one lane per parameter. Every setting has one path in `scripts/params.py`, the registry the render, preflight and the
mixer page's commands all read; `python scripts/params.py list <score.json> [--mix <mix.json>]` prints every path of a
score with its range.

```json
"automation": {
  "strings_pad": {
    "gain_db": [{"section": "B", "edge": "start", "beats": -8, "v": -6, "shape": "exp"},
                {"section": "B", "edge": "start", "v": 0}],
    "send":    [{"bar": 16, "beat": 2, "v": 1.0, "shape": "exp"}, {"bar": 16, "beat": 3.5, "v": 1.8, "shape": "step"},
                {"bar": 17, "v": 1.0}]
  },
  "lead_synth": {"fx.1.wet_db": [[0, -24], [60, -24, "exp"], [64, -10, "step"], [64.5, -24]]}
}
```

| Parameter | Unit and range | Neutral | What it does |
|---|---|---|---|
| `gain_db` | dB, -60 .. +12 | 0 | added to the part's mixed level |
| `pan` | -1 (left) .. +1 (right) | 0 | the balance of a part with no `spatial` block |
| `send` | factor, 0 .. 2 | 1 | multiplies the part's reverb send as mixed |
| `mute` | 0 .. 1 | 0 | above 0.5 the part is silent (write `step` points) |
| `send.<bus>` | dB, -60 .. +12 | 0 | added to the part's send into aux bus `<bus>` (`routing`) |
| `fx.<i>.<param>` | that parameter's own range | none | a parameter of effect `<i>` in the owner's chain (a part: its preset's fx, then the mix's) |
| `fx.<i>.params.<name>` | the plugin's own | none | a value inside a `pedalboard` or `external` (VST3, AU) effect |
| `inst.macro.<name>`, `inst.<dotted key>` | the preset's own | none | a synth's macro or numeric preset key, read note by note (`synth:` parts only) |

A bus (`"bus:<name>"`) takes `gain_db`, `mute` and `fx.<i>.<param>` on its own `fx`; a VCA's `gain_db` lane moves its
members. The master (`"master"`) takes `gain_db` (before the mastering chain) and `fx.<i>.<param>` on `mastering.fx`.

**Any effect moves.** An effect marked `automatable` in the library glides; any other is cut into slices (up to 96 a
lane) and cross-faded, and an event effect (`tape_stop`, `pitch_glide`, `doppler`, `stutter`, `freeze`,
`filter_sweep`) restarts its gesture in each slice, so write those as steps or a few points.

**Points.** `[beat, value]` or `[beat, value, shape]`, beats counted from 0 like every note. Prefer the anchored
forms, because they follow the form when it is rearranged:

- `{"bar": 9, "beat": 0, "v": -3}`: bar 9, counted from 1 through the meter plan, so a 7/8 bar is seven eighths long;
  `beat` is the beat inside that bar, counted from 0;
- `{"section": "B", "edge": "start" | "end", "beats": -2, "v": 0}`: a section of `plan.sections`, offset in beats.

A tempo map or rubato moves every point with the music; nothing is written in seconds.

**Shapes.** The shape of a point belongs to the segment that leaves it.

| Shape | Movement | Use it for |
|---|---|---|
| `linear` | a straight line | slow drifts, the default |
| `exp` | slow start, fast arrival | a swell or riser that arrives on the downbeat |
| `log` | fast start, slow arrival | a release after a hit, a fall-away |
| `s` | eased at both ends | a ride or a breath: the move you should not hear as a move |
| `step` | holds, then jumps at the next point | a drop, a cut to dry, a throw that ends on the bar |

Before the first point a lane holds the first value, after the last point the last value. Two points on one beat
are refused; write a `step` instead.

**fx lanes.** The effect must be marked `"automatable": true` in `references/data/presets/fx/effects.json`
(`shimmer`, `chorus`, `tilt_eq`, `air`, `tremolo` and the rest marked there). `mix` and the keys that own an effect's
timing are not lanes. The lane becomes that effect's `automate` keyframes (`references/sound-design/fx-engine.md`),
so an effect that already has its own `automate` is replaced while the lane runs.

**Clip fades.** An audio clip (a note of an `audio:` track) carries its own fades in its `kw`:
`"fade_in": 2, "fade_out": 4, "fade_shape": "s"` in beats, each at most half the clip. They shape the clip
itself; a lane shapes the whole part.

## 2. The moves a composer writes

Every size here is a starting value. Choose it by ear and by the section's declared emotion, then render.

**The swell into a section.** The bed rises into the arrival instead of jumping at it.
`gain_db` from -4 .. -8 to 0 over the last 1 .. 2 bars before the section, shape `exp`, anchored to the
section's start. Pair it with a crescendo in the notes when the part is played; the lane alone sounds like a fader.

**The ride under the lead.** A bed or counter-line that competes with the lead only when both speak.
`gain_db` -1.5 .. -3 while the lead's phrase sounds, back to 0 in its rests, shape `s` on both moves, a beat
before and after the phrase. This is the hand-written version of `lead_carve`: write it when only a few
phrases collide, use `lead_carve` when every phrase does.

**The throw at a phrase end.** The last word or note opens into the room.
`send` 1 to 1.6 .. 2 on the last beat of the phrase, shape `exp`, then `step` back to 1 on the next downbeat
so the tail rings but the next phrase is dry. Keep it to phrase ends that matter: a throw on every phrase is a
wetter mix, not a gesture.

**Drying a dense passage.** `send` 0.5 .. 0.8 through the busiest section, back to 1 after it, shape `s`. The
room stays the same room; only this part's share of it shrinks.

**The build.** An `fx` lane rises with the riser: `shimmer` `wet_db`, `air` `amount_db`, `tilt_eq` `tilt_db`
toward the top, `chorus` `depth_ms`. Shape `exp`, arriving on the drop, then `step` to its resting value on the drop's downbeat. One or two
parts carry the build; the rest hold still, so the movement reads.

**The drop and the breakdown.** `step` moves: a part cut by -12 .. -60 dB for the bar before the drop, back to 0 on
the downbeat. Write the rest in the notes when the part simply stops; automate it when the tail must keep ringing.

**The drift.** `pan` on an unplaced pad or texture, -0.3 .. 0.3 over eight bars or more, shape `s`. Never on the
lead, the bass or the kick, which stay in the centre. A placed part moves through `spatial.trajectory`, not
`pan`: a pan lane on it does nothing, and preflight says so.

**The outro.** A section-anchored fade on the parts that leave first (`{"section": "outro", "edge": "end", "v": -60}`
from 0, shape `log`), so the room and the last part close the piece. The master fade still applies on top.

## 3. Sizes and limits

- A move under 1 dB is not heard as a move; a ride is 1.5 .. 3 dB, a swell 4 .. 8 dB, a cut is a `step`.
- A `gain_db` lane above +6 dB is warned by preflight: the part is probably mixed too low, so raise it in the
  mix preset instead.
- A lane changes the level the gate reads in that section (`section_emotion`, the balance and dynamics rows).
  Render after writing lanes and read those rows; a swell that fails the section's balance is a lane that is too
  big, not a row to relax.
- Few parts move at once. When everything rides, nothing does: pick the part the listener should follow.

## 4. How it is checked and where it runs

- **Before the render:** `preflight.automation` (`scripts/preflight_lint.py`) fails an unknown part or parameter,
  a value out of range, an unknown shape, two points on one beat, an unknown bar or section, an unknown bus and an
  fx lane on an effect the chain does not have. It warns for a pan lane on a placed part and a `gain_db` lane above +6 dB.
- **The render:** `scripts/automation.py` reads and evaluates the block; the mix applies `gain_db` after the part's
  level, `send` on its reverb send, `pan` in its placement, and fx lanes in its chain
  (`scripts/mix_engine/chains.py`, `scripts/mix_engine/bus.py`, `scripts/mix_engine/placement.py`).
- **Render cost:** `preflight.budget` (`scripts/render_budget.py`) warns, never fails, when a score asks for more than
  the first page (9+ buses, 9+ modifiers on a part, 17+ patterns or clip layers, long lanes, `inst.*` lanes): all are
  allowed and only take longer to render. A sound model over its work estimate renders with `"allow_heavy": true`.
- **The mixer page:** the timeline's `Auto` button shows and edits the `gain_db`, `send`, `pan` and `mute` lanes in
  seconds and saves them back in beats, and the preview plays level, pan and send; any other lane (fx, `send.<bus>`,
  bus, master, inst) is drawn by its range and heard in the render. The commands `automation.set`, `param.list`,
  `param.set` and `fx.*` reach every lane by its path (`mixer-ui/web/js/wiring/command-schema.json`). Click adds a point, drag moves it, right-click deletes it, Alt+click changes
  its shape; on an audio clip, drag the fade handles at its corners and Alt+click one to change the fade's curve.
  A project that still has the old `automation.json` file next to its stems is converted on open.
- **A DAW session:** `scripts/daw_export.py` writes the `gain_db`, `pan` and `send` lanes (and the modifiers) as
  channel automation in the `.dawproject`, in seconds on the render's clock, and prints fx lanes into a bounce of the
  part (`references/workflow/daw-project-export.md`).
- **Not the same thing:** the mix preset's own `automation` section (`curve`, `phrase_boundaries`) shapes the
  fades the engine draws by itself (`references/mixing/mix-defaults-explained.md`). The score's block is what the
  piece asks for.

Nothing here is heard unless `listen.py` ran; a lane that measures right can still sound like a hand on a fader.

## 5. Note FX, Scala tuning, MPE, and time-stretch

Tracks may declare a `note_fx` chain (`arp`, `note_echo`, `scala_tuning`, `harmonize`, `chance`, schema `references/schemas/note_fx.schema.json`, `scripts/note_fx.py`) and per-note `mpe` curves (`pitch_cents`, `pressure`, `timbre`). Audio clips support `"stretch"` layers (`ratio`, `pitch_st`, `scripts/clip_layers.py`), warp markers (`kw.warp`, `scripts/warp.py`) and take-lane comping (`takes` + `comp_regions`, `scripts/comping.py`, `comp.seam`); parts may carry an `articulation_map` (`scripts/articulation_map.py`). See [`../workflow/articulations-warp-takes.md`](../workflow/articulations-warp-takes.md).
