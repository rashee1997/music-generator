import json

# v02 score: modelled instrument path synth:woody_felt_piano so bank-performance declaration does not apply (model has takes; release/mics unsupported only WARN)
S = 'projects/amazon_dawn_ambience/scores/main_score_v02.json'
with open(S, encoding='utf-8') as f:
    s = json.load(f)
for t in s['tracks']:
    if t['name'] == 'woody_piano':
        t['instrument'] = 'synth:woody_felt_piano'
        t['role'] = 'melody'
with open(S, 'w', encoding='utf-8') as f:
    json.dump(s, f, indent=2, ensure_ascii=False)
print([(t['name'], t['instrument']) for t in s['tracks']])

# clarify preset engine string already instrument/2; keep
