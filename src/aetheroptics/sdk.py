from __future__ import annotations
from dataclasses import dataclass
from types import MappingProxyType
from pathlib import Path
import copy, json, platform, sys, uuid
import numpy as np
from pydantic import ValidationError
from .models import Project,RayScene,WaveScene,ParaxialTrain,Grid
from .storage import load_project,save_project,canonical,digest,project_hash,seal_run,inspect_run,atomic_write
from .rays import trace
from .wave import run_wave,propagate
from .paraxial import analyze,paraxial_matrix
from .polarization import run_polarization,apply_jones
from .analysis import field_metrics,profile,ray_detector_metrics,intensity_metrics,intensity_profile
from .capabilities import capabilities
from .errors import SchemaError,DomainError,Cancelled,ExportError

@dataclass(frozen=True)
class Field:
    values: np.ndarray
    grid: Grid
    wavelength_m: float
    normalization: str
    medium_index: float = 1.

@dataclass(frozen=True)
class Intensity:
    values: np.ndarray
    grid: Grid
    wavelength_m: float
    normalization: str
    medium_index: float

class Result:
    def __init__(self,manifest,arrays):
        self._manifest=canonical(manifest)
        self._arrays={}
        for name,value in arrays.items():
            a=np.ascontiguousarray(value)
            # bytes-backed ndarray cannot be made writable by toggling flags.
            self._arrays[name]=np.frombuffer(a.tobytes(),dtype=a.dtype).reshape(a.shape)
    @property
    def memory_bytes(self):return len(self._manifest)+sum(a.nbytes for a in self._arrays.values())
    @property
    def manifest(self):return json.loads(self._manifest)
    @property
    def record(self):return self.manifest["record"]
    @property
    def arrays(self):return MappingProxyType(self._arrays)
    def field(self,plane):
        r=self.record
        if plane not in self._arrays:raise DomainError("unknown field plane")
        if r.get("representation")=="intensity_grid":raise DomainError("incoherent intensity has no complex field or phase")
        return Field(self._arrays[plane],Grid.model_validate(r["planes"][plane]["grid"]),r["wavelength_m"],r["normalization"],r["medium_index"])
    def intensity(self,plane):
        r=self.record
        if plane not in self._arrays:raise DomainError("unknown intensity plane")
        g=Grid.model_validate(r["planes"][plane]["grid"])
        a=self._arrays[plane]
        if r.get("representation")!="intensity_grid":
            a=np.abs(a)**2
            a=np.frombuffer(a.tobytes(),dtype=a.dtype).reshape(a.shape)
        return Intensity(a,g,r["wavelength_m"],r["normalization"],r["medium_index"])
    def profile(self,plane,axis="x",at_m=0.):
        f=self.intensity(plane);return intensity_profile(f.values,f.grid,axis,at_m)
    def mtf(self,plane):
        if not self.record["planes"][plane].get("incoherent_psf"):
            raise DomainError("MTF requires an explicitly declared shift-invariant incoherent PSF")
        from .analysis import mtf
        f=self.intensity(plane)
        return mtf(f.values,f.grid)
    def phase_mask(self,plane):
        f=self.field(plane);threshold=self.record["planes"][plane].get("phase_threshold_amplitude",float(np.max(np.abs(f.values))*1e-12))
        a=np.abs(f.values)>threshold
        return np.frombuffer(a.tobytes(),dtype=a.dtype).reshape(a.shape)

def validate(project):
    try:
        p=Project.model_validate(project.model_dump(mode="json") if isinstance(project,Project) else project)
        from .rays import validate_geometry
        for e in p.experiments:
            if isinstance(e,RayScene):validate_geometry(e)
        return p
    except (ValidationError,DomainError) as e:raise SchemaError(str(e)) from e

def check_cancel(cancel):
    if cancel and cancel():raise Cancelled("cancelled")

