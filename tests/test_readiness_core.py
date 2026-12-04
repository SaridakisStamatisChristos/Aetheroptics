import math
from pathlib import Path
import numpy as np
import pytest
from aetheroptics import run,validate,load_project
from aetheroptics.models import Grid,Plane,WaveSource
from aetheroptics.numeric import axes,power
from aetheroptics.wave import propagate,mask,source_field,apply_mask
from aetheroptics.rays import trace
from aetheroptics.analysis import mtf
from aetheroptics.errors import SchemaError,DomainError
ROOT=Path(__file__).resolve().parents[1]
def example(name):return load_project(ROOT/"examples"/(name+".aopt.json"))

@pytest.mark.parametrize("value",["5e-6",True,False])
def test_strict_numeric_types(value):
    p=example("double-slit").model_dump(mode="json")
    p["experiments"][0]["grid"]["dx_m"]=value
    with pytest.raises(SchemaError):validate(p)

def test_wave_power_overflow():
    g=Grid(nx=4,ny=4,dx_m=1.,dy_m=1.)
    with pytest.raises(DomainError):power(np.full((4,4),1e200),g)

def test_budget_conserves_every_branch():
    p=example("snell");e=p.experiments[0].model_copy(update={"max_segments":1})
    r=trace(e,{m.id:m for m in p.materials})
    assert len(r["segments"])==1
    assert r["ledger"]["unresolved"]==pytest.approx(1.,rel=1e-12)
    assert r["ledger"]["residual_W"]==pytest.approx(0.,abs=1e-12)
    assert not r["valid"]
    e=p.experiments[0].model_copy(update={"min_power_W":.1})
    r=trace(e,{m.id:m for m in p.materials})
    assert r["ledger"]["pruned"]>0
    assert abs(r["ledger"]["residual_W"])<1e-12
    for event in r["events"]:
        if "R_s" in event:
            assert event["reflected_W"]+event["transmitted_W"]==pytest.approx(event["power_W"],rel=1e-12)

def test_focal_plane_direct_complex_oracle():
    g=Grid(nx=10,ny=8,dx_m=4e-6,dy_m=5e-6);x,y=axes(g)
    u=np.zeros((8,10),complex);u[2:5,3:7]=1.;u[1,8]=.4j
    lam=550e-9;f=.2
    a,h,d=propagate(u,g,lam,1.,f,"focal_plane")
    X,Y=axes(h)
    factor=np.exp(4j*np.pi*f/lam)/(1j*lam*f)*g.dx_m*g.dy_m
    b=np.array([[factor*sum(u[i,j]*np.exp(-2j*np.pi*(xx*x[j]+yy*y[i])/(lam*f)) for i in range(8) for j in range(10)) for xx in X] for yy in Y])
    assert np.linalg.norm(a-b)/np.linalg.norm(b)<1e-8
    assert power(a,h)==pytest.approx(power(u,g),rel=1e-10)

def test_fresnel_high_angle_model_warning():
    g=Grid(nx=32,ny=24,dx_m=550e-9,dy_m=550e-9)
    x,y=axes(g);u=np.tile(np.exp(2j*np.pi*12*x/(g.nx*g.dx_m)),(g.ny,1))
    a,_,_=propagate(u,g,550e-9,1.,.001,"asm")
    b,_,d=propagate(u,g,550e-9,1.,.001,"fresnel")
    assert "FRESNEL_APPROXIMATION" in d["warnings"]
    assert np.linalg.norm(a-b)/np.linalg.norm(a)>.1

def test_mask_refinement_and_phase_passivity():
    errors=[]
    for n in (64,128,256):
        g=Grid(nx=n,ny=n,dx_m=.001/n,dy_m=.001/n)
        p=Plane(id="a",kind="circle",z_m=0.,radius_m=.000217)
        m,_=mask(p,g,550e-9);errors.append(abs(m.sum()*g.dx_m*g.dy_m-math.pi*p.radius_m**2))
        u=source_field(WaveSource(kind="plane"),g,1.)
        p=Plane(id="q",kind="phase_grating",z_m=0.,period_m=.0002)
        m,_=mask(p,g,550e-9)
        assert power(apply_mask(u,m,g),g)==pytest.approx(power(u,g),rel=1e-12)
    assert errors[-1]<errors[0]

def test_circular_pupil_mtf():
    g=Grid(nx=256,ny=256,dx_m=5e-6,dy_m=5e-6);x,y=axes(g)
    R=200e-6;lam=550e-9;f=.2
    pupil=(x[None,:]**2+y[:,None]**2<=R**2).astype(complex)
    a,h,_=propagate(pupil,g,lam,1.,f,"focal_plane",padding=2)
    M,(fx,fy)=mtf(abs(a)**2,h)
    t=abs(fx)*lam*f/(2*R);valid=t<=1
    theory=2/np.pi*(np.arccos(t[valid])-t[valid]*np.sqrt(1-t[valid]**2))
    assert np.max(abs(M[h.ny//2,valid]-theory))<.03

def test_zero_polarization_and_cone():
    p=example("quarter-wave").model_dump(mode="json")
    p["experiments"][0]["input"]=[[0.,0.],[0.,0.]]
    r=run(validate(p)).record
    assert all(x["ellipse"] is None and x["dop"] is None for x in r["elements"])
    for name in ("malus","quarter-wave","crossed-polarizers"):
        for row in run(example(name)).record["elements"]:
            s=np.array(row["stokes"]);assert s[0]**2+1e-12>=sum(s[1:]**2)
