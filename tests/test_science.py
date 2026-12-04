import math
import numpy as np
import pytest
from aetheroptics.models import Grid,Constant,Sellmeier,Table,index,ParaxialTrain,JonesElement,WaveSource,Plane
from aetheroptics.numeric import axes,frequencies,transform,inverse,power,rotation
from aetheroptics.rays import snell,segment_hit,circle_hit
from aetheroptics.paraxial import analyze,paraxial_matrix
from aetheroptics.wave import propagate,source_field,apply_mask,mask,coherent,incoherent
from aetheroptics.polarization import stokes,linear,jones_matrix,apply_jones
from aetheroptics.analysis import field_metrics,mtf
from aetheroptics.errors import DomainError

def test_direct_dft_and_parseval():
    g=Grid(nx=10,ny=8,dx_m=.002,dy_m=.003)
    rng=np.random.default_rng(42);u=rng.normal(size=(8,10))+1j*rng.normal(size=(8,10))
    x,y=axes(g);fx,fy=frequencies(g)
    oracle=np.array([[sum(u[i,j]*np.exp(-2j*np.pi*(a*x[j]+b*y[i])) for i in range(8) for j in range(10))*g.dx_m*g.dy_m for a in fx] for b in fy])
    f=transform(u,g)
    assert np.linalg.norm(f-oracle)/np.linalg.norm(oracle)<1e-12
    np.testing.assert_allclose(inverse(f,g),u,rtol=1e-12,atol=1e-12)
    assert abs(np.sum(abs(f)**2)/(10*g.dx_m*8*g.dy_m)-power(u,g))/power(u,g)<1e-12
    np.testing.assert_allclose(rotation(np.pi/2)@[1,0],[0,1],atol=1e-12)

def test_sellmeier_and_table():
    m=Sellmeier(id="test",B=(1.2,.3),C_um2=(.01,2.),range_m=(.2e-6,1e-6),provenance="synthetic independent fixture")
    expected=math.sqrt(1+1.2*.25/(.25-.01)+.3*.25/(.25-2.))
    assert index(m,500e-9)==pytest.approx(expected,rel=1e-12)
    assert index(m,.5e-6)==pytest.approx(index(m,500e-9),rel=1e-12)
    t=Table(id="test",wavelengths_m=(400e-9,600e-9),indices=(1.6,1.4),provenance="synthetic")
    assert index(t,500e-9)==pytest.approx(1.5)
    with pytest.raises(DomainError):index(t,700e-9)

def test_geometry():
    p=np.array([0.,0.]);d=np.array([1.,0.])
    h=segment_hit(p,d,[2.,-1.],[2.,1.],1e-12)
    assert h[0]==2 and h[1]==.5
    assert segment_hit(p,d,[-2.,-1.],[-2.,1.],1e-12) is None
    assert segment_hit(p,d,[1.,1.],[2.,1.],1e-12) is None
    assert circle_hit(p,d,[3.,0.],1.,1e-12)[0]==pytest.approx(2)
    assert circle_hit(p,d,[0.,0.],1.,1e-12)[0]==pytest.approx(1)
    assert circle_hit(p,d,[3.,1.],1.,1e-12)[0]==pytest.approx(3)

def test_geometry_seeded_scalar_oracle():
    rng=np.random.default_rng(834)
    for _ in range(200):
        p=rng.normal(size=2);d=rng.normal(size=2);d/=np.linalg.norm(d)
        a,b=rng.normal(size=(2,2))
        t,s=np.linalg.solve(np.stack([d,a-b],axis=1),a-p)
        h=segment_hit(p,d,a,b,1e-12)
        if t>1e-12 and 0<=s<=1:
            assert h is not None
            np.testing.assert_allclose(p+h[0]*d,a+h[1]*(b-a),rtol=1e-10,atol=1e-12)
        else:assert h is None

