import sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'backend'))
import numpy as np
from temporal import recover,cuts
from disk_cache import DiskCache
def test_repair_static():
    x=np.ones((3,20,20,4),np.float32);x[:,:,:,:3]=.4;x[1,10,10,:3]=.95
    m=np.zeros(x.shape[:3],bool);m[1,10,10]=True
    y,r=recover(x,m);assert r[1,10,10] and np.allclose(y[1,10,10,:3],.4);assert np.array_equal(y[~m],x[~m])
def test_scene_cut():
    x=np.ones((4,20,20,4),np.float32);x[:2,:,:,:3]=0
    assert cuts(x)==[0,2,4]
def test_cache(tmp_path):
    c=DiskCache(tmp_path,100000);a=np.zeros((4,4),np.float32);k=c.key(a,{'v':1});assert c.put(k,a);assert np.array_equal(c.get(k),a);assert c.key(a,{'v':2})!=k
