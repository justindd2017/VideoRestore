import sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'backend'))
import pytest
from media_tools import new_output,inverse_telecine
from comfy_workflow import run_image
def test_refuse_overwrite(tmp_path):
    p=tmp_path/'source.mkv';p.touch()
    with pytest.raises(ValueError): new_output(p,p)
def test_field_order(tmp_path):
    p=tmp_path/'source.mkv';p.touch()
    with pytest.raises(ValueError): inverse_telecine(p,tmp_path/'output.mkv','auto')
def test_workflow_approval():
    with pytest.raises(ValueError): run_image('a','b','c',1,2)
