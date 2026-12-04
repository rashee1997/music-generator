---
title: Orchestration compiler
summary: How to get a Hollywood arrangement from a recipe instead of hand-writing every note.
---

# Orchestration

`scripts/orchestrate.py` compiles `references/data/presets/orchestration/<recipe>.json` + harmony + palette into an arrangement JSON for `scripts/arrange.py`. Recipes: `chase`, `trailer_build`, `emotional_lift`, `dread` (add one by adding a JSON file — lanes, density_map, register bands, doubling, rest_rule, idioms).

Rules: one carrier per section, answer only in carrier rests, never double the lead in the same register, at least one part rests per section, impact = click+body+sub+tail. Edit the output: change instruments, swap bands. Sound still lives in presets; intent in the direction sheet.
