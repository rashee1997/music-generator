# SPDX-License-Identifier: AGPL-3.0-or-later
"""voice_engine - recorded voice as a part: voiceover, podcast, ads, dialogue, audiobook, recorded and sung vocals.

A voice is a recording, so it enters the score the way any recording does (audio_clip.py): an instrument preset holds
the file, its source and its licence, and every note of the track is one clip. What a voice adds is treatment and
judgement, and both are data:

    detect.py   where the speech is, the breaths, the plosive pops, the mouth clicks (numpy only, so clip layers and
                a plugin can call it without the mix engine)
    ops.py      the corrective processors behind the voice_* plugins: noise reduction, EQ, de-breath, de-plosive,
                de-click, de-reverb, and the level to a target with a true-peak ceiling
    measure.py  the measurements an agent reads in words: loudness, true peak, clipping, noise floor, sibilance,
                plosives, breath level, mouth clicks, speaking rate, and against the music under it the loudness
                difference and a speech intelligibility index
    duck.py     music under a voice, turned down by what it takes to keep the voice a set number of LU above it
    preset.py   the `voice` preset kind (references/data/presets/voice/): chain, level target, ducking and check limits

A `voice:<instrument preset>` track renders as its recorded clips, through its voice preset's chain, brought to the
preset's loudness target (render.py). Every number a preset or a check uses names its source in the preset or in
references/instruments-and-vocals/voice-tracks.md, or is marked "starting value".
"""
