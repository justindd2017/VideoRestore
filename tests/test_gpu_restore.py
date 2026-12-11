import pathlib,sys
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'backend'))
import numpy as np
import pytest
from fastapi.testclient import TestClient
from restore import repair,rule_plan
import gpu_restore as g
from server import app

def frame():
    x=np.ones((24,24,4),np.float32);x[:,:,:3]=.4;x[12,12,:3]=.95
    x[1,1,3]=.5;x[2,2,:3]=1.2
    return x
def test_cpu_default(monkeypatch):
    monkeypatch.setattr(g,'capabilities',lambda **kw:pytest.fail('CPU should not probe CUDA'))
    x=frame();p=rule_plan('Remove dust','super8')
    y,m,engine,reason=g.dispatch(x,p,1)
    a,b=repair(x,p,1)
    assert engine=='cpu' and reason=='cpu_requested'
    assert np.array_equal(y,a) and np.array_equal(m,b)
def test_missing_cuda_fallback(monkeypatch):
    monkeypatch.setattr(g,'capabilities',lambda **kw:{'available':False})
    x=frame();p=rule_plan('Remove dust','super8')
    y,m,engine,reason=g.dispatch(x,p,1,'cuda')
    assert engine=='cpu' and reason=='cuda_unavailable' and m[12,12]
def test_unsupported_plan_no_probe(monkeypatch):
    monkeypatch.setattr(g,'capabilities',lambda **kw:pytest.fail('unsupported plan must not probe GPU'))
    y,m,engine,reason=g.dispatch(frame(),rule_plan('Reduce chroma noise','vhs'),.5,'cuda')
    assert engine=='cpu' and reason=='unsupported_cuda_operations'
def test_vram_and_failure_fallback(monkeypatch):
    monkeypatch.setattr(g,'capabilities',lambda **kw:{'available':True})
    monkeypatch.setattr(g,'_run_cuda',lambda *args:(None,'vram_reserve'))
    p=rule_plan('Remove dust','super8')
    assert g.dispatch(frame(),p,1,'cuda')[2:]==('cpu','vram_reserve')
    def fail(*args):raise MemoryError()
    monkeypatch.setattr(g,'_run_cuda',fail)
    assert g.dispatch(frame(),p,1,'cuda')[2:]==('cpu','cuda_failure_MemoryError')
def test_http_gpu_fallback(monkeypatch):
    monkeypatch.setattr(g,'capabilities',lambda **kw:{'available':False})
    h={'X-Width':'24','X-Height':'24','X-Strength':'1','X-Profile':'super8','X-Prompt-Hex':b'Remove dust'.hex(),'X-Engine':'cuda'}
    c=TestClient(app)
    r=c.post('/frame',headers=h,content=frame().tobytes())
    assert r.status_code==200 and r.headers['X-Engine']=='cpu'
    assert r.headers['X-Engine-Reason']=='cuda_unavailable'
    assert c.post('/frame',headers={**h,'X-Engine':'invalid'},content=frame().tobytes()).status_code==422
def test_device_budget():
    assert g.required_mib((2160,3840,4))>g.required_mib((1080,1920,4))
def test_cuda_equivalence_if_hardware_available():
    cp=pytest.importorskip('cupy')
    try:
        if not cp.cuda.runtime.getDeviceCount():pytest.skip('No CUDA hardware')
        cp.ones(1).sum().get()
    except Exception:pytest.skip('CUDA runtime unavailable')
    x=frame()
    for prompt in ('Remove dust','color balance','sharpen'):
        p=rule_plan(prompt,'super8')
        y,m=g._cuda_pixels(x,p,.7,*g._runtime())
        a,b=repair(x,p,.7)
        assert np.allclose(y,a,atol=2e-5)
        assert np.array_equal(m,b)
        assert np.array_equal(y[:,:,3],x[:,:,3])

def test_capability_reports_setup_failure(tmp_path,monkeypatch):
    import json
    status=tmp_path/'cuda-setup.json'
    status.write_text(json.dumps({'status':'failed','detail':'CUDA kernel self-test failed'}),encoding='utf-8-sig')
    monkeypatch.setenv('VIDEORESTORE_CUDA_STATUS',str(status))
    def missing():raise ModuleNotFoundError("No module named 'cupy'")
    monkeypatch.setattr(g,'_runtime',missing)
    result=g.capabilities(refresh=True)
    assert result['available'] is False
    assert result['setup']['status']=='failed'
    assert "No module named 'cupy'" in result['detail']
    assert result['python']==sys.executable
    monkeypatch.setattr(g,'_probe',None)
