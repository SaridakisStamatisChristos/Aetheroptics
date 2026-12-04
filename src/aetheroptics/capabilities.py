import importlib.util, importlib.metadata, shutil, platform, sys
def capabilities():
    return {"python":sys.version.split()[0],"platform":platform.platform(),"cpu":True,
            "packages":{n:importlib.metadata.version(n) for n in ("numpy","scipy","pydantic","matplotlib")},
            "gui":importlib.util.find_spec("PySide6") is not None,
            "ffmpeg":shutil.which("ffmpeg"),"ffprobe":shutil.which("ffprobe"),
            "reference_raytracing":importlib.util.find_spec("raytracing") is not None}
