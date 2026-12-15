"""An active pointing hand and its cuff must clear the other sleeve together."""
import unittest
from rigpack import binary, pieces, props


class PointOrderTests(unittest.TestCase):
    def setUp(self):
        self.hand=pieces.drawings('PointR')
        self.cfg={'body':{'arms':{'R':{'variants':{'Point':'PointR'}}}},
                  'order':['SleeveR',*self.hand,'SleeveL']}
        self._make_model([0,1,2])

    def _make_model(self,keys):
        self.model=binary.Project(100,100)
        part=self.model.part('Arm')
        self.model.param('ParamSignR',keys,0)
        self.model.param('ParamFoldR',[0,1],0)
        for name in self.cfg['order']:
            ids=['ParamFoldR'] if name=='SleeveR' else []
            self.model.mesh('ArtMesh'+name,-1,part,ids,
                            [(0,0),(0,1),(1,0)],[(0,0),(0,1),(1,0)],
                            [0,1,2],lambda x,y,p:(x,y+p.get('ParamFoldR',0)),
                            opacity=lambda p:1-.5*p.get('ParamFoldR',0))

    def test_without_declaration_or_selection(self):
        motions=[{'Type':'point','File':'motions/point.motion3.json'}]
        decl={'Arms':[{'Finger':{'Mesh':'ArtMeshPointRIndex'}}]}
        self.assertEqual(props.foreground_hand(self.cfg,motions),[])
        self.assertEqual(props.foreground_hand(self.cfg,[],decl),[])
        self.assertEqual(props.foreground_hand(self.cfg,motions,decl),self.hand)

    def test_sleeve_tracks_point_only_and_preserves_vertices(self):
        model=self.model
        before=list(model.mforms)
        props.place_hand(model,self.hand,self.cfg)
        sleeve,hand,*_,other=model.meshes
        forms=model.mforms
        self.assertEqual(model.binds[sleeve.band],[1,0])
        self.assertEqual(sleeve.nk,6)
        self.assertEqual(forms[:2],before[:2])
        self.assertEqual(forms[4:6],before[:2])
        for i in range(2):
            alpha,order,start=forms[2+i]
            self.assertEqual((alpha,start),before[i][::2])
            self.assertLess(forms[other.k0][1],order)
            self.assertLess(order,forms[hand.k0][1])
        self.assertEqual(forms[other.k0][2],before[-1][2])

    def test_point_shapes_share_one_sleeve_binding(self):
        side=pieces.drawings('SideR')
        self.cfg['body']['arms']['R']['variants'].update(Relax='RelaxR',PointSide='SideR')
        self.cfg['order'][-1:-1]=[*pieces.drawings('RelaxR'),*side]
        self._make_model([0,1,2,3])
        motions=[{'Type':'point','File':'motions/point_left.motion3.json'}]
        decl={'Arms':[{'Finger':{'Mesh':'ArtMeshPointRIndex'}}]}
        front=props.foreground_hand(self.cfg,motions,decl)
        self.assertEqual(front,self.hand+side)
        model=self.model
        before=model.mforms[:2]
        props.place_hand(model,front,self.cfg)
        meshes={mesh.name:mesh for mesh in model.meshes}
        sleeve=meshes['ArtMeshSleeveR']
        self.assertEqual(model.binds[sleeve.band],[1,0])
        self.assertEqual(sleeve.nk,8)
        self.assertEqual(model.mforms[:2],before)
        self.assertEqual(model.mforms[4:6],before)
        other=model.mforms[meshes['ArtMeshSleeveL'].k0][1]
        for slot,hand in [(1,'ArtMeshPointR'),(3,'ArtMeshSideR')]:
            palm=model.mforms[meshes[hand].k0][1]
            for i in range(2):
                alpha,order,start=model.mforms[slot*2+i]
                self.assertEqual((alpha,start),before[i][::2])
                self.assertLess(other,order)
                self.assertEqual(order,palm-1)

    def test_only_the_occluded_shape_moves_its_cuff(self):
        side=pieces.drawings('SideR')
        self.cfg['body']['arms']['R']['variants']['PointSide']='SideR'
        self.cfg['order']=['SleeveR',*side,'SleeveL',*self.hand]
        self._make_model([0,1,2])
        motions=[{'Type':'point','File':'motions/point_left.motion3.json'}]
        decl={'Arms':[{'Finger':{'Mesh':'ArtMeshPointRIndex'}}]}
        front=props.foreground_hand(self.cfg,motions,decl)
        self.assertEqual(front,side)
        props.place_hand(self.model,front,self.cfg)
        forms=self.model.mforms
        self.assertEqual(forms[2:4],forms[:2])
        self.assertGreater(forms[4][1],forms[0][1])
