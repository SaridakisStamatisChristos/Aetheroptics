import numpy as np
from scipy import fft
from .models import Grid
from .errors import DomainError

def axes(g: Grid):
    return ((np.arange(g.nx)-g.nx//2)*g.dx_m,(np.arange(g.ny)-g.ny//2)*g.dy_m)

def frequencies(g: Grid):
    return (fft.fftshift(fft.fftfreq(g.nx,g.dx_m)),fft.fftshift(fft.fftfreq(g.ny,g.dy_m)))

def checked_field(u,g):
    a=np.asarray(u,dtype=np.complex128)
    if a.shape!=(g.ny,g.nx) or not np.isfinite(a).all():
        raise DomainError("invalid field shape or nonfinite samples")
    return a

def transform(u,g):
    return fft.fftshift(fft.fft2(fft.ifftshift(checked_field(u,g)),workers=1))*g.dx_m*g.dy_m

def inverse(f,g):
    return fft.fftshift(fft.ifft2(fft.ifftshift(checked_field(f,g)),workers=1))/(g.dx_m*g.dy_m)

def power(u,g):
    a=checked_field(u,g)
    with np.errstate(over="ignore",invalid="ignore"):
        result=float(np.sum(np.abs(a)**2,dtype=np.float64)*g.dx_m*g.dy_m)
    if not np.isfinite(result):raise DomainError("field power exceeds numeric range")
    return result

def unit(v):
    a=np.asarray(v,dtype=float)
    if a.shape!=(2,) or not np.isfinite(a).all() or not np.any(a):
        raise DomainError("invalid direction")
    a=a/np.max(np.abs(a))
    return a/np.linalg.norm(a)

def rotation(theta):
    if not np.isfinite(theta): raise DomainError("nonfinite rotation")
    c,s=np.cos(theta),np.sin(theta)
    return np.array([[c,-s],[s,c]])
