import sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'backend'))
import numpy as np
from batch import run_sequence
from resolve_automation import marker_plan,add_markers
def test_batch(tmp_path):
    a=np.ones((3,16,16,4),np.float32);a[:,:,:,:3]=.4;a[1,5,5,:3]=.95
    f=tmp_path/'in.npy';np.save(f,a);r=run_sequence(f,tmp_path/'out','Remove dust','super8',1)
    assert r['complete'];assert marker_plan(r)[0]['frame']==1
    assert np.allclose(np.load(tmp_path/'out'/'restored.npy')[1,5,5,:3],.4)
def test_marker_collision():
    class Timeline:
        def GetStartFrame(self):return 100
        def GetEndFrame(self):return 200
        def GetMarkers(self):return {5:{}}
        def AddMarker(self,*a):return True
    class Project:
        def GetCurrentTimeline(self):return Timeline()
    r=add_markers([{'frame':5,'name':'x','note':'x'},{'frame':6,'name':'x','note':'x'}],confirm=True,project=Project())
    assert not r[0]['added'] and r[1]['added']

def test_temporal_batch(tmp_path):
    a=np.ones((5,24,24,4),np.float32);a[:,:,:,:3]=.4
    a[0,3,3,:3]=.95;a[2,12,12,:3]=.95;a[4,20,20,:3]=.95
    f=tmp_path/'source.npy';np.save(f,a)
    r=run_sequence(f,tmp_path/'temporal','Remove dust','super8',1,temporal=True)
    out=np.load(tmp_path/'temporal'/'restored.npy')
    masks=np.load(tmp_path/'temporal'/'masks.npy')
    assert r['mode']=='temporal' and r['complete']
    assert r['frames'][0]['temporal']['status']=='clip_boundary'
    assert r['frames'][-1]['temporal']['status']=='clip_boundary'
    assert np.array_equal(out[0],a[0]) and np.array_equal(out[-1],a[-1])
    assert masks[2,12,12] and np.allclose(out[2,12,12,:3],.4)
    assert r['frames'][2]['temporal']['accepted']==1
    assert np.array_equal(np.load(f),a)
