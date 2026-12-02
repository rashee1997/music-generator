# The native sampler: multisampled libraries on the CPU

`scripts/sampler_engine/` plays an SFZ library from a part's instrument preset. It is the engine for every `sfz` block
unless the block asks for `"engine": "sfizz"`. It reads the library's own mapping and adds what makes a sampled part
sound played: crossfades between recorded dynamics, a dynamics curve that moves the timbre inside a held note, round
robin, keyswitches, key and duration splits, and held notes of any length.

## 1. The block

Every default below is data: `references/data/presets/sampler/sampler.json` (`defaults`, and `steady` for the held-note
loop), with its provenance; a project overrides a key in its own presets folder (`sampler/sampler.json` under it), a block for one part.

```json
"sfz": {"library": "vsco2_ce", "patch": "ViolinEnsSusVib", "engine": "native",
        "vel_xfade": 16, "dyn_xfade": true, "dyn_depth": 0.6,
        "splits": [{"patch": "SViolinVib", "keys": [87, 127]}],
        "trim_db": -10.2, "tail_s": 3.0}
```

| Key | Does | Default |
|---|---|---|
| `engine` | `auto` (sfizz when installed, else native), `native`, `sfizz` | `auto` |
| `vel_xfade` | velocity units across which two adjacent recorded layers crossfade with equal power; `0` is the hard switch | 16 |
| `dyn_xfade` | the track's dynamics curve moves the layer while a note sounds (a mod-wheel crossfade) | false |
| `dyn_depth` | share of the velocity range a full curve swing moves the layer | 0.6 |
| `round_robin` | cycle `seq_position` takes and draw `lorand`/`hirand` takes from a seeded generator | true |
| `keyswitches` | articulation name to keyswitch key, for `-KS` patches; a note's `art` selects the group | none |
| `splits` | other patches that take notes first: `keys` [lo, hi] and an optional `min_dur_s` | none |
| `loop` | loop the steady part of a recording under a note held past it; `false` plays the recording as it is | `auto` |
| `trim_db` | the stem level, set from a measurement (section 4) | 0 |

## 1b. Recorded or General MIDI: one score, both ways

`scripts/sampling.py` decides, for every part with an `sfz` block, which engine plays it. The mode comes from
`pipeline.py --sampling`, else the score's `"sampling"`, else `auto`:

| Mode | A part with an installed library | A part whose library is not installed |
|---|---|---|
| `auto` | plays the recording | plays the preset's `gm` program; printed, in the render report, `preflight.sampling` WARN |
| `recorded` | plays the recording | the project gate blocks with the install command |
| `gm` | plays the preset's `gm` program | plays the preset's `gm` program |

A block's `"fallback": "gm"` lets that part fall back even in `recorded` mode. A library that is installed but has no patch
of the named name is an error in every mode: a typo never changes the sound. Every sampled preset keeps a `gm` program and
the GM-only realism keys (`velocity_timbre`, the `family` laws): the recorded path ignores them, the GM path needs them.
`preflight.sampling` FAILs a part that would fall back with no `gm` program. The stem cache keeps the two renders of a part
apart, so switching modes never returns the other mode's audio.

## 2. What each feature does to the sound

- **Velocity crossfade.** Between two recorded dynamics the engine plays both and crossfades them over `vel_xfade`, so a
  rising velocity brightens the part through the recordings themselves, with no step at a layer boundary.
- **Expression crossfade.** With `dyn_xfade`, a crescendo written as the score's or the track's `dynamics` curve moves a
  held note from the soft recording towards the loud one while it sounds. The level follows the same curve as CC11 does
  on the sfizz path (`render_natural.DYN_RANGE_DB` across the curve), so a decrescendo darkens and softens a note without
  dropping it out.
- **Round robin.** A repeated note takes the next recording of the same note; the choice is deterministic per render.
- **Splits.** A section patch plays up to its top note and a solo patch above it; a sustain patch takes the long notes of
  a spiccato part (`min_dur_s`), as a player bows a note the run lands on. The first split that takes a note plays it; the
  block's own patch plays the rest.
- **Held notes.** The engine finds the steady part of each recording (the frames within 9 dB of the level held through its
  middle, falling less than 6 dB end to end) and loops inside it, phase-aligned, when a note is held past it. A recording's
  own release is never played in the middle of a note, and a decaying note (piano, harp, a hit) is never looped.
- **Pitch.** Cubic Hermite interpolation at the ratio the key and the note's `c` (cents) ask for.

## 3. Libraries

`vsco2_ce` (VS Chamber Orchestra 2 Community Edition, CC0) is registered in `references/data/presets/sfzlib/`: strings,
brass, woodwinds, keys and percussion in stereo, with two to four recorded dynamics on most sustained patches and round
robin on short articulations. Install the parts a piece needs into the project:

```
python scripts/sfz_libs.py get vsco2_ce --project <dir> --part core,strings,brass,keys,percussion --yes
```

The other catalogued libraries (`sso`, `vcsl`, `freepats`, the pianos) play through the same engine. `python
scripts/sfz_catalog.py recommend <score> --project <dir>` lists what a score could use.

Choose the patch per articulation (sustain, spiccato, pizzicato, tremolo) and check the range: `preflight.range` reads the
patch and its splits, and `sampler_engine.sfz.ignored_opcodes(path)` lists any opcode of a patch the engine does not play.

## 4. Setting the level

A library's stems sit at their own level. Measure, then trim:

1. render the part once with `trim_db: 0`;
2. compare its integrated loudness with the level the part needs (the GM stem it replaces, or the balance the mix preset
   was certified at);
3. write the difference as `trim_db`, with the two numbers in the preset's `sources`.

`projects/antigravity_theme_after/presets/instruments/` holds a worked set: every orchestral part, its patch, splits and
measured trim.

## 5. Gate rows that read a sampled part

| Row | What it reads |
|---|---|
| `preflight.range` | every note inside the patch or one of its splits |
| `stem.dropout` | a hole inside a sounding note (a held note past an unlooped recording would show here) |
| `stem.edge` | a part that stops before its last written note ends (a short articulation on a long note) |
| `stem.tick` | a periodic onset grid that the written notes do not explain |
| `realism.velocity_response` | a part's brightness following its written velocity |
