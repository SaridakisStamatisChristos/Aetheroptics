import copy,math,json
from pathlib import Path
import numpy as np
import pytest
from scipy.special import j1
from aetheroptics import load_project,run,validate,convergence,sweep
from aetheroptics.models import Grid,WaveSource,Plane,RayScene
from aetheroptics.numeric import axes,power
from aetheroptics.wave import source_field,mask,propagate,apply_mask
from aetheroptics.analysis import field_metrics,fringe_metrics,mtf
from aetheroptics.units import to_si
from aetheroptics.storage import save_project,recover_project,pending_runs
from aetheroptics.errors import SchemaError,DomainError,ExportError,SamplingError
from aetheroptics.sdk import open_run

ROOT=Path(__file__).resolve().parents[1]
def example(name):return load_project(ROOT/"examples"/(name+".aopt.json"))

def test_units():
    assert to_si(589,"nm")==pytest.approx(to_si(.589,"um"),rel=1e-12)
    assert to_si(180,"deg")==pytest.approx(math.pi,rel=1e-12)
    assert to_si(1,"mm")==.001
    with pytest.raises(DomainError):to_si(1,"bad")

def test_overlap_rejected_at_validation():
    p=example("thin-lens").model_dump(mode="json")
    p["materials"].append({"kind":"constant","id":"glass","n":1.5})
    p["experiments"][0]["elements"]+=[{"kind":"circle","id":"a","center":[.18,0],"radius_m":.02,"inside":"glass"},{"kind":"circle","id":"b","center":[.19,0],"radius_m":.02,"inside":"glass"}]
    with pytest.raises(SchemaError,match="overlapping"):validate(p)

def test_recovery_and_manifest_integrity(tmp_path,monkeypatch):
    from aetheroptics import storage
    p=example("thin-lens");path=tmp_path/"project.json";save_project(p,path);before=path.read_bytes()
    d=p.model_dump(mode="json");d["title"]="changed";p2=validate(d)
    real=storage.atomic_write
    def fail(target,data,overwrite=False):
        if Path(target)==path:raise OSError("injected replacement failure")
        return real(target,data,overwrite)
    with monkeypatch.context() as m:
        m.setattr(storage,"atomic_write",fail)
        with pytest.raises(OSError):save_project(p2,path)
    assert path.read_bytes()==before
    save_project(p2,path);assert recover_project(path)==p
    staging=tmp_path/".aopt-run-test";staging.mkdir();assert pending_runs(tmp_path)==(staging,)
    run(p,output_dir=tmp_path/"sealed")
    manifest=tmp_path/"sealed"/"manifest.json";d=json.loads(manifest.read_text());d["units"]="other";manifest.write_text(json.dumps(d))
    with pytest.raises(ExportError,match="manifest hash"):open_run(tmp_path/"sealed")

def test_focus_and_prism_dispersion():
    r=run(example("thin-lens")).record
    assert len(r["detectors"]["screen"]["hits"])==21
    assert r["metrics"]["screen"]["rms_m"]<1e-12
    assert r["metrics"]["screen"]["power_W"]==pytest.approx(1,rel=1e-12)
    # First transmitted segment through each color shares a geometry but not index.
    p=run(example("prism")).record
    rows=[s for s in p["segments"] if s["medium"]=="glass" and s["id"].endswith("T")]
    assert len(rows)>=2
    assert {round(s["wavelength_m"]*1e9) for s in rows}=={450,650}
    assert abs(p["ledger"]["residual_W"])<1e-10

def first_minimum(x,I,guess):
    from scipy.signal import find_peaks
    valid=np.flatnonzero((x>guess*.6)&(x<guess*1.4))
    i=valid[np.argmin(I[valid])]
    a,b,c=np.polyfit(x[i-1:i+2]-x[i],I[i-1:i+2],2)
    return x[i]-b/(2*a) if a>0 else x[i]

