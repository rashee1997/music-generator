# World Dawn: STATUS
- [x] 0.x Read AGENTS.md, SKILL.md
- [x] 3.0 Lessons: `lessons.py find` run; applied: M12 (call level), M13/M14 (immersive/channel.bars), P15-P17 (sheet fully updated), E07 (vocal rows)
- [x] 3.2-3.5 Research: reports/research_upbeat_world_fusion_scottish_german_afro_indian_western_realistic_dawn_bird_ambience.md (KB + web, decisions listed)
- [x] 4.x Direction sheet, composer brief, emotion arc (Sunrise hopeful/calm, Jig playful/energetic, Polka playful/joyful, Groove energetic/passionate, Finale joyful/wonder)
- Development plan: the hook (held E, leap to A, turn G-E, climb C#-D-E) is stated by the fiddle in the jig (bar 7), taken by the pipes (bar 11), answered by the accordion, restated by the clarinet in 2/4 (polka), carried by the balafon and traded fiddle/clarinet in 4/4, then stated in A and lifted a whole tone to B in the finale (bar 55).
- Craft pass: hook = fiddle at 11.25 s; arc = hush, jig, polka, groove, finale (energy 0.3, 0.6, 0.7, 0.8, 1.0); density 5, 6, 6, 9, 14 voices, tuba only in the polka, pipes only in the jig; lanes: fiddle 1-3.5 kHz carries, others answer in its rests; contrast = bar and rhythm engine change at each boundary while the eighth note stays; ending = held B5 over a crash and room tail.
- Backends: fiddle, tuba, bass, piano, strings, brass, kit = GM SoundFont; bagpipe (approximation), clarinet, accordion, harmonium, bodhran, djembe, tabla, balafon = modelled synth:; choir and chant = vocal engine; air = synthesised biome env (bird bands ESTIMATE).
- Not checked: nothing auditioned unless listen.py ran; taste and the blend are not measured.

## Failure log
- Render 8 (first mix): 6 FAIL. env.medium_consistency: score.medium declared as the biome's (284.15 K, 89.9 kPa, 88 % RH). tempo.audio 64.0 vs 128 (exactly half; beat tracker 129.2): measured skip with the reason in the score's gate block (lesson M09/P16). pattern + pattern.track_flags_max: the groove looped (tabla 1 different bar in 36, balafon 3 in 32, flat tuba/pipes/harmonium velocity): varied keherwa cycle, djembe fills, balafon riff variants, phrase-arch velocities, long and short chant calls. spatial.z_separation (balafon/tabla 20 deg, clarinet/fiddle 20 deg): tabla 82->102 deg, clarinet elevation 2->18 deg. ambient_bed 6.1 dB jump at 76.5 s (M12): wind bed +4 dB so calls sit nearer 3 dB over it.
