"""Planar (z,x) geometry. Fresnel branches carry incoherent s/p power."""
from collections import deque
import math
import numpy as np
from .models import Segment,Circle,Prism,index
from .numeric import unit
from .errors import DomainError,Cancelled

def cross(a,b): return float(a[0]*b[1]-a[1]*b[0])

def segment_hit(p,d,a,b,eps):
    a,b=np.asarray(a),np.asarray(b)
    v=b-a;den=cross(d,v)
    if abs(den)<=1e-14*np.linalg.norm(v): return None
    t=cross(a-p,v)/den;s=cross(a-p,d)/den
    if t<=eps or not -eps/np.linalg.norm(v)<=s<=1+eps/np.linalg.norm(v): return None
    return float(t),float(np.clip(s,0,1)),unit(np.array([-v[1],v[0]]))

def circle_hit(p,d,c,r,eps):
    v=p-np.asarray(c);b=float(v@d);c0=float(v@v-r*r)
    disc=b*b-c0
    if disc < -1e-14*max(b*b,abs(c0),r*r): return None
    q=-b-math.copysign(math.sqrt(max(0,disc)),b)
    roots=[q,c0/q] if q else [-b]
    roots=[t for t in roots if t>eps]
    if not roots:return None
    t=min(roots);return t,0.,unit(v+t*d)

def snell(d,N,n1,n2):
    d,N=unit(d),unit(N)
    if min(n1,n2)<=0 or not np.isfinite([n1,n2]).all(): raise DomainError("invalid index")
    if d@N>0:N=-N
    c=float(np.clip(-d@N,0,1))
    r=unit(d+2*c*N)
    if n1==n2:return r,d,0.,0.
    if c<1e-13:raise DomainError("unresolved grazing incidence")
    eta=n1/n2;q=1-eta*eta*(1-c*c)
    if q< -1e-14:return r,None,1.,1.
    ct=math.sqrt(max(q,0))
    t=unit(eta*d+(eta*c-ct)*N)
    rs=((n1*c-n2*ct)/(n1*c+n2*ct))**2
    rp=((n2*c-n1*ct)/(n2*c+n1*ct))**2
    return r,t,rs,rp

def contains(obj,p,eps):
    if isinstance(obj,Circle):return np.linalg.norm(np.asarray(p)-obj.center)<obj.radius_m-eps
    if isinstance(obj,Prism):
        signs=[cross(np.subtract(b,a),np.subtract(p,a)) for a,b in zip(obj.vertices,obj.vertices[1:]+obj.vertices[:1])]
        return min(signs)>eps*eps or max(signs)<-eps*eps
    return False

def boundary_distance(obj,p):
    if isinstance(obj,Circle):return abs(np.linalg.norm(np.subtract(p,obj.center))-obj.radius_m)
    if isinstance(obj,Prism):
        return min(distance_segment(p,a,b) for a,b in zip(obj.vertices,obj.vertices[1:]+obj.vertices[:1]))
    return distance_segment(p,obj.a,obj.b)

def distance_segment(p,a,b):
    v=np.subtract(b,a);w=np.subtract(p,a)
    return float(np.linalg.norm(w-v*np.clip(w@v/(v@v),0,1)))

def overlap(a,b,eps):
    if isinstance(a,Circle) and isinstance(b,Circle):
        return np.linalg.norm(np.subtract(a.center,b.center))<=a.radius_m+b.radius_m+eps
    if isinstance(a,Circle):a,b=b,a
    if isinstance(b,Circle):
        return contains(a,b.center,eps) or boundary_distance(a,b.center)<=b.radius_m+eps
    # convex polygon separating-axis test
    for polygon in (a,b):
        for p,q in zip(polygon.vertices,polygon.vertices[1:]+polygon.vertices[:1]):
            v=np.subtract(q,p);normal=unit([-v[1],v[0]])
            x=np.asarray(a.vertices)@normal;y=np.asarray(b.vertices)@normal
            if max(x)<min(y)-eps or max(y)<min(x)-eps:return False
    return True

