import argparse,json,sys
from pathlib import Path
from . import load_project,run,sweep,convergence,open_run,export,capabilities,validate
from .errors import OpticalError,SchemaError,CapabilityUnavailable
from .models import Project
from pydantic import ValidationError

def read_json(path):
    try:
        with open(path,"rb") as f:raw=f.read(4*1024**2+1)
        if len(raw)>4*1024**2:raise SchemaError("JSON exceeds size cap")
        from .storage import strict_json
        return strict_json(raw)
    except (OSError,ValueError) as e:raise SchemaError(str(e)) from e

def parser():
    p=argparse.ArgumentParser(prog="aetheroptics");s=p.add_subparsers(dest="command",required=True)
    q=s.add_parser("doctor");q.add_argument("--json",action="store_true")
    q=s.add_parser("schema");q.add_argument("--out")
    q=s.add_parser("validate");q.add_argument("project");q.add_argument("--json",action="store_true")
    q=s.add_parser("run");q.add_argument("project");q.add_argument("--experiment");q.add_argument("--out",required=True);q.add_argument("--json",action="store_true")
    q=s.add_parser("inspect");q.add_argument("run");q.add_argument("--json",action="store_true")
    q=s.add_parser("sweep");q.add_argument("project");q.add_argument("--spec",required=True);q.add_argument("--out",required=True)
    q=s.add_parser("convergence");q.add_argument("project");q.add_argument("--experiment",required=True);q.add_argument("--out",required=True)
    q=s.add_parser("export");q.add_argument("run");q.add_argument("--format",required=True);q.add_argument("--out",required=True);q.add_argument("--plane");q.add_argument("--overwrite",action="store_true")
    q=s.add_parser("render");q.add_argument("spec");q.add_argument("--out",required=True);q.add_argument("--overwrite",action="store_true")
    q=s.add_parser("exchange-export");q.add_argument("run");q.add_argument("--plane");q.add_argument("--kind",choices=["field","intensity","series","capsule"],default="field");q.add_argument("--out",required=True)
    q=s.add_parser("exchange-inspect");q.add_argument("bundle")
    q=s.add_parser("recover");q.add_argument("project")
    q=s.add_parser("pending-runs");q.add_argument("directory")
    q=s.add_parser("gui");q.add_argument("project",nargs="?")
    return p

def main(argv=None):
    a=parser().parse_args(argv)
    try:
        c=a.command
        if c=="doctor":out=capabilities(probe=True)
        elif c=="schema":
            out=Project.model_json_schema()
            if a.out:Path(a.out).write_text(json.dumps(out,indent=2),encoding="utf-8");return 0
        elif c=="validate":out={"valid":True,"project_id":load_project(a.project).project_id}
        elif c=="run":
            r=run(load_project(a.project),a.experiment,a.out);out={"status":r.manifest["status"],"solver_valid":r.manifest["solver_valid"],"warnings":r.record["warnings"],"run":a.out}
        elif c=="inspect":out=open_run(a.run).manifest
        elif c=="sweep":out=sweep(load_project(a.project),read_json(a.spec),a.out)
        elif c=="convergence":out=convergence(load_project(a.project),a.experiment,a.out)
        elif c=="export":out={"path":str(export(open_run(a.run),a.format,a.out,a.overwrite,a.plane))}
        elif c=="render":
            from .exporters import render_video
            spec=read_json(a.spec);root=Path(a.spec).parent
            project=load_project(root/spec["project"]);r=run(project,spec.get("experiment"));frames=None
            if "sweep" in spec:
                from .sweeps import timeline_frames
                schedule=dict(spec["sweep"])
                if spec.get("experiment"):schedule["experiment"]=spec["experiment"]
                frames=timeline_frames(project,schedule)
            out={"path":str(render_video(r,a.out,spec.get("seconds",10),spec.get("fps",30),spec.get("width",1920),spec.get("height",1080),a.overwrite,frames=frames))}
        elif c=="exchange-export":
            from .exchange import export_field,export_intensity,export_series,export_capsule
            result=open_run(a.run)
            if a.kind=="capsule":path=export_capsule(result,a.out)
            else:
                if not a.plane:raise SchemaError("--plane required for field or series")
                path={"field":export_field,"intensity":export_intensity,"series":export_series}[a.kind](result,a.plane,a.out)
            out={"path":str(path)}
        elif c=="exchange-inspect":
            from .exchange import read_bundle,import_field,import_intensity,import_series
            m,_=read_bundle(a.bundle)
            if m["kind"]=="complex_field":import_field(a.bundle)
            elif m["kind"]=="sampled_curve":import_series(a.bundle)
            elif m["kind"]=="intensity_grid":import_intensity(a.bundle)
            out=m
        elif c=="recover":
            from .storage import recover_project
            out={"recovered":recover_project(a.project).project_id}
        elif c=="pending-runs":
            from .storage import pending_runs
            out={"incomplete":[str(p) for p in pending_runs(a.directory)]}
        elif c=="gui":
            if not capabilities()["gui"]:raise CapabilityUnavailable("install aetheroptics[gui]")
            from .gui import launch
            return launch(a.project)
        print(json.dumps(out,ensure_ascii=False,allow_nan=False,indent=2));return 0
    except OpticalError as e:
        print(json.dumps({"error":e.code,"message":str(e),"path":e.path},ensure_ascii=False),file=sys.stderr);return e.exit_code
    except (ValidationError,KeyError,TypeError,IndexError,ValueError) as e:print(str(e),file=sys.stderr);return 2
    except OSError as e:print(str(e),file=sys.stderr);return 4
    except KeyboardInterrupt:return 130
