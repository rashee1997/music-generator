# Karimpuli: Black Panther in the Ghats - STATUS

State: stereo DRAFT only, UNCERTIFIED, NOT HEARD (listen.py did not run). 7.1, AmbiX 5th order and ADM BW64 are NOT rendered (they wait for a clean stereo gate).

Stem gate: 0 FAIL on all 22 stems (render 18).
Master gate (render 18): 5 FAIL
- groove_pocket_lock 0.23 < 0.3: the accent grouping changes every bar by design (the twist method).
- pattern 16 flags / pattern.track_flags_max (violins_trem 2 flags): not yet fixed.
- clicks 35 events (protected tier-1): sources are staccato brass, snare and chenda transients; a 2.5 ms sample-start fade (new sfz_py `onset_fade_ms`) did not clear it. Not fixed.
- tempo.audio 71.9 vs 144: half-time reading; the beat tracker says 143.6. Possible tier-2 relax with evidence, not yet done.

Attempts without a lower FAIL count at the master stage: 5 (renders 14-18). Per AGENTS.md the loop stops here and asks.

Applied from the reviewer notes: the last chord now rings 3.5 s into the forest. Not applied: upper-mid EQ, kick weight, biome high-shelf, shorter outro (the brief asks forest only to the end).
Backends: chenda uruttu/veekku, braam, contact_sub, violin_tense = hybrids (model + sf2); orchestra = VSCO 2 CE via sfz_py (recorded_wet); forest = modelled biome. All chenda values are ESTIMATE; no recorded chenda library; "Pulimurugan style" is a reading, not a sourced instrument fact.
