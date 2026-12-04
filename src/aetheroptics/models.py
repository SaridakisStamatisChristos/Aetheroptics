from __future__ import annotations
from typing import Annotated, Literal, Union
import math
from pydantic import BaseModel, ConfigDict, Field, model_validator, FiniteFloat, BeforeValidator
from .errors import DomainError

def numeric_input(v):
    if type(v) not in (int,float):
        raise ValueError("scientific quantities require JSON numbers")
    return v

FiniteFloat = Annotated[FiniteFloat, BeforeValidator(numeric_input)]
Pos = Annotated[FiniteFloat, Field(gt=0)]
Nonneg = Annotated[FiniteFloat, Field(ge=0)]
Fraction = Annotated[FiniteFloat, Field(ge=0, le=1)]
ID = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$")]
Vec = tuple[FiniteFloat, FiniteFloat]

class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

class Constant(Model):
    kind: Literal["constant"] = "constant"
    id: ID
    n: Pos
    provenance: str = "ideal constant index"

class Sellmeier(Model):
    kind: Literal["sellmeier"] = "sellmeier"
    id: ID
    B: Annotated[tuple[FiniteFloat, ...],Field(min_length=1,max_length=64)]
    C_um2: Annotated[tuple[FiniteFloat, ...],Field(min_length=1,max_length=64)]
    range_m: tuple[Pos, Pos]
    provenance: Annotated[str, Field(min_length=1)]
    @model_validator(mode="after")
    def check(self):
        if not self.B or len(self.B) != len(self.C_um2) or self.range_m[0] >= self.range_m[1]:
            raise ValueError("invalid coefficient table or validity interval")
        return self

class Table(Model):
    kind: Literal["table"] = "table"
    id: ID
    wavelengths_m: tuple[Pos, ...]
    indices: tuple[Pos, ...]
    provenance: Annotated[str, Field(min_length=1)]
    @model_validator(mode="after")
    def check(self):
        if len(self.indices) != len(self.wavelengths_m) or len(self.indices) < 2 or any(a >= b for a,b in zip(self.wavelengths_m,self.wavelengths_m[1:])):
            raise ValueError("material table must have strictly increasing wavelengths")
        return self

Material = Annotated[Union[Constant,Sellmeier,Table], Field(discriminator="kind")]

def index(material: Material, wavelength_m: float) -> float:
    if not math.isfinite(wavelength_m) or wavelength_m <= 0:
        raise DomainError("vacuum wavelength must be positive")
    if isinstance(material,Constant):
        return material.n
    if isinstance(material,Table):
        import numpy as np
        if not material.wavelengths_m[0] <= wavelength_m <= material.wavelengths_m[-1]:
            raise DomainError("outside material wavelength range")
        return float(np.interp(wavelength_m,material.wavelengths_m,material.indices))
    if not material.range_m[0] <= wavelength_m <= material.range_m[1]:
        raise DomainError("outside Sellmeier wavelength range")
    x = (wavelength_m*1e6)*(wavelength_m*1e6)
    if not math.isfinite(x): raise DomainError("Sellmeier wavelength exceeds numeric range")
    terms=[]
    for b,c in zip(material.B,material.C_um2):
        if abs(x-c) <= 1e-14*max(x,abs(c),1e-30):
            raise DomainError("Sellmeier pole")
        terms.append(b*x/(x-c))
    n2=1+math.fsum(terms)
    if n2 <= 0 or not math.isfinite(n2):
        raise DomainError("invalid Sellmeier index")
    return math.sqrt(n2)

def unique(items):
    ids=[v.id for v in items]
    if len(set(ids))!=len(ids):
        raise ValueError("duplicate IDs")

