---
id: biome-measurements
title: Biome measurements - natural ambient levels, dawn timing, call bands and insect loudness, with sources
domain: sound-design
status: sourced
sources: [https://doi.org/10.1101/2024.07.03.601657, https://doi.org/10.3389/fevo.2022.808589, https://doi.org/10.3390/s24134281, https://pmc.ncbi.nlm.nih.gov/articles/PMC10984171/, https://pmc.ncbi.nlm.nih.gov/articles/PMC11349881/, https://pmc.ncbi.nlm.nih.gov/articles/PMC4375366/, https://pmc.ncbi.nlm.nih.gov/articles/PMC6868047/, https://pmc.ncbi.nlm.nih.gov/articles/PMC6987162/]
used_by: [scripts/biome_kb.py, scripts/project_gate.py, scripts/research_kb.py]
updated: 2026-12-16
---

> Generated from `knowledgebase/data/biome_measurements.json` by `scripts/biome_kb.py --write-md`; edit the JSON.
> Every number is **read in source** (the page or report named in its row, read on 2026-12-16).
> Sources without a link are named reports; find them by title. No audio is kept.

# Biome measurements

Published field measurements of natural soundscapes by biome. Numbers only, with their source; no audio. A number is credited to its source; the licence matters only if a table is copied whole.

An ambience project cites these entries by id in the direction sheet's `biome` block; the project gate blocks an
`env:` score without it (`scripts/biome_kb.py`, `references/workflow/research-step.md`). A city, a room, a vehicle
or another world declares the biome `built` and gives its reason in `deviations`.

## Temperate broadleaf, mixed or conifer forest and woodland (`temperate_forest`)

| Entry | What | Value | Where | Source | Licence |
|---|---|---|---|---|---|
| `dawn.robin_start` | robin song start before sunrise. | mean 57.7; sd 19.1 (min) | UK woodland | [Da Silva et al. 2015, dawn chorus timing of UK woodland birds](https://pmc.ncbi.nlm.nih.gov/articles/PMC4375366/) | CC BY 4.0 |
| `dawn.blackbird_start` | blackbird song start before sunrise. | mean 53.2; sd 17.3 (min) | UK woodland | [Da Silva et al. 2015, dawn chorus timing of UK woodland birds](https://pmc.ncbi.nlm.nih.gov/articles/PMC4375366/) | CC BY 4.0 |
| `dawn.song_thrush_start` | song thrush song start before sunrise. | mean 49.1; sd 14.8 (min) | UK woodland | [Da Silva et al. 2015, dawn chorus timing of UK woodland birds](https://pmc.ncbi.nlm.nih.gov/articles/PMC4375366/) | CC BY 4.0 |
| `dawn.great_tit_start` | great tit song start before sunrise. SD 18-26 min across these three species. | mean 31.4 (min) | UK woodland | [Da Silva et al. 2015, dawn chorus timing of UK woodland birds](https://pmc.ncbi.nlm.nih.gov/articles/PMC4375366/) | CC BY 4.0 |
| `dawn.blue_tit_start` | blue tit song start before sunrise. SD 18-26 min across these three species. | mean 16.2 (min) | UK woodland | [Da Silva et al. 2015, dawn chorus timing of UK woodland birds](https://pmc.ncbi.nlm.nih.gov/articles/PMC4375366/) | CC BY 4.0 |
| `dawn.chaffinch_start` | chaffinch song start before sunrise. SD 18-26 min across these three species. | mean 9.1 (min) | UK woodland | [Da Silva et al. 2015, dawn chorus timing of UK woodland birds](https://pmc.ncbi.nlm.nih.gov/articles/PMC4375366/) | CC BY 4.0 |
| `dawn.chorus_window` | dawn chorus window around sunrise. | from -90; to 90 (min from sunrise) | UK woodland | [Da Silva et al. 2015, dawn chorus timing of UK woodland birds](https://pmc.ncbi.nlm.nih.gov/articles/PMC4375366/) | CC BY 4.0 |
| `insect.mole_cricket_spl` | mole cricket call. | value 96 (dB SPL at 50 cm) | temperate | University of Florida Book of Insect Records, chapter 24 (loudest) | not stated |
| `forest.leaves_rustling` | leaves rustling. a general example on the page, not a measurement made there. | value 20 (dBA) | forest | NPS Mount Rainier soundscape page (a general example, not measured there) | US government page, no statement |
| `nps.grba012_lnat` | natural ambient level (Lnat), late summer. Lnat: natural ambient with human sounds removed, A-weighted, 12.5 Hz-20 kHz; day 07:00-19:00, night 19:00-07:00. | day 26.5; night 19.8 (dBA) | Great Basin GRBA012, 2,642 m, mixed broadleaf forest | NPS SR 2026-438, Great Basin acoustic monitoring | US federal report, no statement |
| `nps.mora004_lnat` | natural ambient level (Lnat), summer. Lnat: natural ambient with human sounds removed, A-weighted, 12.5 Hz-20 kHz; day 07:00-19:00, night 19:00-07:00. Natural sounds: wind, water, night insects. | day 34.2; night 35.2 (dBA) | Mount Rainier MORA004, 750 m, dry forest | Mount Rainier Acoustical Monitoring Report 2011 (NPS) | US federal report, no statement |
| `nps.mora_wet_forest_lnat` | natural ambient level (Lnat), summer. Lnat: natural ambient with human sounds removed, A-weighted, 12.5 Hz-20 kHz; day 07:00-19:00, night 19:00-07:00. Natural sounds: water, wind. ranges across the two sites. | day 34.0-35.9; night 33.1-36.6 (dBA) | Mount Rainier MORA001/002, 850-1,000 m, wet forest | Mount Rainier Acoustical Monitoring Report 2011 (NPS) | US federal report, no statement |


## Cold desert and salt shrubland (`cold_desert_scrub`)

| Entry | What | Value | Where | Source | Licence |
|---|---|---|---|---|---|
| `nps.grsa001_lnat` | natural ambient level (Lnat), fall. Lnat: natural ambient with human sounds removed, A-weighted, 12.5 Hz-20 kHz; day 07:00-19:00, night 19:00-07:00. | day 17.3; night 14.7 (dBA) | Great Sand Dunes GRSA001, salt shrubland | NPS NRTR 2008-001, Great Sand Dunes acoustic monitoring | US federal report, no statement |


## Sagebrush and pinyon steppe (`sagebrush`)

| Entry | What | Value | Where | Source | Licence |
|---|---|---|---|---|---|
| `nps.grba010_lnat` | natural ambient level (Lnat), late summer. Lnat: natural ambient with human sounds removed, A-weighted, 12.5 Hz-20 kHz; day 07:00-19:00, night 19:00-07:00. louder at night. | day 25.8; night 35.3 (dBA) | Great Basin GRBA010, 2,076 m | NPS SR 2026-438, Great Basin acoustic monitoring | US federal report, no statement |


## High grassland and tree line (`montane_grassland`)

| Entry | What | Value | Where | Source | Licence |
|---|---|---|---|---|---|
| `nps.grba011_lnat` | natural ambient level (Lnat), late summer. Lnat: natural ambient with human sounds removed, A-weighted, 12.5 Hz-20 kHz; day 07:00-19:00, night 19:00-07:00. three days of data only. | day 24.6; night 25.1 (dBA) | Great Basin GRBA011, 2,804 m, tree line | NPS SR 2026-438, Great Basin acoustic monitoring | US federal report, no statement |
| `nps.vall001_lnat` | natural ambient level (Lnat), summer. Lnat: natural ambient with human sounds removed, A-weighted, 12.5 Hz-20 kHz; day 07:00-19:00, night 19:00-07:00. the report's text gives slightly different night values. | day 24.5; night 16.0 (dBA) | Valles Caldera VALL001, ~2,640 m | Valles Caldera Acoustic Monitoring Report 2020 (NPS) | US federal report, no statement |
| `nps.vall002_lnat` | natural ambient level (Lnat), summer. Lnat: natural ambient with human sounds removed, A-weighted, 12.5 Hz-20 kHz; day 07:00-19:00, night 19:00-07:00. the report's text gives slightly different night values. | day 34.5; night 22.4 (dBA) | Valles Caldera VALL002, ~2,640 m | Valles Caldera Acoustic Monitoring Report 2020 (NPS) | US federal report, no statement |


## Low prairie grassland (`prairie`)

| Entry | What | Value | Where | Source | Licence |
|---|---|---|---|---|---|
| `insect.mole_cricket_spl` | mole cricket call. | value 96 (dB SPL at 50 cm) | temperate | University of Florida Book of Insect Records, chapter 24 (loudest) | not stated |
| `nps.pipe001_lnat` | natural ambient level (Lnat), late spring. Lnat: natural ambient with human sounds removed, A-weighted, 12.5 Hz-20 kHz; day 07:00-19:00, night 19:00-07:00. | day 36.3; night 34.6 (dBA) | Pipestone PIPE001 | Pipestone acoustic monitoring report (NPS, hosted by Colorado State University) | US federal report, no statement |


## Subalpine meadow (`subalpine_meadow`)

| Entry | What | Value | Where | Source | Licence |
|---|---|---|---|---|---|
| `nps.mora_subalpine_lnat` | natural ambient level (Lnat), summer. Lnat: natural ambient with human sounds removed, A-weighted, 12.5 Hz-20 kHz; day 07:00-19:00, night 19:00-07:00. Natural sounds: wind. ranges across the three sites. | day 22.4-24.9; night 20.4-24.4 (dBA) | Mount Rainier MORA003/005/006, 1,540-1,950 m | Mount Rainier Acoustical Monitoring Report 2011 (NPS) | US federal report, no statement |


## Alpine ground near creeks, waterfalls or glacier (`alpine_running_water`)

| Entry | What | Value | Where | Source | Licence |
|---|---|---|---|---|---|
| `nps.mora_alpine_water_lnat` | natural ambient level (Lnat), summer. Lnat: natural ambient with human sounds removed, A-weighted, 12.5 Hz-20 kHz; day 07:00-19:00, night 19:00-07:00. Natural sounds: running water all the time, rain, birds, insects, marmots. ranges across the two sites. | day 43.2-49.3; night 43.4-50.4 (dBA) | Mount Rainier MORA008/009, ~1,800 m, near creeks and glacier | Mount Rainier Acoustical Monitoring Report 2011 (NPS) | US federal report, no statement |


## Coastal pine, scrub, beach and dune grassland (`coastal_dune`)

| Entry | What | Value | Where | Source | Licence |
|---|---|---|---|---|---|
| `nps.guis001_lnat` | natural ambient level (Lnat), late spring. Lnat: natural ambient with human sounds removed, A-weighted, 12.5 Hz-20 kHz; day 07:00-19:00, night 19:00-07:00. Natural sounds: wind, birds, some waves. | day 38.4; night 36.3 (dBA) | Gulf Islands GUIS001, coastal pine behind dunes | Gulf Islands acoustic monitoring report (NPS, hosted by Colorado State University) | US federal report, no statement |
| `nps.guis002_lnat` | natural ambient level (Lnat), late spring. Lnat: natural ambient with human sounds removed, A-weighted, 12.5 Hz-20 kHz; day 07:00-19:00, night 19:00-07:00. Natural sounds: birds, waves, wind. louder at night from wind. | day 41.3; night 46.6 (dBA) | Gulf Islands GUIS002, beach and coastal scrub | Gulf Islands acoustic monitoring report (NPS, hosted by Colorado State University) | US federal report, no statement |
| `nps.guis003_lnat` | natural ambient level (Lnat), late spring. Lnat: natural ambient with human sounds removed, A-weighted, 12.5 Hz-20 kHz; day 07:00-19:00, night 19:00-07:00. Natural sounds: waves, birds, wind. | day 39.0; night 48.0 (dBA) | Gulf Islands GUIS003, dune grassland | Gulf Islands acoustic monitoring report (NPS, hosted by Colorado State University) | US federal report, no statement |


## Tropical lowland rainforest (`tropical_rainforest`)

| Entry | What | Value | Where | Source | Licence |
|---|---|---|---|---|---|
| `tropical.cricket_band` | cricket band. | lo 4000; hi 8000 (Hz) | tropical forest | [Frontiers in Ecology and Evolution 2022, tropical forest soundscape](https://doi.org/10.3389/fevo.2022.808589) | not stated on the page read |
| `tropical.orthopteran_band` | high insect band (orthopterans), peaks at dusk and night. | lo 8000; hi 24000 (Hz) | tropical forest | [Frontiers in Ecology and Evolution 2022, tropical forest soundscape](https://doi.org/10.3389/fevo.2022.808589) | not stated on the page read |
| `tropical.frog_band` | frog band. just below the crickets; the paper gives no number. | no number | tropical forest | [Frontiers in Ecology and Evolution 2022, tropical forest soundscape](https://doi.org/10.3389/fevo.2022.808589) | not stated on the page read |
| `tropical.day_parts` | day parts used for the soundscape (sunrise ~06:00, sunset ~18:30). | dawn 05:30-09:00; day 09:10-15:50; dusk 16:00-19:30; night 19:40-05:20 (local time) | tropical forest | [Frontiers in Ecology and Evolution 2022, tropical forest soundscape](https://doi.org/10.3389/fevo.2022.808589) | not stated on the page read |
| `gibbon.bornean_band` | Bornean gibbon song range. | lo 400; hi 1800 (Hz) | Danum Valley, Sabah (lowland rainforest) | [Bornean gibbon calling in Danum Valley, Sabah](https://pmc.ncbi.nlm.nih.gov/articles/PMC6987162/) | CC BY 4.0 |
| `gibbon.bornean_male_solo` | Bornean gibbon male solo: start after nautical dawn, and length. | start_after_nautical_dawn_min 27; median_clock 05:46; length_min 41; length_range_min 6-88 | Danum Valley, Sabah (lowland rainforest) | [Bornean gibbon calling in Danum Valley, Sabah](https://pmc.ncbi.nlm.nih.gov/articles/PMC6987162/) | CC BY 4.0 |
| `gibbon.bornean_duet` | Bornean gibbon pair duet: start after nautical dawn, and length. | start_after_nautical_dawn_min 135; median_clock 07:38; length_min 15; length_range_min 2-55 | Danum Valley, Sabah (lowland rainforest) | [Bornean gibbon calling in Danum Valley, Sabah](https://pmc.ncbi.nlm.nih.gov/articles/PMC6987162/) | CC BY 4.0 |
| `gibbon.bornean_rate` | Bornean gibbon call rate. | calls 250; recorder_hours 14784; hours_per_call 59 | Danum Valley, Sabah (lowland rainforest) | [Bornean gibbon calling in Danum Valley, Sabah](https://pmc.ncbi.nlm.nih.gov/articles/PMC6987162/) | CC BY 4.0 |
| `langur.thomas_loud_call` | Thomas langur loud call. morning call from the sleeping tree; unit counts are approximate. | length_s 4; energy_hz 1200-3000; f0_hz 510-600; harsh_units 12; tonal_units 10; morning_call_before 06:30; heard_to_m 700 | Sumatra rainforest | Wich et al. 2003, Thomas langur loud calls (Utrecht repository PDF) | not stated |
| `hornbill.rufous` | rufous hornbill (Buceros) call. | band_hz 500-3000; peak_hz 800-900; note_s 0.27-0.29 | Philippines, mostly captive birds | [Hornbill vocalisations, Philippines (mostly captive birds)](https://pmc.ncbi.nlm.nih.gov/articles/PMC6868047/) | CC BY 4.0 |
| `hornbill.penelopides` | small hornbills (Penelopides) call. | band_hz 1300-7400; peak_hz 3300-4700; note_s 0.12-0.26 | Philippines, mostly captive birds | [Hornbill vocalisations, Philippines (mostly captive birds)](https://pmc.ncbi.nlm.nih.gov/articles/PMC6868047/) | CC BY 4.0 |
| `hornbill.rhyticeros` | wreathed-type hornbill (Rhyticeros plicatus) call. | band_hz 200-3200; peak_hz 850; note_s 0.59 | Philippines, mostly captive birds | [Hornbill vocalisations, Philippines (mostly captive birds)](https://pmc.ncbi.nlm.nih.gov/articles/PMC6868047/) | CC BY 4.0 |
| `insect.asian_cicada_chorus` | cicada choruses. day and dusk choruses; many species overlap this band. | band_hz 2000-10000 (Hz) | Asian tropics (Borneo) | [bioRxiv 2024.07.03.601657, Asian tropical insect choruses](https://doi.org/10.1101/2024.07.03.601657) | not stated |
| `insect.asian_crickets_katydids` | crickets and katydids. crickets mostly at night. | crickets_hz 2000-9000; mecopoda_katydids_hz 2000-80000 | Asian tropics | [bioRxiv 2024.07.03.601657, Asian tropical insect choruses](https://doi.org/10.1101/2024.07.03.601657) | not stated |

- **Gap** `gap.tropical_rainforest_level`: measured natural ambient level (dBA) for a tropical or Asian rainforest.
- **Gap** `gap.macaque_pitch`: macaque call frequencies (a Dryad dataset on four macaque species has durations but no pitch values).
- **Gap** `gap.tropical_frog_bird_bands`: frog and bird frequency bands from the tropical-forest soundscape paper (the paper gave none; the Asian fauna entries cover some species).

## Tropical dry deciduous forest, scrub and monsoon plains (South Asia) (`tropical_dry_forest`)

| Entry | What | Value | Where | Source | Licence |
|---|---|---|---|---|---|
| `frog.microhyla_nilphamariensis` | ornate narrow-mouthed frog call. calls after sunset, more on rainy nights. | dominant_hz 2800; range_hz 1500-4100; call_s 0.39; pulses 17; pulses_per_s 39 | Delhi, India | [Microhyla nilphamariensis advertisement call, Delhi](https://pmc.ncbi.nlm.nih.gov/articles/PMC10984171/) | CC BY 4.0 |
| `ghats.bird_activity` | bird activity peak and loudest hour of large non-passerines. | bird_peak 06:00-09:00; non_passerines_loudest 18:00-19:00 (local time) | Anaikatty Hills, Coimbatore, Tamil Nadu (dry deciduous scrub) | Journal of Threatened Taxa 2019, 11(12), birds of the Anaikatty Hills, Coimbatore | CC BY 4.0 |
| `ghats.peafowl_band` | peafowl call band. | lo 550; hi 10300 (Hz) | Anaikatty Hills, Coimbatore, Tamil Nadu (dry deciduous scrub) | Journal of Threatened Taxa 2019, 11(12), birds of the Anaikatty Hills, Coimbatore | CC BY 4.0 |
| `ghats.indian_pitta_band` | Indian pitta call band. | lo 1700; hi 4700 (Hz) | Anaikatty Hills, Coimbatore, Tamil Nadu (dry deciduous scrub) | Journal of Threatened Taxa 2019, 11(12), birds of the Anaikatty Hills, Coimbatore | CC BY 4.0 |

- **Gap** `gap.macaque_pitch`: macaque call frequencies (a Dryad dataset on four macaque species has durations but no pitch values).

## Hot desert and savanna (`hot_desert_savanna`)

| Entry | What | Value | Where | Source | Licence |
|---|---|---|---|---|---|
| `insect.cicada_spl` | cicada calling song. | typical 106; max 108.9 (dB SPL at 50 cm) | desert and savanna species | University of Florida Book of Insect Records, chapter 24 (loudest) | not stated |

- **Gap** `gap.hot_desert_level`: measured natural ambient level (dBA) for a hot desert site (the Death Valley page links a CSV that was not opened).

## Open water, heard under water (`ocean`)

| Entry | What | Value | Where | Source | Licence |
|---|---|---|---|---|---|
| `ocean.rain_underwater` | rain noise under water. | light_rain_peak_hz 15000; heavy_rain_band_hz 4000-21000; db_per_mm_h_at_13khz 0.31-0.48 | ocean | Schwock and Abadi 2021, JASA, rain noise under water (author PDF) | not stated |


## Any biome (`any`)

Cited for the sound they describe; they cover no biome on their own.

| Entry | What | Value | Source | Licence |
|---|---|---|---|---|
| `rain.hard_shell` | rain on a hard shell, in air (rooftop test) | dry_below_hz 2500; 5_mm_h_adds_hz 2500-5000; 58_mm_h_adds_above_hz 5000 | [Sensors 2024, rain on a hard shell](https://doi.org/10.3390/s24134281) | MDPI, not confirmed |
| `index.ndsi_split` | NDSI split between biophony and anthropophony; biophony above, anthropophony below | split_hz 2000 (Hz) | [Silent Cities dataset paper](https://pmc.ncbi.nlm.nih.gov/articles/PMC11349881/) | CC BY 4.0 |

- **Gap** `gap.wind_in_leaves`: an in-air spectrum with dB values for wind in leaves.
- **Gap** `gap.rain_in_air`: an in-air rain spectrum with dB values (only the hard-shell test is held).
- **Gap** `gap.licences`: confirmed licences for the Frontiers 2022 paper, the UF insect records and the SanctSound spectra product.

## Reading the levels

- Dry open land is very quiet, about 15-26 dBA; forests sit around 26-36 dBA; the coast 38-48 dBA; ground near running
  water 43-50 dBA (summary of the NPS rows above).
- Night is often 5-10 dB quieter in dry grassland and forest, but louder at the coast and in sagebrush, where wind or
  insects pick up (same rows).