def validate_geometry(scene):
    z0,z1,x0,x1=scene.bounds_m
    eps=max(1e-12,1e-10*max(z1-z0,x1-x0))
    solids=[e for e in scene.elements if isinstance(e,(Circle,Prism))]
    def inside_bounds(p):return z0-eps<=p[0]<=z1+eps and x0-eps<=p[1]<=x1+eps
    for obj in scene.elements:
        if isinstance(obj,Circle):
            p=np.asarray(obj.center);r=obj.radius_m
            if r<=eps or not all(inside_bounds(p+q) for q in ([r,0],[-r,0],[0,r],[0,-r])):
                raise DomainError("circle exceeds trace domain or minimum feature size",obj.id)
        elif isinstance(obj,Prism):
            if not all(inside_bounds(p) for p in obj.vertices) or min(math.dist(a,b) for a,b in zip(obj.vertices,obj.vertices[1:]+obj.vertices[:1]))<=eps:
                raise DomainError("prism exceeds trace domain or minimum feature size",obj.id)
        elif not inside_bounds(obj.a) or not inside_bounds(obj.b) or math.dist(obj.a,obj.b)<=eps:
            raise DomainError("segment exceeds trace domain or minimum feature size",obj.id)
    for i,a in enumerate(solids):
        for b in solids[i+1:]:
            if overlap(a,b,eps):raise DomainError("overlapping or touching dielectric solids",a.id)
    for src in scene.sources:
        for obj in solids:
            if boundary_distance(obj,src.p)<=eps:raise DomainError("source on dielectric boundary",src.id)
            if contains(obj,src.p,eps) and src.medium_id!=obj.inside:raise DomainError("invalid source medium",src.id)
        for obj in scene.elements:
            if isinstance(obj,Segment) and obj.kind=="interface":
                if boundary_distance(obj,src.p)<=eps:raise DomainError("source on interface",src.id)
    return eps,solids

