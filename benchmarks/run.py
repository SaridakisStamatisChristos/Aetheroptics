"""Predeclared CPU workload suite. Measurements are observations, not speedup claims."""
from __future__ import annotations
import argparse,json,math,os,platform,statistics,subprocess,sys,tempfile,time
from pathlib import Path
import numpy as np
from aetheroptics import validate,run,load_project
from aetheroptics.models import Grid
from aetheroptics.numeric import axes,power
from aetheroptics.wave import propagate
from aetheroptics.errors import ResourceLimitError,SchemaError
from aetheroptics.storage import canonical
from aetheroptics.capabilities import capabilities
ROOT=Path(__file__).resolve().parents[1]

def rss():
    if os.name!="nt":
        import resource
        x=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return int(x if sys.platform=="darwin" else x*1024)
    import ctypes
    from ctypes import wintypes
    class Counters(ctypes.Structure):
        _fields_=[("cb",wintypes.DWORD),("PageFaultCount",wintypes.DWORD)]+[(k,ctypes.c_size_t) for k in ("PeakWorkingSetSize","WorkingSetSize","QuotaPeakPagedPoolUsage","QuotaPagedPoolUsage","QuotaPeakNonPagedPoolUsage","QuotaNonPagedPoolUsage","PagefileUsage","PeakPagefileUsage")]
    c=Counters();c.cb=ctypes.sizeof(c)
    process=ctypes.windll.kernel32.GetCurrentProcess()
    if ctypes.windll.psapi.GetProcessMemoryInfo(process,ctypes.byref(c),c.cb):return int(c.PeakWorkingSetSize)
    return None

def measure(name,fn,settings,warmups=3,repetitions=10):
    for _ in range(warmups):fn()
    rows=[]
    for i in range(repetitions):
        start=time.perf_counter();metrics=fn();elapsed=time.perf_counter()-start
        rows.append({"index":i,"wall_s":elapsed,"process_peak_rss_bytes":rss(),"metrics":metrics})
    times=[x["wall_s"] for x in rows]
    return {"id":name,"status":"MEASURED","settings":settings,"warmups":warmups,"repetitions":repetitions,
            "median_s":statistics.median(times),"max_s":max(times),"raw":rows}

def bench_ray(n,surfaces):
    # Fixed workload: finite mirrors outside the illuminated strip and an absorbing screen.
    # All candidates are considered; no ray is discarded to improve timing.
    objects=[{"id":f"m{i}","kind":"mirror","a":[-.1+.5*i/(surfaces-1),.065],"b":[-.1+.5*i/(surfaces-1),.08]} for i in range(surfaces-1)]
    objects.append({"id":"screen","kind":"detector","a":[.45,-.04],"b":[.45,.04]})
    p=validate({"project_id":"bench","title":"Finite-surface workload","experiments":[{"mode":"ray","id":"r","bounds_m":[-.2,.5,-.1,.1],
        "sources":[{"id":"s","kind":"collimated_line","p":[-.15,0.],"width_m":.04,"count":n}],"elements":objects,
        "max_depth":16,"min_power_W":1e-10}]})
    def f():
        result=run(p).record;l=result["ledger"]
        if l["unresolved"] or abs(l["residual_W"])>1e-10:raise RuntimeError("invalid ray workload")
        return {"segments":len(result["segments"]),"detected_W":l["terminal_detectors"],"pruned_W":l["pruned"],"residual_W":l["residual_W"]}
    return f

def wave_project(n=512,padding=1,planes=2,memory_budget_mib=512):
    return {"project_id":"wavebench","title":"Gaussian propagation workload","experiments":[{"mode":"scalar_wave","id":"w",
        "source":{"kind":"gaussian","waist_m":.0002,"wavelength_m":550e-9},"memory_budget_mib":memory_budget_mib,"grid":{"nx":n,"ny":n,"dx_m":5e-6,"dy_m":5e-6},
        "planes":[{"id":f"p{i}","kind":"detector","z_m":i*.03} for i in range(planes)],"propagation":{"method":"asm","padding_factor":padding}}]}

def bench_wave():
    g=Grid(nx=512,ny=512,dx_m=5e-6,dy_m=5e-6);x,y=axes(g)
    u=np.exp(-(x[None,:]**2+y[:,None]**2)/(.0002**2)).astype(complex);p=power(u,g)
    def f():
        v,h,d=propagate(u,g,550e-9,1.,.03,"asm")
        residual=abs(power(v,h)-p)/p
        if residual>1e-10:raise RuntimeError("periodic ASM norm contract")
        return {"relative_norm_residual":residual,"warnings":d["warnings"],"array_bytes":v.nbytes}
    return f

def bench_sweep():
    from aetheroptics import sweep
    p=validate(wave_project())
    def f():
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/"sweep"
            rows=sweep(p,{"path":["planes",1,"z_m"],"start":.001,"stop":.032,"count":32,"metric":["p1","power"]},out)
            if len(rows)!=32 or any(x["status"]!="COMPLETED" for x in rows):raise RuntimeError("sweep member failed")
            return {"members":len(rows),"output_bytes":sum(x.stat().st_size for x in out.rglob("*") if x.is_file()),"power_range":[min(x["metric"] for x in rows),max(x["metric"] for x in rows)]}
    return f

