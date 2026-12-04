"""Actual Qt window on the selected platform plugin; save observable screenshots."""
import os,sys,time
from pathlib import Path
from PySide6.QtWidgets import QApplication
from aetheroptics import load_project
from aetheroptics.gui import Studio
ROOT=Path(__file__).resolve().parents[1]
def main(out):
    out.mkdir(parents=True,exist_ok=True)
    app=QApplication.instance() or QApplication([])
    for name in ("thin-lens","double-slit","quarter-wave"):
        w=Studio(load_project(ROOT/"examples"/(name+".aopt.json")));w.resize(1280,720);w.show();app.processEvents()
        w.start_run();deadline=time.monotonic()+30
        while w.thread is not None and time.monotonic()<deadline:app.processEvents();time.sleep(.02)
        if w.thread is not None or w.result is None:raise RuntimeError("native GUI run failed")
        if not w.run_action.isEnabled() or not w.toolbar.isVisible():raise RuntimeError("essential operation unavailable")
        screenshot=w.grab()
        if screenshot.isNull() or not screenshot.save(str(out/(name+".png"))):raise RuntimeError("screenshot failed")
        w.undo_stack.setClean();w.close();app.processEvents()
    import json
    (out/"environment.json").write_text(json.dumps({"qt_platform":app.platformName(),"scale":os.environ.get("QT_SCALE_FACTOR"),"requested_window":[1280,720]},indent=2),encoding="utf-8")
if __name__=="__main__":main(Path(sys.argv[1]))
