import hashlib, json, os, tempfile, shutil
from pathlib import Path
from .models import Project
from .errors import SchemaError, ExportError, Cancelled, ResourceLimitError
from pydantic import ValidationError

MAX_PROJECT_BYTES=4*1024**2

def canonical(obj):
    return json.dumps(obj,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode("utf-8")

def digest(data):
    return hashlib.sha256(data).hexdigest()

def file_digest(path):
    h=hashlib.sha256()
    with open(path,"rb") as f:
        for chunk in iter(lambda:f.read(1024**2),b""): h.update(chunk)
    return h.hexdigest()

def project_hash(p):
    return digest(canonical(p.model_dump(mode="json",exclude={"view"})))

def load_project(path):
    try:
        with open(path,"rb") as f: data=f.read(MAX_PROJECT_BYTES+1)
        if len(data)>MAX_PROJECT_BYTES: raise SchemaError("project exceeds file size cap")
        project=Project.model_validate_json(data)
        from .models import RayScene
        from .rays import validate_geometry
        for e in project.experiments:
            if isinstance(e,RayScene):validate_geometry(e)
        return project
    except (OSError,ValidationError,ValueError) as e:
        raise SchemaError(str(e)) from e

def atomic_write(path,data,overwrite=False):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".aopt-",dir=p.parent)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(data);f.flush();os.fsync(f.fileno())
        if overwrite:
            os.replace(tmp,p)
        else:
            os.link(tmp,p)
            os.unlink(tmp)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def save_project(p,path):
    # Revalidate before replacement.
    from .sdk import validate
    checked=validate(p)
    p=Path(path)
    if p.exists():
        # Preserve the last valid revision, never replace the backup with malformed data.
        with p.open("rb") as f:old=f.read(MAX_PROJECT_BYTES+1)
        if len(old)>MAX_PROJECT_BYTES:raise SchemaError("existing project exceeds size limit")
        try:Project.model_validate_json(old)
        except ValidationError:raise SchemaError("existing project invalid; recover or save to a new path")
        atomic_write(str(p)+".bak",old,overwrite=True)
    atomic_write(p,canonical(checked.model_dump(mode="json")),overwrite=True)

def seal_run(path,manifest,arrays,cancel=None):
    import numpy as np
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    if p.exists(): raise ExportError("run destination exists")
    staging=Path(tempfile.mkdtemp(prefix=".aopt-run-",dir=p.parent))
    try:
        records={}
        for name,value in arrays.items():
            if cancel and cancel(): raise Cancelled("run cancelled")
            if not name.replace("_","").replace("-","").isalnum(): raise ExportError("invalid array ID")
            a=np.asarray(value)
            if a.dtype.kind not in "fcbiu" or not np.isfinite(a).all(): raise ExportError("invalid array")
            f=staging/(name+".npy")
            with f.open("wb") as out: np.save(out,a,allow_pickle=False);out.flush();os.fsync(out.fileno())
            records[f.name]={"sha256":file_digest(f),"shape":list(a.shape),"dtype":str(a.dtype)}
        manifest={**manifest,"files":records}
        raw=canonical(manifest)
        atomic_write(staging/"manifest.sha256",digest(raw).encode("ascii"))
        atomic_write(staging/"manifest.json",raw)
        if cancel and cancel(): raise Cancelled("run cancelled")
        if p.exists(): raise ExportError("run destination exists")
        # Destination is required absent; rename is atomic within filesystem.
        os.rename(staging,p)
    except BaseException:
        shutil.rmtree(staging,ignore_errors=True)
        raise
    return manifest

def inspect_run(path,load_arrays=True):
    import numpy as np
    p=Path(path)
    try:
        with (p/"manifest.json").open("rb") as f: raw=f.read(64*1024**2+1)
        if len(raw)>64*1024**2: raise ExportError("manifest exceeds cap")
        if (p/"manifest.json").is_symlink() or (p/"manifest.sha256").is_symlink():raise ExportError("unsafe manifest link")
        with (p/"manifest.sha256").open("rb") as f: checksum=f.read(65)
        if checksum!=digest(raw).encode("ascii"):
            raise ExportError("run manifest hash mismatch")
        m=json.loads(raw)
        canonical(m)
        if m["schema_version"]!="1.0.0" or m["status"]!="COMPLETED": raise ExportError("not a completed supported run")
        if m.get("configuration_sha256")!=digest(canonical(m["configuration"])): raise ExportError("configuration hash mismatch")
        if m.get("record_sha256")!=digest(canonical(m["record"])): raise ExportError("record hash mismatch")
        arrays={};total=0
        if len(m["files"])>64:raise ExportError("too many result arrays")
        for name,entry in m["files"].items():
            f=p/name
            if Path(name).name!=name or not name.endswith(".npy") or not name[:-4].replace("_","").replace("-","").isalnum() or f.is_symlink(): raise ExportError("unsafe array path")
            total+=f.stat().st_size
            if total>512*1024**2: raise ResourceLimitError("array limit")
            if file_digest(f)!=entry["sha256"]: raise ExportError("array hash mismatch")
            if load_arrays:
                with f.open("rb") as stream:
                    version=np.lib.format.read_magic(stream)
                    if version==(1,0): shape,fortran,dtype=np.lib.format.read_array_header_1_0(stream)
                    elif version==(2,0): shape,fortran,dtype=np.lib.format.read_array_header_2_0(stream)
                    else: raise ExportError("unsupported array header")
                    import math
                    if dtype.kind not in "fcbiu" or math.prod(shape)*dtype.itemsize>512*1024**2 or math.prod(shape)*dtype.itemsize!=f.stat().st_size-stream.tell():
                        raise ExportError("unsafe array header")
                a=np.load(f,allow_pickle=False)
                if list(a.shape)!=entry["shape"] or str(a.dtype)!=entry["dtype"] or not np.isfinite(a).all(): raise ExportError("array metadata mismatch")
                a.flags.writeable=False
                arrays[name[:-4]]=a
        return m,arrays
    except (OSError,KeyError,ValueError,TypeError) as e:
        if isinstance(e,(ExportError,ResourceLimitError)): raise
        raise ExportError(str(e)) from e

def pending_runs(parent):
    """Report only incomplete owned staging directories, without deleting anything."""
    return tuple(p for p in sorted(Path(parent).glob(".aopt-run-*")) if p.is_dir() and not p.is_symlink())

def recover_project(path):
    p=Path(path);backup=Path(str(p)+".bak")
    project=load_project(backup)
    atomic_write(p,canonical(project.model_dump(mode="json")),overwrite=True)
    return project
