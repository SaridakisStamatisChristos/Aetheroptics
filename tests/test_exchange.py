from pathlib import Path
import numpy as np
import pytest,zipfile
from aetheroptics import load_project,run
from aetheroptics.exchange import export_field,import_field,export_series,import_series,export_capsule,read_bundle
from aetheroptics.errors import ExportError
ROOT=Path(__file__).resolve().parents[1]

def test_neutral_series_capsule(tmp_path):
    r=run(load_project(ROOT/"examples/double-slit.aopt.json"))
    p=tmp_path/"series.zip";export_series(r,"screen",p);m,a=import_series(p)
    x,y=r.profile("screen");np.testing.assert_array_equal(a[:,0],x);np.testing.assert_array_equal(a[:,1],y)
    p=tmp_path/"capsule.zip";export_capsule(r,p);m,files=read_bundle(p)
    assert m["kind"]=="research_capsule" and set(files)=={"run.json","figure.csv","figure.svg","figure.png","fields.npz"}

def test_exchange_path_escape(tmp_path):
    p=tmp_path/"bad.zip"
    with zipfile.ZipFile(p,"w") as z:z.writestr("manifest.json","{}");z.writestr("../escape","bad")
    with pytest.raises(ExportError):read_bundle(p)
