"""Head turns fitted to a synthetic direction sheet."""
from copy import deepcopy
from unittest import TestCase
from rigpack import turn,portrait
from rigpack.acting import X,Y

class Probe:
    def __init__(self):self.maps={}
    def warp(self,name,parent,part,axes,box,cols,rows,move):
        self.maps[name]=move
        return name

def sheet():
    rows=[]
    for y in (-1,0,1):
        for x in (-1,0,1):
            rows.append(dict(neck=[80,120,140],jaw=[100+7*x,120+y],cheeks=[62+x,138+x],
                eyes=[[68+9*x,70+3*y],[88+11*x,70+3*y],[112+11*x,70+3*y],[132+9*x,70+3*y]],
                irises=[[78+10*x,70+3*y],[122+10*x,70+3*y]],nose=[100+12*x,90+4*y],
                mouth=[[90+8*x,100+2*y],[110+8*x,100+2*y]]))
    guide=dict(neck=[80,120],source=dict(nose=[100,90],noseLeft=[96,90],noseRight=[104,90],cheeks=[62,138]),
               views=rows)
    eyes={s:dict(corners=rows[4]["eyes"][i:i+2],white=s,iris="I"+s,lash="Top"+s,crease="Fold"+s)
          for i,s in ((0,"R"),(2,"L"))}
    cfg=dict(body=dict(head=[100,80,100,100],neck=dict(jaw=[100,120]),portrait=guide),markers={},
        features=dict(skin="Skin",eyes=eyes,nose={"front":"a","left":"b","right":"c"},
        mouth=dict(corners=rows[4]["mouth"],open="Speak",closed="Rest")),order=["Jewel","@face"])
    portrait.register(cfg)
    return cfg

class TestTurn(TestCase):
    def test_groups_without_names(self):
        from rigpack import pieces
        groups=pieces.group_map(sheet(),['Skin','Speak','Rest','SmileLash','b'])
        self.assertEqual(groups,dict(Skin='PartFace',Speak='PartMouth',Rest='PartMouth',SmileLash='PartEyes',b='PartFace'))
    def test_without_nose_layers(self):
        cfg=sheet()
        del cfg['body']['portrait']['source']['noseLeft']
        with self.assertRaises(ValueError):turn.install(Probe(),0,cfg,0,{})
        del cfg['features']['nose']
        turn.install(Probe(),0,cfg,0,{})
    def test_motion_on_separate_surfaces(self):
        cfg=sheet()
        eye=cfg["markers"]["eyeR0"]
        self.assertEqual(eye[0],"TopR")
        probe=Probe()
        _,parents=turn.install(probe,0,cfg,0,{})
        self.assertEqual(parents["IR"],"WarpViewIrisR")
        self.assertEqual(parents["FoldR"],parents["R"])
        for dx in (-1,0,1):
            for dy in (-1,0,1):
                def move(k,x,y):return probe.maps[parents[k]](x,y,{X:20*dx,Y:-12*dy})
                self.assertEqual(move("Skin",100,120),(100+7*dx,120+dy))
                self.assertEqual(move("Rest",100,100),(100+8*dx,100+2*dy))
                self.assertEqual(move("Skin",100,100)[0],100+dx)
                self.assertEqual(move("IR",78,70),(78+10*dx,70+3*dy))
                self.assertAlmostEqual(move("IR",83,70)[0]-move("IR",73,70)[0],min(10,10+dx))
                self.assertEqual(move("R",88,70)[0]-move("R",68,70)[0],20+2*dx)
                self.assertEqual(move("L",132,70)[0]-move("L",112,70)[0],20-2*dx)
                for k,x in (("a",100),("b",96),("c",104)):
                    self.assertEqual(move(k,x,90),(100+12*dx,90+4*dy))
    def test_scale_and_pan(self):
        v=sheet()["body"]["portrait"]["views"][0]
        z=deepcopy(v)
        tr=lambda p:[p[0]*2+3,p[1]*2+6]
        for key in ("jaw","nose"):z[key]=tr(v[key])
        for key in ("eyes","irises","mouth"):z[key]=[tr(p) for p in v[key]]
        z["cheeks"]=[x*2+3 for x in v["cheeks"]]
        z["neck"]=[163,243,286]
        self.assertEqual(turn.normalize(v,40),turn.normalize(z,40))
    def test_attachment(self):
        cfg=sheet()
        g=cfg["body"]["portrait"]
        tr=dict(layers=["Jewel"],source=[[20,30],[40,30]],views=[v['eyes'][:2] for v in g["views"]])
        g["tracks"]=[tr]
        m=Probe()
        turn.install(m,0,cfg,0,{})
        move=m.maps[m.depth_parents["Jewel"]]
        self.assertEqual(move(20,30,{X:0,Y:0}),(20,30))
        self.assertEqual(move(40,30,{X:20,Y:0}),(51,30))
        cfg["body"]["yaw_layers"]={"Jewel":1}
        with self.assertRaises(ValueError):turn.install(m,0,cfg,0,{})
    def test_relative_peaks(self):
        poses=[{X:25,Y:4},{X:30,Y:5},{X:-27,Y:-3}]
        turn.fit_motion(poses)
        self.assertEqual(poses[1],{X:20,Y:5})
        self.assertLess(poses[0][X],poses[1][X])
        self.assertEqual(poses[2][X],-18)

    def test_scale_matches_projected_travel(self):
        guide = sheet()["body"]["portrait"]
        # Four times the eye spacing in pixels should give the same fitted motion.
        for factor in (1, 4):
            g = deepcopy(guide)
            g["corners"] = [[factor*x, factor*y] for x,y in guide["corners"]]
            g["neck"] = [v*factor for v in guide["neck"]]
            for i, view in enumerate(g["views"]):
                # A strongly asymmetric guide, including a large vertical offset.
                if i == 5:
                    view["eyes"] = [[x+12,y] for x,y in view["eyes"]]
                if i == 1:
                    view["eyes"] = [[x,y-8] for x,y in view["eyes"]]
            poses = [{X:20, Y:12}, {X:-10, Y:-6}, {X:0, Y:0}]
            turn.fit_motion(poses, g)
            self.assertEqual(poses, [{X:10,Y:6}, {X:-5,Y:-3}, {X:0,Y:0}])

    def test_subtle_views_do_not_gain_motion(self):
        poses = [{X:6,Y:-2}, {X:-3,Y:1}]
        before = deepcopy(poses)
        turn.fit_motion(poses, sheet()["body"]["portrait"])
        self.assertEqual(poses, before)


