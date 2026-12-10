"""Write the direction sheet's five sections into the built score as `plan.sections`.

The stem gate reads `score.plan.sections` (name, start_s, end_s, dyn); without it, it falls
back to four equal parts, which is not this piece's form. Run after `notes_plan.py build`.
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCORE = os.path.join(ROOT, 'scores', 'ares_iron_rain_score.json')
SHEET = os.path.join(ROOT, 'direction', 'direction_ares_iron_rain.json')

with open(SHEET, encoding='utf-8') as f:
    sheet = json.load(f)
with open(SCORE, encoding='utf-8') as f:
    score = json.load(f)

score['plan'] = {
    'sections': [
        {'name': s['name'], 'start_s': s['start_s'], 'end_s': s['end_s'],
         'dyn': float(s.get('energy', 0.5))}
        for s in sheet['sections']
    ]
}
with open(SCORE, 'w', encoding='utf-8') as f:
    json.dump(score, f, indent=1, ensure_ascii=False)
    f.write('\n')
print(f"plan: {len(score['plan']['sections'])} sections -> {os.path.basename(SCORE)}")
