"""Versioned neutral exchange; no sibling package imports or live-compatibility claims."""
from pathlib import Path,PurePosixPath
import io,json,zipfile,math,csv,tempfile
import numpy as np
from .models import Grid
from .storage import canonical,digest,atomic_write
from .errors import ExportError
from .sdk import Field,Intensity,export

SCHEMA="aether.exchange/1.0"
MAX_BYTES=128*1024**2
def manifest(result,kind):
    m=result.manifest
    return {"schema":SCHEMA,"producer":{"name":"AetherOptics","version":"1.0.0rc1"},
            "kind":kind,"source_sha256":m["configuration_sha256"],"run_id":m["run_id"],
            "units":"SI","assumptions":{"mode":m["mode"],"solver_valid":m["solver_valid"],"warnings":m["record"]["warnings"]},
            "datasets":[]}

def pack(meta,files,path):
    entries={d["path"]:d for d in meta["datasets"]}
    if len(entries)!=len(meta["datasets"]) or set(entries)!=set(files):raise ExportError("dataset manifest mismatch")
    for name,value in files.items():
        entries[name]["sha256"]=digest(value);entries[name]["bytes"]=len(value)
    raw=canonical(meta)
    if sum(map(len,files.values()))+len(raw)>MAX_BYTES:raise ExportError("bundle size cap")
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w",compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json",raw)
        for name,value in sorted(files.items()):z.writestr(name,value)
    atomic_write(path,out.getvalue())
    return Path(path)

def safe_name(name):
    p=PurePosixPath(name)
    return bool(name) and not p.is_absolute() and ".." not in p.parts and "\\" not in name and ":" not in name and str(p)==name and not name.endswith("/")

def read_bundle(path):
    try:
        with zipfile.ZipFile(path) as z:
            infos=z.infolist();names=[i.filename for i in infos]
            if len(names)>32 or len(names)!=len(set(names)) or "manifest.json" not in names or any(not safe_name(n) for n in names) or sum(i.file_size for i in infos)>MAX_BYTES:
                raise ExportError("unsafe exchange bundle layout or size")
            if any((i.external_attr>>16)&0o170000==0o120000 for i in infos):raise ExportError("symlink exchange entry")
            m=json.loads(z.read("manifest.json"));canonical(m)
            if m.get("schema")!=SCHEMA or m.get("units")!="SI" or m.get("kind") not in ("complex_field","intensity_grid","sampled_curve","research_capsule"):
                raise ExportError("unsupported exchange schema")
            ds=m["datasets"];entries={d["path"]:d for d in ds}
            if len(entries)!=len(ds) or set(entries)!=set(names)-{"manifest.json"}:raise ExportError("dataset manifest mismatch")
            data={}
            for name,d in entries.items():
                value=z.read(name)
                if d.get("sha256")!=digest(value) or d.get("bytes")!=len(value):raise ExportError("exchange hash or length mismatch")
                data[name]=value
            return m,data
    except (OSError,ValueError,TypeError,KeyError,zipfile.BadZipFile) as e:
        if isinstance(e,ExportError):raise
        raise ExportError(str(e)) from e

def export_field(result,plane,path):
    f=result.field(plane);buf=io.BytesIO();np.save(buf,f.values,allow_pickle=False);raw=buf.getvalue()
    meta=manifest(result,"complex_field")
    meta["datasets"]=[{"path":"field.npy","dtype":"complex128","shape":[f.grid.ny,f.grid.nx],
          "axis_order":"yx","sampling":"centered_nodes","grid":f.grid.model_dump(),"axes_units":"m","frame":"transverse x,y",
          "wavelength_m":f.wavelength_m,"medium_index":f.medium_index,"normalization":f.normalization,
          "phase_convention":"exp(-i omega t)"}]
    return pack(meta,{"field.npy":raw},path)

def import_field(path):
    m,files=read_bundle(path)
    if m["kind"]!="complex_field" or set(files)!={"field.npy"}:raise ExportError("not a complex-field bundle")
    d=m["datasets"][0];raw=files["field.npy"]
    if d.get("axis_order")!="yx" or d.get("sampling")!="centered_nodes" or d.get("axes_units")!="m" or d.get("frame")!="transverse x,y" or d.get("phase_convention")!="exp(-i omega t)":
        raise ExportError("invalid optical axis or phase convention")
    g=Grid.model_validate(d["grid"]);b=io.BytesIO(raw)
    if np.lib.format.read_magic(b)!=(1,0):raise ExportError("unsupported array header")
    shape,fortran,dtype=np.lib.format.read_array_header_1_0(b)
    if shape!=(g.ny,g.nx) or d.get("shape")!=list(shape) or d.get("dtype")!="complex128" or dtype!=np.dtype("complex128") or math.prod(shape)*dtype.itemsize!=len(raw)-b.tell():
        raise ExportError("field shape/dtype mismatch")
    a=np.load(io.BytesIO(raw),allow_pickle=False)
    w,n=d["wavelength_m"],d["medium_index"]
    if not np.isfinite(a).all() or not all(isinstance(v,(float,int)) and math.isfinite(v) and v>0 for v in (w,n)) or d["normalization"] not in ("power_W","normalized"):raise ExportError("invalid optical metadata")
    a=np.frombuffer(a.tobytes(),dtype=a.dtype).reshape(a.shape)
    return Field(a,g,w,d["normalization"],n)

