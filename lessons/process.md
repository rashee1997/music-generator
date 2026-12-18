---
section: process
title: How a session goes wrong
lessons:
- id: P01
  title: renders and memory
  keywords: [render, second render, memory, concurrent, pgrep, 15 GB, mixing stage, 8 channel, stereo only]
  symptom: a crash or a killed process in the mix stage
  cause: two renders at once with an order-4 or 5 field and an 8-channel stage
  fix: pgrep -f scripts/pipeline.py before starting; stereo-only renders can overlap a stem stage; check free -g in the mix stage; never two 7.1 renders
  evidence: CHECKLIST.md rule 21
- id: P02
  title: a wait loop that waits for itself
  keywords: [pgrep -f, waiter, until loop, deadlock, background, command line]
  symptom: a queued render that never starts
  cause: pgrep -f matches the waiter's own command line
  fix: wait with a script file or a pidfile; never pgrep -f a string that is in your own argv
  evidence: '2026-11-28'
- id: P03
  title: say "running" only after looking
  keywords: [status, running, finished, report, honest, notification, watcher, monitor]
  symptom: the user asks "it's running?" and it was not
  cause: a render ended hours earlier and no watcher had reported
  fix: set a background watcher for every render (until ! pgrep; grep the scoreboard); check pgrep and the log's mtime before answering
  evidence: '2026-11-28'
- id: P04
  title: scaffold leftovers block a render
  keywords: [scaffold, TODO, direction sheet, duration_s, licence, real-world references, material_set, materials preset, research note, BLOCKED]
  symptom: the project gate blocks with TODO placeholders, a missing Licence line or an unknown material set
  cause: a copied scaffold file kept its template values; a space names a material_set the project lacks
  fix: move the template out of direction/; fill project, medium, brief, audience, story, gate_reason, notes, duration_s, in/out points; give every sfx source slug a "Real-world references" section with Licence and Measured lines; copy the materials preset into presets/materials
  evidence: quiet_frequency_trailer, 2026-11-28
- id: P05
  title: stale files in stems/
  keywords: [stems, stale, stems.json, snare_b, leftover, removed part]
  symptom: a KeyError reading stems.json, or a gate row about a part that no longer exists
  cause: a stem file from an earlier render stays after the part was removed
  fix: delete it; code that walks stems/ must filter by stems.json
  evidence: trailer snare_b
- id: P06
  title: changing several things per render
  keywords: [one change at a time, attempts, five attempts, rca, failure log, report, ask]
  symptom: a render that cannot say which change worked
  cause: several levers moved at once
  fix: one cause per render, written in STATUS.md; after 5 renders without a lower FAIL count, stop and ask (CHECKLIST.md 8.2)
  evidence: CHECKLIST.md 8.2
- id: P07
  title: relaxing, skipping or waiving a row
  keywords: [relax, skip, waive, gate, loosen, ask the user, rule 20, mismatch, protected, auto mode refused]
  symptom: an edit that excuses a row was refused by the permission check
  cause: it was a decision about the piece's ending, not a measurement
  fix: ask, with the row, the value, the cost of the material fix, what the relaxation hides and the bounded change; protected rows are never relaxed; an unimportant row with a mismatch verdict and a measurement needs no question
  evidence: trailer ending, 2026-11-28
- id: P08
  title: map a listening note to its source before editing
  keywords: [listening note, time stamps, feedback, mechanical burst, roar, timeline, source, mapping]
  symptom: a fix aimed at the wrong sound
  cause: the note names times, not parts
  fix: list the events at those times from the story clock (TX, hits, passes) and the continuous beds in the stems; say the mapping to the user, then change only those
  evidence: trailer notes at 0:06, 0:25, 0:31, 1:45, 1:49
- id: P09
  title: Hand-written YAML or an untested writer corrupts a data file
  keywords: [yaml, front matter, colon, unquoted, closing ---, safe_dump, append, duplicate check, writer]
  symptom: 'a data file full of prose fails to parse ('': '' or ''@'' inside an unquoted value, no closing ---); an ''add'' command appended a mis-indented entry and the duplicate check let a copy through'
  cause: values typed by hand are not quoted, and a writer that edits text instead of loading and dumping the structure was never run against a real file
  check: run the tool's own check and one add/update on a scratch copy before committing data files
  fix: write data files only with yaml.safe_dump (load, change, dump); compare duplicates by overlap on the smaller keyword set, not Jaccard
  avoid: committing a data file or its writer before a round trip (write, check, find) has passed
  evidence: lessons system, 2026-11-28
