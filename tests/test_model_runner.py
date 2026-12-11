import sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'backend'))
import pytest
from model_runner import run_tape,run_reviewed_swin,verified_checkout
def test_explicit_confirmation():
    with pytest.raises(ValueError):run_tape('a','b','c','d','e')
    with pytest.raises(ValueError):run_reviewed_swin('a','b','c','d','e','x',[])
def test_revision_required(tmp_path):
    with pytest.raises(ValueError):verified_checkout(tmp_path,'main')
