import csv,json,zipfile,io
from pathlib import Path
import numpy as np
import pytest
from aetheroptics import load_project,run,export
from aetheroptics.exchange import export_intensity,import_intensity,read_bundle
from aetheroptics.errors import ExportError
ROOT=Path(__file__).resolve().parents[1]
def test_vector_text_and_detector_exports(tmp_path):
    r=run(load_project(ROOT/"examples/thin-lens.aopt.json"))
    for name in ("events","detector","metrics"):
        p=tmp_path/(name+".csv");export(r,name,p)
        rows=list(csv.reader(p.open(encoding="utf-8")))
        assert len(rows)>2 and rows[0][1]==r.manifest["configuration_sha256"]
        if name=="detector":assert sum(float(row[3]) for row in rows[2:])==pytest.approx(1.)
    p=tmp_path/"bench.svg";export(r,"svg",p)
    import xml.etree.ElementTree as ET
    root=ET.parse(p).getroot()
    assert root.findall(".//{http://www.w3.org/2000/svg}text")
    assert root.findall(".//{http://www.w3.org/2000/svg}path")
def test_intensity_grid_exchange(tmp_path):
    r=run(load_project(ROOT/"examples/double-slit.aopt.json"))
    p=tmp_path/"intensity.zip";export_intensity(r,"screen",p)
    f=import_intensity(p);np.testing.assert_array_equal(f.values,r.intensity("screen").values)
    m,data=read_bundle(p);m["datasets"][0]["axes_units"]="pixel"
    q=tmp_path/"bad.zip"
    with zipfile.ZipFile(q,"w") as z:
        z.writestr("manifest.json",json.dumps(m));z.writestr("intensity.npy",data["intensity.npy"])
    with pytest.raises(ExportError):import_intensity(q)
