import sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'backend'))
import numpy as np,pytest
from gpu_budget import GPUAdmission
from color_pipeline import to_display,to_linear,process_linear_rgba
def test_budget():
    g=GPUAdmission(reserve_mib=4096,probe=lambda:[{'index':0,'total_mib':20480,'free_mib':10000}])
    with g.acquire(5000):pass
    with pytest.raises(MemoryError):
        with g.acquire(7000):pass
def test_roundtrip():
    x=np.linspace(0,1,100,dtype=np.float32);assert np.allclose(to_linear(to_display(x)),x,atol=1e-6)
def test_identity():
    x=np.ones((20,20,4),np.float32)*.25;x[:,:,3]=1
    y,m=process_linear_rgba(x,lambda a:(a.copy(),np.zeros(a.shape[:2],bool)));assert np.array_equal(y,x)
