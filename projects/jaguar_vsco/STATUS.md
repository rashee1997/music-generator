# Amazon Jaguar (VSCO) — STATUS

VSCO (SFZ/recorded_wet) recreation of the Black Jaguar SF2 chase cue (`projects/jaguar_chase`).
Soul kept byte-for-byte: D minor, 134 BPM, D-Eb pulse, stare/build/chase/climax/close/outro,
night-forest bed, no animal voice/SFX. Only the backend changed: SoundFont -> VSCO 2 CE.

## Lessons first (Step 0)

- Lessons: E21 (gain_db not copied across backends), A10 (brass climax below v95 = polite), E12 (VSCO long notes need auto_loop), E18 (wet tail gate envelope), E11 (round-robin one take).
- References: `scoring-with-vsco.md`, `sfz-libraries.md`, `lessons-first.md`, `arranging-for-tension.md` S4, `soundfont-realism.md` (the SF2 side being replaced).
- Research: `reports/research_amazon_jaguar_chase_cinematic_vsco.md` (KB: cinematic-hybrid-scoring, tension-orchestration, brazil-turkic-mongolian; Evenant action cues).
- Backend: VSCO/SFZ `recorded_wet` for all orchestra parts; modelled `synth:` for the 3 tension layers. `listen.py` is measurement only (earshot not installed).

## Libs (symlink, not a copy)

`projects/jaguar_vsco/libs` is a symlink to `/f/music-generator-libs/ares_iron_rain/libs`
(verify: `ls -la projects/jaguar_vsco | grep libs`). Nothing was downloaded; the Strings,
Brass and Percussion parts just ride through the link. Woodwinds and Keys samples were never
fetched for ares either, so this piece uses no woodwind/key patches.

## SF2 -> VSCO map (every deviation said)

| SF2 part | VSCO instrument | art | Deviation |
|---|---|---|---|
| violins tremolo (to 92) | solo_violin | tremolo | section range ends D6; solo covers it |
| violins staccato | violins | staccato | - |
| violins harmonics | solo_violin | sustain | VSCO has no harmonics patch: a soft sustain stands in; the glass harmonic colour is lost |
| violas staccato | violas | staccato | - |
| celli marcato | celli | staccato | VSCO has no marcato patch; the ff staccato recording carries the attack |
| celli sustain | celli | sustain | - |
| celli col legno | celli | spiccato | VSCO has no col legno; the bounce is the closest recorded articulation |
| contrabass staccato/sustain | contrabass | staccato/sustain | - (solo bass, doubled by celli in the score) |
| horns/trombones | horn/trombone | staccato/sustain | velocities >= 80 lifted +22 so climaxes reach the brassy layer (v>=95); the SF2 original topped out at 95-97 |
| flute runs | solo_violin | sustain | Woodwinds not in the symlinked library: the run line is strings doubling |
| timpani | timpani | hit | - |
| bass drum (GM kit) | orch_perc | hit | kit slot 36 |
| conga (GM kit) | orch_perc | hit | kit slot 63; a different recorded percussion sound, not a conga |
| 3 synth layers + forest env | unchanged | - | modelled synths kept; env preset copied |

## Hollywood, not retro (what makes this a mockup, not a game loop)

- Dynamics are written velocity to recorded layers, not one-layer gain. No `velocity_timbre` anywhere (refused on `sfz:` by design, and unnecessary).
- Brass climaxes written at top velocity (v>=95 reaches the layer; the SF2 cue sat at 75-97, which in VSCO is mid-layer).
- One recording per articulation (`art` on every note); the SF2 `velocity_timbre` banding is gone.
- Doubling does the section work: celli + contrabass at the octave on the pulse, solo violin on top (flute would have doubled here - library has no woodwinds).
- Recorded room kept as recorded: send x (1-dryness), stereo pairs kept. Space preset is the night forest, small.

## Checks

- `notes_plan.py check`: 0 FAIL 0 WARN (close tension 0.55: its tension is the semitone transposition of the pulse, not a vertical clash, so no interval device is claimed).
- `composer_brief.py check --score`: PASS (hook on jag_celli_marc bar 9, beat 32; pedal/bed tracks in `copy_ok`).
- `presets.py validate`: all presets have their required keys.
- `preflight_lint.py`: 0 FAIL. WARNs inherited from the SF2 score (note collisions, parallel fifths, orch.range on horns_sus, tempo-map span) — see render log.
- `pipeline.py --max-attempts 5`: pending.
- `listen.py`: measurements only. Nothing was heard; no ear claim.
