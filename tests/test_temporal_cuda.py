import pathlib,sys
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'backend'))
import numpy as np
import pytest
from fastapi.testclient import TestClient
from restore import rule_plan
from temporal_live import repair_center_report,dust_settings
import temporal_cuda as tc
from server import app

def clip():
    a=np.ones((3,32,32,4),np.float32);a[:,:,:,:3]=.4;a[1,16,16,:3]=.95
    return a
def plan():return rule_plan('Remove dust','super8')
def test_sensitivity_defaults_and_bounds():
    assert dust_settings(.5)==(.17,5,3)
    assert dust_settings(1)[1]>5 and dust_settings(1)[2]==5
    with pytest.raises(ValueError):dust_settings(float('nan'))
def test_sensitivity_detects_larger_defect():
    a=clip();a[1,15:18,15:18,:3]=.58
    _,low,_=repair_center_report(a,plan(),1,.5)
    _,high,r=repair_center_report(a,plan(),1,1)
    assert np.count_nonzero(high)>np.count_nonzero(low)
    assert r['accepted']>0
def test_cpu_fallback(monkeypatch):
    monkeypatch.setattr(tc.gpu,'capabilities',lambda **kw:{'available':False})
    a=clip();out,m,r=tc.dispatch_temporal(a,plan(),1,'cuda')
    assert r['engine']=='cpu' and r['engine_reason']=='cuda_unavailable' and m[16,16]
def test_gpu_admission_fallback(monkeypatch):
    monkeypatch.setattr(tc.gpu,'capabilities',lambda **kw:{'available':True})
    monkeypatch.setattr(tc.gpu,'run_bounded_cuda',lambda *a,**k:(None,'vram_reserve'))
    _,m,r=tc.dispatch_temporal(clip(),plan(),1,'cuda')
    assert r['engine']=='cpu' and r['engine_reason']=='vram_reserve' and m[16,16]
def test_gpu_dispatch_success(monkeypatch):
    monkeypatch.setattr(tc.gpu,'capabilities',lambda **kw:{'available':True})
    a=clip()
    monkeypatch.setattr(tc.gpu,'run_bounded_cuda',lambda *a_,**kw:(repair_center_report(a,plan(),1),'cuda'))
    _,m,r=tc.dispatch_temporal(a,plan(),1,'cuda')
    assert r['engine']=='cuda' and m[16,16] and r['estimated_gpu_mib']>=512
def test_cache_and_sensitivity_http():
    a=clip();a[1,16,16,:3]=.93
    h={'X-Width':'32','X-Height':'32','X-Strength':'.77','X-Profile':'super8','X-Prompt-Hex':b'Remove dust'.hex(),'X-Dust-Sensitivity':'.66'}
    c=TestClient(app)
    r=c.post('/temporal',headers=h,content=a.tobytes())
    assert r.status_code==200 and r.headers['X-Temporal-Cache']=='miss'
    again=c.post('/temporal',headers=h,content=a.tobytes())
    assert again.headers['X-Temporal-Cache']=='hit' and again.content==r.content
    r2=c.post('/temporal',headers={**h,'X-Dust-Sensitivity':'.67'},content=a.tobytes())
    assert r2.headers['X-Temporal-Cache']=='miss'
    assert c.post('/temporal',headers={**h,'X-Dust-Sensitivity':'nan'},content=a.tobytes()).status_code==422
def test_cuda_hardware_if_available():
    cp=pytest.importorskip('cupy')
    try:cp.ones(1).sum().get()
    except Exception:pytest.skip('CUDA runtime unavailable')
    a=clip()
    result,reason=tc.gpu.run_bounded_cuda(a[1].shape,
        lambda cp,nd:tc.cuda_center(a,plan(),1,.5,cp,nd),temporal=True)
    if result is None:pytest.skip(reason)
    out,m,r=result
    assert m[16,16] and r['accepted']==1 and np.allclose(out[16,16,:3],.4)
    assert np.array_equal(out[~m],a[1][~m])
    a[0,:,:,:3]=.05
    result,_=tc.gpu.run_bounded_cuda(a[1].shape,
        lambda cp,nd:tc.cuda_center(a,plan(),1,.5,cp,nd),temporal=True)
    assert result is not None and result[2]['status']=='scene_boundary' and not result[1].any()
