"""Small model exporter. Geometry inputs in artboard pixels. MOC3 format 4.0 layout."""
import struct,itertools,math
from array import array
from pathlib import Path
from types import SimpleNamespace as NS

STEP=10  # Draw order between consecutive meshes. Leaves room to slot a layer in between.

def draw_order(index):
 return 100+STEP*index

class Project:
 def __init__(self,w,h):
  self.w,self.h=w,h
  self.multiply_layers=set()
  self.params=[];self.warps=[];self.meshes=[];self.parts=[]
  self.binds=[];self.positions=array('f');self.uvs=array('f');self.tris=array('H');self.masks=[]
  self.wforms=[];self.mforms=[]
 def part(self,name):
  self.parts.append(name)
  return len(self.parts)-1
 def param(self,name,keys,default,label='',*,unit=1):
  # A keyform is authored in geometry units. The public parameter can
  # use a larger unit to retain fine displacements around zero in Core.
  self.params.append(NS(name=name,keys=[k*unit for k in keys],values=keys,
                        default=default*unit,label=label or name))
 def keyset(self,ids):
  rev={p.name:i for i,p in enumerate(self.params)}
  ind=[rev[k] for k in ids]
  self.binds.append(ind)
  return len(self.binds)-1,[dict(zip(ids[::-1],a)) for a in itertools.product(*(self.params[i].values for i in ind[::-1]))]
 def position(self,pt,par):
  x,y=pt
  if par<0:return (x-self.w/2)/self.w,(y-self.h/2)/self.w
  x0,y0,w,h=self.warps[par].rect
  return (x-x0)/w,(y-y0)/h
 def warp(self,name,par,part,ids,rect,cols,rows,move):
  band,keys=self.keyset(ids)
  x0,y0,w,h=rect
  wp=NS(name=name,band=band,par=par,part=part,rect=rect,cols=cols,rows=rows,k0=len(self.wforms),nk=len(keys))
  self.warps.append(wp)
  for params in keys:
   self.wforms.append(len(self.positions))
   for r in range(rows+1):
    for c in range(cols+1):
     pt=move(x0+w*c/cols,y0+h*r/rows,params)
     self.positions.extend(self.position(pt,par))
  return len(self.warps)-1
 def mesh(self,name,par,part,ids,pts,uv,tri,move,opacity=lambda p:1,mask=None,tex=0):
  band,keys=self.keyset(ids)
  order=draw_order(len(self.meshes))
  m=NS(name=name,band=band,par=par,part=part,nv=len(pts),uv=len(self.uvs),tr=len(self.tris),nt=len(tri),k0=len(self.mforms),nk=len(keys),mask=len(self.masks) if mask is not None else 0,nm=int(mask is not None),tex=tex)
  assert len(uv)==m.nv and len(tri)%3==0 and 0<=min(tri)<=max(tri)<len(pts)<32768
  if mask is not None:self.masks.append(mask)
  self.meshes.append(m)
  for xy in uv:self.uvs.extend(xy)
  self.tris.extend(tri)
  for params in keys:
   self.mforms.append((opacity(params),order,len(self.positions)))
   for x,y in pts:self.positions.extend(self.position(move(x,y,params),par))
  return len(self.meshes)-1
 def save(self,path):
  Path(path).write_bytes(self.encode())
 def encode(self):
  pp,ds,ms,ps=self.parts,self.warps,self.meshes,self.params
  np,nd,nm,nparam=map(len,[pp,ds,ms,ps])
  groups=self.binds+[[] for _ in pp]
  masks=self.masks or [-1]
  data=bytearray(1984)
  data[:5]=b'MOC3\3'
  def blob(i,raw):
   assert len(data)%64==0
   struct.pack_into('<I',data,64+i*4,len(data))
   data.extend(raw)
   data.extend(bytes(-len(data)%64))
  def A(i,v,t='i'):
   if t=='s': raw=b''.join(struct.pack('64s',s.encode('ascii')) for s in v)
   elif isinstance(v,array): raw=v.tobytes()
   else:raw=array(t,v).tobytes()
   blob(i,raw)
  def columns(i,items,cols):
   for k,col in enumerate(cols):
    key,t=(col if isinstance(col,tuple) else (col,'i'))
    vals=[getattr(item,key) if isinstance(key,str) else key(item) if callable(key) else key for item in items]
    A(i+k,vals,t)
  def begins(lst):
   offset=0
   for sub in lst:
    yield offset if sub else 0
    offset+=len(sub)
  def flat(lst):return itertools.chain.from_iterable(lst)
  keys=[p.keys for p in ps]
  counts=[np,nd,nd,0,nm,nparam,np,len(self.wforms),0,len(self.mforms),len(self.positions),sum(map(len,groups)),len(groups),nparam,sum(map(len,keys)),len(self.uvs),len(self.tris),len(masks),1,nm,0,0,0]
  A(0,counts+[0]*9)
  A(1,[self.w,self.w*.5,self.h*.5,self.w,self.h,0],'f')
  A(2,[0]*np,'q');A(3,pp,'s');A(4,range(len(self.binds),len(self.binds)+np));A(5,range(np))
  columns(6,pp,[1,1,1,-1])
  columns(10,ds,[(0,'q'),('name','s'),'band',1,1,'part','par',0]);A(18,range(nd))
  columns(19,ds,['band','k0','nk',lambda d:(d.rows+1)*(d.cols+1),'rows','cols'])
  for i in range(25,29):A(i,[])
  # Double sided on all meshes. Bit 1 selects multiplicative blending.
  def flags(mesh):return 6 if mesh.name in self.multiply_layers else 4
  columns(29,ms,[(0,'q')]*4+[('name','s'),'band','k0','nk',1,1,'part','par','tex',(flags,'B'),'nv','uv','tr','nt','mask','nm'])
  columns(49,ps,[(0,'q'),('name','s'),(lambda p:max(p.keys),'f'),(lambda p:min(p.keys),'f'),('default','f'),0,2])
  A(56,range(nparam));A(57,[1]*nparam)
  A(58,[500]*np,'f');A(59,[1]*len(self.wforms),'f');A(60,self.wforms)
  for i in range(61,68):A(i,[])
  for i,v in enumerate(zip(*self.mforms)):A(68+i,v,'f' if i<2 else 'i')
  A(71,self.positions)
  A(72,flat(groups));A(73,begins(groups));A(74,map(len,groups))
  A(75,begins(keys));A(76,map(len,keys));A(77,flat(keys),'f')
  A(78,self.uvs);A(79,self.tris);A(80,masks)
  for i,v in enumerate([0,nm,nm,max(1000,100+nm*10),0]):A(81+i,[v])
  A(86,[0]*nm);A(87,range(nm));A(88,[-1]*nm)
  for i in range(89,101):A(i,[])
  A(101,[1]*nd);data.extend(bytes(128))
  return data
