import sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'backend'))
import numpy as np
from fastapi.testclient import TestClient
from server import app
from restore import rule_plan,repair
client=TestClient(app)
def image():
 x=np.ones((16,20,4),np.float32);x[:,:,:3]=.4;x[7,8,:3]=.95;return x
def headers(prompt='Remove dust',**kw):
 return {'X-Width':'20','X-Height':'16','X-Strength':'1','X-Profile':'super8','X-Prompt-Hex':prompt.encode().hex(),**kw}
def test_dust():
 x=image();r=client.post('/frame',headers=headers(),content=x.tobytes());assert r.status_code==200,r.text
 y=np.frombuffer(r.content,np.float32).reshape(x.shape);assert np.allclose(y[7,8,:3],.4);assert np.array_equal(y[:,:,3],x[:,:,3]);assert np.allclose(y[0,0],x[0,0])
def test_mask():
 r=client.post('/frame',headers=headers(**{'X-Output':'mask'}),content=image().tobytes());assert r.status_code==200; y=np.frombuffer(r.content,np.float32).reshape(16,20,4);assert y[7,8,0]==1 and y[0,0,0]==0
def test_unsupported():
 r=client.post('/frame',headers=headers('Remove dust and scratches'),content=image().tobytes());assert r.status_code==422
 r=client.post('/frame',headers=headers('Remove dust and scratches',**{'X-Allow-Partial':'1'}),content=image().tobytes());assert r.status_code==200 and 'scratch' in r.headers['x-unsupported']
def test_bad_size(): assert client.post('/frame',headers=headers(),content=b'bad').status_code==422
def test_outside_range_and_alpha():
 x=image();x[2,2,:3]=2;x[3,3,3]=.5;y,_=repair(x,rule_plan('color balance','video8'),1);assert np.array_equal(x[2,2],y[2,2]);assert np.array_equal(x[3,3],y[3,3])
def test_noop():
 x=image();y,_=repair(x,rule_plan('Remove dust','vhs'),0);assert np.array_equal(x,y)
def test_tape_profile():
 r=client.post('/plan',json={'prompt':'Reduce chroma noise and chroma bleed','profile':'video8'});assert r.status_code==200;assert set(r.json()['operations'])=={'chroma_noise','chroma_bleed'}
def test_unknown_profile(): assert client.post('/plan',json={'prompt':'Remove dust','profile':'xyz'}).status_code==422
def test_negation(): assert rule_plan('Do not sharpen; remove dust','super8')['operations']==['dust']