class TestHairline(TestCase):
    @staticmethod
    def measured():
        cfg=sheet()
        cfg["body"]["portrait"]["hairline"]=dict(layers=["Jewel"],axis=97,
            samples=[[30,[94,100,106]],[60,[88,100,112]]],
            temples=[[50,[98,100,102]],[150,[99,100,101]]])
        return cfg

    @staticmethod
    def motion(cfg,key="Jewel"):
        m=Probe()
        turn.install(m,0,cfg,0,{})
        return m.maps[m.depth_parents[key]]

    def test_automatic_roots_respect_other_parents_and_opt_out(self):
        cfg=sheet()
        g=cfg["body"]["portrait"]
        cfg["hair_roles"]=dict.fromkeys(["Front","Child","Pinned","Still","Far","Edge"],"bangs")
        cfg["hair_roles"]["Back"]="rear"
        cfg["order"].extend(cfg["hair_roles"])
        cfg["hair"]=[dict(layer="Front"),dict(layer="Child",attach_to="Front")]
        cfg["body"]["yaw_layers"]=dict(Front=.4,Still=0,Far=-.2,Edge="contour")
        g["tracks"]=[dict(layers=["Pinned"],views=[v["nose"] for v in g["views"]])]
        def shift():
            return self.motion(cfg,"Front")(100,60,{X:20,Y:0})[0]-100
        original=shift()
        portrait.register(cfg)
        self.assertEqual(g["hairline"]["layers"],["Front"])
        self.assertGreater(shift(),original)
        g["hairline"]=False
        portrait.register(cfg)
        self.assertEqual(shift(),original)

    def test_midline_and_temples_follow_their_own_landmarks(self):
        move=self.motion(self.measured())
        for x,dx in [(50,2),(97,9),(150,1)]:
            for yaw in (-1,0,1):
                for pitch in (-1,0,1):
                    self.assertEqual(move(x,45,{X:yaw*20,Y:-pitch*12}),(x+yaw*dx,45+3*pitch))

    def test_row_origin_and_scale(self):
        cfg=self.measured()
        g=cfg["body"]["portrait"]
        g["neck"]=[60,140]  # The original is twice the width of a reference.
        g["hairline"]["samples"][0][1]=[100,105,114,94,100,106,87,97,107]
        move=self.motion(cfg)
        self.assertEqual([move(97,30,{X:20,Y:y})[0] for y in (12,0,-12)],[115,109,117])
        self.assertEqual(move(97,30,{X:0,Y:12})[0],97)

    def test_invalid_measurement_or_competing_track(self):
        for bad in (dict(samples=[[30,[90,110]]]),dict(layers=["Jewel","Jewel"]),{}):
            cfg=self.measured()
            g=cfg["body"]["portrait"]
            g["hairline"].update(bad)
            if not bad:g["tracks"]=[dict(layers=["Jewel"],views=[v["nose"] for v in g["views"]])]
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                turn.install(Probe(),0,cfg,0,{})

    def test_inset_wisp_and_crown_share_the_forehead(self):
        cfg=sheet()
        cfg["order"]+=["Part","Inset","Tail"]
        cfg["hair_roles"]=dict(Part="bangs",Inset="wisp",Tail="wisp")
        cfg["hair"]=[dict(layer="Inset",root=[90,40]),dict(layer="Tail",root=[48,40])]
        cfg["body"]["portrait"]["crown"]=dict(source=10,views=[10]*9)
        portrait.register(cfg)
        m=Probe()
        turn.install(m,0,cfg,0,{})
        self.assertEqual(m.depth_parents["Inset"],m.depth_parents["Part"])
        self.assertNotIn("Tail",m.depth_parents)
        move=m.maps[m.depth_parents["Part"]]
        self.assertEqual(move(100,10,{X:20,Y:0})[0],100)
        self.assertEqual(move(100,70,{X:20,Y:0})[0],111)

    def test_inertia_reads_the_same_root_as_the_rig(self):
        from rigpack import hair
        cfg=self.measured()
        cfg["hair_inertia"]="root"
        cfg["hair"]=[dict(layer="Jewel",root=[97,45]),dict(layer="Tip",attach_to="Jewel",root=[50,45])]
        before=deepcopy(cfg)
        self.assertEqual([v["_yaw"] for v in hair.attached(cfg)],[.9,.2])
        self.assertEqual(cfg,before)
        cfg["body"]["portrait"]["hairline"]["layers"].append("Tip")
        cfg["order"].append("Tip")
        with self.assertRaisesRegex(ValueError,"independent"):
            self.motion(cfg)

    def test_crossing_and_out_of_frame_pins(self):
        cfg=self.measured()
        g=cfg["body"]["portrait"]
        g["hairline"]["samples"][0][1][2]=160
        with self.assertRaisesRegex(ValueError,"hairline"):
            turn.validate(g,(160,160))
        g["hairline"]["samples"][0][1][2]=145
        with self.assertRaisesRegex(ValueError,"folds"):
            self.motion(cfg)

    def test_side_seams_and_nape_follow_the_contour_before_tip_sway(self):
        cfg=sheet()
        cfg["hair_roles"]=dict(Part="bangs",Lock="side",Back="rear",Tip="wisp",Pin="accessory",Fixed="rear")
        cfg["order"].extend(cfg["hair_roles"])
        cfg["hair"]=[dict(layer="Tip",attach_to="Lock")]
        cfg["body"]["yaw_layers"]=dict(Lock=.7,Back=.1,Fixed=0)
        g=cfg["body"]["portrait"]
        g["views"][5]["eyes"][0][0]-=4
        g["views"][5]["cheeks"]=[64,142]
        portrait.register(cfg)
        portrait.register(cfg)
        self.assertEqual(g["hairline"],dict(layers=["Part","Lock","Back","Pin"],sides=True))
        lock=self.motion(cfg,"Lock")
        back=self.motion(cfg,"Back")
        pose={X:20,Y:0}
        self.assertEqual([lock(x,70,pose)[0]-x for x in (68,132)],[8,10])
        self.assertEqual([lock(x,120,pose)[0]-x for x in (68,132)],[2,4])
        for yaw in (-20,0,20):
            for pitch in (-12,0,12):
                for x,y in [(45,30),(151,70),(80,120)]:
                    p={X:yaw,Y:pitch}
                    self.assertEqual(lock(x,y,p),back(x,y,p))
                self.assertEqual(back(80,120,p)[1],120-pitch/12)
                self.assertEqual(back(80,180,p),(80,180))
        self.assertNotEqual(lock(80,150,pose),back(80,150,pose))

    def test_upper_temple_measurements_do_not_pin_the_cheeks(self):
        cfg=self.measured()
        cfg["hair_roles"]={"Strand":"side"}
        cfg["order"].append("Strand")
        portrait.register(cfg)
        move=self.motion(cfg,"Strand")
        pose={X:20,Y:0}
        self.assertEqual(move(50,25,pose)[0],52)
        self.assertEqual(move(68,70,pose)[0],78)
        self.assertEqual(move(68,120,pose)[0],69)
        cfg=self.measured()
        cfg["body"]["portrait"]["hairline"]["sides"]=False
        self.assertEqual(self.motion(cfg)(50,120,pose)[0],52)
