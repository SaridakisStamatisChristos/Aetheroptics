"""Neutral typed field bundle; not a claim of live sibling compatibility."""
from pathlib import Path
import io,json,zipfile,math
import numpy as np
from .models import Grid
from .storage import canonical,digest,atomic_write
from .errors import ExportError
from .sdk import Field

def export_field(result,plane,path):
    f=result.field(plane);b=io.BytesIO();np.save(b,f.values,allow_pickle=False);raw=b.getvalue()
    meta={"schema_version":"1.0.0","kind":"complex_field","units":"SI","axis_order":"yx","sampling":"centered_nodes",
          "grid":f.grid.model_dump(),"wavelength_m":f.wavelength_m,"normalization":f.normalization,
          "phase_convention":"exp(-i omega t)","sha256":digest(raw),"source_sha256":result.manifest["configuration_sha256"]}
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w",compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json",canonical(meta));z.writestr("field.npy",raw)
    atomic_write(path,out.getvalue())
    return Path(path)

def import_field(path):
    with zipfile.ZipFile(path) as z:
        infos=z.infolist()
        if len(infos)!=2 or {i.filename for i in infos}!={"manifest.json","field.npy"} or sum(i.file_size for i in infos)>80*1024**2:raise ExportError("invalid bundle layout or size")
        m=json.loads(z.read("manifest.json"));raw=z.read("field.npy")
    if m.get("schema_version")!="1.0.0" or m.get("kind")!="complex_field" or m.get("units")!="SI" or m.get("axis_order")!="yx" or m.get("sampling")!="centered_nodes" or m.get("phase_convention")!="exp(-i omega t)" or m.get("sha256")!=digest(raw):
        raise ExportError("invalid field manifest or hash")
    g=Grid.model_validate(m["grid"]);b=io.BytesIO(raw)
    if np.lib.format.read_magic(b)!=(1,0):raise ExportError("unsupported array header")
    shape,fortran,dtype=np.lib.format.read_array_header_1_0(b)
    if shape!=(g.ny,g.nx) or dtype!=np.dtype("complex128") or math.prod(shape)*dtype.itemsize!=len(raw)-b.tell():raise ExportError("field shape/dtype mismatch")
    a=np.load(io.BytesIO(raw),allow_pickle=False)
    w=m["wavelength_m"]
    if not np.isfinite(a).all() or not isinstance(w,(float,int)) or not math.isfinite(w) or w<=0 or m["normalization"] not in ("power_W","normalized"):raise ExportError("invalid optical metadata")
    a=np.frombuffer(a.tobytes(),dtype=a.dtype).reshape(a.shape)
    return Field(a,g,w,m["normalization"])