def test_snell_fresnel_and_reversal():
    for a in np.linspace(.01,1.3,25):
        d=np.array([math.cos(a),math.sin(a)])
        r,t,rs,rp=snell(d,[-1.,0.],1.,1.5)
        assert np.linalg.norm(t)==pytest.approx(1,abs=1e-12)
        assert t[1]==pytest.approx(math.sin(a)/1.5,abs=1e-12)
        np.testing.assert_allclose(r,[-d[0],d[1]],atol=1e-12)
        _,rev,*_=snell(-t,[1.,0.],1.5,1.)
        np.testing.assert_allclose(rev,-d,atol=1e-10)
    _,_,rs,rp=snell([1.,0.],[-1.,0.],1.,1.5)
    assert rs==pytest.approx(.04,abs=1e-12) and rp==pytest.approx(.04,abs=1e-12)
    a=math.atan(1.5);_,_,_,rp=snell([math.cos(a),math.sin(a)],[-1.,0.],1.,1.5)
    assert rp<1e-20
    a=math.asin(1/1.5)
    for delta in (-1e-7,1e-7):
        _,t,rs,rp=snell([math.cos(a+delta),math.sin(a+delta)],[-1.,0.],1.5,1.)
        assert (t is None)==(delta>0)

def test_abcd():
    t=ParaxialTrain(id="lens",steps=[{"kind":"space","distance_m":.3},{"kind":"lens","focal_m":.1}])
    r=analyze(t)
    assert r["image_distance_m"]==pytest.approx(.15,rel=1e-10)
    assert r["magnification"]==pytest.approx(-.5,rel=1e-10)
    assert r["determinant"]==pytest.approx(1.,abs=1e-12)
    t=ParaxialTrain(id="telescope",steps=[{"kind":"lens","focal_m":.2},{"kind":"space","distance_m":.25},{"kind":"lens","focal_m":.05}])
    assert analyze(t)["effective_focal_m"] is None

@pytest.mark.parametrize("method",["asm","fresnel"])
def test_fourier_mode(method):
    g=Grid(nx=16,ny=12,dx_m=1e-6,dy_m=2e-6);x,y=axes(g)
    fx=1/(g.nx*g.dx_m);fy=2/(g.ny*g.dy_m);lam=550e-9;z=1e-4;k=2*np.pi/lam
    u=np.exp(2j*np.pi*(fx*x[None,:]+fy*y[:,None]))
    kz=math.sqrt(k*k-(2*np.pi)**2*(fx*fx+fy*fy)) if method=="asm" else k-np.pi*lam*(fx*fx+fy*fy)
    a,_,_=propagate(u,g,lam,1,z,method)
    np.testing.assert_allclose(a,u*np.exp(1j*z*kz),rtol=1e-11,atol=1e-11)
    assert power(a,g)==pytest.approx(power(u,g),rel=1e-11)
    b,_,_=propagate(u,g,lam,1,0.,method,evanescent="discard")
    np.testing.assert_array_equal(b,u)

def test_evanescent():
    g=Grid(nx=16,ny=8,dx_m=50e-9,dy_m=50e-9);x,y=axes(g);fx=4/(g.nx*g.dx_m)
    u=np.tile(np.exp(2j*np.pi*fx*x),(g.ny,1));lam=550e-9;z=1e-7
    a,_,_=propagate(u,g,lam,1,z)
    q=math.sqrt((2*np.pi*fx)**2-(2*np.pi/lam)**2)
    np.testing.assert_allclose(a,u*np.exp(-z*q),atol=1e-12)
    b,_,d=propagate(u,g,lam,1,z,evanescent="discard")
    assert power(b,g)<1e-24 and d["spectral_loss"]==pytest.approx(power(u,g),rel=1e-12)

