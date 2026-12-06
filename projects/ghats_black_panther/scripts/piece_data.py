"""piece_data.py - the clock and the shape of "Karimpuli": shared by build_direction.py and build_score.py (no sound here).

144 bpm, 4/4: one bar = 60/144*4 = 1.6667 s, so 60 bars = 100.0 s exactly (the chase) and 12 more bars = 20 s of forest.
One sixteenth = 0.25 beat = 0.1042 s. The twists are made by changing how the 16 sixteenths of a bar are grouped.
"""
BPM = 144.0
BEAT_S = 60.0 / BPM
BAR_S = BEAT_S * 4
CHASE_BARS = 60
TOTAL_BARS = 72
CHASE_END_S = CHASE_BARS * BAR_S          # 100.0 s: every instrument stops here
DUR_S = TOTAL_BARS * BAR_S                # 120.0 s

# (name, first bar, last bar, energy, role)
SECTIONS = [
    ('eyes', 1, 2, 0.25, 'place'), ('bolt', 3, 10, 0.70, 'build'), ('dodge', 11, 20, 0.80, 'build'),
    ('ravine', 21, 29, 0.90, 'peak'), ('hide', 30, 34, 0.40, 'break'), ('flank', 35, 46, 0.90, 'peak'),
    ('leap', 47, 59, 1.00, 'peak'), ('final', 60, 60, 1.00, 'button'), ('forest', 61, 72, 0.10, 'place'),
]
# contacts: the start bar of each near-miss (a braam hit and stop-time) and the last one at bar 60 beat 2
HIT_BARS = [11, 21, 29, 45, 55]
FINAL_HIT_S = (CHASE_BARS - 1) * BAR_S + BEAT_S      # 98.75 s


def bar_t(bar):                       # start of a bar in seconds
    return (bar - 1) * BAR_S


def sec_times():
    return [(n, bar_t(a), bar_t(b + 1), e, r) for n, a, b, e, r in SECTIONS]


HITS_S = [round(bar_t(b), 4) for b in HIT_BARS] + [round(FINAL_HIT_S, 4)]


# placement: (azimuth, elevation, distance m); azimuth 0 = front, positive = right, 180 = behind. Distinct per part.
SP = {
    'ghats_night': (0, 0, 8.0), 'chenda_uruttu': (20, 0, 3.0), 'chenda_veekku': (-25, 0, 4.0), 'snare': (-8, 0, 3.0), 'bass_drum': (3, 0, 5.0),
    'contact_sub': (152, 0, 2.0), 'braam': (180, 0, 3.0), 'violin_tense': (-52, 8, 5.0),
    'basses_spic': (160, 0, 3.0), 'basses_sus': (148, 0, 3.0), 'cellos_spic': (135, 0, 4.0), 'cellos_trem': (105, 0, 4.0),
    'violins_spic': (-45, 4, 5.0), 'violins_trem': (-60, 6, 5.0), 'solo_spic': (-72, 8, 4.0), 'solo_trem': (-85, 8, 4.5),
    'horns_sus': (80, 0, 6.0), 'horns_stac': (95, 0, 6.5), 'trombones_stac': (125, 0, 6.5), 'trombones_sus': (115, 0, 6.0),
    'tuba_stac': (165, 0, 6.5), 'tuba_sus': (172, 0, 6.0),
}
