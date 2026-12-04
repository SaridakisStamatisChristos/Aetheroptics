import numpy as np
from .numeric import axes,frequencies,checked_field
from .errors import DomainError

def field_metrics(u,g):
    return intensity_metrics(np.abs(checked_field(u,g))**2,g)

def intensity_metrics(I,g):
    I=checked_intensity(I,g);x,y=axes(g);X,Y=np.meshgrid(x,y)
    total=I.sum()
    if not total:return {"power":0.,"peak":0.,"centroid_m":None,"rms_radius_m":None,"fwhm_x_m":None,"encircled_energy":None,"undefined_reason":"zero integrated intensity"}
    cx=float((I*X).sum()/total);cy=float((I*Y).sum()/total)
    r=np.hypot(X-cx,Y-cy);rms=float(np.sqrt((I*r*r).sum()/total))
    order=np.argsort(r.ravel());rr=r.ravel()[order];cumulative=np.cumsum(I.ravel()[order])/total
    bins=np.linspace(0,rr[-1],128);idx=np.searchsorted(rr,bins,side="right")-1
    ee=np.where(idx>=0,cumulative[np.maximum(idx,0)],0.);ee[-1]=1.
    line=I[np.argmin(abs(y-cy))]
    fwhm=half_max_width(x,line)
    return {"power":float(total*g.dx_m*g.dy_m),"peak":float(I.max()),"centroid_m":[cx,cy],"rms_radius_m":rms,"fwhm_x_m":fwhm,
            "encircled_energy":{"radius_m":bins.tolist(),"fraction":ee.tolist()},"width_undefined_reason":"half maximum is not bracketed by the sampled profile" if fwhm is None else None}

def checked_intensity(I,g):
    a=np.asarray(I)
    if np.iscomplexobj(a) or a.shape!=(g.ny,g.nx) or not np.isfinite(a).all() or np.any(a<0):
        raise DomainError("invalid intensity grid")
    return a.astype(float,copy=False)

def profile(u,g,axis="x",at_m=0.):
    return intensity_profile(np.abs(checked_field(u,g))**2,g,axis,at_m)

def intensity_profile(I,g,axis="x",at_m=0.):
    x,y=axes(g);I=checked_intensity(I,g)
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
    return {"power_W":float(p),"centroid_m":c,"rms_m":float(np.sqrt(((x-c)**2)@w/p)) if p else None,"undefined_reason":None if p else "zero detected power"}

def half_max_width(x,values):
    x=np.asarray(x);v=np.asarray(values)
    if len(x)!=len(v) or len(v)<3 or not np.isfinite(v).all() or np.max(v)<=0:return None
    peak=int(np.argmax(v));half=v[peak]/2;lo=hi=peak
    while lo>0 and v[lo]>=half:lo-=1
    while hi<len(v)-1 and v[hi]>=half:hi+=1
    if lo==peak or hi==peak or v[lo]>=half or v[hi]>=half:return None
    left=x[lo]+(x[lo+1]-x[lo])*(half-v[lo])/(v[lo+1]-v[lo])
    right=x[hi-1]+(x[hi]-x[hi-1])*(half-v[hi-1])/(v[hi]-v[hi-1])
    return float(right-left)

def fringe_metrics(x,intensity,region):
    """Measured peak separation and Michelson contrast in a declared spatial ROI."""
    from scipy.signal import find_peaks
    x=np.asarray(x,dtype=float);v=np.asarray(intensity,dtype=float)
    if x.ndim!=1 or v.shape!=x.shape or not np.isfinite(x).all() or not np.isfinite(v).all() or np.any(v<0) or not np.all(np.diff(x)>0) or len(region)!=2 or not region[0]<region[1]:
        raise DomainError("invalid fringe profile or region")
    inside=(x>=region[0])&(x<=region[1]);x=x[inside];v=v[inside]
    if len(v)<3 or v.max()==0:return {"spacing_m":None,"contrast":None,"sample_pitch_m":None,"peaks_m":[]}
    peaks,_=find_peaks(v,prominence=.05*v.max())
    locations=[]
    for i in peaks:
        if i==0 or i==len(v)-1:continue
        # fit local quadratic in centered physical coordinates
        a,b,c=np.polyfit(x[i-1:i+2]-x[i],v[i-1:i+2],2)
        shift=-b/(2*a) if a<0 else 0.
        locations.append(float(x[i]+np.clip(shift,x[i-1]-x[i],x[i+1]-x[i])))
    return {"spacing_m":float(np.median(np.diff(locations))) if len(locations)>1 else None,
            "contrast":float((v.max()-v.min())/(v.max()+v.min())),"sample_pitch_m":float(np.max(np.diff(x))),"peaks_m":locations}
