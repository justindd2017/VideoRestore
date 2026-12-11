import pathlib,sys
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'backend'))
import numpy as np
from fastapi.testclient import TestClient
from server import app
from temporal_live import repair_center
from restore import rule_plan
def source():
    x=np.ones((3,24,24,4),np.float32);x[:,:,:,:3]=.4;x[1,12,12,:3]=.95;return x
def test_temporal():
    x=source();y,m=repair_center(x,rule_plan('Remove dust','super8'),1)
    assert m[12,12] and np.allclose(y[12,12,:3],.4)
    assert np.array_equal(y[~m],x[1][~m])
def test_scene_boundary():
    x=source();x[0,:,:,:3]=.05
    y,m=repair_center(x,rule_plan('Remove dust','super8'),1)
    assert not m.any() and np.array_equal(y,x[1])
def test_disagreement():
    x=source();x[0,:,:,:3]=.34;x[2,:,:,:3]=.46
    y,m=repair_center(x,rule_plan('Remove dust','super8'),1)
    assert not m.any() and np.array_equal(y,x[1])
def test_zero_strength():
    x=source();y,m=repair_center(x,rule_plan('Remove dust','super8'),0)
    assert np.array_equal(y,x[1]) and not m.any()
def test_temporal_http():
    c=TestClient(app);x=source()
    h={'X-Width':'24','X-Height':'24','X-Strength':'1','X-Profile':'super8','X-Prompt-Hex':b'Remove dust'.hex()}
    r=c.post('/temporal',headers=h,content=x.tobytes())
    assert r.status_code==200,r.text
    y=np.frombuffer(r.content,dtype='<f4').reshape(24,24,4)
    assert np.allclose(y[12,12,:3],.4)
    assert c.post('/temporal',headers=h,content=x[1].tobytes()).status_code==422
    r=c.post('/temporal',headers={**h,'X-Output':'mask'},content=x.tobytes())
    assert np.frombuffer(r.content,dtype='<f4').reshape(24,24,4)[12,12,0]==1
