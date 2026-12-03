# Ghats Dawn: STATUS
- [x] 0.x Read AGENTS.md, SKILL.md
- [x] 3.0 Lessons: `lessons.py find` run for the brief; ids applied: see session log (30 s piece, short-form rows, hybrid layer gain)
- [x] 3.2-3.5 Research: reports/research_ghats_dawn_new_year_fusion.md (decisions listed)
- [x] 4.x Direction sheet, composer brief, emotion arc (Mist calm/dreamy, Song hopeful/tender, Welcome joyful/wonder)
- Development plan: the hook (A to F# leap, then D-B-A fall) is stated bar 5, answered by the veena a step higher bar 7, lifted bar 9, restated in 4/4 bar 11 and climbed to D6 bar 14.
- Craft pass: hook = violin leap at 9.7 s; arc = mist, song, welcome; density 2-4, 6, 9 voices; lanes: violin 1-3 kHz, veena below, santoor/glass above 5 kHz; contrast = vacuum bar 10; ending = held D6 into tail.
- Backends: violin/piano/strings/choir = GM SoundFont; tanpura (approximation), ghatam, santoor, veena = modelled synth:; glass = hybrid (INVENTED); air = synthesised env.
- [ ] Render / gate / delivery: in progress
## Failure log
- Preflight note: `groove_pocket_lock` measures the autocorrelation at the score's base `ts` only and ignores `meter_plan` (a 7/8 base measured 0.23, 6/8 and 4/4 measure 0.43-0.45). The base `ts` is the 6/8 of the longest section; `meter_plan` still carries the real 7/8, 6/8, 4/4 plan. No threshold was changed. To confirm the plan is honoured in the render, check the bar map in the pipeline log.
- imm.surround_ratio fault (-11.4 dB vs window -9..-2): tanpura -24->-88, ghatam 38->80, piano -42->-60, strings -78->-102 deg.
- channel.bars (7.1) FC +9.4 dB at bar 8 (veena answer): veena trajectory 52->72 deg (bar 5), 30->45 (bar 11/14).
- channel.bars FC jump = violin re-entry at 16.25 s after resting 12.5-16 s (measured FC -41 dB then -24); veena move did not change it. Fix in notes: violin holds a pp A (beats 20-25.9) under the veena answer.
## Revision 2 (user: djembe instead of santoor, vocals, created nature instruments, cinematic, less congested ambience)
- santoor and GM choir removed; djembe (synth), timpani (synth), dew_mbira (INVENTED retuned mbira + droplet voice), canopy_glass (INVENTED hybrid: glass harmonica model + choir air), vocal engine: ghats_hum (mist), ghats_choir (sectioned cinematic), ghats_chant (answers djembe). Ghatam stops at the arrival; djembe takes over.
- Ambience thinned: bed -31 dB moved to 2.5-9 kHz (clear of the music's midrange), chatter layer removed, thrush bouts 7->4 and 5->2.5 per min, levels -26/-31.
