"""Scalar monochromatic forward propagation; exp(-i omega t)."""
import math
import numpy as np
from .numeric import axes,frequencies,transform,inverse,power,checked_field
from .models import Grid,index
from .errors import DomainError,SamplingError,ResourceLimitError,Cancelled

def source_field(source,g,n):
    x,y=axes(g);X,Y=np.meshgrid(x,y);lam=source.wavelength_m/n
    fx,fy=np.sin(source.tilt_rad)/lam
    if fx*fx+fy*fy>1/lam**2 or abs(fx)>=.5/g.dx_m or abs(fy)>=.5/g.dy_m:
        raise DomainError("source tilt outside propagating Nyquist domain")
    u=np.exp(2j*np.pi*(fx*X+fy*Y))
    if source.kind=="gaussian":u*=np.exp(-(X**2+Y**2)/source.waist_m**2)
    if source.normalization=="power_W":
        p=power(u,g)
        if p==0:raise DomainError("source underflow")
        u*=math.sqrt(source.power_W/p)
    return u

def mask(p,g,lam):
    x,y=axes(g);X,Y=np.meshgrid(x,y);r=np.hypot(X,Y)
    k=p.kind;warn=[]
    if k=="detector":return np.ones((g.ny,g.nx)),warn
    if k=="lens":
        phase=-np.pi*(X**2+Y**2)/(lam*p.focal_m)
        if max(np.max(np.abs(np.diff(phase,axis=0))),np.max(np.abs(np.diff(phase,axis=1))))>np.pi/2:
            warn.append("MASK_PHASE_UNDERSAMPLED")
        return np.exp(1j*phase),warn
    if k in ("slit","rectangle","double_slit"):
        u=np.abs(X)<=p.width_m/2
        if k=="double_slit":u=np.abs(np.abs(X)-p.separation_m/2)<=p.width_m/2
        m=u & (np.abs(Y)<=p.height_m/2)
        if min(p.width_m/g.dx_m,p.height_m/g.dy_m)<4:warn.append("FEATURE_UNDERSAMPLED")
    elif k in ("circle","annulus"):
        m=r<=p.radius_m
        if k=="annulus":m &= r>=p.inner_radius_m
        width=p.radius_m*2 if k=="circle" else p.radius_m-p.inner_radius_m
        if width/max(g.dx_m,g.dy_m)<4:warn.append("FEATURE_UNDERSAMPLED")
    else:
        phase=2*np.pi*X/p.period_m
        if p.period_m/g.dx_m<4:warn.append("FEATURE_UNDERSAMPLED")
        m=(np.cos(phase)>=0).astype(float) if k=="amplitude_grating" else np.exp(1j*p.phase_rad*np.cos(phase))
        if k=="phase_grating" and np.max(np.abs(np.diff(p.phase_rad*np.cos(phase),axis=1)))>np.pi/2:warn.append("MASK_PHASE_UNDERSAMPLED")
    return m,warn

def apply_mask(u,m,g):
    a=checked_field(u,g);m=np.asarray(m)
    if m.shape!=a.shape or not np.isfinite(m).all() or np.max(np.abs(m))>1+1e-12:
        raise DomainError("mask must be finite, passive, and grid matched")
    return a*m

def edge_fraction(u):
    v=np.abs(u)**2;h,w=v.shape;dy=max(1,math.ceil(.05*h));dx=max(1,math.ceil(.05*w))
    total=v.sum()
    return float((total-v[dy:-dy,dx:-dx].sum())/total) if total else 0.

def spectral_quantile(value,weights,q=.999):
    v=np.asarray(value).ravel();w=np.asarray(weights).ravel();order=np.argsort(v)
    cumulative=np.cumsum(w[order])
    return float(v[order[min(np.searchsorted(cumulative,q*cumulative[-1]),len(v)-1)]]) if cumulative[-1]>0 else 0.

