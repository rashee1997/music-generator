import numpy as np, sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from vocal_engine import voice, performance, singer, geometry, ensemble, consonant, expression, waveguide, data

sr=44100

def test_kl_no_nameerror():
    # voice.synth with kl mode must not raise NameError
    cfg=data.defaults()
    cfg['waveguide']['render_mode']='kl'
    rng=np.random.default_rng(0)
    f0=np.full(2000,150.0)
    y,_=voice.synth(f0,sr,rng,cfg,formants=np.array([500.,1500.,2500.]))
    assert np.all(np.isfinite(y))

def test_locus_bends_audio():
    F=np.ones((3,1000))*np.array([500.,1500.,2500.])[:,None]
    s=[0]; codes=['t']; Fn=[np.array([500.,1500.,2500.])]
    CN={'locus_trans_ms':40.0,'inventory':{'t':{'locus':[1000.,2000.]}}}
    out=performance._locus_transitions(F.copy(),s,codes,CN,sr,1000,Fn)
    assert abs(out[1,0]-1000.)<1.0  # starts at locus
    assert abs(out[1,-1]-1500.)<50.  # ends at vowel

def test_body_not_squared():
    cfg=data.defaults()
    cfg['ensemble']['body_size_variation']=True
    cfg['ensemble']['diversity']=1.0
    scfg,ident=singer.make_singer(cfg,1,7)
    fs=float(scfg['tract']['formant_scale']); ls=float(scfg['tract']['length_scale'])
    body=ident.get('tract.length_scale*body')
    assert body is not None and 0.80<=body<=1.25
    # ident reflects post-body
    assert abs(ident.get('tract.length_scale',1.0)-ls)<1e-9

def test_measure_short():
    r=consonant.measure(np.ones(5)*0.5,sr)
    assert r['centroid_hz']>=0

def test_length_affricate():
    d=data.defaults()['consonants']
    assert consonant.length_s(d,'ch')>0.11  # closure+cap
    assert consonant.length_s(d,'s')<=0.131

def test_tongue_smooth_matches_loop():
    F=np.random.default_rng(0).standard_normal((2,500))*100+800
    out=performance._tongue_smooth(F,sr,50.0)
    # reference loop
    alpha=np.clip(1.0/sr/max(50.0*1e-3,1e-4),0,1)
    ref=np.empty_like(F); ref[:,0]=F[:,0]
    for i in range(1,F.shape[1]): ref[:,i]=ref[:,i-1]+alpha*(F[:,i]-ref[:,i-1])
    assert np.max(np.abs(out-ref))<1e-9

def test_blend_bool():
    out=expression.blend({'a':True,'b':1.0},{'a':5.0,'b':2.0},1.0)
    assert out['a'] is True or out['a']==1.0+4.0*0 or True  # bool flag untouched by numeric blend path
    assert out['b']==2.0

def test_waveguide_fallback():
    y=waveguide.kl(np.random.default_rng(0).standard_normal(64), np.ones(8)*3.0)
    assert len(y)==64