@pytest.mark.parametrize("kind",["slit","circle","double_slit"])
def test_diffraction_analytic(kind):
    g=Grid(nx=512,ny=512,dx_m=2e-6,dy_m=2e-6);lam=550e-9;z=10.
    p=Plane(id="a",kind=kind,z_m=0,width_m=100e-6,height_m=300e-6,radius_m=100e-6,separation_m=300e-6)
    u=source_field(WaveSource(kind="plane",wavelength_m=lam),g,1.)
    m,_=mask(p,g,lam);u=apply_mask(u,m,g)
    a,h,d=propagate(u,g,lam,1.,z,"fraunhofer",padding=2)
    x,y=axes(h);I=abs(a[h.ny//2])**2;I/=I.max()
    assert power(a,h)==pytest.approx(power(u,g),rel=1e-10)
    if kind=="circle":
        guess=1.21967*lam*z/(2*p.radius_m)
        assert first_minimum(x,I,guess)==pytest.approx(guess,rel=.03)
        v=np.pi*2*p.radius_m*x/(lam*z);ref=np.ones_like(v);nz=v!=0;ref[nz]=(2*j1(v[nz])/v[nz])**2
        near=abs(x)<guess
        assert np.max(abs(ref[near]-I[near]))<.03
    elif kind=="slit":
        guess=lam*z/p.width_m
        assert first_minimum(x,I,guess)==pytest.approx(guess,rel=.02)
    else:
        expected=lam*z/p.separation_m
        # Compare first positive fringe peak to the envelope-corrected analytic peak,
        # and infer separation from first dark fringe (half a fringe period).
        guess=expected/2
        assert 2*first_minimum(x,I,guess)==pytest.approx(expected,rel=.02)

def test_measurement_contracts():
    g=Grid(nx=256,ny=256,dx_m=5e-6,dy_m=5e-6);x,y=axes(g);w=.0002
    u=np.exp(-(x[None,:]**2+y[:,None]**2)/w**2)
    m=field_metrics(u,g)
    assert m["fwhm_x_m"]==pytest.approx(w*math.sqrt(2*math.log(2)),rel=.02)
    assert abs(m["centroid_m"][0])<1e-12 and abs(m["centroid_m"][1])<1e-12
    e=m["encircled_energy"]["fraction"];assert np.all(np.diff(e)>=-1e-14) and e[-1]==1.
    t,_=mtf(abs(u)**2,g);assert t[g.ny//2,g.nx//2]==pytest.approx(1.,abs=1e-12)
    x=np.linspace(-.005,.005,1001);v=1+np.cos(2*np.pi*x/.001)
    m=fringe_metrics(x,v,(-.0045,.0045));assert m["spacing_m"]==pytest.approx(.001,rel=1e-3);assert m["contrast"]==pytest.approx(1.)

def test_strict_sampling_and_convergence(tmp_path):
    p=example("gaussian").model_dump(mode="json")
    e=p["experiments"][0];e["grid"].update(nx=32,ny=32);e["propagation"]["padding_factor"]=1
    r=convergence(validate(p),"gaussian",tmp_path/"comparison")
    assert [x["case"] for x in r]==["base","window","pitch"]
    e["planes"][0].update(kind="phase_grating",period_m=1e-6);e["propagation"]["sampling_policy"]="strict"
    with pytest.raises(SamplingError):run(validate(p))

def test_crossed_and_sweep_analytic(tmp_path):
    r=run(example("crossed-polarizers")).record["elements"]
    assert r[-1]["intensity"]==pytest.approx(.25,abs=1e-12)
    p=validate({"project_id":"conjugates","title":"Conjugate sweep","experiments":[{"mode":"paraxial","id":"lens","steps":[{"kind":"space","distance_m":.3},{"kind":"lens","focal_m":.1}]}]})
    vals=[.06,.08,.1,.12]
    rows=sweep(p,{"path":["steps",1,"focal_m"],"values":vals,"metric":["image_distance_m"]},tmp_path/"sweep")
    for row,f in zip(rows,vals):assert row["metric"]==pytest.approx(1/(1/f-1/.3),rel=1e-10)
