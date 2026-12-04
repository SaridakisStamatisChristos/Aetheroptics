"""Bounded deterministic parameter schedules shared by CLI, SDK and timeline."""
from __future__ import annotations
from itertools import product
import copy,math
from typing import Annotated,Literal
import numpy as np
from pydantic import Field,StrictInt,StrictStr,model_validator,ValidationError
from .models import Model,FiniteFloat,ID
from .errors import SchemaError,ResourceLimitError,Cancelled

PathPart=StrictStr|StrictInt
ParameterPath=Annotated[tuple[PathPart,...],Field(min_length=1,max_length=8)]

class SweepAxis(Model):
    path: ParameterPath
    values: Annotated[tuple[FiniteFloat,...],Field(max_length=128)]=()
    spacing: Literal["linear","log"]="linear"
    start: FiniteFloat|None=None
    stop: FiniteFloat|None=None
    count: Annotated[int,Field(ge=2,le=128,strict=True)]|None=None
    @model_validator(mode="after")
    def check(self):
        if self.values:
            if any(x is not None for x in (self.start,self.stop,self.count)):raise ValueError("specify values or spacing, not both")
        elif self.start is None or self.stop is None or self.count is None:
            raise ValueError("spacing requires start, stop and count")
        elif self.spacing=="log" and min(self.start,self.stop)<=0:
            raise ValueError("log spacing requires positive endpoints")
        return self
    def samples(self):
        if self.values:return self.values
        fn=np.geomspace if self.spacing=="log" else np.linspace
        return tuple(float(x) for x in fn(self.start,self.stop,self.count))

class SweepSpec(Model):
    experiment: ID|None=None
    axes: Annotated[tuple[SweepAxis,...],Field(min_length=1,max_length=4)]
    metric: ParameterPath|None=None
    @model_validator(mode="after")
    def check(self):
        paths=[a.path for a in self.axes]
        if len(set(paths))!=len(paths):raise ValueError("duplicate sweep axis")
        if math.prod(len(a.samples()) for a in self.axes)>128:raise ValueError("sweep exceeds 128 jobs")
        return self

def parse(spec):
    if not isinstance(spec,dict):raise SchemaError("sweep must be an object")
    raw=copy.deepcopy(spec)
    if "axes" not in raw:
        axis={k:raw.pop(k) for k in ("path","values","spacing","start","stop","count") if k in raw}
        raw["axes"]=[axis]
    try:return SweepSpec.model_validate(raw)
    except ValidationError as e:raise SchemaError(str(e)) from e

def _get(obj,key):
    if type(key) is int and isinstance(obj,list) and 0<=key<len(obj):return obj[key]
    if type(key) is str and isinstance(obj,dict) and key in obj:return obj[key]
    raise SchemaError("invalid typed parameter path")

def set_parameter(data,path,value):
    if path[0] in ("id","mode","seed"):raise SchemaError("not a scientific parameter")
    obj=data
    for part in path[:-1]:obj=_get(obj,part)
    key=path[-1];old=_get(obj,key)
    if type(old) not in (int,float):raise SchemaError("target must be numeric")
    if type(old) is int:
        if not float(value).is_integer():raise SchemaError("integer parameter requires integer sample")
        value=int(value)
    obj[key]=value

def compile_schedule(project,spec):
    from .sdk import validate
    p=validate(project);s=parse(spec)
    eid=s.experiment or p.experiments[0].id
    ids=[e.id for e in p.experiments]
    if eid not in ids:raise SchemaError("unknown sweep experiment")
    result=[]
    for values in product(*(a.samples() for a in s.axes)):
        raw=p.model_dump(mode="json");target=raw["experiments"][ids.index(eid)]
        for axis,v in zip(s.axes,values):set_parameter(target,axis.path,v)
        result.append((values,validate(raw)))
    return s,eid,result

def metric_value(record,path):
    if not path:return record.get("metrics",record)
    obj=record if path[0] in record else record.get("metrics",record)
    for k in path:obj=_get(obj,k)
    return obj

def timeline_frames(project,spec,cancel=None,progress=None):
    """Keyframes are computed samples, never interpolated fields."""
    from .sdk import run
    s,eid,schedule=compile_schedule(project,spec)
    frames=[];cache={};size=0
    from .storage import project_hash
    for i,(_,p) in enumerate(schedule):
        if cancel and cancel():raise Cancelled("timeline cancelled")
        key=project_hash(p)
        if key not in cache:
            result=run(p,eid,cancel=cancel)
            size+=sum(a.nbytes for a in result.arrays.values())
            if size>256*1024**2:raise ResourceLimitError("timeline retained field cap; reduce grid or keyframes")
            cache[key]=result
        frames.append(cache[key])
        if progress:progress((i+1)/len(schedule))
    return frames
