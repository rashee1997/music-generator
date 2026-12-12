import json

p = 'projects/amazon_dawn_ambience/presets/environments/amazon_dawn.json'
env = json.load(open(p, encoding='utf-8'))

for lyr in env['layers']:
    if lyr['name'] == 'frogs':
        lyr['call'] = 'physalaemus_whine'
        lyr['gain_db'] = -25.0          # low whine is felt more than heard at distance; a notch quieter than the old bright trill
        lyr['bouts_per_min'] = 12.0
        lyr['individuals'] = 4
        lyr['spatial']['distance'] = 11.0  # bank-side, a little closer than the old 13 m spot
        lyr['space'] = {  # seat it in the same dark clearing wash as the birds (added 2026-12-12)
            'rt60_s': 2.2, 'hf_ratio': 0.3, 'predelay_ms': 28.0, 'size': 1.3,
            'mix': 0.25, 'diffusion': 0.65, 'low_cut_hz': 120.0}

env['note'] = env.get('note', '').replace(
    'frog_trill (Gerhardt & Doherty 1988)',
    'physalaemus_whine (Kaefer et al. 2011, Physalaemus ephippifer: 818->840->443 Hz whine 0.41 s + ~5 chucks; ESTIMATE chuck pitch/gap)')

json.dump(env, open(p, 'w', encoding='utf-8'), indent=2, ensure_ascii=False)
print('frogs layer:', [l for l in env['layers'] if l['name'] == 'frogs'][0]['call'],
      [l for l in env['layers'] if l['name'] == 'frogs'][0]['gain_db'])

r = 'projects/amazon_dawn_ambience/reports/research_amazon_dawn_ambience.md'
s = open(r, encoding='utf-8').read()
s += """

## Frog fix (user: "frog sound is like bird sound") 2026-12-12
- The layer used the shipped frog_trill: a North-American Hyla versicolor-based preset (1080->1140 Hz, 23 pulses/s, 600-900 ms) - bright, high and
  trilled, so in a dawn mix it reads as birdsong. That was the shipped-library default, not a project-written call.
- Replaced with a project-owned physalaemus_whine from measured Amazon data:
  - URL: https://amphibiaweb.org/species/3396 - Physalaemus ephippifer (Brazilian Amazon): whine-like, ascending then decreasing, ~5 pulses follow; call 0.41 s; 818 Hz initial, 840 Hz max, 443 Hz final (Kaefer, Erdtmann & Lima 2011).
  - URL: https://www.mapress.com/zt/article/view/zootaxa.4725.1.1 - Physalaemus cuvieri clade: continuous whine-like emission, fundamental >400 Hz, S-shaped harmonics (dark harmonics used).
  - URL: https://repository.si.edu/server/api/core/bitstreams/07e7d52a-d53e-4423-9c0d-d0255bfbfa55/content - Leptodactylus lithonaetes: 0.62-0.91 s calls, initial-rise dominant 596-776 Hz (low leptodactylid band corroboration).
- ESTIMATE (stated in preset): chuck pitch 520->430 Hz, 28-42 ms pulses, 50-90 ms gaps, 4-6 pulses. Rejected: Dendropsophus-type micro-trills (3.4 kHz dominant, ~103 pulses/s) - real, but they read as bird/insect ticks at snippet level.
- Shipped frog_trill left untouched for other projects (wetland_night, maya_temple) which use it deliberately at night.
"""
open(r, 'w', encoding='utf-8').write(s)
print('research appended')
