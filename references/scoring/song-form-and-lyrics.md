---
title: Song form and lyrics
summary: How a song is built (verse, chorus, bridge; the Tamil pallavi, anupallavi and charanam), how words are set to notes so they sing naturally, and the lead sheet a real singer reads.
tags: [song, lyrics, words, verse, chorus, bridge, pallavi, anupallavi, charanam, text setting, syllables, lead sheet, tamil]
load_when:
  - the plan says singing is "lyrics for a real singer"
  - a request asks for a song, a jingle or a film song
  - a vocal line needs words, or words need a tune
---

# Song form and lyrics

The engine's voice sings sounds (vowels and syllables, `references/instruments-and-vocals/vocal-engine.md`), not words:
it has no language and no text setting. So a song with words is delivered as two things: the instrumental track with a
guide melody (sung on vowels or played by an instrument), and a lead sheet that a real singer reads, with every syllable
under its note (`scripts/notation_export.py --musicxml`, from each note's `lyric`). Say this in the plan
(`singing: lyrics for a real singer`) so the person knows what they will get.

## 1. Forms

| Form | Sections | Where it is used |
| --- | --- | --- |
| Verse and chorus | intro, verse, chorus, verse, chorus, bridge, chorus, outro | most pop, film and jingle songs |
| Pallavi, anupallavi, charanam | pallavi (the refrain), anupallavi (a second idea, usually higher), charanam (verses), each returning to the pallavi | Tamil and other South Indian film and classical songs |
| Strophic | the same tune for every verse | folk songs, lullabies, hymns |
| AABA | two statements, a contrasting bridge, the statement again | standards, some ballads |
| Jingle | a hook of 3 to 8 seconds, said once or twice | ads, logos, ringtones (`short-form-and-ringtones.md`) |

What each section does:

- **Verse / charanam:** tells the story. Lower and more speech-like, the same tune each time, new words each time.
- **Pre-chorus:** lifts toward the chorus: the tune climbs, the chords move faster, the rhythm tightens.
- **Chorus / pallavi:** the idea the song is about, the same words every time, the tune's peak and the title. It
  comes early (within the first 30 to 45 seconds in a film or pop song) and comes back at least three times.
- **Anupallavi:** in the Tamil form, a second idea above the pallavi, which leads back to it.
- **Bridge:** something not heard yet (a new chord, a quieter or a bigger moment) before the last chorus.
- **Interludes:** in Tamil film songs the instrumental pieces between pallavi and charanam (the BGM interludes) are
  often where the composer's own colour shows: a flute or nadaswaram solo, a rhythm break, a violin run.

Plan the form in the plan's `what_happens` in plain words ("0:30 the chorus: the title line, the highest notes"), and
in the composer brief's `form` in musical terms.

## 2. Setting words to notes

1. **Speak the line first.** Say it aloud at the song's tempo and tap where the weight falls. The tune's strong beats
   go on those syllables.
2. **One syllable, one note** for most of the line; stretch a syllable over several notes (a melisma) only on an open
   vowel at a line's end or on the word that matters most.
3. **Long notes on open vowels** (a, aa, o, oo, e), never on a closed sound (a stop such as "k" or "t", or "i" in
   "sit"). A singer cannot hold a consonant.
4. **The highest note on the most important word**, usually the title in the chorus.
5. **Leave breaths.** A rest at least every two bars at a slow tempo, every bar at a fast one.
6. **Rhyme where lines end**, and keep the number of syllables of matching lines close, so the second verse fits the
   first verse's tune.

## 3. Tamil text setting

Tamil has no strong word stress like English: syllables carry nearly even weight (`knowledgebase/cultures/tamil-mixing.md`,
read in source). So:

- **Count syllables, not stresses.** Long vowels (aa, ii, uu, ee, oo, ai, au) take about twice the time of short ones
  (a, i, u, e, o); put long vowels on long notes and on strong beats.
- **The first syllable of a line** usually lands on the tala's first beat or just after it (an eduppu, the point where
  the line enters, which can be on the beat or after it, `knowledgebase/cultures/tamil.md`).
- **Fast lines** (kuthu and dance songs) set one short syllable per sixteenth; keep the consonant clusters on the
  beats where the drums leave room.
- **A word never splits across a breath.**
- Have a Tamil speaker read the lyric against the tune before recording; natural flow in Tamil is easy to break from
  written rules alone.

## 4. Writing the lead sheet

Each note of the vocal part carries its syllable in `lyric`; a word spread over several notes uses hyphens
(`"ka-"`, `"-da-"`, `"-lae"`), and a held melisma puts the syllable on its first note only:

```json
{"name": "lead_vocal", "instrument": "voice", "role": "vocal",
 "notes": [{"t": 0, "d": 1, "p": 64, "v": 80, "lyric": "en"},
           {"t": 1, "d": 1, "p": 67, "v": 84, "lyric": "kaa-"},
           {"t": 2, "d": 2, "p": 69, "v": 90, "lyric": "-dhal"}]}
```

`python scripts/notation_export.py <score> --musicxml out/lead_sheet.musicxml` prints the words under the notes, ready
for MuseScore or a singer. Keep the lyric text itself in the project (`direction/lyrics.md`), with the section names,
so the person can read and change it without the score.

## 5. Check it

- The chorus comes back at least three times and holds the title (`critique.hook` reads the tune's returns).
- Read the lyric aloud over the sketch (`scripts/sketch.py`): every long note on an open vowel, no word cut by a breath.
- Ask the person: "Do the words sit naturally?" A native speaker of the language is the only real check.