- id: P10
  title: a paper host the fetch tool cannot resolve
  keywords: [web fetch, allowlist, pmc, ENOTFOUND, curl, captcha, R2, literature, subagent]
  symptom: web-fetch subagents report getaddrinfo ENOTFOUND for a host the session's network allows
  cause: the fetch tool resolves hosts on its own; a host added with update_environment is reachable by curl through the proxy but not by that tool, and several journal sites answer an automated client with a bot challenge
  check: curl -sL -o /dev/null -w '%{http_code}' <url> from Bash; then save the page into its own scratch directory and strip tags with python -I
  fix: 'do not spawn a second round of fetch agents: curl the page into an empty scratch dir, read the text, quote only what is on it; a page that returns a challenge stays abstract-only in the KB, never circumvent it'
  avoid: citing a number from a search snippet as read in source; retrying a fetch agent on a host it already failed
  evidence: '2026-11-29'
- id: P11
  title: a hook tested by calling it, not through the pipeline
  keywords: [pipeline, hook, integration, project_dir, run_gate, persist, end to end, test the real path]
  symptom: a new artefact or report that passes its unit tests and is never produced by a real render
  cause: the pipeline calls run_gate(None, ..., score=score) and passes no project folder, so anything keyed on project_dir inside the gate silently does not run; the unit test passed project_dir by hand
  check: delete the artefact, run the real pipeline, and look for the file and its log lines
  fix: hook new stages in pipeline.py, where project_dir is known, and prove them with a real run after deleting the output; identify a published file by its decoded samples, not its bytes or name (certification embeds tags)
  avoid: calling the function directly and calling it tested
  evidence: 2026-11-29, emotion.json
- id: P12
  title: a tier that only reports changes nothing
  keywords: [tier, invariant, relax, waiver, protected, gate-hacking, authority, rows, tiers]
  symptom: a tier-1 row (a click, a hole, a missing part) relaxed or skipped by a profile, while the report still calls the row an invariant
  cause: the tier map was read only by the scoreboard, and the relaxation route refused nothing but the twelve protected rows, so 36 of the 48 invariants were relaxable by any profile
  check: python3 scripts/gate_tiers.py list; then gate_profiles.relax_authority(<row>) - a tier-1 row must come back never or ask
  fix: 'gate_profiles.relax_authority reads the tier; row_problems refuses a relax or skip it does not allow (including a score''s gate block, which then does not take effect); gate_profiles.py relax needs --user-approved for a relax=ask row, which writes "waiver": true'
  avoid: 'adding a second list of relaxable rows in Python: the opt-in belongs to rows.json ("relax": "ask"), only on tier-1 rows, where gate_tiers.problems checks it'
  evidence: 2026-11-30, tests/test_gate_relax_authority.py
- id: P13
  title: research that never reaches the gate
  keywords: [research, idiom, instrumentation, acoustics, prediction, direction sheet, mismatch, score hash, bank]
  symptom: a research note full of sources, and a piece whose idiom, parts and room are decided at the score - after the gate already said no
  cause: the sheet had no field for the idiom, the bank's limits, the room's numbers or the rows the brief was expected to disagree with, so step 3.5 decisions ended in a report nothing read
  check: does the sheet carry idiom, instrumentation, acoustics and predicted_gate_conflicts (CHECKLIST.md 4.3b)? project_gate.research_block_problems names what is missing
  fix: fill the four blocks before the first render; a predicted row needs why, expected and the score's sha256, and rca.py turns it into mismatch only while that hash still matches
  avoid: writing a prediction after the render - the hash refuses it and the row stays a fault; a tradition with no convention and no anti-pattern is a word, not a direction
  evidence: 2026-11-30, tests/test_direction_research_blocks.py
