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
- `pipeline.py --max-attempts 5`: ran 2026-12-11; stems 0 FAIL, mix written (82.5 s, -16.3 LUFS, -1.50 dBTP), master v01 certified.
  The run was stopped by the user during stage 5b, so the 7.1.4 deliverable was never written.
- `listen.py`: measurements only. Nothing was heard; no ear claim.

## Spatial review: why this cue is a wall of sound, not a room (2026-12-11)

The critique is right: strong epic scale and immersion, only moderate pinpoint localization. Measured, not guessed:

- **One depth plane.** `spatial.distance` is 3.30 m on 15 parts and 3.52 m on 5 (spread 0.22 m). Every stem therefore
  gets the same air damping (`space.distance.air_damping 0.45`, `min_cutoff 2200`), the same pre-delay law
  (`base_ms 14` + 2.5 ms/m) and the same wet/dry. Distance is the strongest localization cue in the engine and it is constant.
- **Vertical is three shelves.** Elevations are only 0 / 18 / 34 deg (13 / 5 / 3 parts), and `immersive.height_by_role`
  adds 0-38 more by role. SP02 already warns that 20-35 deg reads as ear-level in dense passages.
- **Azimuth without separation.** 20 parts on a 280 deg arc but with five duplicated azimuths (-90, -60, -30, 60, 110);
  `widen_by_role` adds 0.2-0.4 width to pad/chord/counter, and VSCO is `recorded_wet` so each part keeps a recorded
  stereo pair. A 1-2 m wide stereo source cannot be pointed at, however it is panned.
- **One room over everything.** 14 stems send 0.08-0.20 into the single 1.4 s forest room, so the diffuse field is uniform
  and it outweighs the small direct-field differences.
- **The bed is inverted.** `forest_night` has no `spatial` block (plain pan) and `binaural.bed: false`, so the tree/insect
  bed is a near, wide, plain-panned element - and it is the stem carrying the sub. The farthest thing in the scene is mixed
  as the nearest.
- **Weight is bought with copies.** 50 of 66 celli+bass simultaneous slots are the octave; violins and violas share the
  same pitches on 54 slots; 9-14 parts sound at once at neighbouring azimuths and identical radius, so they fuse.
- **The deliverable itself:** `immersive.engine hoa_bus`, order 5, decoded to `stereo_bs775`. Low-order Ambisonics in
  stereo is diffuse by construction: it buys scale and immersion, and it inherently blunts pinpoint localization.
  That trade is a design decision, not a bug - if pinpoint matters, the stereo master must not be the HOA decode.

Lessons added: `SP06` (one distance = one depth plane) and `A12` (octave/unison doublings at one distance fuse into a mass).
`lessons.py check`: 95 lessons, 0 problems. Not yet applied to the score.

## v2 render (2026-12-11, render_v2.log)

Staging, mix, treatment, trajectories applied (see commit). Render: 2015.2 s, stems 0 FAIL 0 WARN (21/21, cached), master -16.0 LUFS / -1.5 dBTP, 237 PASS 46 WARN 3 FAIL. Uncertified: `out/_draft_jaguar_vsco.wav`; `out/jaguar_vsco.wav` untouched (gate did not certify).

**3 FAILs (reported, not relaxed):**
- `clicks`: 1 click event (high-pass MAD 1, LPC 1) — likely a stem onset.
- `stereo.correlation`: +0.12 (floor +0.15) — centre cancellation.
- `imm_foldown`: mono fold-down +3.2 LU vs stereo (limit 3) — phone-speaker thinning.

**Bed fix (this pass):** the ambience bed was inaudible after staging because the env preset's layers already carry 6-20 m distances, then a track-level `spatial.distance 16 m` was applied again: 1/(1+falloff*(d-1)) = -18.6 dB vs -1.9 dB at 1.5 m, plus a 7.6 kHz low-pass over the 3.3-6.2 kHz insect wall. Moved the bed to 2.0 m and `level_by_role.environment` -12 -> -16.5 so the net gain returns to the v1 -20 dB (LP 14.7 kHz). Lesson `SP07` added. `presets.py validate` clean.

** fx_plan (step 4.9g):** not yet written in STATUS.md; the per-stem/per-section fx decisions are recorded only inside the presets and `inst_eq` of the mix preset. To be filled before certification.

**Not heard:** listen.py measurements only; no ear claim. 10-channel deliverable target: `immersive_5_1_4` (output_targets in mix preset); the last written multichannel file is `out/_draft_jaguar_vsco_immersive_7_1_4.wav` from the earlier pass.

## fx_plan (step 4.9g) — creative fx, project-specific

Every stem and section carries a written treatment; dry stems are named with a why.

- @melody (horns marc + violins stac): tape saturator + slapback ping-delay on the chase/climax (22-68 s), stereo width on the climax. Why: brass hero needs grit and space to read as cinematic lead.
- @pad (violins trem + synth cluster): shimmer on the climax (43-73 s) + air across. Why: lift the tension pad into the upper register at the peak.
- @chord (violas, celli legno, horns sus, trombones): tape wobble + 1.12 width across. Why: glue the chord bed and add analogue movement.
- @counter (flute-run as violin): dotted 1/8 delay across. Why: separate the run line from the strings.
- @bass (celli + contrabass): tube saturator + compressor on the chase. Why: punch and weight for the pulse.
- @drum (timpani, bass drum, conga): transient shaper (+3 attack, -2.5 sustain) + compressor across. Why: snap and control.
- jag_synth_breath: filter-sweep riser 0-43 s + tremolo (rate 0.5->8 Hz) + doppler. Why: the moving overhead colour.
- jag_synth_drone: phaser + shimmer. Why: slow evolving tension.
- jag_synth_cluster: air + tilt_eq (darken). Why: keep the cluster from clashing with the trem pad.
- forest_night: slow phaser on the insect wall. Why: movement in the bed.
- mastering: tape saturator + upward comp + 1.08 width. Why: glue and lift.