class Grid(Model):
    nx: Annotated[int, Field(ge=2,le=2048,strict=True)] = 512
    ny: Annotated[int, Field(ge=2,le=2048,strict=True)] = 512
    dx_m: Pos
    dy_m: Pos
    x0_m: Literal[0.0] = 0.0
    y0_m: Literal[0.0] = 0.0
    @model_validator(mode="after")
    def check(self):
        if min(self.nx*self.dx_m,self.ny*self.dy_m,self.dx_m*self.dy_m)<=0 or not all(math.isfinite(v) and v>0 for v in (self.nx*self.dx_m,self.ny*self.dy_m,self.dx_m*self.dy_m,1/(self.nx*self.dx_m),1/(self.ny*self.dy_m))):
            raise ValueError("grid extent or quadrature outside numeric range")
        if self.nx%2 or self.ny%2:
            raise ValueError("only even grid sizes supported")
        return self

class RaySource(Model):
    id: ID
    kind: Literal["single","point_fan","collimated_line"]="single"
    p: Vec
    angle_rad: FiniteFloat=0.
    spread_rad: Nonneg=0.
    width_m: Nonneg=0.
    count: Annotated[int,Field(ge=1,le=4096,strict=True)]=1
    wavelength_m: Pos=550e-9
    power_W: Nonneg=1.
    medium_id: ID="vacuum"
    polarization: Literal["unpolarized","s","p"]="unpolarized"
    @model_validator(mode="after")
    def check(self):
        if self.kind=="single" and self.count!=1:
            raise ValueError("single ray count must be one")
        if self.spread_rad>2*math.pi:
            raise ValueError("fan spread exceeds full circle")
        return self

class Segment(Model):
    kind: Literal["mirror","interface","lens","stop","detector"]
    id: ID
    a: Vec
    b: Vec
    reflectivity: Fraction=1.
    front: ID="vacuum"
    back: ID="vacuum"
    focal_m: FiniteFloat=.1
    behavior: Literal["absorb","observe"]="absorb"
    bins: Annotated[int,Field(ge=1,le=4096,strict=True)]=64
    @model_validator(mode="after")
    def check(self):
        if math.dist(self.a,self.b)<=1e-12:
            raise ValueError("degenerate segment")
        if self.kind=="lens" and self.focal_m==0:
            raise ValueError("zero lens focal length")
        return self

class Circle(Model):
    kind: Literal["circle"]="circle"
    id: ID
    center: Vec
    radius_m: Pos
    inside: ID
    outside: ID="vacuum"