def trace(scene,materials,cancel=None,progress=None):
    z0,z1,x0,x1=scene.bounds_m
    eps,solids=validate_geometry(scene)
    # Reject ambiguous boundaries at launch.
    q=deque();ledger={k:0. for k in ("source_power","escaped","absorbed","terminal_detectors","pruned","unresolved")}
    per_source={s.id:{k:0. for k in ledger} for s in scene.sources}
    def add(source,key,value):
        ledger[key]+=value;per_source[source][key]+=value
    for s in scene.sources:
        d0=np.array([math.cos(s.angle_rad),math.sin(s.angle_rad)])
        samples=np.linspace(-.5,.5,s.count) if s.count>1 else [0.]
        add(s.id,"source_power",s.power_W)
        for j,u in enumerate(samples):
            p=np.asarray(s.p,dtype=float);angle=s.angle_rad
            if s.kind=="point_fan":angle+=u*s.spread_rad
            if s.kind=="collimated_line":p=p+u*s.width_m*np.array([-d0[1],d0[0]])
            if not (z0<p[0]<z1 and x0<p[1]<x1):raise DomainError("source sample outside bounds")
            for obj in solids:
                if boundary_distance(obj,p)<=eps:raise DomainError("source on dielectric boundary")
                if contains(obj,p,eps) and s.medium_id!=obj.inside:raise DomainError("invalid source medium")
            d=np.array([math.cos(angle),math.sin(angle)])
            weight=s.power_W/s.count
            split={"s":1.,"p":0.,"unpolarized":.5}[s.polarization]
            q.append((f"{s.id}-{j}",None,s.id,p,d,s.medium_id,weight*split,weight*(1-split),s.wavelength_m,0.,0))
    segments=[];events=[];warnings=set()
    detectors={e.id:{"bins_W":[0.]*e.bins,"hits":[],"length_m":math.dist(e.a,e.b),"behavior":e.behavior} for e in scene.elements if isinstance(e,Segment) and e.kind=="detector"}
    def push(rid,src,p,d,medium,ps,pp,w,opl,depth,tag):
        P=ps+pp
        if P<=0:return
        if P<scene.min_power_W:add(src,"pruned",P);return
        if len(segments)+len(q)>=scene.max_segments:
            add(src,"unresolved",P);warnings.add("SEGMENT_CAP");return
        if depth>scene.max_depth:
            add(src,"unresolved",P);warnings.add("DEPTH_CAP");return
        q.append((rid+tag,rid,src,p,d,medium,ps,pp,w,opl,depth))
    while q:
        if cancel and cancel():raise Cancelled("ray trace cancelled")
        if len(segments)>=scene.max_segments:
            for _,_,src,_,_,_,ps,pp,*_ in q:add(src,"unresolved",ps+pp)
            warnings.add("SEGMENT_CAP");break
        rid,parent,src,p,d,medium,ps,pp,w,opl,depth=q.popleft()
        P=ps+pp
        if P==0:continue
        n=index(materials[medium],w)
        bounds=[]
        for i,lo,hi in ((0,z0,z1),(1,x0,x1)):
            if abs(d[i])>1e-15:
                t=((hi if d[i]>0 else lo)-p[i])/d[i]
                if t>=-eps:bounds.append(max(0.,t))
        if not bounds:raise DomainError("ray outside trace bounds")
        distance=min(bounds);hits=[]
        for obj in sorted(scene.elements,key=lambda e:e.id):
            if isinstance(obj,Circle):
                h=circle_hit(p,d,obj.center,obj.radius_m,eps)
                if h:hits.append((h[0],obj.id,obj,h[1],h[2]))
            elif isinstance(obj,Prism):
                for i,(a,b) in enumerate(zip(obj.vertices,obj.vertices[1:]+obj.vertices[:1])):
                    h=segment_hit(p,d,a,b,eps)
                    if h:hits.append((h[0],f"{obj.id}:{i}",obj,h[1],h[2]))
            else:
                h=segment_hit(p,d,obj.a,obj.b,eps)
                if h:hits.append((h[0],obj.id,obj,h[1],h[2]))
        hits.sort(key=lambda h:(h[0],h[1]))
        hit=hits[0] if hits and hits[0][0]<=distance+eps else None
        if hit:distance=hit[0]
        end=p+distance*d;opl+=n*distance
        row={"id":rid,"parent_id":parent,"source_id":src,"start_m":p.tolist(),"end_m":end.tolist(),"power_W":P,"wavelength_m":w,"medium":medium,"s_power_W":ps,"p_power_W":pp,"opl_m":opl,"status":"HIT" if hit else "ESCAPED"}
        segments.append(row)
        if not hit:add(src,"escaped",P);continue
        if len(hits)>1 and abs(hits[1][0]-hit[0])<=eps:
            row["status"]="AMBIGUOUS_HIT";add(src,"unresolved",P);warnings.add("AMBIGUOUS_HIT");continue
        _,edge,obj,s,N=hit
        event={"ray_id":rid,"element_id":obj.id,"edge_id":edge,"power_W":P,"incidence_rad":math.acos(min(1.,abs(float(d@N))))}
        events.append(event)
        if isinstance(obj,Segment):
            if obj.kind=="detector":
                det=detectors[obj.id];i=min(obj.bins-1,int(s*obj.bins))
                det["bins_W"][i]+=P;det["hits"].append({"coordinate_m":s*det["length_m"],"power_W":P,"ray_id":rid})
                if obj.behavior=="absorb":add(src,"terminal_detectors",P);row["status"]="DETECTED";continue
                push(rid,src,end,d,medium,ps,pp,w,opl,depth+1,"O");continue
            if obj.kind=="stop":add(src,"absorbed",P);row["status"]="BLOCKED";continue
            if obj.kind=="mirror":
                add(src,"absorbed",P*(1-obj.reflectivity))
                push(rid,src,end,unit(d-2*(d@N)*N),medium,ps*obj.reflectivity,pp*obj.reflectivity,w,opl,depth+1,"R");continue
            if obj.kind=="lens":
                tangent=unit(np.subtract(obj.b,obj.a));axis=np.array([tangent[1],-tangent[0]])
                if d@axis<0:axis=-axis
                h=float((end-(np.asarray(obj.a)+obj.b)/2)@tangent);ax=float(d@axis)
                if ax<=1e-13:add(src,"unresolved",P);warnings.add("LENS_GRAZING");continue
                slope=float(d@tangent)/ax
                if abs(math.atan(slope))>.2 or abs(math.atan(slope-h/obj.focal_m))>.2:warnings.add("PARAXIAL_ANGLE")
                push(rid,src,end,unit(axis+(slope-h/obj.focal_m)*tangent),medium,ps,pp,w,opl,depth+1,"L");continue
            # Segment normal points to declared front.
            before,after=(obj.front,obj.back) if d@N<0 else (obj.back,obj.front)
        else:
            # At a convex boundary determine interior from the approaching point.
            center=np.asarray(obj.center if isinstance(obj,Circle) else np.mean(obj.vertices,axis=0))
            if N@(center-end)>0:N=-N
            before,after=(obj.outside,obj.inside) if d@N<0 else (obj.inside,obj.outside)
        if medium!=before:
            row["status"]="MEDIUM_MISMATCH";add(src,"unresolved",P);warnings.add("MEDIUM_MISMATCH");continue
        try:r,t,rs,rp=snell(d,N,n,index(materials[after],w))
        except DomainError:
            add(src,"unresolved",P);warnings.add("GRAZING");continue
        event.update({"R_s":rs,"R_p":rp,"reflected_W":ps*rs+pp*rp,"transmitted_W":ps*(1-rs)+pp*(1-rp),"reflection_direction":r.tolist(),"transmission_direction":None if t is None else t.tolist(),"n1":n,"n2":index(materials[after],w)})
        push(rid,src,end,r,medium,ps*rs,pp*rp,w,opl,depth+1,"R")
        if t is not None:push(rid,src,end,t,after,ps*(1-rs),pp*(1-rp),w,opl,depth+1,"T")
        if progress and len(segments)%128==0:progress(min(.99,len(segments)/scene.max_segments))
    ledger["residual_W"]=ledger["source_power"]-sum(ledger[k] for k in ("escaped","absorbed","terminal_detectors","pruned","unresolved"))
    for entry in per_source.values():entry["residual_W"]=entry["source_power"]-sum(entry[k] for k in ("escaped","absorbed","terminal_detectors","pruned","unresolved"))
    return {"segments":segments,"events":events,"detectors":detectors,"ledger":ledger,"per_source":per_source,"warnings":sorted(warnings),"valid":not warnings and ledger["unresolved"]==0}
