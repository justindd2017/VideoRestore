import sys,pathlib,json,hashlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'backend'))
from model_manager import verify_manifest
def test_manifest(tmp_path):
    data=b'example';(tmp_path/'weights.bin').write_bytes(data);p=tmp_path/'manifest.json'
    p.write_text(json.dumps({'models':[{'id':'test','source':'local','license_reviewed':True,'revision':'a'*40,'files':[{'path':'weights.bin','sha256':hashlib.sha256(data).hexdigest()}]}]}))
    assert verify_manifest(p,tmp_path)[0]['verified']
    (tmp_path/'weights.bin').write_bytes(b'changed')
    assert not verify_manifest(p,tmp_path)[0]['verified']