def test_fraunhofer_direct_asymmetric():
    g=Grid(nx=10,ny=8,dx_m=3e-6,dy_m=5e-6);x,y=axes(g)
    u=np.zeros((8,10),complex);u[2:5,3:7]=1;u[1,8]=.6j
    lam=550e-9;z=.4
    a,h,d=propagate(u,g,lam,1,z,"fraunhofer")
    X,Y=axes(h);k=2*np.pi/lam
    b=np.array([[sum(u[i,j]*np.exp(-2j*np.pi*(xx*x[j]+yy*y[i])/(lam*z)) for i in range(8) for j in range(10))*g.dx_m*g.dy_m*np.exp(1j*k*z+1j*k*(xx*xx+yy*yy)/(2*z))/(1j*lam*z) for xx in X] for yy in Y])
    assert np.linalg.norm(a-b)/np.linalg.norm(b)<1e-10
    assert power(a,h)==pytest.approx(power(u,g),rel=1e-10)
    with pytest.raises(DomainError):propagate(u,g,lam,1,0,"fraunhofer")

def test_source_masks_and_gaussian():
    g=Grid(nx=256,ny=256,dx_m=5e-6,dy_m=5e-6);w=.0002;lam=550e-9;z=.1
    u=source_field(WaveSource(kind="gaussian",waist_m=w,wavelength_m=lam,power_W=2.),g,1.)
    assert power(u,g)==pytest.approx(2,rel=1e-12)
    assert field_metrics(u,g)["rms_radius_m"]*math.sqrt(2)==pytest.approx(w,rel=.01)
    a,h,d=propagate(u,g,lam,1,z,"asm",2)
    expect=w*math.sqrt(1+(z/(math.pi*w*w/lam))**2)
    assert field_metrics(a,h)["rms_radius_m"]*math.sqrt(2)==pytest.approx(expect,rel=.02)
    p=Plane(id="p",kind="circle",z_m=0,radius_m=.0002)
    m,_=mask(p,g,lam)
    assert m.sum()*g.dx_m*g.dy_m==pytest.approx(math.pi*p.radius_m**2,rel=.02)
    assert power(apply_mask(u,m,g),g)<=power(u,g)
    with pytest.raises(DomainError):apply_mask(u,np.full(u.shape,2),g)

def test_coherence_and_zero():
    a=np.ones((4,4),complex);m={"wavelength":1,"group":"a"}
    np.testing.assert_allclose(abs(coherent([a,a],[0,0],[m,m]))**2,4)
    assert np.max(abs(coherent([a,a],[0,np.pi],[m,m]))**2)<1e-12
    np.testing.assert_allclose(incoherent([a,a],[1,1]),2)
    with pytest.raises(DomainError):coherent([a,a],[0,0],[m,{}])
    with pytest.raises(DomainError):incoherent([a,a],[1,-1])
    g=Grid(nx=4,ny=4,dx_m=1,dy_m=1)
    assert field_metrics(a*0,g)["centroid_m"] is None

@pytest.mark.parametrize("theta",[0,np.pi/6,np.pi/4,np.pi/2])
def test_malus(theta):
    p=JonesElement(id="p",kind="polarizer",angle_rad=theta)
    assert stokes(apply_jones(linear(0),[p]))[0]==pytest.approx(math.cos(theta)**2,abs=1e-12)

def test_jones_conventions():
    e=JonesElement(id="q",kind="quarter_wave")
    j=jones_matrix(e);np.testing.assert_allclose(j.conj().T@j,np.eye(2),atol=1e-12)
    np.testing.assert_allclose(stokes(j@linear(np.pi/4)),[1,0,0,1],atol=1e-12)
    assert stokes(np.array([1,1j])/np.sqrt(2))[3]==pytest.approx(1.)
    p=JonesElement(id="p",kind="polarizer",angle_rad=np.pi/4)
    assert not np.allclose(jones_matrix(p)@j,j@jones_matrix(p))
    h=JonesElement(id="h",kind="half_wave",angle_rad=.3)
    assert abs(np.vdot(linear(.6),jones_matrix(h)@linear(0)))==pytest.approx(1,abs=1e-12)
