import json, shutil
src='projects/amazon_dawn_ambience/out/amazon_dawn_ambience_v02.wav'
dst='projects/amazon_dawn_ambience/out/_v02_stereo_backup_before_guardfix.wav'
shutil.copyfile(src,dst); print('backed up',dst)
M='projects/amazon_dawn_ambience/presets/mix/amazon_dawn_ambience_mix.json'
with open(M,encoding='utf-8') as f: m=json.load(f)
mm=m.setdefault('mastering',{})
print('mastering before:', mm)
mm['true_peak_write_guard_db']=0.15
m['character']=m.get('character','')+' v02 guard fix: mastering.true_peak_write_guard_db=0.15 (delivery.true_peak binaural failed at exactly -1.5000 dBTP borderline; write guard now 0.15dB below -1.5 ceiling).'
with open(M,'w',encoding='utf-8') as f: json.dump(m,f,indent=2,ensure_ascii=False)
print('mastering after true_peak_write_guard_db=', mm.get('true_peak_write_guard_db'))
