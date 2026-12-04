---
title: Choosing a library
summary: The four questions before a download, so a part gets the source it needs and nothing more is fetched.
tags: [library, download, licence, catalog, sfz, bank, selection]
load_when:
  - a score names an instrument the engine has no preset for
  - deciding between a model, an installed bank and a download
  - a licence has to be read before a library is used
---

# Choosing a library - the decision an agent makes before downloading anything

A score names an instrument ("solo cello", "trailer brass", "glass harmonica"). Turning that into sound has three
sources of truth, in this order:

1. **A modelled preset** (`synth:<name>`) - no download, instant, and every one is checkable with
   `scripts/model_check.py`. Right for sketches, for instruments nothing samples (cristal baschet, theremin,
   singing bowl), and for parts that must be editable note by note.
2. **A bank already in the project** (`bank:<name>`) - no download, but limited to what is installed.
3. **A sample library** - a download of 100 MB to 4 GB, and the only way to get a real recorded performance.

Most parts should not trigger a download. Reach for one when the part is exposed, when the modelled version is the
weak link in the arrangement, or when the brief is explicitly "recorded" or "orchestral session". A download that is
not used by a part is waste, a licence hazard, and 4 GB of the user's disk.

## The four questions, in order

### 1. What does the part actually need?

Read the part, not the instrument name. A cello line of long sustained notes needs a legato patch with vibrato and
dynamic layers. A cello line that is 16th-note ostinato needs short articulations and round robins, and will sound
*worse* with a great legato bank. A pad is one note held for eight bars: it needs nothing but a good sustain.

| the part is | needs | does not need |
|---|---|---|
| sustained melody, exposed | legato, vibrato, 2+ dynamic layers | many articulations |
| rhythmic ostinato | staccato/spiccato, round robins | long legato |
| pad / bed | one good sustain, quiet dynamics | round robins |
| trailer hit / braam | one loud layer, sub | legato, keyswitch |
| solo line with expression | dynamic layers, vibrato, portamento | 12 articulations |
| bed under a dense mix | anything in tune | the best recording |

### 2. What is already here?

```
python scripts/library_catalog.py list --installed          # what libs/ holds now
python scripts/library_catalog.py needs cello               # what the catalogue offers for a family or instrument
```

`needs` merges by instrument, so a request for "strings" does not silently pull four string libraries. Read the
`installed` list before doing anything else: re-downloading a library that is on disk is the most common waste.

### 3. Is the licence usable for this project?

Two separate questions, and they are not the same:

- **`commercial_ok`** - may music made with it be sold? Most free libraries say yes.
- **`bank_redistribute_ok`** - may the *converted bank* be shipped inside this repository or an app? Almost none
  do. CC0 and CC-BY libraries can be converted and shipped; "free for use" licences (SSO Sampling Plus, NBO,
  Philharmonia) generally cannot, so the samples must stay outside the repository and be fetched per machine.

A library whose licence is `unread` is refused by the fetcher. Read the licence page and fill it in; never assume.

### 4. Can this machine afford it?

```
python scripts/library_fetch.py --need cello --max-gb 2 --dry-run
```

`--max-gb` is a hard ceiling on a single library. A dry run prints the plan and the disk cost. Fetch the part you
need with `--part`, not the whole repository:

```
python scripts/library_fetch.py vsco2_ce --part cello --project projects/demo
```

## Where the answer comes from

- `references/data/library_catalog.json` - every catalogued library with licence, size and the parts it can supply.
  Generated from the upstream `instruments.yml` plus curated entries; do not hand-edit, use
  `library_catalog.py refresh`.
- `references/data/library_curated.json` - the curated entries (repository, licence, parts) the catalogue is built
  from. This is the file to edit when a library's details change.
- `scripts/library_fetch.py` - downloads. Refuses unread licences, over-budget sizes, and parts the library does not
  have.
- `scripts/library_ingest.py` - after a download: scans it, writes a project `sfzlib` preset with a `patches` menu,
  and `--probe` renders three notes to prove it plays.
- `python scripts/model_check.py <name>` - the modelled alternative, when no download is justified.

## What "don't hallucinate" means here

Never write a library name, repository URL, patch path, part name or licence into a score, preset or reply unless
it came from `library_catalog.json`, from the fetch/ingest output, or from a page you actually read. If the
catalogue has no entry, say so and offer the modelled preset or ask. A plausible-looking path that 404s costs a
render, and a guessed licence is a legal problem, not a typo.

Concretely: `library_catalog.py show <id>` prints what is known. If a field is missing there, it is unknown - do not
fill it in from memory of the library's website.

## The four instrument-level traps

- **A bank with one velocity layer is not a dynamic instrument.** `library_ingest.py` reports `vel_layers` per
  patch; the family laws (`references/data/presets/families/families.json`) fill the gap with `velocity_brightness`
  and `air`, but a 1-layer bank still cannot do a real crescendo. Prefer a bank with 2+ layers for anything exposed.
- **A modelled instrument with no `family` gets no laws at all.** Every shipped preset declares one; a new one must
  too, or the velocity laws, bloom and air of that family never apply.
- **A patch menu (`patches`) is per family, layered first.** Pick from `presets/sfzlib/<lib>.json`, never type a
  patch path from memory - the entry folder of a downloaded library is not the folder you would guess.
- **Verify before you write.** `library_ingest.py ... --probe "<patch>"` renders three notes and reports peak and
  per-note RMS. A library that scans but renders silence is broken, not installed.
