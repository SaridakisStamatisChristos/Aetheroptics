"""Deny Python socket operations and run actual CLI entrypoints in one installed interpreter."""
import sys
from pathlib import Path
def deny(event,args):
    if event.startswith("socket."):raise RuntimeError("network operation forbidden: "+event)
sys.addaudithook(deny)
from aetheroptics.cli import main
root=Path(__file__).resolve().parents[1]
out=Path(sys.argv[1])
for args in (["doctor","--json"],["validate",str(root/"examples/double-slit.aopt.json")],["run",str(root/"examples/double-slit.aopt.json"),"--out",str(out)],["inspect",str(out),"--json"]):
    if main(args)!=0:raise SystemExit(1)
