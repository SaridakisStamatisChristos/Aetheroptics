import csv,io,json,os,tempfile,shutil,subprocess
from pathlib import Path
import numpy as np
from .storage import atomic_write,canonical,digest
from .errors import ExportError,CapabilityUnavailable,Cancelled,DomainError
from .render import figure
from .numeric import axes

def export_result(result,format,path,overwrite=False,plane=None):
    m=result.manifest;r=m["record"];p=Path(path);format=format.lower()
    if format=="json":data=canonical(m)
    elif format in ("csv","events","detector","metrics"):
        out=io.StringIO();w=csv.writer(out)
        w.writerow(["source_configuration_sha256",m["configuration_sha256"]])
        if format=="events":
            if m["mode"]!="ray":raise DomainError("event export requires ray run")
            w.writerow(["ray_id","element_id","edge_id","power_W","incidence_rad","R_s","R_p","reflected_W","transmitted_W","n1","n2"])
            for e in r["events"]:w.writerow([e.get(k) for k in ("ray_id","element_id","edge_id","power_W","incidence_rad","R_s","R_p","reflected_W","transmitted_W","n1","n2")])
        elif format=="detector":
            if m["mode"]!="ray":raise DomainError("detector-bin export requires ray run")
            w.writerow(["detector","bin","coordinate_m","power_W","line_density_W_per_m"])
            for name,d in r["detectors"].items():
                if plane is not None and name!=plane:continue
                dx=d["length_m"]/len(d["bins_W"])
                w.writerows([name,i,(i+.5)*dx,power,power/dx] for i,power in enumerate(d["bins_W"]))
        elif format=="metrics":
            w.writerow(["metric_path","value","unit","undefined_reason"])
            def flatten(obj,path=()):
                if isinstance(obj,dict):
                    for key,v in sorted(obj.items()):yield from flatten(v,(*path,key))
                elif isinstance(obj,list):
                    for i,v in enumerate(obj):yield from flatten(v,(*path,str(i)))
                else:
                    key=next((k for k in reversed(path) if not k.isdigit()),"")
                    unit="m" if key.endswith("_m") else "W" if key.endswith("_W") else "rad" if key.endswith("_rad") else ("W" if r.get("normalization")=="power_W" else "normalized integral") if key=="power" else ("W/m²" if r.get("normalization")=="power_W" else "normalized intensity") if key=="peak" else "dimensionless"
                    yield ["/".join(path),obj,unit,"undefined for current signal/model" if obj is None else ""]
            w.writerows(flatten(r.get("metrics",r.get("ledger",r.get("elements",r)))))
        elif m["mode"]=="scalar_wave":
            plane=plane or list(r["planes"])[-1];x,y=result.profile(plane);w.writerow(["x_m","intensity_W_per_m2" if r["normalization"]=="power_W" else "intensity_normalized"]);w.writerows(zip(x,y))
        elif m["mode"]=="ray":
            w.writerow(["ray_id","parent_id","source_id","z_start_m","x_start_m","z_end_m","x_end_m","power_W","opl_m","wavelength_m","status"])
            for row in r["segments"]:w.writerow([row["id"],row["parent_id"],row["source_id"],*row["start_m"],*row["end_m"],row["power_W"],row["opl_m"],row["wavelength_m"],row["status"]])
        elif m["mode"]=="polarization":
            w.writerow(["element","S0","S1","S2","S3","degree_of_polarization"]);w.writerows([e["id"],*e["stokes"],e["dop"]] for e in r["elements"])
        else:
            w.writerow(["metric","value"]);w.writerows((k,json.dumps(v,allow_nan=False)) for k,v in r.items())
        data=out.getvalue().encode()
    elif format=="npz":
        if not result.arrays:raise CapabilityUnavailable("NPZ requires field arrays")
        arrays={"manifest_json":np.frombuffer(canonical(m),dtype=np.uint8)}
        for name,a in result.arrays.items():
            f=result.intensity(name);x,y=axes(f.grid)
            arrays.update({name+"_x_m":x,name+"_y_m":y})
            if r.get("representation")=="intensity_grid":arrays[name+"_intensity"]=a
            else:arrays.update({name+"_real":a.real,name+"_imag":a.imag})
        b=io.BytesIO();np.savez_compressed(b,**arrays);data=b.getvalue()
    elif format in ("svg","png"):
        b=io.BytesIO();f=figure(result,plane)
        if format=="svg":
            from matplotlib import rc_context
            with rc_context({"svg.fonttype":"none","svg.hashsalt":m["configuration_sha256"]}):f.savefig(b,format=format,metadata={"Description":m["configuration_sha256"],"Date":None})
        else:f.savefig(b,format=format,metadata={"Source":m["configuration_sha256"]})
        data=b.getvalue();f.clear()
    else:raise CapabilityUnavailable("unsupported export format")
    try:atomic_write(p,data,overwrite)
    except OSError as e:raise ExportError(str(e)) from e
    return p

