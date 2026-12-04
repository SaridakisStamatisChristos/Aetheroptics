import numpy as np
from .numeric import axes,frequencies,checked_field
from .errors import DomainError

def field_metrics(u,g):
    I=np.abs(checked_field(u,g))**2;x,y=axes(g);X,Y=np.meshgrid(x,y)
    total=I.sum()
    if not total:return {"power":0.,"peak":0.,"centroid_m":None,"rms_radius_m":None,"fwhm_x_m":None,"encircled_energy":None}
    cx=float((I*X).sum()/total);cy=float((I*Y).sum()/total)
    r=np.hypot(X-cx,Y-cy);rms=float(np.sqrt((I*r*r).sum()/total))
    order=np.argsort(r.ravel());rr=r.ravel()[order];cumulative=np.cumsum(I.ravel()[order])/total
    bins=np.linspace(0,rr[-1],128);ee=np.interp(bins,rr,cumulative);ee[-1]=1.
    line=I[np.argmin(abs(y-cy))]
    idx=np.flatnonzero(line>=line.max()/2)
    fwhm=float(x[idx[-1]]-x[idx[0]]) if len(idx)>1 else None
    return {"power":float(total*g.dx_m*g.dy_m),"peak":float(I.max()),"centroid_m":[cx,cy],"rms_radius_m":rms,"fwhm_x_m":fwhm,
            "encircled_energy":{"radius_m":bins.tolist(),"fraction":ee.tolist()}}

def profile(u,g,axis="x",at_m=0.):
    x,y=axes(g);I=np.abs(checked_field(u,g))**2
    if axis=="x":return x,I[np.argmin(abs(y-at_m)),:]
    if axis=="y":return y,I[:,np.argmin(abs(x-at_m))]
    raise DomainError("axis must be x or y")

def mtf(psf,g):
    I=np.asarray(psf,dtype=float)
    if I.shape!=(g.ny,g.nx) or not np.isfinite(I).all() or np.any(I<0) or I.sum()==0:raise DomainError("invalid incoherent PSF")
    from scipy import fft
    return np.abs(fft.fftshift(fft.fft2(fft.ifftshift(I))))/I.sum(),frequencies(g)

def ray_detector_metrics(det):
    w=np.array([h["power_W"] for h in det["hits"]]);x=np.array([h["coordinate_m"] for h in det["hits"]]);p=w.sum()
    c=float(x@w/p) if p else None
    return {"power_W":float(p),"centroid_m":c,"rms_m":float(np.sqrt(((x-c)**2)@w/p)) if p else None}
