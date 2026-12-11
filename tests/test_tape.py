import pathlib,sys
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'backend'))
import numpy as np
from tape import dropout_mask,chroma_shift,correct_rows
def test_dropout():
    a=np.ones((20,40,4),np.float32);a[:,:,:3]=.3;b=a.copy();b[8,4:30,:3]=.9
    m=dropout_mask(b,a,min_run=7);assert m[8,15] and not m[7,15]
def test_chroma_identity():
    a=np.ones((10,20,4),np.float32)*.4;a[:,:,3]=1
    assert np.allclose(chroma_shift(a),a,atol=1e-5)
def test_row_correction():
    r=np.random.default_rng(4);a=np.ones((12,60,4),np.float32);a[:,:,:3]=r.random((12,60,1));b=a.copy();b[5]=np.roll(a[5],3,axis=0)
    y,s=correct_rows(b,a);assert s[5]==3 and np.allclose(y[5,8:-8],a[5,8:-8])
