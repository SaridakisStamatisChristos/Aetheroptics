import numpy as np
import pytest
from pathlib import Path
from aetheroptics import load_project,sweep
from aetheroptics.sweeps import compile_schedule,timeline_frames
from aetheroptics.errors import SchemaError,Cancelled
ROOT=Path(__file__).resolve().parents[1]
def test_cartesian_order_and_log_spacing(tmp_path):
    p=load_project(ROOT/"examples/malus.aopt.json")
    spec={"axes":[{"path":["elements",0,"angle_rad"],"start":.1,"stop":1.,"count":3,"spacing":"log"},
                  {"path":["elements",0,"retardance_rad"],"values":[0.,1.]}],"metric":["elements",1,"intensity"]}
    rows=sweep(p,spec,tmp_path/"sweep")
    assert len(rows)==6
    for row in rows:assert row["metric"]==pytest.approx(np.cos(row["value"][0])**2,abs=1e-12)
    assert rows[0]["value"]==[.1,0.] and rows[1]["value"]==[.1,1.]
def test_prevalidate_and_cancel(tmp_path):
    p=load_project(ROOT/"examples/malus.aopt.json")
    with pytest.raises(SchemaError):compile_schedule(p,{"path":["elements",-1,"angle_rad"],"values":[0.]})
    with pytest.raises(Cancelled):sweep(p,{"path":["elements",0,"angle_rad"],"values":[0.,1.]},tmp_path/"cancel",cancel=lambda:True)
    import json
    d=json.loads((tmp_path/"cancel"/"index.json").read_text());assert not d["complete"] and d["members"]==[]
def test_timeline_reuses_identical_revisions():
    p=load_project(ROOT/"examples/malus.aopt.json")
    f=timeline_frames(p,{"path":["elements",0,"angle_rad"],"values":[0.,1.,0.]})
    assert f[0] is f[2] and f[0].record!=f[1].record
