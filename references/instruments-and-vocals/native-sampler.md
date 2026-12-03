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

## 1c. Connected notes: legato, glide and the pedal

A sustained recording starts with its own bow or breath attack, and many ensemble takes bloom for 0.3 to 0.7 s before they
reach their held level. Played note after note, that is a part of separate starts ("tan ... tun") where the GM design plays
one connected line. Three things make a recorded part connect:

| Block key | Does |
|---|---|
| `"legato": true` (or a dict of overrides) | notes written as one stroke join: the new note starts as the previous one ends, the two crossfade (equal power between pitches, linear on a repeated pitch), the new note starts where its recording has settled instead of at its attack, and its pitch slides in from the previous note for steps up to `glide_max_semitones` |
| the part's `gm` name (piano, harp, celesta, mallets) or a track's `pedal` | a sustain pedal pressed through each harmony and lifted at each change, exactly as the GM path presses it (`humanize_engine.articulation.auto_pedal`); a note written to end under it lets go when it lifts |
| the patch itself | a part the GM design plays as connected notes takes a sustain patch; a spiccato patch is for notes written `staccato` |

A key struck again while it is still down replaces the earlier strike, as it does on the GM program: the earlier note lets go
over `retrigger_release_s` (0 stacks them). A pulse written as notes held to the end of the bar and struck every beat would
otherwise sound as three or four out-of-phase copies of one pitch.

What joins: a note that starts within `max_gap_s` of the previous note's end (or while it sounds), within
`max_interval_semitones`, at least `min_note_s` long, with an articulation not in `never_join_art`, and that overlaps the earlier note by no more than `max_overlap_s` (notes held
together are a chord, not a hand-over). A chord changing joins voice
by voice, nearest pitch first. A leap, a rest, a short note and a staccato mark start a new bow. All numbers are in
`references/data/presets/sampler/sampler.json` `legato`, with their provenance, and a block overrides any of them:

```json
"legato": {"crossfade_s": 0.06, "glide_max_semitones": 0}
```

Check a recorded part against its GM design (render the piece with `--sampling gm` and with `--sampling recorded`, keep both
stems folders):

```
python scripts/helpers/sampling_parity.py <gm stems> <recorded stems> --score scores/x_score.json
```

It prints, per part, the share of written time the part is silent and the onset burst above 3 kHz, and FLAGs a recorded part
that is further from the GM design than `parity` in `sampler.json` allows. Advisory: it says a part differs, not which sounds
better.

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

## 1d. A written bend (`gl`, `gs`)

A note written with `gl` (cents) starts that far off pitch and slides in over `gs` seconds along the same curve as the General
MIDI path (`slide = gl * (1 - age/gs)^2`), so one score bends alike in both modes. The numbers (default `gs` 0.14 s, the
curve power, the largest bend 1200 cents, the shortest and longest `gs`) are `bend` in
`references/data/presets/sampler/sampler.json`. A recording is bent by resampling, so its timbre moves with its pitch: use it
for cents to a few semitones (a scoop, a fall, a meend), and a larger slide on a modelled or GM part. The per-note `c`
(cents) plays too. Renderer natural-17.
