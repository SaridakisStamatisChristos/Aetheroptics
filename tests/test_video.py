import shutil
from pathlib import Path
import pytest,json
from aetheroptics import load_project,run
from aetheroptics.exporters import render_video

@pytest.mark.slow
def test_real_mp4(tmp_path):
    assert shutil.which("ffmpeg") and shutil.which("ffprobe"),"video acceptance requires installed FFmpeg"
    p=load_project(Path(__file__).resolve().parents[1]/"examples/thin-lens.aopt.json")
    r=run(p);dest=tmp_path/"video.mp4";render_video(r,dest,seconds=1,fps=6,width=640,height=360)
    meta=json.loads((tmp_path/"video.mp4.json").read_text())
    assert meta["frames"]==6 and len(set(meta["decoded_sha256"]))>=2 and dest.stat().st_size>1000
