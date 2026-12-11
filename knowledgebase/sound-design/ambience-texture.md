---
id: ambience-texture
title: Ambience texture - random containers, granular clouds, feedback delay networks and shimmer
domain: sound-design
status: partly-sourced
sources: [https://docs.unity3d.com/Manual/AudioRandomContainer-fundamentals.html, https://splice.com/blog/audio-soundscape-for-video-games, https://www.gamedeveloper.com/audio/video-game-audio-under-the-hood-eon-altar-ambience-system, https://www.asoundeffect.com/game-audio-immersion/, https://cmtext.indiana.edu/synthesis/chapter4_granular.php, https://www.sfu.ca/sonic-studio-webdav/handbook/Gran.html, https://en.wikipedia.org/wiki/Granular_synthesis, https://www.dsprelated.com/freebooks/pasp/FDN_Reverberation.html, https://ccrma.stanford.edu/~jos/pasp05/Choice_Delay_Lengths.html, https://www.soundonsound.com/techniques/creating-shimmer-reverb-effects, https://www.soundonsound.com/reviews/eventide-shimmerverb, https://www.valhalladsp.com/shimmer/ValhallaShimmerNotes.pdf, https://www.dafx.de/paper-archive/2026/papers/DAFx26_paper_05.pdf]
used_by: [scripts/texture.py, references/spatial/ambience-texture.md]
updated: 2026-12-11
---

> **Not verified** in places: `read in source` means the page (or its search summary) was read on 2026-12-11;
> `computed` was measured with this skill's code; `starting value` is a modelling choice of this skill, not measured.
> Roads, *Microsound* (MIT Press, 2001, pp. 20-28) is cited through the Wikipedia article, not read.

# Ambience texture

How a recorded or generated place avoids audible repetition, how a granular cloud is built, and how a feedback delay
network (FDN) and a shimmer make a long, unreal space. The rules that use these facts are in
`references/spatial/ambience-texture.md`.

## Repetition and the random container

| Fact | Status |
|---|---|
| A short ambience loop is detected as a loop quickly; a loop bed should hold as few distinguishing features as possible | read in source (Splice; Eon Altar write-up) |
| A random container plays a pool of clips in random order; *Avoid Repeating Last* sets how many items play before one may repeat; *Shuffle* plays every clip once before any repeats | read in source (Unity Audio Random Container) |
| Randomised volume and pitch per play add further variation | read in source (Unity) |
| A bed plus sporadic one-shots at random times and places is the common structure (birds, wind, grass over a continuous bed) | read in source (Splice; A Sound Effect, game audio immersion) |
| Equal-power crossfade: gains sin/cos keep summed power constant for uncorrelated signals; equal-gain (linear) keeps it for identical ones | from memory (standard result) |

## Granular synthesis

| Fact | Status |
|---|---|
| A grain is a short enveloped burst of 1-100 ms; 10-100 ms in teaching texts | read in source (Wikipedia; Indiana University CMT) |
| Typical grains 10-30 ms, under 50 ms | read in source (SFU handbook, Truax) |
| Densities of about 100 to 2000 grains per second (several hundred to several thousand) | read in source (Indiana; SFU) |
| Similar grains fuse into a pitched sound; varied grains into a noise-like texture | read in source (Indiana) |
| Asynchronous (stochastic) scattering is the form associated with dense clouds | read in source (SFU) |
| First computer implementation by Roads, 1974 | read in source (Wikipedia, Microsound) |

## Feedback delay networks

| Fact | Status |
|---|---|
| Jot's FDN is considered among the best choices for high-quality artificial reverberation, and lets the reverberation time be set per band | read in source (Smith, PASP, FDN Reverberation) |
| Delay lengths are chosen mutually prime: the lossless prototype runs longest before its response repeats, and lines share fewer modes | read in source (Smith, choice of delay lengths) |
| A Hadamard feedback matrix has entries +-1 (scaled), orthogonal rows, order 1, 2 or a multiple of 4; a Householder matrix feeds every line from every other | read in source (Smith) |
| Per-line loss for a T60: g = 10^(-3 M / (T60 fs)); a one-pole low-pass with pole p = ln(10)/4 log10(g) (1 - 1/a^2), a = T60(pi)/T60(0), makes the high band decay faster | from memory (Jot's method as given by Smith, PASP) |
| Individual feedback combs sound poor; cross-coupled ones can sound good; tuning remains partly trial and error | read in source (Smith) |
| An 8-line network of this form, asked for T60 2.0 s at one band, measures 2.00 s (Schroeder backward integration, -5 to -35 dB) | computed (`texture.fdn`) |

## Shimmer

| Fact | Status |
|---|---|
| Shimmer is a pitch-shifted reverb tail in a feedback loop; +12 semitones with feedback of 0.5 or more is the classic sound | read in source (Sound On Sound) |
| Pitch shifters inside the feedback loop give a more complex result than shifting only the tail | read in source (Sound On Sound review of Eventide ShimmerVerb) |
| A loop of cascaded diffusion stages and pitch shifters is a known design | read in source (Valhalla Shimmer notes) |
| Non-linear or time-varying stages inside an FDN no longer preserve the T60 strictly and may alias | read in source (DAFx 2026, Dal Santo and Pi) |
| Unrolling the loop into passes (shift, reverberate, scale by the feedback) keeps the base decay as asked | starting value (this skill's choice) |

## Ethereal

There is no measured definition of an ethereal place. The traits the engine aims at (sustain without attacks, movement
below 0.1 Hz, an octave-and-fifth halo, a decay of 5-10 s with a soft top, no fixed place) are starting values of this
skill, to be judged by ear and by the director's review.
