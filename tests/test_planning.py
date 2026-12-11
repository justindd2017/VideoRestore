import sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'backend'))
import pytest
from planning import approve,approved_plan,create_draft,profiles
def test_reviewed_plan(tmp_path,monkeypatch):
    monkeypatch.setenv('VIDEORESTORE_PLAN_DIR',str(tmp_path))
    draft=create_draft({'prompt':'remove dust','profile':'super8'})
    with pytest.raises(ValueError): approve({'plan':draft})
    result=approve({'plan':draft,'confirm':True})
    assert approved_plan(result['prompt'],'super8')==draft
    with pytest.raises(ValueError): approved_plan(result['prompt'],'vhs')
def test_invalid_operations(tmp_path,monkeypatch):
    monkeypatch.setenv('VIDEORESTORE_PLAN_DIR',str(tmp_path))
    with pytest.raises(ValueError): approve({'confirm':True,'plan':{'profile':'super8','operations':['invent'],'unsupported':[]}})
def test_profiles():
    assert 'chroma_noise' in profiles()['video8']['suggested_operations']
