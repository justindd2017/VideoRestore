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

def test_frame_diagnostic_logging(caplog):
    import logging
    c=TestClient(app); x=source()
    h={'X-Width':'24','X-Height':'24','X-Strength':'1','X-Profile':'super8','X-Prompt-Hex':b'Remove dust'.hex(),
       'X-VR-Diagnostic':'version=rc5 reason=host_temporal_unsupported enabled=1 host_temporal=0 previous=not_attempted next=not_attempted'}
    with caplog.at_level(logging.INFO,logger='uvicorn.error'):
        r=c.post('/frame',headers=h,content=x[1].tobytes())
    assert r.status_code==200
    assert 'VR temporal route=/frame size=24x24' in caplog.text
    assert 'reason=host_temporal_unsupported' in caplog.text
    assert 'Remove dust' not in caplog.text
def test_temporal_diagnostic_logging(caplog):
    import logging
    c=TestClient(app);x=source()
    h={'X-Width':'24','X-Height':'24','X-Strength':'1','X-Profile':'super8','X-Prompt-Hex':b'Remove dust'.hex(),
       'X-VR-Diagnostic':'version=rc5 reason=temporal_active previous=ok next=ok'}
    with caplog.at_level(logging.INFO,logger='uvicorn.error'):
        r=c.post('/temporal',headers=h,content=x.tobytes())
    assert r.status_code==200
    assert 'VR temporal route=/temporal size=24x24' in caplog.text
    assert 'reason=temporal_active' in caplog.text

def test_context_rejects_moving_local_detail(monkeypatch):
    import temporal_live
    # Force perfect global alignment to isolate the local motion rejection.
    # Neighbors agree at the dust pixel, but not in the surrounding texture.
    x=source();x[1,10:15,10:15,:3]=.55;x[1,12,12,:3]=.95
    monkeypatch.setattr(temporal_live,'align',lambda a,b:(b.copy(),np.ones(a.shape[:2],bool)))
    out,mask,report=temporal_live.repair_center_report(x,rule_plan('Remove dust','super8'),1)
    assert report['consensus']>=1 and report['context_rejected']>=1
    assert report['status']=='local_context_rejected'
    assert not mask[12,12] and np.array_equal(out,x[1])

def test_report_accepts_recorded_sample():
    from temporal_live import repair_center_report
    x=source();out,m,r=repair_center_report(x,rule_plan('Remove dust','super8'),.5)
    assert r['status']=='repaired' and r['accepted']==1
    assert m[12,12] and np.allclose(out[12,12,:3],.675)
    assert np.array_equal(out[:,:,3],x[1,:,:,3])

def test_reject_invalid_neighbor(monkeypatch):
    import temporal_live
    x=source();x[0,12,12,3]=.2
    monkeypatch.setattr(temporal_live,'align',lambda a,b:(b.copy(),np.ones(a.shape[:2],bool)))
    out,m,r=temporal_live.repair_center_report(x,rule_plan('Remove dust','super8'),1)
    assert not m.any() and r['status']=='neighbors_invalid'
    assert np.array_equal(out,x[1])

def test_http_temporal_statistics(caplog):
    import logging
    x=source();c=TestClient(app)
    h={'X-Width':'24','X-Height':'24','X-Strength':'1','X-Profile':'super8','X-Prompt-Hex':b'Remove dust'.hex()}
    with caplog.at_level(logging.INFO,logger='uvicorn.error'):
        r=c.post('/temporal',headers=h,content=x.tobytes())
    assert r.status_code==200
    assert r.headers['X-Temporal-Status']=='repaired'
    assert r.headers['X-Temporal-Accepted']=='1'
    assert 'VR temporal result status=repaired' in caplog.text