def propagate(u,g,wavelength_m,n,z,method="asm",padding=1,evanescent="decay",support_m=None):
    u=checked_field(u,g)
    if not np.isfinite([wavelength_m,n,z]).all() or wavelength_m<=0 or n<=0 or z<0 or padding not in (1,2,4) or method not in ("asm","fresnel","fraunhofer","focal_plane") or evanescent not in ("decay","discard"):
        raise DomainError("invalid propagation parameters")
    pin=power(u,g)
    if support_m is not None and (not np.isfinite(support_m) or support_m<0):raise DomainError("invalid illuminated support")
    if z==0:
        if method in ("fraunhofer","focal_plane"):raise DomainError("far-field distance must be positive")
        return u.copy(),g,{"power_in":pin,"power_out":pin,"crop_loss":0.,"warnings":[],"method":method,"distance_m":0.}
    nx,ny=g.nx*padding,g.ny*padding
    if max(nx,ny)>2048 or nx*ny*112+32*g.nx*g.ny>512*1024**2:raise ResourceLimitError("FFT working set cap")
    pg=Grid(nx=nx,ny=ny,dx_m=g.dx_m,dy_m=g.dy_m)
    sx=(nx-g.nx)//2;sy=(ny-g.ny)//2
    a=np.pad(u,((sy,sy),(sx,sx))) if padding>1 else u
    lam=wavelength_m/n
    if not np.isfinite(lam) or lam<=0 or not np.isfinite(2*np.pi/lam):raise DomainError("wavelength/index outside numeric range")
    k=2*np.pi/lam
    fx,fy=frequencies(pg);FX,FY=np.meshgrid(fx,fy)
    f2=FX**2+FY**2
    F=transform(a,pg);weights=np.abs(F)**2
    warnings=[]
    nyquist=spectral_quantile(np.maximum(np.abs(FX)*2*g.dx_m,np.abs(FY)*2*g.dy_m),weights)
    if nyquist>.8:warnings.append("NEAR_NYQUIST")
    if support_m is None:
        x,y=axes(g);X,Y=np.meshgrid(x,y)
        support_m=spectral_quantile(np.hypot(X,Y),np.abs(u)**2)
    crop=0.;spectral_loss=0.;phase_error=0.;fresnel_number=support_m**2/(lam*z)
    if method in ("fraunhofer","focal_plane"):
        outg=Grid(nx=nx,ny=ny,dx_m=lam*z/(nx*g.dx_m),dy_m=lam*z/(ny*g.dy_m))
        xx,yy=axes(outg);X,Y=np.meshgrid(xx,yy)
        # focal_plane: field in back focal plane of ideal Fourier-transform lens,
        # input referenced to front focal plane; z parameter is f, total axial path 2f.
        phase=np.exp(2j*k*z) if method=="focal_plane" else np.exp(1j*k*z+1j*k*(X**2+Y**2)/(2*z))
        out=F*phase/(1j*lam*z)
        if method=="fraunhofer" and fresnel_number>.1:warnings.append("FAR_FIELD_REGIME")
        if spectral_quantile(lam*np.sqrt(f2),weights)>.2:warnings.append("HIGH_ANGLE")
    else:
        q=k*k-(2*np.pi)**2*f2
        if method=="asm":
            root=np.sqrt(q.astype(complex));H=np.exp(1j*z*root)
            if evanescent=="discard":H[q<0]=0
        else:
            H=np.exp(1j*k*z-1j*np.pi*lam*z*f2)
            error=np.abs(z*(np.sqrt(np.maximum(q,0))-(k-np.pi*lam*f2)))
            phase_error=spectral_quantile(error,weights)
            if phase_error>.1 or np.sum(weights[q<0])>1e-3*np.sum(weights):warnings.append("FRESNEL_APPROXIMATION")
        # Transfer phase variation over adjacent frequencies where appreciably occupied.
        phase=np.real(z*np.sqrt(q.astype(complex))) if method=="asm" else z*(k-np.pi*lam*f2)
        for axis in (0,1):
            delta=np.abs(np.diff(phase,axis=axis));active=np.maximum(np.take(weights,range(weights.shape[axis]-1),axis=axis),np.take(weights,range(1,weights.shape[axis]),axis=axis))>weights.max()*1e-8
            if np.any(delta[active]>np.pi):warnings.append("TRANSFER_UNDERSAMPLED");break
        b=inverse(F*H,pg)
        spectral_loss=pin-power(b,pg)
        out=b[sy:sy+g.ny,sx:sx+g.nx].copy();outg=g
        crop=power(b,pg)-power(out,g)
        if edge_fraction(out)>1e-3:warnings.append("EDGE_ENERGY")
    pout=power(out,outg)
    return out,outg,{"power_in":pin,"power_out":pout,"crop_loss":crop,"spectral_loss":spectral_loss,
        "warnings":sorted(set(warnings)),"method":method,"distance_m":z,"input_grid":g.model_dump(),"output_grid":outg.model_dump(),
        "padded_shape":[ny,nx],"edge_energy":edge_fraction(out),"spectral_nyquist_fraction":nyquist,
        "support_m":support_m,"fresnel_number":fresnel_number,"paraxial_phase_error_rad":phase_error}

def coherent(fields,phases,metadata):
    if not fields or len(fields)!=len(phases) or len(metadata)!=len(fields) or any(m!=metadata[0] for m in metadata):
        raise DomainError("coherent fields require matching wavelength, grid, normalization and group")
    a=[np.asarray(x,dtype=complex) for x in fields]
    if any(x.shape!=a[0].shape or not np.isfinite(x).all() for x in a) or not np.isfinite(phases).all():raise DomainError("invalid coherent samples")
    return sum(x*np.exp(1j*p) for x,p in zip(a,phases))

def incoherent(fields,weights):
    if not fields or len(fields)!=len(weights) or not np.isfinite(weights).all() or min(weights)<0:raise DomainError("invalid incoherent weights")
    a=[np.asarray(x) for x in fields]
    if any(x.shape!=a[0].shape or not np.isfinite(x).all() for x in a):raise DomainError("invalid incoherent samples")
    return sum(w*np.abs(x)**2 for w,x in zip(weights,a))

def run_wave(scene,materials,cancel=None,progress=None):
    g=scene.grid;n=index(materials[scene.source.medium_id],scene.source.wavelength_m)
    lam=scene.source.wavelength_m/n;u=source_field(scene.source,g,n)
    arrays={};planes={};warnings=set();z=0.
    for i,p in enumerate(scene.planes):
        if cancel and cancel():raise Cancelled("wave run cancelled")
        diag=None
        if p.z_m>z:
            u,g,diag=propagate(u,g,scene.source.wavelength_m,n,p.z_m-z,scene.propagation.method,scene.propagation.padding_factor,scene.propagation.evanescent_policy)
            warnings.update(diag["warnings"])
        pin=power(u,g);m,w=mask(p,g,lam);warnings.update(w)
        u=apply_mask(u,m,g);pout=power(u,g)
        if scene.propagation.sampling_policy=="strict" and warnings:raise SamplingError(", ".join(sorted(warnings)))
        arrays[p.id]=u.copy()
        planes[p.id]={"grid":g.model_dump(),"z_m":p.z_m,"kind":p.kind,"power":pout,"mask_loss":pin-pout,"propagation":diag,"warnings":w}
        z=p.z_m
        if progress:progress((i+1)/len(scene.planes))
    return {"planes":planes,"wavelength_m":scene.source.wavelength_m,"medium_index":n,"normalization":scene.source.normalization,
            "phase_convention":"exp(-i omega t)","warnings":sorted(warnings),"valid":not warnings},arrays
