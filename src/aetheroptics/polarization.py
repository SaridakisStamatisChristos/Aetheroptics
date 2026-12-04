import numpy as np
from .numeric import rotation
from .errors import DomainError,Cancelled

def linear(theta):
    if not np.isfinite(theta):raise DomainError("invalid angle")
    return np.array([np.cos(theta),np.sin(theta)],complex)

def jones_matrix(element):
    r=rotation(element.angle_rad)
    if element.kind=="polarizer":d=[1.,0.]
    else:
        delta={"quarter_wave":np.pi/2,"half_wave":np.pi}.get(element.kind,element.retardance_rad)
        d=[1.,np.exp(1j*delta)]
    return r@np.diag(d)@r.T

def stokes(j):
    j=np.asarray(j,dtype=complex)
    if j.shape!=(2,) or not np.isfinite(j).all():raise DomainError("invalid Jones vector")
    x,y=j
    with np.errstate(over="ignore",invalid="ignore"):
        s0=abs(x)**2+abs(y)**2
        out=np.array([s0,abs(x)**2-abs(y)**2,2*(x*y.conjugate()).real,-2*(x*y.conjugate()).imag],float)
    if not np.isfinite(out).all():raise DomainError("Jones power outside numeric range")
    return out

def apply_jones(j,elements):
    for e in elements:j=jones_matrix(e)@j
    return j

def ellipse(j,count=181):
    if stokes(j)[0]==0:return None
    return np.real(np.asarray(j)[:,None]*np.exp(-1j*np.linspace(0,2*np.pi,count))).T

def run_polarization(scene,cancel=None):
    j=np.array([complex(*z) for z in scene.input])
    modes=[j]
    if scene.unpolarized:
        p=stokes(j)[0]
        modes=[np.array([1.,0.])*np.sqrt(p/2),np.array([0.,1.])*np.sqrt(p/2)]
    elif scene.ensemble:
        modes=[np.array([complex(*z) for z in m.vector])*np.sqrt(m.weight) for m in scene.ensemble]
    rows=[]
    for e in (None,*scene.elements):
        if cancel and cancel():raise Cancelled("polarization cancelled")
        if e is not None:modes=[jones_matrix(e)@m for m in modes]
        s=sum(stokes(m) for m in modes)
        if not np.isfinite(s).all():raise DomainError("ensemble Stokes outside numeric range")
        dop=None if s[0]==0 else float(min(1.,np.linalg.norm(s[1:]/s[0])))
        ell=ellipse(modes[0]) if len(modes)==1 else None
        rows.append({"id":"input" if e is None else e.id,"stokes":s.tolist(),"dop":dop,"intensity":float(s[0]),
                     "jones":[[[float(z.real),float(z.imag)] for z in m] for m in modes],
                     "ellipse":None if ell is None else ell.tolist()})
    return {"elements":rows,"frame":"fixed transverse x,y, forward z","phase_convention":"exp(-i omega t); (1,i)/sqrt(2) has S3=+1","valid":True,"warnings":[]}