def bench_gui():
    os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
    from PySide6.QtWidgets import QApplication
    from aetheroptics.gui import Studio
    app=QApplication.instance() or QApplication([])
    w=Studio(load_project(ROOT/"examples/double-slit.aopt.json"));w.show();app.processEvents()
    w.show_result(run(w.project));app.processEvents()
    ax=w.canvas.figure.axes[0];initial=ax.get_xlim()
    def f():
        ax.set_xlim(initial[0]*.9,initial[1]*.9);w.canvas.draw();app.processEvents()
        ax.set_xlim(*initial);w.canvas.draw();app.processEvents()
        return {"draws":2,"solver_recomputed":False}
    return app,w,f

def bench_video():
    from aetheroptics.exporters import render_video
    r=run(load_project(ROOT/"examples/thin-lens.aopt.json"))
    def f():
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/"film.mp4";render_video(r,out,seconds=10,fps=30,width=1920,height=1080)
            meta=json.loads(Path(str(out)+".json").read_text())
            if meta["frames"]!=300:raise RuntimeError("video frame count")
            return {"output_bytes":out.stat().st_size,"frames":meta["frames"],"codec":meta["stream"]["codec_name"],"encoder":meta["encoder"]}
    return f

def main():
    p=argparse.ArgumentParser();p.add_argument("--suite",choices=["base","core"],default="base");p.add_argument("--json",type=Path,required=True);a=p.parse_args()
    settings={"cpu":platform.processor(),"machine":platform.machine(),"os":platform.platform(),"logical_cores":os.cpu_count(),
              "python":sys.version,"dependencies":capabilities()["packages"],"fft":"scipy.fft, workers=1",
              "power_mode":"not observed","virtualized_ci":bool(os.environ.get("GITHUB_ACTIONS")),
              "rss_semantics":"process lifetime peak; child encoder excluded"}
    if sys.platform.startswith("linux"):
        settings["cpu_model"]=next((l.split(":",1)[1].strip() for l in Path("/proc/cpuinfo").read_text().splitlines() if l.startswith("model name")),"unknown")
        settings["memory_kib"]=next((l.split(":",1)[1].strip() for l in Path("/proc/meminfo").read_text().splitlines() if l.startswith("MemTotal")),"unknown")
    rows=[]
    cold=[]
    for _ in range(10):
        t=time.perf_counter();subprocess.run([sys.executable,"-m","aetheroptics","doctor","--json"],stdout=subprocess.DEVNULL,check=True)
        cold.append(time.perf_counter()-t)
    settings["cold_doctor_wall_s"]=cold
    rows.append(measure("W1",bench_ray(256,20),{"rays":256,"surfaces":20,"depth_cap":16,"fixture":"finite-strip-v1"}))
    rows.append(measure("W2",bench_ray(4096,40),{"rays":4096,"surfaces":40,"depth_cap":16,"fixture":"finite-strip-v1"}))
    rows.append(measure("W3",bench_wave(),{"grid":[512,512],"dtype":"complex128","padding":1}))
    try:
        p4=validate(wave_project(1024,2,3,memory_budget_mib=768))
    except (SchemaError,ResourceLimitError) as e:
        raise RuntimeError("W4 explicit bounded configuration rejected") from e
    else:
        def f4():
            r=run(p4);ledger=r.record["power_ledger"]
            if abs(ledger["residual"])>1e-10*ledger["input"] or len(r.arrays)!=3:raise RuntimeError("W4 power or plane-count contract")
            return {"array_bytes":sum(x.nbytes for x in r.arrays.values()),"valid":r.manifest["solver_valid"],"warnings":r.record["warnings"],"power_residual":ledger["residual"]}
        rows.append(measure("W4",f4,{"grid":[1024,1024],"padding":2,"planes":3,"memory_budget_mib":768}))
    if a.suite=="base":
        rows.append(measure("W5",bench_sweep(),{"grid":[512,512],"members":32,"output":"sealed runs"},warmups=0,repetitions=3))
        app,w,f=bench_gui()
        try:rows.append(measure("W6",f,{"rendering":"Qt cached field, two synchronous draws"},warmups=3,repetitions=10))
        finally:w.close();app.processEvents()
        rows.append(measure("W7",bench_video(),{"duration_s":10,"resolution":[1920,1080],"fps":30,"fixture":"thin-lens reveal"},warmups=0,repetitions=3))
    result={"suite":a.suite,"environment":settings,"workloads":rows,"targets_are_not_pass_fail":True}
    a.json.parent.mkdir(parents=True,exist_ok=True);a.json.write_bytes(canonical(result))
    print(json.dumps({row["id"]:{"status":row["status"],"median_s":row.get("median_s")} for row in rows},indent=2))
if __name__=="__main__":main()
