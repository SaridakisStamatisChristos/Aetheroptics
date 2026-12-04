import numpy as np
import pytest
from aetheroptics import validate,run,export,open_run
from aetheroptics.errors import DomainError,SchemaError
def project(composition="coherent",phase=0.):
    source={"kind":"plane","wavelength_m":550e-9,"power_W":1.}
    return {"project_id":"composition","title":"Composition","experiments":[{"id":"wave","mode":"scalar_wave",
        "source":source,"components":[{"id":"other","source":source,"phase_rad":phase}],"composition":composition,
        "grid":{"nx":32,"ny":32,"dx_m":1e-5,"dy_m":1e-5},
        "planes":[{"id":"screen","kind":"detector","z_m":0.}]}]}
def test_composition_full_pipeline(tmp_path):
    p=project();single=project();single["experiments"][0]["components"]=[]
    a=run(validate(single)).intensity("screen").values
    r=run(validate(p))
    np.testing.assert_allclose(r.intensity("screen").values,4*a,rtol=1e-12)
    r=run(validate(project(phase=np.pi)))
    assert np.max(r.intensity("screen").values)/np.max(a)<1e-12
    r=run(validate(project("incoherent")),output_dir=tmp_path/"run")
    np.testing.assert_allclose(r.intensity("screen").values,2*a,rtol=1e-12)
    assert r.record["metrics"]["screen"]["power"]==pytest.approx(2.)
    with pytest.raises(DomainError):r.field("screen")
    rr=open_run(tmp_path/"run");np.testing.assert_array_equal(rr.intensity("screen").values,r.intensity("screen").values)
    export(rr,"npz",tmp_path/"data.npz")
    with np.load(tmp_path/"data.npz",allow_pickle=False) as z:
        assert "screen_intensity" in z and "screen_imag" not in z
    export(rr,"png",tmp_path/"plot.png")
    assert (tmp_path/"plot.png").stat().st_size>100
def test_invalid_composition():
    p=project();p["experiments"][0]["components"][0]["source"]={"kind":"plane","wavelength_m":650e-9}
    with pytest.raises(SchemaError):validate(p)
    with pytest.raises(SchemaError):validate(project("incoherent",.2))
