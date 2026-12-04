import os,time
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from pathlib import Path
import pytest
pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication
from aetheroptics.gui import Studio
from aetheroptics import load_project,run
ROOT=Path(__file__).resolve().parents[1]
def test_comparison_and_computed_timeline():
    app=QApplication.instance() or QApplication([])
    p=load_project(ROOT/"examples/malus.aopt.json")
    w=Studio(p);w.show();app.processEvents()
    w.show_result(run(p));w.pin_reference()
    w.sweep_json.setPlainText('{"path":["elements",0,"angle_rad"],"values":[0.0,0.5,1.0]}')
    w.compute_timeline()
    deadline=time.monotonic()+15
    while w.thread is not None and time.monotonic()<deadline:app.processEvents();time.sleep(.02)
    assert w.thread is None and len(w.timeline)==3
    w.timeline_slider.setValue(2);app.processEvents()
    assert w.result is w.timeline[2]
    w.compare()
    assert w.tabs.currentWidget() is w.compare_canvas
    assert len(w.compare_canvas.figure.axes[0].patches)==8
    w.undo_stack.setClean();w.close();app.processEvents()
def test_stale_worker_result_does_not_publish():
    app=QApplication.instance() or QApplication([])
    w=Studio();r=run(w.project);old=w.revision
    w.revision+=1;w.finished(old,r,None)
    assert w.result is None
    w.close();app.processEvents()


def test_focus_plot_docks_remain_accessible():
    from PySide6.QtWidgets import QApplication
    from aetheroptics.gui import Studio
    app=QApplication.instance() or QApplication([])
    w=Studio();w.show();app.processEvents()
    w.focus_plot();app.processEvents()
    assert all(not d.isVisible() for d in w.dock_widgets)
    assert w.run_action.isEnabled()
    w.dock_widgets[0].toggleViewAction().trigger();app.processEvents()
    assert w.dock_widgets[0].isVisible()
    w.undo_stack.setClean();w.close();app.processEvents()