class Prism(Model):
    kind: Literal["prism"]="prism"
    id: ID
    vertices: Annotated[tuple[Vec,...],Field(min_length=3,max_length=64)]
    inside: ID
    outside: ID="vacuum"
    @model_validator(mode="after")
    def check(self):
        v=self.vertices
        # Every non-edge vertex must lie strictly on the same side of each directed edge.
        sign=None
        for i,a in enumerate(v):
            b=v[(i+1)%len(v)]
            for j,c in enumerate(v):
                if j in (i,(i+1)%len(v)):
                    continue
                q=(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
                if abs(q)<=1e-24:
                    raise ValueError("degenerate prism")
                if sign is None:
                    sign=q>0
                elif (q>0)!=sign:
                    raise ValueError("prism must be simple and strictly convex")
        return self

Element=Annotated[Union[Segment,Circle,Prism],Field(discriminator="kind")]

class RayScene(Model):
    id: ID
    mode: Literal["ray"]="ray"
    bounds_m: tuple[FiniteFloat,FiniteFloat,FiniteFloat,FiniteFloat]
    sources: Annotated[tuple[RaySource,...],Field(min_length=1,max_length=64)]
    elements: Annotated[tuple[Element,...],Field(max_length=256)]=()
    max_depth: Annotated[int,Field(ge=1,le=128,strict=True)]=32
    max_segments: Annotated[int,Field(ge=1,le=200000,strict=True)]=200000
    min_power_W: Nonneg=1e-10
    seed: int=42
    @model_validator(mode="after")
    def check(self):
        z0,z1,x0,x1=self.bounds_m
        if not z0<z1 or not x0<x1 or not math.isfinite(z1-z0) or not math.isfinite(x1-x0):
            raise ValueError("invalid bounds")
        unique((*self.sources,*self.elements))
        if sum(s.count for s in self.sources)>4096:
            raise ValueError("too many primary rays")
        for s in self.sources:
            if not (z0<s.p[0]<z1 and x0<s.p[1]<x1):
                raise ValueError("source outside open bounds")
        return self

class ParaxialStep(Model):
    kind: Literal["space","lens","surface","interface"]
    distance_m: Nonneg=0.
    n: Pos=1.
    n2: Pos=1.
    focal_m: FiniteFloat=.1
    radius_m: FiniteFloat=.1
    @model_validator(mode="after")
    def check(self):
        if (self.kind=="lens" and not self.focal_m) or (self.kind=="surface" and not self.radius_m):
            raise ValueError("zero focal length or radius")
        return self

class ParaxialTrain(Model):
    id: ID
    mode: Literal["paraxial"]="paraxial"
    steps: Annotated[tuple[ParaxialStep,...],Field(min_length=1,max_length=512)]
    n_out: Pos=1.
    seed: int=42

class WaveSource(Model):
    kind: Literal["plane","gaussian"]="plane"
    wavelength_m: Pos=550e-9
    medium_id: ID="vacuum"
    normalization: Literal["power_W","normalized"]="power_W"
    power_W: Nonneg=1.
    tilt_rad: Vec=(0.,0.)
    waist_m: Pos=.00025

class CoherentSource(Model):
    id: ID
    source: WaveSource
    phase_rad: FiniteFloat=0.
    coherence_group: ID="group"
    weight: Nonneg=1.

class Propagation(Model):
    method: Literal["asm","fresnel","fraunhofer","focal_plane"]="asm"
    padding_factor: Literal[1,2,4]=1
    evanescent_policy: Literal["decay","discard"]="decay"
    sampling_policy: Literal["warn","strict"]="warn"

class Plane(Model):
    id: ID
    kind: Literal["detector","slit","double_slit","circle","annulus","rectangle","amplitude_grating","phase_grating","lens"]
    z_m: Nonneg
    incoming: Propagation|None=None
    incoherent_psf: bool=False
    width_m: Pos=.0001
    height_m: Pos=.001
    separation_m: Pos=.0005
    radius_m: Pos=.00025
    inner_radius_m: Nonneg=.0001
    period_m: Pos=.0001
    phase_rad: FiniteFloat=math.pi
    focal_m: FiniteFloat=.1
    @model_validator(mode="after")
    def check(self):
        if self.incoherent_psf and self.kind!="detector":raise ValueError("PSF declaration requires a detector plane")
        if self.kind=="annulus" and self.inner_radius_m>=self.radius_m:
            raise ValueError("invalid annulus")
        if self.kind=="double_slit" and self.separation_m<self.width_m:
            raise ValueError("overlapping slits")
        if self.kind=="lens" and self.focal_m==0:
            raise ValueError("zero focal length")
        return self

class WaveScene(Model):
    id: ID
    mode: Literal["scalar_wave"]="scalar_wave"
    source: WaveSource
    components: Annotated[tuple[CoherentSource,...],Field(max_length=8)]=()
    composition: Literal["coherent","incoherent"]="coherent"
    grid: Grid
    memory_budget_mib: Annotated[int, Field(ge=64,le=1024,strict=True)]=512
    planes: Annotated[tuple[Plane,...],Field(min_length=1,max_length=32)]
    propagation: Propagation=Propagation()
    seed: int=42
    @model_validator(mode="after")
    def check(self):
        unique(self.planes);unique(self.components)
        for c in self.components:
            if c.source.medium_id!=self.source.medium_id or c.source.normalization!=self.source.normalization:
                raise ValueError("composition requires common medium and normalization")
            if c.source.wavelength_m!=self.source.wavelength_m:
                raise ValueError("initial plane stack requires one wavelength; broadband is reserved for later campaigns")
        if self.composition=="coherent" and any(c.coherence_group!="group" for c in self.components):
            raise ValueError("coherent composition requires the same coherence group")
        if self.composition=="incoherent" and any(c.phase_rad!=0 for c in self.components):
            raise ValueError("relative phase is not defined between incoherent sources")
        if any(a.z_m>b.z_m for a,b in zip(self.planes,self.planes[1:])):
            raise ValueError("planes must be ordered in z")
        last=0.
        padding=1
        terminal_padding=1
        for i,p in enumerate(self.planes):
            policy=p.incoming or self.propagation
            if p.z_m>last:
                padding=max(padding,policy.padding_factor)
                if policy.method in ("fraunhofer","focal_plane"):
                    if i!=len(self.planes)-1 or p.kind!="detector":
                        raise ValueError("far-field propagation must terminate at detector")
                    terminal_padding=policy.padding_factor
            elif p.incoming is not None and policy.method in ("fraunhofer","focal_plane"):
                raise ValueError("far-field propagation requires positive distance")
            last=p.z_m
        n=self.grid.nx*padding
        m=self.grid.ny*padding
        retained=self.grid.nx*self.grid.ny*(len(self.planes)-1+terminal_padding**2)
        if max(n,m)>2048 or 112*n*m+32*retained+32*self.grid.nx*self.grid.ny*len(self.components)>self.memory_budget_mib*1024**2:
            raise ValueError("estimated working set exceeds resource limit; reduce grid/padding/planes or explicitly raise memory_budget_mib (maximum 1024)")
        return self

class JonesElement(Model):
    id: ID
    kind: Literal["polarizer","retarder","quarter_wave","half_wave"]
    angle_rad: FiniteFloat=0.
    retardance_rad: FiniteFloat=0.

class JonesMode(Model):
    id: ID
    vector: tuple[Vec,Vec]
    weight: Nonneg=1.

class PolarizationScene(Model):
    id: ID
    mode: Literal["polarization"]="polarization"
    input: tuple[Vec,Vec]=((1.,0.),(0.,0.))
    unpolarized: bool=False
    ensemble: Annotated[tuple[JonesMode,...],Field(max_length=32)]=()
    elements: Annotated[tuple[JonesElement,...],Field(max_length=512)]=()
    seed: int=42
    @model_validator(mode="after")
    def check(self):
        unique(self.elements);unique(self.ensemble)
        if self.unpolarized and self.ensemble:
            raise ValueError("choose unpolarized input or explicit ensemble")
        return self

Experiment=Annotated[Union[RayScene,ParaxialTrain,WaveScene,PolarizationScene],Field(discriminator="mode")]

class Project(Model):
    schema_version: Literal["1.0.0"]="1.0.0"
    project_id: ID
    title: Annotated[str,Field(min_length=1,max_length=200)]
    units: Literal["SI"]="SI"
    experiments: Annotated[tuple[Experiment,...],Field(min_length=1,max_length=64)]
    materials: Annotated[tuple[Material,...],Field(min_length=1,max_length=256)]=(Constant(id="vacuum",n=1.),)
    view: dict[str,Literal["light","dark","linear","log","phase"]]={}
    @model_validator(mode="after")
    def check(self):
        unique(self.experiments);unique(self.materials)
        materials={m.id:m for m in self.materials}
        for e in self.experiments:
            if isinstance(e,WaveScene):
                if e.source.medium_id not in materials: raise ValueError("missing wave medium")
                index(materials[e.source.medium_id],e.source.wavelength_m)
            if isinstance(e,RayScene):
                refs={s.medium_id for s in e.sources}
                for obj in e.elements:
                    if isinstance(obj,Segment):
                        refs.update((obj.front,obj.back))
                    else:
                        refs.update((obj.inside,obj.outside))
                if not refs<=materials.keys(): raise ValueError("missing ray medium")
                for s in e.sources:
                    for m in refs: index(materials[m],s.wavelength_m)
        return self

ProjectSpec=Project
