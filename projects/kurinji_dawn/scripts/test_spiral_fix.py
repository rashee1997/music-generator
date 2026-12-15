import sys, json, copy
sys.path.insert(0, 'scripts')
import pattern_audit, numpy as np

base = json.load(open('projects/kurinji_dawn/scores/kurinji_dawn_score.json', encoding='utf-8'))

def build(lead_dur, hum_mode):
    s = copy.deepcopy(base)
    for t in s['tracks']:
        if t['name'] == 'dawn_lead':
            tpl = dict(t['notes'][0]); notes = []
            seq = [(6,62),(24,64),(42,66),(60,69),(80,71),(99,69),(118,66),(137,64),(156,62),(172,62)]
            for i,(st,p) in enumerate(seq):
                n = dict(tpl); du = lead_dur if i < 9 else 8.0
                n.update({'t': float(st), 'p': p, 'd': float(du), 'v': 40+i%5}); notes.append(n)
            t['notes'] = notes
        if t['name'] == 'dawn_hum':
            tpl = dict(t['notes'][0]); notes = []
            if hum_mode == 'pedal':
                for st,du,p,v in [(12,58,50,42),(70,58,50,42),(128,52,50,40)]:
                    n = dict(tpl); n.update({'t': float(st), 'p': p, 'd': float(du), 'v': v,
                                             'breath': 0.2, 'consonant': 'm', 'vowel': 'm'}); notes.append(n)
            elif hum_mode == 'arch':
                for n0,p in zip(t['notes'], [50,57,54,52,50,45,47,50,50]):
                    n = dict(n0); n['p'] = p; notes.append(n)
            t['notes'] = notes
    return s

for ld in (13.0, 16.0, 20.0):
    for hm in ('pedal', 'arch'):
        s = build(ld, hm)
        CEs,_,CE_key,N,_ = pattern_audit._spiral_series(s)
        moms = [float(np.linalg.norm(CEs[i]-CEs[i-1])) for i in range(1, len(CEs))]
        strains = [float(np.linalg.norm(ce-CE_key)) for ce in CEs]
        print(f'lead_dur={ld} hum={hm} maxmom={max(moms):.3f} at bar {(int(np.argmax(moms))+1)*2} '
              f'last_strain={strains[-1]:.3f} p30={float(np.percentile(strains,30)):.3f}')
        rows = pattern_audit.spiral_tension_arc(s)
        print('  ', rows)
        print('  contour:', [r[0] for r in pattern_audit.melodic_contour_feel(s)])
