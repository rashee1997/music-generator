"""DAWproject import (scripts/daw_import.py): a project.xml the way the export writes it, changed in a DAW, comes back
as the mixer's save payload: fader minus gain staging, send, notes, the person's own markers and new lanes, with a
report of what could not come over. Hand-written XML, so the dawproject package is not needed."""
import io
import os
import sys
import unittest
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))

import daw_import  # noqa: E402

XML = '''<?xml version="1.0" encoding="UTF-8"?>
<Project version="1.0">
  <Transport><Tempo unit="bpm" value="{bpm}" id="t0"/></Transport>
  <Structure>
    <Track contentType="audio" name="Master" id="m"><Channel role="master" id="mc"><Volume unit="decibel" value="0" id="mv"/></Channel></Track>
    <Track contentType="audio" name="Cello" id="c" comment="role melody; level includes -2.0 dB gain staging">
      <Channel role="regular" id="cc"><Mute value="{mute}" id="cm"/><Pan unit="normalized" value="{pan}" id="cp"/>
        <Volume unit="decibel" value="{vol}" id="cv"/>
        <Sends><Send id="cs"><Volume unit="normalized" value="{send}" id="csv"/></Send></Sends></Channel></Track>
    <Track contentType="audio" name="Choir" id="h" comment="role pad; spatial {{}}">
      <Channel role="regular" id="hc"><Pan unit="normalized" value="0.9" id="hp"/><Volume unit="decibel" value="-6" id="hv"/></Channel></Track>
    <Track contentType="notes" name="Cello (notes)" id="cn"><Channel role="regular" id="cnc"><Mute value="true" id="cnm"/></Channel></Track>
    <Track contentType="audio" name="Guitar take" id="g"><Channel role="regular" id="gc"><Volume unit="decibel" value="0" id="gv"/></Channel></Track>
  </Structure>
  <Arrangement id="a">
    <Lanes timeUnit="seconds" id="l">
      <Lanes track="c" id="cl">
        <Points unit="decibel" id="pts"><Target parameter="cv"/><RealPoint time="0" value="{vol}" interpolation="linear"/><RealPoint time="2" value="-4" interpolation="hold"/></Points>
      </Lanes>
      <Clips track="cn" timeUnit="beats" id="nc"><Clip time="0" duration="8" contentTimeUnit="beats"><Notes timeUnit="beats" track="cn" id="nn">
        {notes}
      </Notes></Clip></Clips>
    </Lanes>
    <Markers timeUnit="beats" id="mk">{markers}</Markers>
  </Arrangement>
</Project>'''


def dawproject(**kw):
    vals = dict(bpm=120, mute='false', pan=0.5, vol=-5.0, send=0.25,
                notes='<Note time="0" duration="1" key="60" vel="0.8" channel="0"/><Note time="1" duration="1" key="62" vel="0.8" channel="0"/>',
                markers='<Marker time="0" name="Intro"/><Marker time="4" name="Enter: Cello"/>')
    vals.update(kw)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as zf:
        zf.writestr('project.xml', XML.format(**vals))
        zf.writestr('metadata.xml', '<MetaData/>')
    return buf.getvalue()


SESSION = dict(bpm=120.0, tempo_points=[], markers=[dict(beat=0.0, name='Intro')],
               tracks=[dict(name='Cello', gain_db=-3.0, pan=0.0, send=0.25, spatial={},
                            notes=[dict(t=0, d=1, p=60, v=0.8), dict(t=1, d=1, p=62, v=0.8)]),
                       dict(name='Choir', gain_db=-6.0, pan=0.0, send=0.0, spatial={'azimuth': 30}, notes=[])])


class DawImport(unittest.TestCase):
    def test_unchanged_round_trip_is_empty(self):
        res = daw_import.plan(daw_import.read_project(dawproject()), SESSION, {'automation': {'Cello': {'gain_db': [[0, 0]]}}})
        self.assertEqual(res['payload'], {})
        self.assertTrue(any('Guitar take' in d for d in res['report']['dropped']))
        self.assertTrue(any('Choir: pan' in d for d in res['report']['dropped']))     # placed by spatial

    def test_changes_come_over(self):
        notes = ('<Note time="0" duration="1" key="60" vel="0.8" channel="0"/><Note time="1" duration="2" key="64" vel="0.5" channel="0"/>')
        marks = '<Marker time="0" name="Intro"/><Marker time="4" name="Enter: Cello"/><Marker time="16" name="Swell"/>'
        res = daw_import.plan(daw_import.read_project(dawproject(vol=-8.0, send=0.4, pan=0.25, notes=notes, markers=marks,
                                                                  mute='true', bpm=100)), SESSION, {})
        p = res['payload']
        self.assertEqual(p['tracks']['Cello'], {'gain_db': -6.0, 'send': 0.4})       # -8 fader - (-2) staging
        self.assertEqual(p['notes']['Cello'], [[0.0, 1.0, 60, 102, 0], [1.0, 2.0, 64, 64]])
        self.assertEqual(p['score_meta']['markers'], [{'beat': 16.0, 'name': 'Swell'}])
        self.assertEqual(p['score_meta']['automation']['Cello']['pan'], [[0.0, -0.5, 'step']])
        lane = p['score_meta']['automation']['Cello']['gain_db']
        self.assertEqual(lane, [[0.0, 0.0, 'linear'], [4.0, 4.0, 'step']])            # 2 s at 120 bpm, -4 - (-8)
        self.assertTrue(any('tempo 100' in d for d in res['report']['dropped']))
        self.assertTrue(any('muted' in d for d in res['report']['dropped']))

    def test_score_lane_kept_unless_replaced(self):
        score = {'automation': {'Cello': {'gain_db': [[0, -1]]}}}
        res = daw_import.plan(daw_import.read_project(dawproject(vol=-8.0)), SESSION, score)
        self.assertNotIn('gain_db', res['payload'].get('score_meta', {}).get('automation', {}).get('Cello', {}))
        res = daw_import.plan(daw_import.read_project(dawproject(vol=-8.0)), SESSION, score, replace_lanes=True)
        self.assertIn('gain_db', res['payload']['score_meta']['automation']['Cello'])


if __name__ == '__main__':
    unittest.main()
