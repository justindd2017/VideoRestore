import sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'backend'))
import numpy as np,pytest
from inpaint import composite,propainter
def test_mask_composite():
    a=np.ones((3,12,12,4),np.float32)*.4;a[:,:,:,3]=1
    m=np.zeros(a.shape[:3],bool);m[1,3,4]=True
    g=np.zeros(a.shape[:3]+(3,),np.float32);y=composite(a,g,m)
    assert np.array_equal(y[~m],a[~m]);assert np.all(y[1,3,4,:3]==0);assert y[1,3,4,3]==1
def test_inpaint_opt_in():
    with pytest.raises(ValueError):propainter(None,None,'a','b','c')
