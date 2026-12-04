import importlib.util,importlib.metadata,shutil,platform,sys,subprocess
from functools import lru_cache

@lru_cache(maxsize=4)
def _encoder_probe(ffmpeg):
    if not ffmpeg:return {"available":False,"reason":"FFmpeg not on PATH"}
    try:
        version=subprocess.run([ffmpeg,"-version"],capture_output=True,text=True,timeout=10,check=True).stdout.splitlines()[0]
        encoders=subprocess.run([ffmpeg,"-hide_banner","-encoders"],capture_output=True,text=True,timeout=10,check=True).stdout
        return {"available":any("libx264" in row.split() for row in encoders.splitlines()),"version":version,"codec":"libx264"}
    except (OSError,subprocess.SubprocessError,IndexError) as e:
        return {"available":False,"reason":str(e)}

def capabilities(probe=False):
    ffmpeg=shutil.which("ffmpeg");ffprobe=shutil.which("ffprobe")
    result={"python":sys.version.split()[0],"platform":platform.platform(),"cpu":True,
            "packages":{n:importlib.metadata.version(n) for n in ("numpy","scipy","pydantic","matplotlib")},
            "gui":importlib.util.find_spec("PySide6") is not None,"ffmpeg":ffmpeg,"ffprobe":ffprobe,
            "reference_raytracing":importlib.util.find_spec("raytracing") is not None}
    if probe:
        result["video_encoder"]={**_encoder_probe(ffmpeg),"ffprobe_available":ffprobe is not None}
    return result
