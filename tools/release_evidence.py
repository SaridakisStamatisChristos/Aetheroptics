"""Generate actual scientific visual references and full-length encoded movies."""
import subprocess,sys
from pathlib import Path
from aetheroptics import load_project,run,export
from aetheroptics.render import figure

ROOT=Path(__file__).resolve().parents[1]
def main(out):
    out.mkdir(parents=True,exist_ok=False)
    for name in ("reflection","prism","thin-lens","airy","double-slit","quarter-wave"):
        r=run(load_project(ROOT/"examples"/(name+".aopt.json")),output_dir=out/(name+"-run"))
        export(r,"svg",out/(name+".svg"))
        fig=figure(r,size=(16,9),dpi=120,scale="log" if name in ("airy","double-slit") else "linear",reveal=.5 if name=="quarter-wave" else 1.)
        fig.savefig(out/(name+".png"),dpi=120,metadata={"Source":r.manifest["configuration_sha256"]});fig.clear()
    for name in ("lens","young","polarization"):
        subprocess.run([sys.executable,"-m","aetheroptics","render",str(ROOT/"examples"/(name+"-film.json")),"--out",str(out/(name+".mp4"))],check=True)

if __name__=="__main__":main(Path(sys.argv[1]))
