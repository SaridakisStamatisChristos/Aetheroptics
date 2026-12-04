import numpy as np
from .errors import DomainError

def paraxial_matrix(steps):
    m=np.eye(2)
    for s in steps:
        if s.kind=="space":k=np.array([[1.,s.distance_m/s.n],[0.,1.]])
        elif s.kind=="lens":k=np.array([[1.,0.],[-s.n/s.focal_m,1.]])
        elif s.kind=="surface":k=np.array([[1.,0.],[-(s.n2-s.n)/s.radius_m,1.]])
        else:k=np.eye(2)
        m=k@m
        if not np.isfinite(m).all():raise DomainError("nonfinite ABCD product")
    return m

def analyze(train):
    m=paraxial_matrix(train.steps);a,b,c,d=m.ravel();n=train.n_out
    l=None if abs(d)<1e-14 else float(-n*b/d)
    return {"matrix":m.tolist(),"determinant":float(np.linalg.det(m)),"image_distance_m":l,
            "magnification":None if l is None else float(a+l*c/n),
            "effective_focal_m":None if abs(c)<1e-14 else float(-n/c),
            "back_focal_m":None if abs(c)<1e-14 else float(-n*a/c),
            "afocal":bool(abs(c)<1e-14),"virtual_image":l is not None and l<0,
            "convention":"x, n theta; traversal rightmost first"}
