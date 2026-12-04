import os,math
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import pytest
pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication
from aetheroptics.gui import Studio,default_project
from aetheroptics import run
from aetheroptics.storage import project_hash
def test_typed_lens_edit_and_new_modes():
    app=QApplication.instance() or QApplication([])
    w=Studio();w.show();app.processEvents()
    w.objects.setCurrentRow(1)
    ctrl,old,_,factor=w.properties.fields[("focal_m",)]
    assert factor==1000
    h=project_hash(w.project);ctrl.setText("120");w.apply_component()
    assert w.project.experiments[0].elements[0].focal_m==pytest.approx(.12)
    assert project_hash(w.project)!=h
    w.undo_stack.undo();assert project_hash(w.project)==h
    w.undo_stack.setClean();w.close();app.processEvents()
    for mode in ("scalar_wave","polarization","paraxial"):
        assert run(default_project(mode)).manifest["mode"]==mode