- id: P14
  title: a sandbox without the player or the SoundFont
  keywords: [tinysoundfont, no-deps, pyaudio, SoundFont, ensure_soundfont, tests, baseline, worktree]
  symptom: tests that render fail with No SoundFont found or no tinysoundfont module
  cause: tinysoundfont needs pip install --no-deps (its audio dependency does not build) and soundbank.ensure_soundfont() finds the cached GeneralUser GS
  check: python -c 'import tinysoundfont'; scripts/soundbank.ensure_soundfont()
  fix: pip install --no-deps tinysoundfont==0.3.7; take the baseline in a git worktree of HEAD so an edit mid-run cannot contaminate it
  avoid: a baseline run started in the tree you are editing
  evidence: 'natural-12 session; last_carriage 2026-12-18 (no prebuilt sfizz_render for linux in the sandbox; pyyaml missing from .venv broke lessons.py: pip install pyyaml)'
- id: P15
  title: a score's master.profile must exist in mastering.profiles
  keywords: [master.profile, mastering.profiles, immersive, ValueError, cue]
  symptom: 'the stereo master certifies but the 8-channel stage raises: master profile cue is not in mastering.profiles'
  cause: an invented profile name; the stereo chain falls back silently, the spatial path refuses it
  check: python scripts/gate_profiles.py or read mastering.profiles in the mix preset
  fix: use a profile that exists (default, streaming, broadcast, cinema, podcast) or omit master.profile
  avoid: inventing a profile name in a score
  evidence: ghats_dawn render 3
- id: P16
  title: groove_pocket_lock reads only the score's base ts
  keywords: [groove_pocket_lock, meter_plan, ts, mixed meter, autocorrelation, tempo.audio]
  rows: [groove_pocket_lock, tempo.audio]
  symptom: preflight FAIL groove_pocket_lock 0.23 on a 7/8-6/8-4/4 piece; tempo.audio reads 2/3 of the declared tempo
  cause: the row lags by one bar of the base ts and ignores meter_plan; the audio autocorrelation locks to the dotted-quarter of the 6/8 section
  check: pattern_audit.groove_pocket_lock(score) with ts set to each meter in the plan
  fix: set the base ts to the longest section's meter (the meter_plan still carries the real plan) and record a measured skip for tempo.audio with the ratio and the beat tracker value
  avoid: changing the meter plan to satisfy the row
  evidence: ghats_dawn preflight
- id: P17
  title: a revision must update the whole direction sheet and brief
  keywords: [direction sheet, composer brief, palette change, stale, instrumentation, research note]
  symptom: after swapping instruments the parts and staging were updated but the section text, story, idiom, expression, hits and brief still named the old parts
  cause: only the blocks the gate checks were edited
  check: grep the old part names across direction/, reports/ and composer_brief.json
  fix: after any palette change, rewrite sections[].music, story, pulse, hits, idiom, expression, harmony_plan, the brief's orchestration and evidence lines, and append the research note's decisions
  avoid: treating a passing gate as an updated sheet
  evidence: ghats_dawn rev 2, user asked why the sheet was not updated
- id: P18
  title: section bars in a mixed-meter score are base-ts bars for the preflight
  keywords: [meter_plan, start_bar, end_bar, preflight.arc, mixed meter, sections]
  rows: [preflight.arc]
  symptom: preflight.arc predicted the Finale at -90 dB
  cause: scripts read plan start_bar/end_bar with the base ts only, so bars of a 6/8 and 2/4 plan land past the end
  fix: write plan start_bar/end_bar as base-ts bars (beat/4+1) and keep start_s/end_s true; the real bars stay in meter_plan
  evidence: world_dawn_90
- id: P19
  title: a shipped preset copied without reading its sources
  keywords: [shipped hybrid, copy, sources, hybrid_pulse, trailer_impact, taiko, forbidden instruments, brief]
  symptom: a 'no Indian instruments' brief nearly shipped Indian and taiko layers
  cause: hybrid_pulse and trailer_impact layer culture-specific sources the preset name does not show
  fix: read every layer and source of a shipped preset before copying it into a brief that forbids instruments
  evidence: last_carriage 2026-12-18
---