def export_series(result,plane,path,axis="x"):
    f=result.intensity(plane);x,y=result.profile(plane,axis)
    stream=io.StringIO();w=csv.writer(stream);w.writerow(["coordinate_m","intensity"]);w.writerows(zip(x,y))
    m=manifest(result,"sampled_curve")
    m["datasets"]=[{"path":"profile.csv","dtype":"float64","shape":[len(x),2],"axes_units":["m","W/m2" if f.normalization=="power_W" else "normalized"],"axis":axis,
        "sample_pitch_m":float(x[1]-x[0]),"normalization":f.normalization,"frame":"transverse x,y","wavelength_m":f.wavelength_m}]
    return pack(m,{"profile.csv":stream.getvalue().encode()},path)

def import_series(path):
    m,files=read_bundle(path)
    if m["kind"]!="sampled_curve" or set(files)!={"profile.csv"}:raise ExportError("not sampled curve")
    d=m["datasets"][0];reader=csv.reader(io.StringIO(files["profile.csv"].decode("utf-8")))
    if next(reader)!=["coordinate_m","intensity"]:raise ExportError("invalid profile header")
    a=np.array([[float(x) for x in row] for row in reader],dtype=float)
    if a.ndim!=2 or a.shape[1]!=2 or list(a.shape)!=d.get("shape") or not np.isfinite(a).all() or np.any(a[:,1]<0) or not np.all(np.diff(a[:,0])>0):
        raise ExportError("invalid sampled profile")
    if d.get("axis") not in ("x","y") or d.get("axes_units") not in (["m","W/m2"],["m","normalized"]) or not np.allclose(np.diff(a[:,0]),d["sample_pitch_m"],rtol=1e-12,atol=0.):
        raise ExportError("incompatible sampled profile units/pitch")
    return m,a

def export_capsule(result,path):
    m=manifest(result,"research_capsule");files={"run.json":canonical(result.manifest)}
    with tempfile.TemporaryDirectory() as tmp:
        for fmt in ("csv","svg","png"):
            p=Path(tmp)/("figure."+fmt);export(result,fmt,p);files[p.name]=p.read_bytes()
        if result.arrays:
            p=Path(tmp)/"fields.npz";export(result,"npz",p);files[p.name]=p.read_bytes()
    m["datasets"]=[{"path":name,"media_type":{"json":"application/json","csv":"text/csv","svg":"image/svg+xml","png":"image/png","npz":"application/zip"}[name.rsplit(".",1)[-1]],"provenance":"computed optical run"} for name in sorted(files)]
    return pack(m,files,path)

def export_intensity(result,plane,path):
    f=result.intensity(plane);buf=io.BytesIO();np.save(buf,f.values,allow_pickle=False)
    m=manifest(result,"intensity_grid")
    m["datasets"]=[{"path":"intensity.npy","dtype":"float64","shape":[f.grid.ny,f.grid.nx],
          "axis_order":"yx","sampling":"centered_nodes","grid":f.grid.model_dump(),"axes_units":"m","frame":"transverse x,y",
          "wavelength_m":f.wavelength_m,"medium_index":f.medium_index,"normalization":f.normalization,
          "value_units":"W/m2" if f.normalization=="power_W" else "normalized","phase_convention":None}]
    return pack(m,{"intensity.npy":buf.getvalue()},path)

def import_intensity(path):
    m,files=read_bundle(path)
    if m["kind"]!="intensity_grid" or set(files)!={"intensity.npy"}:raise ExportError("not an intensity-grid bundle")
    d=m["datasets"][0];raw=files["intensity.npy"]
    if d.get("axis_order")!="yx" or d.get("sampling")!="centered_nodes" or d.get("axes_units")!="m" or d.get("frame")!="transverse x,y" or d.get("phase_convention") is not None:
        raise ExportError("invalid intensity axis/frame or phase declaration")
    g=Grid.model_validate(d["grid"]);b=io.BytesIO(raw)
    if np.lib.format.read_magic(b)!=(1,0):raise ExportError("unsupported intensity header")
    shape,fortran,dtype=np.lib.format.read_array_header_1_0(b)
    if shape!=(g.ny,g.nx) or d.get("shape")!=list(shape) or d.get("dtype")!="float64" or dtype!=np.dtype("float64") or math.prod(shape)*dtype.itemsize!=len(raw)-b.tell():
        raise ExportError("intensity shape/dtype mismatch")
    a=np.load(io.BytesIO(raw),allow_pickle=False)
    w,n=d["wavelength_m"],d["medium_index"];norm=d["normalization"]
    if not np.isfinite(a).all() or np.any(a<0) or not all(type(v) in (float,int) and math.isfinite(v) and v>0 for v in (w,n)) or norm not in ("power_W","normalized") or d.get("value_units")!=("W/m2" if norm=="power_W" else "normalized"):
        raise ExportError("invalid intensity values or optical metadata")
    a=np.frombuffer(a.tobytes(),dtype=a.dtype).reshape(a.shape)
    return Intensity(a,g,w,norm,n)
