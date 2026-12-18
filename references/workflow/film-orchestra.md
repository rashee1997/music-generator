# The film orchestra

A template for orchestral film cues: which families, how big each section is, where it sits, and how film writers
voice and double. The data is `references/data/presets/orchestra/film_orchestra.json`; every number is a starting
value, not a rule for a given cue.

## The families

| Family | Sections (players) | Seat on `decca_tree_scoring` (x, y m) |
|---|---|---|
| Strings | violins 1 (16), violins 2 (14), violas (12), celli (10), basses (8) | front: violins left, violas and celli right, basses behind the celli |
| Woodwinds | flutes, oboes, clarinets, bassoons (3 each) | centre, behind the strings |
| Brass | horns (6), trumpets (3), trombones (3), tuba (1) | back row: horns left, trumpets centre, low brass right |
| Percussion | timpani, 3 players | back wall |
| Keys and harp | harp, piano or celesta | stage left |

A sampled section already holds several players (VSCO, SF2 ensembles). Write one track per section, not one per player.

## What the check does

`preflight.film_sections` (`scripts/media/film_sections.py`, with `scripts/film_sections.py` retained as a legacy
import) looks at a cue that reads as orchestral film music: its
`piece_type`, mix, space or title says cinematic, orchestral, film or trailer, it uses `decca_tree_scoring`, or it has
three families or more. If one of strings, woodwinds, brass or percussion is missing, it **warns**. It never fails.
Leaving a family out is a musical choice. Say so in the score and the warning goes:

```json
"sections_omitted": {"brass": "a quiet string elegy; brass would weigh it down"}
```

## Voicings

- **Big tune:** violins 1 and 2 in octaves, horns in unison on the tune, celli and basses on the bass. Trumpets join
  only at the peak.
- **Warm pad:** divided violas and celli, close position, middle register. Basses pizzicato or silent.
- **Heroic brass:** horns carry the theme; trombones and tuba hold the chords below; strings run figures above.
- **Tension:** high violin cluster or tremolo, low brass sustain, timpani roll. Woodwinds wait for the release.
- **Intimate:** a solo woodwind or solo cello over a thin string bed, no brass.

## Doublings

- A flute an octave above the violins lightens a tune; an oboe in unison sharpens it.
- A clarinet doubling the violas fills the middle without sounding like a new colour.
- Horns doubling the celli in unison make a bass line heroic.
- A bassoon with the celli or basses defines the low line.
- Harp or piano doubling a pizzicato line marks each attack.

## The stage

Put the cue on the scoring stage with a microphone rig (`references/spatial/mic-rigs.md`). The rig's seating table
places every section; parts it does not know take `spatial.stage_xy`.
