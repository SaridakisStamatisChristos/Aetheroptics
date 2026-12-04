"""Prepare and install a platform-local, hash-verified wheelhouse."""
import argparse,hashlib,json,sys,subprocess,platform
from pathlib import Path

def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda:f.read(1024**2),b""):h.update(b)
    return h.hexdigest()

def prepare(directory):
    directory.mkdir(parents=True,exist_ok=False)
    subprocess.run([sys.executable,"-m","pip","wheel","--wheel-dir",str(directory),".[gui]"],check=True)
    wheels=sorted(directory.glob("*.whl"))
    lock={"schema":"aetheroptics-wheelhouse/1","python":list(sys.version_info[:2]),"platform":sys.platform,
          "machine":platform.machine(),"wheels":[{"name":p.name,"sha256":sha(p)} for p in wheels]}
    (directory/"lock.json").write_text(json.dumps(lock,indent=2),encoding="utf-8")

def install(directory):
    lock=json.loads((directory/"lock.json").read_text(encoding="utf-8"))
    if lock["schema"]!="aetheroptics-wheelhouse/1" or lock["python"]!=list(sys.version_info[:2]) or lock["platform"]!=sys.platform or lock["machine"]!=platform.machine():
        raise ValueError("wheelhouse OS/Python/architecture mismatch")
    expected={x["name"]:x["sha256"] for x in lock["wheels"]}
    actual={p.name:sha(p) for p in directory.glob("*.whl")}
    if not expected or actual!=expected:raise ValueError("wheelhouse file or hash mismatch")
    paths=[str(directory/name) for name in sorted(expected)]
    subprocess.run([sys.executable,"-m","pip","install","--no-index","--no-deps",*paths],check=True)
    subprocess.run([sys.executable,"-m","pip","check"],check=True)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("action",choices=["prepare","install"]);p.add_argument("directory",type=Path);a=p.parse_args()
    (prepare if a.action=="prepare" else install)(a.directory.resolve())
