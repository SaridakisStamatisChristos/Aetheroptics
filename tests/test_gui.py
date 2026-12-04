import os,time
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import pytest
pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication
from aetheroptics.gui import Studio,default_project
from aetheroptics.storage import project_hash

@pytest.mark.gui
def test_desktop_edit_undo_run():
    app=QApplication.instance() or QApplication([])
    w=Studio();w.show();app.processEvents()
    h=project_hash(w.project);d=w.data();d["experiments"][0]["elements"][0]["focal_m"]=.12
    assert w.commit(d,"lens");assert project_hash(w.project)!=h
    w.undo_stack.undo();assert project_hash(w.project)==h
    w.undo_stack.redo();assert project_hash(w.project)!=h
    w.start_run();deadline=time.monotonic()+20
    while w.thread is not None and time.monotonic()<deadline:app.processEvents();time.sleep(.02)
    assert w.thread is None and w.result is not None
    assert w.result.record["segments"]
    w.undo_stack.setClean();w.close();app.processEvents()