def run(project,experiment_id=None,output_dir=None,cancel=None,progress=None):
    p=validate(project)
    if experiment_id is None:
        if len(p.experiments)!=1:raise SchemaError("select an experiment ID")
        e=p.experiments[0]
    else:
        matches=[e for e in p.experiments if e.id==experiment_id]
        if not matches:raise SchemaError("unknown experiment ID")
        e=matches[0]
    check_cancel(cancel)
    mats={m.id:m for m in p.materials};arrays={}
    if isinstance(e,RayScene):
        record=trace(e,mats,cancel,progress)
        record["metrics"]={k:ray_detector_metrics(v) for k,v in record["detectors"].items()}
        if record["ledger"]["unresolved"]>0:raise DomainError("incomplete trace: "+", ".join(record["warnings"]))
    elif isinstance(e,WaveScene):
        record,arrays=run_wave(e,mats,cancel,progress)
        metric_fn=intensity_metrics if record.get("representation")=="intensity_grid" else field_metrics
        record["metrics"]={name:metric_fn(a,Grid.model_validate(record["planes"][name]["grid"])) for name,a in arrays.items()}
        from .analysis import fringe_metrics
        if any(plane.kind=="double_slit" for plane in e.planes):
            for name,a in arrays.items():
                if record["planes"][name]["kind"]!="detector":continue
                g=Grid.model_validate(record["planes"][name]["grid"]);xx,yy=(intensity_profile if record.get("representation")=="intensity_grid" else profile)(a,g)
                extent=float(max(abs(xx.min()),abs(xx.max())))
                record["metrics"][name]["fringes"]=fringe_metrics(xx,yy,(-extent,extent))
    elif isinstance(e,ParaxialTrain):
        record=analyze(e);record.update({"valid":True,"warnings":[]})
    else:record=run_polarization(e,cancel)
    check_cancel(cancel)
    config={"experiment":e.model_dump(mode="json"),"materials":[m.model_dump(mode="json") for m in p.materials]}
    m={"schema_version":"1.0.0","run_id":str(uuid.uuid4()),"status":"COMPLETED","mode":e.mode,"experiment_id":e.id,
       "project_sha256":project_hash(p),"configuration":config,"configuration_sha256":digest(canonical(config)),
       "record":record,"record_sha256":digest(canonical(record)),"solver_valid":record["valid"],"environment":capabilities(),
       "backend":"aetheroptics CPU / scipy.fft single worker","seed":e.seed,"units":"SI"}
    if output_dir is not None:m=seal_run(output_dir,m,arrays,cancel)
    if progress:progress(1.)
    return Result(m,arrays)

def open_run(path):
    m,a=inspect_run(path);return Result(m,a)

def sweep(project,spec,output_dir,cancel=None,progress=None):
    from .sweeps import compile_schedule,metric_value
    from .errors import OpticalError
    s,eid,schedule=compile_schedule(project,spec)
    out=Path(output_dir);out.mkdir(parents=True,exist_ok=False)
    members=[]
    try:
        for i,(values,p2) in enumerate(schedule):
            check_cancel(cancel);dest=out/f"{i:04d}"
            row={"index":i,"value":values[0] if len(values)==1 else list(values),"parameters":[{"path":list(a.path),"value":v} for a,v in zip(s.axes,values)]}
            try:
                r=run(p2,eid,dest,cancel)
                row.update(status="COMPLETED",run=dest.name,configuration_sha256=r.manifest["configuration_sha256"])
                try:row["metric"]=metric_value(r.record,s.metric)
                except SchemaError as e:row.update(metric=None,metric_reason=str(e))
            except Cancelled:raise
            except OpticalError as e:row.update(status="FAILED",reason=str(e),code=e.code)
            members.append(row)
            if progress:progress((i+1)/len(schedule))
    finally:atomic_write(out/"index.json",canonical({"spec":s.model_dump(mode="json"),"members":members,"complete":len(members)==len(schedule)}))
    return members

def convergence(project,experiment_id,output_dir,cancel=None):
    p=validate(project);e=next((x for x in p.experiments if x.id==experiment_id),None)
    if not isinstance(e,WaveScene):raise DomainError("convergence requires scalar wave experiment")
    g=e.grid;out=Path(output_dir);out.mkdir(parents=True,exist_ok=False)
    records=[];reference=None
    for name,pitch in (("base",1.),("window",1.),("pitch",.5)):
        data=p.model_dump(mode="json");target=next(x for x in data["experiments"] if x["id"]==experiment_id)
        scale=1 if name=="base" else 2
        target["grid"].update(nx=g.nx*scale,ny=g.ny*scale,dx_m=g.dx_m*pitch,dy_m=g.dy_m*pitch)
        r=run(validate(data),experiment_id,out/name,cancel)
        final=list(r.arrays)[-1];f=r.intensity(final)
        comparison=None
        if reference is None:reference=f
        else:
            from scipy.interpolate import RegularGridInterpolator
            from .numeric import axes
            x,y=axes(reference.grid);xx,yy=axes(f.grid)
            ix=np.flatnonzero((x>=xx[0])&(x<=xx[-1]));iy=np.flatnonzero((y>=yy[0])&(y<=yy[-1]))
            if len(ix) and len(iy):
                X,Y=np.meshgrid(x[ix],y[iy])
                samples=RegularGridInterpolator((yy,xx),f.values,bounds_error=True)(np.stack((Y,X),axis=-1))
                original=reference.values[np.ix_(iy,ix)];denom=np.linalg.norm(samples)
                comparison={"relative_intensity_l2":float(np.linalg.norm(original-samples)/denom) if denom else None,
                            "overlap_fraction":float(original.size/reference.values.size),"comparison":"linear intensity sampling on overlapping physical coordinates"}
        records.append({"case":name,"metrics":r.record["metrics"],"valid":r.manifest["solver_valid"],"grid":f.grid.model_dump(),"comparison_to_base":comparison})
    atomic_write(out/"comparison.json",canonical(records))
    return records

def export(result,format,path,overwrite=False,plane=None):
    from .exporters import export_result
    return export_result(result,format,path,overwrite,plane)
