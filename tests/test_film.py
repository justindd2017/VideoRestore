import sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'backend'))
import numpy as np,pytest
from film import scratch_candidates,dust_candidates,deflicker
from dart_runner import run_dart
def test_scratch():
    a=np.ones((40,40,4),np.float32);a[:,:,:3]=.4;a[5:35,20,:3]=.95
    m=scratch_candidates(a,min_length=20);assert m[20,20] and not m[20,12]
def test_dust():
    a=np.ones((20,20,4),np.float32);a[:,:,:3]=.4;a[10,10,:3]=0
    assert dust_candidates(a)[10,10]
def test_deflicker():
    a=np.ones((3,20,20,4),np.float32);a[:,:,:,:3]=.4;a[1,:,:,:3]=.44
    y,g=deflicker(a);assert g[1]<1 and np.allclose(y[1,:,:,:3],.4)
def test_dart_color_rejected():
    with pytest.raises(ValueError):run_dart('a','b','c','d','e',confirm=True)