Dry by design: jag_violins_harm (fx role, already a shimmer-treated solo line — second room would muddy), jag_celli_marc (bass, corrective law only).

## Creative pass (2026-12-11, render_v3.log)

Creative fx applied per the fx_plan above (tape saturation, slapback delay, shimmer, tape wobble, dotted delay, tube comp, transient shaper, filter-sweep riser, phaser) + mastering glue; back azimuths pulled 10 deg inward. Render: 1388.9 s, stems 0 FAIL 0 WARN, 238 PASS 45 WARN 2 FAIL.

**Result vs previous pass:** clicks FAIL resolved (1 -> 0). But the added stereo width/delay pushed decorrelation the wrong way: stereo.correlation +0.12 -> +0.05 (floor 0.15), imm_foldown +3.2 -> +3.5 (limit 3). The creative widths (1.25/1.12) and delays are the cause. Trade-off: more cinematic colour vs mono compatibility.

**Not yet decided:** tighten the widths/delays to recover correlation (costs some of the new colour) or accept the 2 FAILs. Gate says stop retrying; reported here.

## v04 update (2026-12-11) - latest workflow + bass/loudness/cue
- hollywood_stage shipped preset fixed (carve_db -4.0, max_boost_db 12.0 added); presets.py validate clean.
- metadata.json filled (attcheck / Black Jaguar / 2026); performance.json filled from template stub (round-robin/release/legato for VSCO).
- Bass fixed: bass HP 35->22 Hz (contrabass fundamental ~32 Hz was cut), lowshelf +2.5 dB at 85 Hz, level_by_role bass -6->-1 (above drums), basses gain -6->-2, distances 5.2/6.8->3.5/4.0 m, basses_stac chase/climax velocity +10, celli_sus rebalanced to dynamics. Sub now carried by basses+drums, not only forest bed (realism.sub_weight 13 dB loss is the measurement).
- Loudness fixed: master -16->-14 LUFS, tone neutral->theatrical (low shelf), mastering crest_floor 8 + highpass 22 + virtual_bass on, master glue adds bus comp + stronger upward comp (crest 18 dB -> target <12 dB). Previous measured -17.16 LUFS vs -16 target, crest 18.1 dB.
- Cue arrangement: flutes_run -48/6 -> -68/18 (z_separation 20deg FAIL -> 40deg+16 elev), horns_sus 38->50 (in range), trombones_marc step voice-leading (parallel fifths), flutes_run d capped 0.5 (playable), violins_trem 86 overlap shortened, tempo.audio measured skip recorded in score gate. Mix hero/support: melody -1, bass -1, drums -4, pad -11, env -18; lead_carve masking on, bass dry send.
- Sheet: meter considered added, palette added (4.9e), instrumentation per-part 21 entries (4.3b), expression cues distinct per section, predicted_gate_conflicts declared (tempo.audio, roughness_partials, z_separation), delivery aligned to score stereo+immersive_5_1_4, loudness -14.
- fx: presets/fx/ authored (11 files), mix fx table + mastering reference names; mix_schema.fx_problems empty, all chains resolve.

## v05 high-tension arc (2026-12-11) - user critique applied
- Whistle removed: jag_violins_harm (p93 overhead solo) and jag_synth_breath (p93-96 highs) deleted from the score. No notes above p92 except violins_trem staccato peaks; overhead tension moved to mid register.
- Invented instruments (declared INVENTED, instrument/2, starting values): jag_invented_gong (low tuned stone gong, replaces sine drone as sub body, 8 harmonics/2% noise) and jag_invented_thorn (mid snarling filament, metallic bow noise 12%, replaces harm+breath, notes transposed -24 into p62-75, plus Eb clash crumbs p73/75). Both authored project-owned; old synth presets kept but unused.
- Bass boosted theatrical: level_by_role bass +1, lowshelf +4 dB, basses gain 0, celli -1.5/-2.5, theatrical block on, virtual bass drive 6/gain -6, master theatrical.
- Tension arc A13 applied (new lesson "high tension is an arc, not a level"): celli marc chase split into 16ths with Eb rubs (40 splits), conga syncopated +0.5 off-beat, violas Eb every 3rd, horns Ab tritone in climax, creep LP sweep 250->8000 Hz 0-22 s on @bass, suck-back dynamics (beat 94 -> 0.22 then slam 96), escalation braam reverse swell + riser sweep + distortion/saturation build to beat 124 = 100%, hard cut at beat 152-153 (1.0 -> 0.08) then near-silence before forest returns.
- Transitions (user-requested SFX, project-authored from shipped starts): sfx:jag_whoosh (beat 46), sfx:jag_riser (beat 90-95), sfx:jag_boom (beat 152 cut). Seconds tuned so tails finish; riser tail WARN remains (recipe ends -10 dB, advisory).
- Preflight: 0 FAIL, 12 WARN (advisory tension/parallels/roughness as predicted). Render: render_v05.log.
