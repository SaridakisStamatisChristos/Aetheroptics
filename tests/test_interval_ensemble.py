import numpy as np
import pytest
from aetheroptics import validate,run
from aetheroptics.models import Grid,WaveSource,Plane
from aetheroptics.wave import source_field,propagate,mask,apply_mask
from aetheroptics.errors import SchemaError

def test_explicit_interval_stack():
    grid={"nx":64,"ny":64,"dx_m":1e-5,"dy_m":1e-5}
    source={"kind":"gaussian","waist_m":.00012}
    planes=[{"id":"a","kind":"circle","radius_m":.0002,"z_m":0.},
            {"id":"b","kind":"lens","focal_m":.2,"z_m":.03,"incoming":{"method":"asm"}},
            {"id":"c","kind":"detector","z_m":.07,"incoming":{"method":"fresnel"}}]
    raw={"project_id":"wave","title":"Stack","experiments":[{"id":"w","mode":"scalar_wave","source":source,"grid":grid,"planes":planes}]}
    r=run(validate(raw));g=Grid.model_validate(grid);u=source_field(WaveSource.model_validate(source),g,1.)
    u=apply_mask(u,mask(Plane.model_validate(planes[0]),g,550e-9)[0],g)
    u,g,_=propagate(u,g,550e-9,1.,.03,"asm")
    u=apply_mask(u,mask(Plane.model_validate(planes[1]),g,550e-9)[0],g)
    u,g,_=propagate(u,g,550e-9,1.,.07-.03,"fresnel")
    np.testing.assert_allclose(r.field("c").values,u,rtol=1e-9,atol=1e-9)
    planes[1]["incoming"]["method"]="fraunhofer"
    with pytest.raises(SchemaError):validate(raw)

def test_jones_weighted_ensemble():
    raw={"project_id":"p","title":"Ensemble","experiments":[{"id":"pol","mode":"polarization","ensemble":[
        {"id":"x","vector":[[1.,0.],[0.,0.]],"weight":.75},{"id":"y","vector":[[0.,0.],[1.,0.]],"weight":.25}],
        "elements":[{"id":"p","kind":"polarizer","angle_rad":0.}]}]}
    rows=run(validate(raw)).record["elements"]
    np.testing.assert_allclose(rows[0]["stokes"],[1,.5,0,0],atol=1e-12)
    assert rows[0]["dop"]==pytest.approx(.5)
    assert rows[0]["ellipse"] is None
    assert rows[1]["intensity"]==pytest.approx(.75)
    assert rows[1]["dop"]==pytest.approx(1.)
