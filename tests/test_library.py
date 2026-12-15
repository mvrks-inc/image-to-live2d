import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase,main
import os
import contextlib
import io
from equip_hands import assemble,DEFAULT,select_hands
from hand_sheet import pairs
from rigpack import pieces,whole
from rigpack.pieces import FINGERS

class LibraryTests(TestCase):
    def test_arm_review_separates_neutral_art_before_packing(self):
        from arm_review import plates
        arms=dict(L=dict(library={'Point':{}},variants={'Point':'PointL'}),
                  R=dict(layers={'hand':'PalmR'},drape=dict(layer='Cuff',raised='CuffUp')))
        visible={'Body':'torso','Mouth':'torso','ShoulderL':'L','SleeveL':'L',
                 'HandL':'L','HandLIndex':'L','PalmR':'R','Cuff':'R'}
        order=['Body','@face','Guide','ShoulderL','SleeveL','HandL','HandLIndex',
               'PointL','PointLIndex','Cuff','CuffUp','PalmR']
        mouth=dict(corners=[[40,60],[60,60]],open='Mouth',closed='Closed')
        cfg=dict(body=dict(arms=arms),features=dict(mouth=mouth),hidden=['Guide'],order=order)
        with TemporaryDirectory() as t:
            root=Path(t).resolve()
            (root/'parts').mkdir()
            for key in visible:
                (root/'parts'/(key+'.png')).touch()
            self.assertEqual({k:side for k,side,path in plates(cfg,(100,100),root)},visible)

    def test_new_arm_defaults_preserve_measured_limits(self):
        from self_test import config
        for lead in 'RL':
            cfg=config()
            cfg['body']['wave_side']=lead
            arms=cfg['body']['arms']
            other=arms['L' if lead=='R' else 'R']
            other.update(limits=dict(elbow=[-33,41]),backing=True)
            whole.stage(cfg)
            self.assertEqual(arms[lead]['limits'],dict(arm=[-80,80],elbow=[-150,150],wrist=[-60,60]))
            self.assertFalse(arms[lead]['backing'])
            self.assertEqual(other['limits'],dict(arm=[-80,80],elbow=[-33,41],wrist=[-60,60]))
            self.assertTrue(other['backing'])

    def test_relative_path(self):
        # Minimal registration, no SDK and no character files.
        arm={"wrist":[10,20],"tip":[10,6],"fingers":{f:{"root":[10,12],"path":"M 9 9 Z"} for f in FINGERS}}
        cfg={"body":{"arms":dict(L=arm,R=arm)},"source":"original.png"}
        with TemporaryDirectory() as t,contextlib.redirect_stdout(io.StringIO()):
            root=Path(t)
            (root/cfg["source"]).write_bytes(b"registration-test")
            path=root/"project.json"
            path.write_text(json.dumps(cfg))
            assemble(path,Path(os.path.relpath(DEFAULT)),root/"relative")
            assemble(path,DEFAULT,root/"absolute")
            for f in (root/"relative").iterdir():
                self.assertEqual(f.read_bytes(),(root/"absolute"/f.name).read_bytes())
            ready=json.loads((root/'absolute/project.json').read_text())
            arms=ready['body']['arms']
            self.assertIn('Offer',arms['L']['library']['Side']['turn_from'])
            for side in arms:
                self.assertTrue(0 < arms[side]['library']['Relax']['fold'] < 1)
            self.assertEqual(list(arms['L']['library']),
                             ['Offer','Peace','Palm','Point','Good','Chin','Fist','Side','Mini','Relax','PointSide'])
            self.assertEqual(list(arms['R']['library']),['Point','Relax','PointSide'])
            for side in arms:
                self.assertEqual(arms[side]['limits'],dict(arm=[-80,80],elbow=[-150,150],wrist=[-60,60]))
                self.assertFalse(arms[side]['backing'])
            for pose in arms['L']['library'].values():
                self.assertTrue((root/'absolute'/pose['sheet']).is_file())

    def test_cues_and_registration(self):
        sheet=json.loads((DEFAULT/'poses.json').read_text())
        cfg={'body':{'wave_side':'R'},'actions':{tag:{'R':cue} for tag,cue in sheet['actions'].items()}}
        cfg['actions']['nod']={'L':{'shapes':[{'variant':'Back'}]}}
        selected=select_hands(cfg,sheet['library'])
        self.assertEqual(list(selected['L']),['Point','Back','Relax','PointSide'])
        self.assertEqual(list(selected['R']),
                         ['Offer','Peace','Palm','Point','Good','Chin','Fist','Side','Mini','Relax','PointSide'])
        extras=select_hands(cfg,sheet['library'],add_motion=['thumbs_up','custom_finger_heart','shrug'])
        self.assertEqual(extras, selected)
        self.assertEqual(select_hands(cfg,sheet['library'],full=True)['R'].keys(),
                         {'Peace','Palm','Point','Side','Relax'})
        restored=select_hands(cfg,sheet['library'],add_motion=['think','shake_head','fist_pump'])
        self.assertEqual(restored, selected)
        for options in ({'tags':'standard'}, {'acting_set':False}):
            basic = select_hands(cfg, sheet['library'], **options)
            self.assertEqual(set(selected['R']) - set(basic['R']), {'Good', 'Chin', 'Fist'})
        without_thumb = dict(sheet['library'])
        without_thumb.pop('Good')
        self.assertNotIn('Good', select_hands(cfg, without_thumb)['R'])
        with self.assertRaisesRegex(ValueError, 'thumbs_up_wink'):
            select_hands(cfg, without_thumb, add_motion=['custom_thumbs_up_wink'])
        self.assertEqual(restored['L'],selected['L'])
        full=select_hands(cfg,sheet['library'],all_poses=True)
        for side in 'RL':
            self.assertEqual(list(full[side]),list(sheet['library']))

    def test_extend_prior_slots_without_renumbering(self):
        sheet=json.loads((DEFAULT/'poses.json').read_text())
        cfg={'body':{},'actions':{k:{'L':v} for k,v in sheet['actions'].items()}}
        prior=['Peace','Palm','Point','Fist','Side','Relax']
        slots=[f'L/{i}/{name}' for i,name in enumerate(prior,1)]
        selected=select_hands(cfg,sheet['library'],baseline={'features':{'slots':slots[::-1]}})
        self.assertEqual(list(selected['L']),prior+['Offer','Good','Chin','Mini','PointSide'])
        self.assertEqual(list(selected['R']),['Point','Relax','PointSide'])
        for bad in (slots[1:],slots+['L/3/Offer'],slots+['L/7/Point']):
            with self.assertRaisesRegex(ValueError,'from last time'):
                select_hands(cfg,sheet['library'],baseline={'features':{'slots':bad}})

    def test_new_gestures_require_their_own_drawings(self):
        lib=json.loads((DEFAULT/'poses.json').read_text())['library']
        with TemporaryDirectory() as t:
            path=Path(t)/'selection.json'
            for name,via,held in [('present','Side','Offer'),('think','Relax','Chin'),
                                  ('point','Relax','Point'),('love','Relax','Mini')]:
                with self.subTest(name=name):
                    path.write_text(json.dumps({'motions':[name]}))
                    poses=select_hands({'body':{}},lib,selection=path)
                    expected={via,held,'PointSide'} if name=='point' else {via,held}
                    self.assertEqual(set(poses['L']),expected)
                    self.assertEqual(set(poses['R']),expected if name=='point' else set())
                    if name=='point':
                        custom=select_hands({'body':{}},{k:lib[k] for k in (held,via)},selection=path)
                        for hand in custom.values():
                            self.assertEqual(list(hand),['Point','Relax'])
                    with self.assertRaisesRegex(ValueError,name+'.*'+held):
                        select_hands({'body':{}},{via:lib[via]},selection=path)

    def test_selection_and_prior_slots(self):
        lib=json.loads((DEFAULT/'poses.json').read_text())['library']
        cfg={'body':{}}
        with TemporaryDirectory() as t:
            path=Path(t)/'selection.json'
            path.write_text(json.dumps({'motions':['nod','custom_finger_heart']}))
            selected=select_hands(cfg,lib,selection=path)
            self.assertEqual(list(selected['L']),['Mini','Relax'])
            self.assertFalse(selected['R'])
            old={'features':{'slots':['R/1/OK','L/2/Good','L/1/Relax']}}
            selected=select_hands(cfg,lib,selection=path,baseline=old)
            self.assertEqual(list(selected['L']),['Relax','Good','Mini'])
            self.assertEqual(list(selected['R']),['OK'])
            with self.assertRaisesRegex(ValueError,'Relax'):
                select_hands(cfg,{'Mini':lib['Mini']},selection=path)

    def test_hand_turn_respects_art_and_mirroring(self):
        lib=json.loads((DEFAULT/'poses.json').read_text())['library']
        ends=[]
        for side,mirror in [('L',-1),('R',1)]:
            arm=dict(wrist=[0,0],width=50,direction=0,mirror=mirror,library=lib)
            hand=pieces.geometry(arm,'Palm')[0]
            point=hand['Index']['tip']
            move=pieces.turn(arm,side,'Palm',hand)
            params={'ParamHandTurn'+side:1}
            self.assertEqual(move(*point,{},'Index'),tuple(point))
            self.assertEqual(move(0,0,params),(0,0))
            self.assertIsNone(pieces.turn(arm,side,'Side',hand))
            self.assertIsNone(pieces.turn(arm,side,'Point',hand))
            end=move(*point,params,'Index')
            self.assertNotEqual(end,tuple(point))
            ends.append(end)
        self.assertAlmostEqual(ends[0][0],-ends[1][0])
        self.assertAlmostEqual(ends[0][1],ends[1][1])

    def test_sheet_uses_actual_signs(self):
        arms={'R':{'variants':{'A':'AR','B':'BR'}},'L':{'variants':{'B':'BL','C':'CL'}}}
        self.assertEqual(pairs(arms),[('Base',{'R':0,'L':0}),('A',{'R':1,'L':0}),
                                     ('B',{'R':2,'L':1}),('C',{'R':0,'L':2})])

if __name__=="__main__":main()
