import copy
from pathlib import Path
import pytest
from aetheroptics import validate,load_project
from aetheroptics.models import Project
from aetheroptics.storage import project_hash,save_project
from aetheroptics.errors import SchemaError

ROOT=Path(__file__).resolve().parents[1]
BASE=load_project(ROOT/"examples/double-slit.aopt.json").model_dump(mode="json")

@pytest.mark.parametrize("path,value",[
(["schema_version"],"2.0.0"),(["units"],"mm"),(["project_id"],"../x"),(["title"],""),(["experiments"],[]),(["materials"],[]),
(["experiments",0,"mode"],"unknown"),(["experiments",0,"id"],"a/b"),(["experiments",0,"source","wavelength_m"],0),
(["experiments",0,"source","wavelength_m"],-1),(["experiments",0,"source","wavelength_m"],float("nan")),
(["experiments",0,"source","wavelength_m"],float("inf")),(["experiments",0,"source","power_W"],-1),
(["experiments",0,"source","medium_id"],"missing"),(["experiments",0,"source","normalization"],"unknown"),
(["experiments",0,"source","kind"],"laser3d"),(["experiments",0,"source","waist_m"],0),(["experiments",0,"grid","nx"],0),
(["experiments",0,"grid","nx"],13),(["experiments",0,"grid","nx"],4096),(["experiments",0,"grid","nx"],10.5),
(["experiments",0,"grid","ny"],1),(["experiments",0,"grid","dx_m"],0),(["experiments",0,"grid","dy_m"],float("inf")),
(["experiments",0,"grid","x0_m"],.1),(["experiments",0,"grid","y0_m"],.1),(["experiments",0,"planes",0,"width_m"],0),
(["experiments",0,"planes",0,"separation_m"],1e-7),(["experiments",0,"planes",1,"z_m"],-1),
(["experiments",0,"planes",1,"id"],"pupil"),(["experiments",0,"propagation","padding_factor"],3),
(["experiments",0,"propagation","method"],"invalid"),(["experiments",0,"propagation","sampling_policy"],"ignore"),
(["materials",0,"n"],0),(["materials",0,"n"],float("inf")),(["materials",0,"kind"],"unknown")
])
def test_invalid(path,value):
    raw=copy.deepcopy(BASE);obj=raw
    for key in path[:-1]:obj=obj[key]
    obj[path[-1]]=value
    with pytest.raises(SchemaError):validate(raw)

def test_equivalent_view_and_schema(tmp_path):
    p=validate(BASE);d=copy.deepcopy(BASE);d["view"]={"theme":"dark"}
    assert project_hash(p)==project_hash(validate(d))
    path=tmp_path/"project.json";save_project(p,path);assert load_project(path)==p
    assert Project.model_json_schema()["title"]=="Project"
