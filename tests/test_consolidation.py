import copy
import pytest
import numpy as np
from aetheroptics import validate,run
from aetheroptics.errors import SchemaError,ResourceLimitError
from aetheroptics.models import Grid
from aetheroptics.wave import propagate
from aetheroptics.ray_selection import related_segments

def test_bounded_memory_config():
    e={"mode":"scalar_wave","id":"w","source":{"kind":"gaussian"},"grid":{"nx":1024,"ny":1024,"dx_m":5e-6,"dy_m":5e-6},"planes":[{"id":f"p{i}","kind":"detector","z_m":i*.03} for i in range(3)],"propagation":{"method":"asm","padding_factor":2}}
    p={"project_id":"budget","title":"Budget","experiments":[e]}
    with pytest.raises(SchemaError):validate(p)
    e["memory_budget_mib"]=768
    assert validate(p).experiments[0].memory_budget_mib==768
    for bad in (63,1025,True,"768"):
        e["memory_budget_mib"]=bad
        with pytest.raises(SchemaError):validate(p)
    g=Grid(nx=32,ny=32,dx_m=5e-6,dy_m=5e-6)
    u=np.ones((32,32),complex)
    with pytest.raises(ResourceLimitError):propagate(u,g,550e-9,1.,.1,memory_budget_mib=1025)
    v,h,d=propagate(u,g,550e-9,1.,.1,memory_budget_mib=64)
    assert abs(d["power_in"]-d["power_out"])<1e-12*d["power_in"]

def test_branch_ancestry_not_prefix():
    rows=[{"id":x,"parent_id":p} for x,p in [("s-1",None),("s-10",None),("s-1R","s-1"),("s-1T","s-1"),("s-1RR","s-1R"),("s-10R","s-10")]]
    assert related_segments(rows,"s-1R")=={"s-1","s-1R","s-1RR"}
    assert related_segments(rows,"s-10")=={"s-10","s-10R"}
    assert related_segments(rows,"missing")==set()


def test_cli_duplicate_spec_and_nonascii_path(tmp_path):
    import json,subprocess,sys
    from pathlib import Path
    from aetheroptics import load_project
    from aetheroptics.storage import save_project
    from aetheroptics.sdk import open_run
    root=Path(__file__).resolve().parents[1]
    p=load_project(root/"examples"/"thin-lens.aopt.json")
    path=tmp_path/"optical project δοκιμή.json";save_project(p,path)
    out=tmp_path/"sealed result"
    cmd=[sys.executable,"-m","aetheroptics"]
    c=subprocess.run(cmd+["run",str(path),"--out",str(out),"--json"],capture_output=True,text=True,encoding="utf-8")
    assert c.returncode==0,c.stderr
    assert json.loads(c.stdout)["status"]=="COMPLETED"
    assert open_run(out).record==run(p).record
    bad=tmp_path/"duplicate.json";bad.write_text('{"path":["elements",0,"focal_m"],"path":[]}',encoding="utf-8")
    c=subprocess.run(cmd+["sweep",str(path),"--spec",str(bad),"--out",str(tmp_path/"bad")],capture_output=True,text=True,encoding="utf-8")
    assert c.returncode==2 and not (tmp_path/"bad").exists()
