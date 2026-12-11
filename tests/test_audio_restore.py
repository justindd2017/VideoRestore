import sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'backend'))
import numpy as np,pytest
from audio_restore import silence_candidates
from resolve_bridge import import_media
def test_silence():
    x=np.ones((1000,2))*.1;x[300:500]=0
    r=silence_candidates(x,1000);assert r==[{'start_s':.3,'end_s':.5}]
def test_import_requires_confirmation():
    with pytest.raises(ValueError):import_media(['x.wav'])
