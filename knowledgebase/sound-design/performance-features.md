---
id: performance-features
title: What a sample format does not give you, and what each performance feature is for
domain: sound-design
status: unverified
sources: [sf2_spec_2_04, sfzformat_roundrobin, fletcher_rossing_physics_of_musical_instruments, guettler_bowed_attack, burred_piano_acoustics, ableton_multisampling_roundrobin]
used_by: [scripts/bank_performance.py, scripts/soundbank_build.py, scripts/instrument_engine/render.py, references/instruments-and-vocals/performance-features.md]
updated: 2026-12-01
---

> **Not verified.** The pages behind the sources were not opened while this was written: each statement is what the
> format specification and the instrument-physics literature are known to say about their subject. Every number here is a
> starting value until it is measured on a bank or a model (`scripts/soundbank_audit.py`, `scripts/realism_report.py`).
> The skill's own measurements of its bank path and its model path are in `references/instruments-and-vocals/performance-features.md`.

# What a sample format does not give you

## 1. The four things a note-on cannot express

A SoundFont 2 preset maps one key and one velocity range to one sample, and the player starts that sample on a note-on.
The format has no generator for any of the following, so a bank that holds one recording per key repeats the same
recording for every repeat, stops dead at its loop when the note ends, re-attacks every slurred pair, and sits at one
distance from the listener.

| Feature | What is wrong without it | What carrying it costs |
|---|---|---|
| Round robin | the same recording plays twice in a row, heard as a machine gun on a repeated note | one more take per key per variant, and a bank per variant |
| Key-off (release) samples | a released note is a cut or a loop fade, never the sound of the instrument being stopped | one recording per key of the stopping action |
| Legato transitions | a slurred pair is two attacks, which no bowed or blown player produces | one recording per interval, or per group of intervals |
| Microphone sets | the instrument sits at one distance and one angle whatever the cue asks for | one full set of takes per position |

`sf2_spec_2_04` defines the generators a preset and an instrument zone may carry; none of them triggers a second take, a
note-off sample, a transition or a second position. `sfzformat_roundrobin` shows the opcodes that do (`seq`, `rand`,
`lorand` variants), which is why an SFZ library can hold a round robin a SoundFont cannot.

## 2. Why a repeated note needs a second take

Two recordings of one instrument differ in the things a player cannot repeat: where the bow, plectrum or hammer lands, how
hard the contact is, how the room's early reflections arrive. On a string or a bar the contact point decides which modes
are excited — `fletcher_rossing_physics_of_musical_instruments` gives the mode excitation of a struck or plucked body as
a function of strike position and contact width, and `burred_piano_acoustics` measures the same for a struck string.

Consequence for a model: a second take is not a second recording, it is the same physics with the contact moved a little.
The mode balance shifts, the pitch and the level do not. A strike spread of zero is a hammer with no width, which no
instrument has; the small spread a take introduces is the modelled equivalent of a different contact.

## 3. What a key-off sound is

`guettler_bowed_attack` covers the start of a bowed note; the end is the complementary event and the same physics: the
string is damped by the finger, the bore is closed by the pad, the bar is caught. That event has its own transient, a
short broadband pulse that decays with the damping, and it is what a listener uses to tell a stopped note from a faded
one. Its length is set by the damper, not by the note: a hand on a string stops it in a few tens of milliseconds, a
sustain pedal lets a piano ring for as long as its own decay allows.

## 4. What a legato transition is

A slurred pair on a bowed or blown instrument is one continuous excitation with a pitch change, not two onsets: the bow
does not leave the string and the airstream does not stop. `guettler_bowed_attack` measures the transient of the onset
itself, which is exactly what a transition sample must *not* have. A transition is therefore recorded as the interval —
the spectral slide from the first pitch to the second — and the destination's sustain joins it once the slide is over,
which is why the join needs a crossfade and not an edit.

## 5. What a microphone set is

`fletcher_rossing_physics_of_musical_instruments` treats a radiating body as a set of sources whose contributions arrive
with different delays and amplitudes at a listener; two positions therefore differ in the balance of the body's
radiation and in the arrival of the room, not in the note played. For a model the same distinction appears as its
`voices`: a second pickup is a second weighting of the same modes, written in the instrument preset.

## 6. Starting values the skill uses

| Number | Value | Where it comes from |
|---|---|---|
| release gain under the note | -6 dB | starting value: loud enough to be heard under the note's own ring, quiet enough not to be a second note |
| release hold | 140 ms | starting value: a damper's own decay is tens of milliseconds; the hold keeps the sample alive past the note |
| legato window | 40 ms | starting value: the gap under which two notes are heard as one stroke rather than two |
| legato crossfade | 30 ms | starting value: the shortest ramp that does not read as a step |
| model variation between takes | 0.12 | starting value: enough that a repeat is not the same waveform, small enough not to change the instrument's colour |
| microphone passes | 4 | starting value: a cost limit, one render per set |

None of these is a measurement of a real recording. They are the numbers a piece inherits and may replace, and a piece
that changes one writes its reason beside it.
