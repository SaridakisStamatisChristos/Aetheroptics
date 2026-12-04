import copy,json,sys,subprocess
from pathlib import Path
import numpy as np
import pytest
from aetheroptics import load_project,run,open_run,export,sweep,validate
from aetheroptics.errors import OpticalError,Cancelled,DomainError,ExportError
from aetheroptics.exchange import export_field,import_field
from aetheroptics.storage import project_hash,save_project
from aetheroptics.models import Project

ROOT=Path(__file__).resolve().parents[1]
EXAMPLES=sorted((ROOT/"examples").glob("*.aopt.json"))

@pytest.mark.parametrize("path",EXAMPLES,ids=lambda p:p.stem)
def test_all_examples(path):
    p=load_project(path);r=run(p)
    assert r.manifest["status"]=="COMPLETED"
    m=r.manifest["mode"];record=r.record
    if m=="ray":
        assert record["segments"]
        l=record["ledger"];assert abs(l["residual_W"])<=1e-10*l["source_power"]
        assert l["unresolved"]==0
    elif m=="scalar_wave":assert r.arrays and all(np.isfinite(a).all() for a in r.arrays.values())
    elif m=="polarization":assert len(record["elements"])>1
    else:assert record["matrix"]

def test_straight_trace_and_opl():
    p=validate({"project_id":"straight","title":"straight","experiments":[{"id":"a","mode":"ray","bounds_m":[-1,2,-1,1],"sources":[{"id":"s","p":[0,0],"medium_id":"glass"}]}],"materials":[{"kind":"constant","id":"glass","n":1.5}]})
    r=run(p);s=r.record["segments"][0]
    assert s["end_m"]==[2,0] and s["opl_m"]==pytest.approx(3)
    assert r.record["ledger"]["escaped"]==1

def test_observe_and_branch_budget():
    p=load_project(ROOT/"examples/snell.aopt.json");d=p.model_dump(mode="json")
    e=d["experiments"][0];e["elements"][1]["behavior"]="observe"
    r=run(validate(d));l=r.record["ledger"]
    assert l["terminal_detectors"]==0 and l["escaped"]==pytest.approx(1)
    e["max_segments"]=1
    with pytest.raises(DomainError):run(validate(d))

def test_roundtrip_export_and_tamper(tmp_path):
    p=load_project(ROOT/"examples/double-slit.aopt.json")
    path=tmp_path/"ελληνικά run";r=run(p,output_dir=path);rr=open_run(path)
    np.testing.assert_array_equal(r.field("screen").values,rr.field("screen").values)
    with pytest.raises(ValueError):rr.field("screen").values.flags.writeable=True
    for fmt in ("csv","json","npz","png","svg"):
        out=tmp_path/("test."+fmt);export(rr,fmt,out);assert out.stat().st_size>100
        if fmt=="png":assert out.read_bytes()[:8]==bytes.fromhex("89504e470d0a1a0a")
        if fmt=="svg":
            import xml.etree.ElementTree as ET
            assert ET.parse(out).getroot().tag.endswith("svg")
        if fmt=="npz":
            with np.load(out,allow_pickle=False) as z:np.testing.assert_array_equal(z["screen_real"]+1j*z["screen_imag"],rr.field("screen").values)
        with pytest.raises(ExportError):export(rr,fmt,out)
    bundle=tmp_path/"exchange.zip";export_field(rr,"screen",bundle);f=import_field(bundle)
    np.testing.assert_array_equal(f.values,rr.field("screen").values);assert f.grid==rr.field("screen").grid
    file=path/"screen.npy";a=bytearray(file.read_bytes());a[-1]^=1;file.write_bytes(a)
    with pytest.raises(ExportError):open_run(path)

def test_cancellation_and_cli(tmp_path):
    p=load_project(ROOT/"examples/thin-lens.aopt.json")
    with pytest.raises(Cancelled):run(p,output_dir=tmp_path/"cancel",cancel=lambda:True)
    assert not (tmp_path/"cancel").exists()
    save_project(p,tmp_path/"project with spaces.json")
    cmd=[sys.executable,"-m","aetheroptics","run",str(tmp_path/"project with spaces.json"),"--out",str(tmp_path/"run"),"--json"]
    cp=subprocess.run(cmd,capture_output=True,text=True,check=True)
    assert json.loads(cp.stdout)["status"]=="COMPLETED"
    assert open_run(tmp_path/"run").record==run(p).record
    cp=subprocess.run([sys.executable,"-m","aetheroptics","validate",str(tmp_path/"missing")],capture_output=True)
    assert cp.returncode==2

def test_sweep(tmp_path):
    p=load_project(ROOT/"examples/malus.aopt.json")
    spec={"path":["elements",0,"angle_rad"],"values":[0.,.3,.7,1.2],"metric":["elements",1,"intensity"]}
    rows=sweep(p,spec,tmp_path/"sweep")
    for row in rows:assert row["metric"]==pytest.approx(np.cos(row["value"])**2,abs=1e-12)

def test_zero_power_and_mixture():
    p=load_project(ROOT/"examples/malus.aopt.json").model_dump(mode="json");e=p["experiments"][0];e["unpolarized"]=True
    r=run(validate(p)).record["elements"]
    assert r[0]["dop"]==pytest.approx(0,abs=1e-12)
    assert r[1]["intensity"]==pytest.approx(.5,abs=1e-12)
    assert r[1]["dop"]==pytest.approx(1,abs=1e-12)
