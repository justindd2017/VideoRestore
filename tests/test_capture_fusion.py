import sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'backend'))
import numpy as np
from capture_fusion import estimate_offset,fuse
def test_offset():
    rng=np.random.default_rng(12);a=rng.random((10,24,24,4),dtype=np.float32);a[:,:,:,3]=1
    b=np.concatenate([a[:1],a],axis=0);r=estimate_offset(a,b,max_offset=2)
    assert r['offset']==1 and r['confident']
def test_fusion():
    a=np.ones((3,20,20,4),np.float32);a[:,:,:,:3]=.4
    p=a.copy();p[1,5,6,:3]=.99
    m=np.zeros(p.shape[:3],bool);m[1,5,6]=True;z=np.zeros_like(m)
    y,r=fuse(p,[a,a],[m,z,z],[0,0]);assert r[1,5,6] and np.allclose(y,a)