def render_video(result,path,seconds=10,fps=30,width=1920,height=1080,overwrite=False,cancel=None,progress=None,frames=None):
    ffmpeg=shutil.which("ffmpeg");ffprobe=shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:raise CapabilityUnavailable("install FFmpeg and ffprobe locally")
    if type(seconds) not in (int,float) or not np.isfinite(seconds) or any(type(v) is not int for v in (fps,width,height)) or not (1<=seconds<=20 and 1<=fps<=60 and 2<=width<=1920 and 2<=height<=1080 and width%2==height%2==0 and seconds*fps<=1200):
        raise DomainError("invalid video resource bounds")
    n=round(seconds*fps);p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    if (p.exists() or Path(str(p)+".json").exists()) and not overwrite:raise ExportError("video destination or manifest exists")
    with tempfile.TemporaryDirectory(prefix=".aopt-video-",dir=p.parent) as tmp:
        tmp=Path(tmp);hashes=[];source_hashes=[];cached={}
        # PNG staging is bounded by the frame and dimension caps.
        for i in range(n):
            if cancel and cancel():raise Cancelled("video cancelled")
            q=i/max(1,n-1)
            current=frames[min(len(frames)-1,round(q*(len(frames)-1)))] if frames else result
            reveal=q if not frames and current.manifest["mode"] in ("ray","polarization") else 1.
            file=tmp/f"{i:06d}.png"
            key=(current.manifest["configuration_sha256"],reveal)
            if key in cached:
                previous,h=cached[key];os.link(previous,file)
            else:
                fig=figure(current,reveal=reveal,size=(width/120,height/120),dpi=120)
                fig.savefig(file,dpi=120);fig.clear();h=digest(file.read_bytes());cached[key]=(file,h)
            hashes.append(h);source_hashes.append(key[0])
            if progress:progress(.8*(i+1)/n)
        if len(set(hashes))==1:raise DomainError("static video; supply actual parameter-sweep frames")
        target=tmp/"video.mp4";cmd=[ffmpeg,"-nostdin","-v","error","-y","-framerate",str(fps),"-i",str(tmp/"%06d.png"),"-c:v","libx264","-pix_fmt","yuv420p","-threads","2",str(target)]
        proc=subprocess.Popen(cmd,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
        import time
        start=time.monotonic()
        try:
            while proc.poll() is None:
                if cancel and cancel():raise Cancelled("encoding cancelled")
                if time.monotonic()-start>300:raise ExportError("encoder time limit")
                time.sleep(.1)
            err=proc.stderr.read()
            if proc.returncode:raise ExportError(err.decode(errors="replace"))
        finally:
            if proc.poll() is None:proc.kill();proc.wait()
            proc.stderr.close()
        probe=subprocess.run([ffprobe,"-v","error","-count_frames","-select_streams","v:0","-show_streams","-of","json",str(target)],capture_output=True,check=True,timeout=60)
        stream=json.loads(probe.stdout)["streams"][0]
        if int(stream["nb_read_frames"])!=n or stream["width"]!=width or stream["height"]!=height or abs(float(stream["duration"])-n/fps)>1/fps or stream.get("pix_fmt")!="yuv420p":raise ExportError("encoded stream does not match request")
        # Decode and verify the actual first, middle and last frames.
        decoded=[]
        for i in (0,n//2,n-1):
            frame=subprocess.run([ffmpeg,"-v","error","-i",str(target),"-vf",f"select=eq(n\\,{i})","-frames:v","1","-f","rawvideo","-pix_fmt","rgb24","-"],capture_output=True,check=True,timeout=60).stdout
            if len(frame)!=width*height*3 or np.frombuffer(frame,dtype=np.uint8).std()<1:raise ExportError("blank/invalid decoded frame")
            decoded.append(digest(frame))
        if len(set(decoded))<2:raise ExportError("decoded frames do not change")
        if cancel and cancel():raise Cancelled("video cancelled")
        version=subprocess.run([ffmpeg,"-version"],capture_output=True,text=True,timeout=10,check=True).stdout.splitlines()[0]
        atomic_write(p,target.read_bytes(),overwrite)
        atomic_write(str(p)+".json",canonical({"frame_sha256":hashes,"source_configuration_sha256":source_hashes,"decoded_sha256":decoded,"fps":fps,"frames":n,"encoder":version,"stream":stream}),overwrite)
        if progress:progress(1.)
    return p
