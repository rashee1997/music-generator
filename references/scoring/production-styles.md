---
title: Production styles
summary: The style overlay for a fusion brief: which instruments lead each role, where a style lives, and what it leaves alone.
tags: [style, fusion, production, overlay, lead, arrangement, rahman]
load_when:
  - the brief names a production style
  - a fusion needs an arrangement voice
  - adding a style
---

# Production styles: the arrangement voice of a fusion

A style is an overlay on a fusion's planned roles. It puts its own instruments first in a role, so the style leads
and the cultures support; it does not touch the cultures' scales, tempo bands or soul rules.

## Where a style lives

`references/data/presets/styles/<name>.json` (the skill) and `<project>/presets/styles/<name>.json` (a project, which adds to
the skill's). `scripts/fusion.py` reads them through `load_styles()`; adding a style is adding a file, not changing code.

```json
{"name": "rahman",
 "note": "lush strings over the melody, choral voices, counterpoint, a leitmotif line",
 "roles_add": {"pad": ["slow_strings"], "lift": ["violin"], "chorus": ["choir_formant"]},
 "sources": "the brief that asked for it"}
```

`roles_add` maps a role to instrument ids, in the order they should lead it. `note` is the sentence that goes into
the sheet's direction, so write what a listener would say the production does.

## How a brief uses one

The style is read only for a fusion: `brief["fusion"]` (the cultures) plus `brief["style"]` (the name). `compose.py`
passes it to `fusion.plan(cultures, key=..., style=brief.get('style'))`. A non-fusion brief has no style key, and an
unknown name raises with the list of known styles rather than falling back to none.

```
{"fusion": ["tamil", "west_african"], "style": "rahman", "emotion": "hopeful", "duration_s": 90}
```

## The shipped styles

| Name | What it leads with | Use it when |
|---|---|---|
| `rahman` | `slow_strings` pad, `violin` lift, `choir_formant` chorus | the brief asks for lush strings over the melody, a leitmotif line, a choral build |
| `indo_afro_motivational` | `bansuri`/`sitar` lead, `kalimba`/`kora` pluck | West African drums and Indian raga melody in one uplifting piece |
| `indo_arab_desert` | `ney`/`oud`/`sitar` lead, `oud`/`qanun` pluck | a desert-caravan adventure: maqam colour, frame drums, cinematic builds |

## What the style does not decide

- Scales, modes and tempo: the cultures own those, and the soul gate checks them on the piece.
- Which culture's instruments may not appear: `avoid_instruments` in the soul profile still applies.
- Level, space and mastering: the mix preset and the lead's band are the mix gate's business.
- Words: the choir and hum are texture, not lyrics.

## Adding a style

1. Name it after what is heard, not after a person, unless the brief names one.
2. Put only the roles the style really changes in `roles_add`; a role left out keeps the cultures' choice.
3. Name instruments the knowledge base knows, and prefer `synth:`/`hybrid:` ids the project can render.
4. Write `note` as the direction sentence, and cite the brief or the knowledge base id in `sources`.
5. Run a fusion with the style and listen: the overlay is audible as a change of lead, not of harmony.
