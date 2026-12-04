import json
from pathlib import Path
import numpy as np
import pytest
from aetheroptics import load_project,run,validate,save_project
from aetheroptics.storage import project_lock
from aetheroptics.errors import ExportError,SchemaError,DomainError
ROOT=Path(__file__).resolve().parents[1]
def test_project_writer_exclusion_and_duplicate_json(tmp_path):
    p=load_project(ROOT/"examples/thin-lens.aopt.json");f=tmp_path/"project.json";save_project(p,f)
    before=f.read_bytes()
    with project_lock(f):
        with pytest.raises(ExportError):save_project(p,f)
    assert f.read_bytes()==before
    f.write_text('{"project_id":"x","project_id":"y"}')
    with pytest.raises(SchemaError,match="duplicate JSON key"):load_project(f)
def test_power_ledger_phase_and_declared_mtf():
    p=load_project(ROOT/"examples/airy.aopt.json").model_dump(mode="json")
    p["experiments"][0]["planes"][-1]["incoherent_psf"]=True
    r=run(validate(p));l=r.record["power_ledger"]
    assert abs(l["residual"])<1e-10*l["input"]
    plane=list(r.arrays)[-1];a=r.phase_mask(plane)
    assert a.dtype==bool and not a.flags.writeable
    assert a.sum()==r.record["planes"][plane]["phase_valid_samples"]
    m,_=r.mtf(plane);assert m[m.shape[0]//2,m.shape[1]//2]==pytest.approx(1.)
    p["experiments"][0]["planes"][-1]["incoherent_psf"]=False
    with pytest.raises(DomainError):run(validate(p)).mtf(plane)
