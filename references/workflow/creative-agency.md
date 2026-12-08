---
title: Creative agency
summary: How agents stay creative without breaking the gate — sandbox, candidates, palette, pressure.
tags: [creative, agency, candidates, palette, sandbox, pressure, originality]
load_when:
  - before the first note of any piece
  - a render passes the gate but sounds generic
---

# Creative agency

The pipeline protects the render; it does not write the music. To stay creative inside it:

1. **Sandbox first:** render one stem at a time (stem cache makes this cheap) and A/B `synth:` vs `hybrid:` vs a General MIDI program for that part before committing the full score (`sfz:` alone only when the user asked: SFZ is the secondary source).
2. **Candidates, not one draft:** use `scripts/candidates.py` + `phrase.py` to generate several hook developments, rank, choose — never write one line and hope.
3. **Palette is a search:** `scripts/palette.py --suggest` widens; you choose with `why` + two rejected alternatives. Custom/hybrid is ~1/3 of parts; GM is fallback or layer. For an orchestral brief, `scripts/instrument_notes.py suggest "<brief>"` lists SSO + SoundFont (+ model) hybrid recipes; choose where each source earns its place (`orchestral-hybrid-craft.md`).
4. **Pressure before the gate:** `arc_report.py` section means must rise with `sheet.energy`; a green gate is not the review (`director-craft.md` §5). Fix pressure in the writing, never by loosening a row.
5. **Custom instruments are primary:** `knowledgebase/world_instruments_db.json` `native_instrument_2` / `waveguide_required` play `synth:<id>` through its mic array; invented = `hybrid:<name>` marked INVENTED. A band the samples lack is not fixed by EQ — say so, synthesise it (family `air` / `velocity_brightness` envelope), or use a bank that has it.
6. **Each instrument has notes:** before a part's first note read `python scripts/instrument_notes.py show <instrument>` (register, Hollywood idiom, dynamics, which source plays it), and direct the cue's dynamics with `instrument_notes.py dynamics`: terraced crescendo, a breath before the hit, a stop-time silence, a loud stretch that is long.
7. **Libraries:** any CC0/permissive library (SSO, VSCO 2 CE, VCSL, Iowa, Freepats) enters via `scripts/library_ingest.py` (licence-read required) → SFZ path or `soundbank_build.py` → `soundbank_audit.py`. Never commit samples.

Copy the sheet, run the tools, keep the brief the judge.

**Read `AGENTS.md` section 0 first.** It is the version of this page that decides whether the piece is worth making:
have one idea worth defending, write the music before the compliance, treat the numbers in the rules as starting
points rather than quotas, and leave the shipped mix defaults alone unless a measurement or the brief asks for a
change. The step-by-step order is `CHECKLIST.md`; it is the safety net, not the composer.
