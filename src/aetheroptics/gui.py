"""Qt raster desktop; all computations go through the public SDK."""
from __future__ import annotations
import json,copy,threading,uuid,math
from pathlib import Path
import numpy as np
from PySide6.QtCore import Qt,QObject,QThread,Signal,Slot,QSettings
from PySide6.QtGui import QAction,QKeySequence,QUndoStack,QUndoCommand
from PySide6.QtWidgets import (QApplication,QMainWindow,QDockWidget,QWidget,QVBoxLayout,QHBoxLayout,QFormLayout,
    QPushButton,QListWidget,QComboBox,QLabel,QLineEdit,QPlainTextEdit,QFileDialog,QMessageBox,
    QProgressBar,QTabWidget,QTreeWidget,QTreeWidgetItem,QInputDialog,QSplitter,QScrollArea,QAbstractItemView,QCheckBox,QSlider,QTableWidget,QTableWidgetItem,QDialog,QDialogButtonBox)
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg,NavigationToolbar2QT
from matplotlib.figure import Figure
from .sdk import run,sweep,load_project,validate,save_project,open_run,export
from .render import figure
from .models import Project
from .storage import project_hash
from .exporters import render_video
from .property_editor import PropertyForm

def default_project(mode="ray"):
    if mode!="ray":
        e={"id":"experiment","mode":mode}
        if mode=="scalar_wave":e.update(source={"kind":"gaussian","waist_m":.0002},grid={"nx":256,"ny":256,"dx_m":5e-6,"dy_m":5e-6},planes=[{"id":"screen","kind":"detector","z_m":.05}])
        elif mode=="polarization":e.update(elements=[{"id":"analyzer","kind":"polarizer","angle_rad":.5}])
        elif mode=="paraxial":e.update(steps=[{"kind":"space","distance_m":.3},{"kind":"lens","focal_m":.1}])
        else:raise ValueError("unsupported experiment mode")
        return validate({"project_id":"untitled","title":"Untitled "+mode,"experiments":[e]})
    return validate({"project_id":"untitled","title":"Untitled optical bench","experiments":[{
        "id":"bench","mode":"ray","bounds_m":[-.2,.4,-.15,.15],
        "sources":[{"id":"source","kind":"collimated_line","p":[-.1,0],"width_m":.04,"count":21}],
        "elements":[{"id":"lens","kind":"lens","a":[0,-.05],"b":[0,.05],"focal_m":.1},
                    {"id":"screen","kind":"detector","a":[.1,-.05],"b":[.1,.05]}]}]})

class Revision(QUndoCommand):
    def __init__(self,w,old,new,title):
        super().__init__(title);self.w=w;self.old=old;self.new=new
    def redo(self):self.w.apply_revision(self.new)
    def undo(self):self.w.apply_revision(self.old)

class Worker(QObject):
    finished=Signal(int,object,object)
    progress=Signal(float)
    def __init__(self,revision,operation,stop):
        super().__init__();self.revision=revision;self.operation=operation;self.stop=stop
    @Slot()
    def execute(self):
        try:
            result=self.operation(self.stop.is_set,self.progress.emit)
            self.finished.emit(self.revision,result,None)
        except Exception as e:self.finished.emit(self.revision,None,str(e))

class Studio(QMainWindow):
    def __init__(self,project=None):
        super().__init__();self.setWindowTitle("AetherOptics • Optical laboratory");self.resize(1360,820)
        self.project=project or default_project();self.path=None;self.revision=0;self.result=None;self.history=[];self.reference=None;self.timeline=[];self.sweep_rows=[]
        self.thread=None;self.worker=None;self.stop=None;self.drag=None;self.selected_id=None
        self.undo_stack=QUndoStack(self);self.settings=QSettings("Aether","AetherOptics")
        self.tabs=QTabWidget();self.setCentralWidget(self.tabs)
        self.plot=QWidget();self.plotlayout=QVBoxLayout(self.plot);self.plotlayout.setContentsMargins(2,2,2,2)
        self.tabs.addTab(self.plot,"Optical workspace")
        self.editor=QPlainTextEdit();self.editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        ed=QWidget();l=QVBoxLayout(ed);l.addWidget(QLabel("Typed SI project JSON — Apply validates the entire revision."));l.addWidget(self.editor)
        apply=QPushButton("Apply validated revision");apply.clicked.connect(self.apply_json);l.addWidget(apply);self.tabs.addTab(ed,"Project source")
        self.canvas=None;self.nav=None;self.dock_widgets=[]
        screen=self.screen() or QApplication.primaryScreen()
        self.compact_plot=bool(screen and screen.availableGeometry().width()<1100)
        self.experiments=QComboBox();self.experiments.currentIndexChanged.connect(self.change_experiment)
        self.toolbar=self.addToolBar("Project");self.toolbar.setMovable(False)
        for label,slot,key in (("New",self.new_project,"Ctrl+N"),("Open",self.open_project,"Ctrl+O"),("Save",self.save,"Ctrl+S"),("Save as",self.save_as,"Ctrl+Shift+S")):
            self.action(label,slot,key)
        self.toolbar.addAction(self.undo_stack.createUndoAction(self,"Undo"));self.toolbar.addAction(self.undo_stack.createRedoAction(self,"Redo"))
        self.toolbar.addSeparator();self.toolbar.addWidget(self.experiments)
        self.run_action=self.action("Run",self.start_run,"Ctrl+R");self.cancel_action=self.action("Cancel",self.cancel,"Esc");self.cancel_action.setEnabled(False)
        self.action("Export",self.export_dialog,"Ctrl+E")
        self.progress=QProgressBar();self.progress.setRange(0,100);self.progress.setMaximumWidth(110);self.toolbar.addWidget(self.progress)
        self.palette=QComboBox();self.objects=QListWidget();self.objects.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection);self.objects.currentTextChanged.connect(self.select_object)
        left=QWidget();l=QVBoxLayout(left);l.addWidget(QLabel("Optical components"));l.addWidget(self.palette)
        add=QPushButton("Insert component");add.clicked.connect(self.add_component);l.addWidget(add);l.addWidget(self.objects)
        for title,fn in (("Duplicate",self.duplicate),("Delete",self.delete),("Rotate (degrees)",self.rotate_component),("Resize",self.resize_component),("Move earlier",lambda:self.reorder(-1)),("Move later",lambda:self.reorder(1))):
            b=QPushButton(title);b.clicked.connect(fn);l.addWidget(b)
        self.snap=QCheckBox("Snap translation to 1 mm");l.addWidget(self.snap)
        self.dock("Components",left,Qt.DockWidgetArea.LeftDockWidgetArea)
        self.inspector=QPlainTextEdit();self.inspector.setMaximumBlockCount(1000)
        right=QWidget();l=QVBoxLayout(right)
        self.property_tabs=QTabWidget();self.properties=PropertyForm();self.property_tabs.addTab(self.properties,"Properties");self.property_tabs.addTab(self.inspector,"SI JSON");l.addWidget(self.property_tabs)
        b=QPushButton("Apply component");b.clicked.connect(self.apply_component);l.addWidget(b)
        b=QPushButton("Experiment settings");b.clicked.connect(self.edit_settings);l.addWidget(b)
        self.plane=QComboBox();self.plane.currentIndexChanged.connect(self.redraw);l.addWidget(QLabel("Computed plane"));l.addWidget(self.plane)
        self.scale=QComboBox();self.scale.addItems(["linear","log","phase"]);self.scale.currentTextChanged.connect(self.redraw);l.addWidget(QLabel("Field display"));l.addWidget(self.scale)
        self.probe=QLabel("Click a computed field to probe.");self.probe.setWordWrap(True);l.addWidget(self.probe)
        self.dock("Inspector",right,Qt.DockWidgetArea.RightDockWidgetArea)
        lower=QTabWidget();self.diagnostics=QPlainTextEdit();self.diagnostics.setReadOnly(True);lower.addTab(self.diagnostics,"Diagnostics & metrics")
        browser=QWidget();l=QVBoxLayout(browser);self.runs=QListWidget();self.runs.currentRowChanged.connect(self.select_run);l.addWidget(self.runs)
        b=QPushButton("Open sealed run");b.clicked.connect(self.open_history);l.addWidget(b)
        b=QPushButton("Seal selected run");b.clicked.connect(self.seal_history);l.addWidget(b)
        b=QPushButton("Pin selected reference");b.clicked.connect(self.pin_reference);l.addWidget(b)
        b=QPushButton("Compare selected to reference");b.clicked.connect(self.compare);l.addWidget(b)
        lower.addTab(browser,"Run history")
        sweep_panel=QWidget();l=QVBoxLayout(sweep_panel);self.sweep_json=QPlainTextEdit('{"path":["elements",0,"focal_m"],"values":[0.08,0.1,0.12]}');l.addWidget(self.sweep_json)
        b=QPushButton("Run parameter sweep");b.clicked.connect(self.start_sweep);l.addWidget(b)
        self.sweep_table=QTableWidget(0,3);self.sweep_table.setHorizontalHeaderLabels(["Parameters","Status","Metric"]);l.addWidget(self.sweep_table);lower.addTab(sweep_panel,"Sweep")
        video_panel=QWidget();l=QVBoxLayout(video_panel);self.video_spec=QPlainTextEdit('{"seconds":10,"fps":30}');l.addWidget(self.video_spec)
        b=QPushButton("Compute keyframes from sweep");b.clicked.connect(self.compute_timeline);l.addWidget(b)
        self.timeline_slider=QSlider(Qt.Orientation.Horizontal);self.timeline_slider.setRange(0,0);self.timeline_slider.valueChanged.connect(self.preview_frame);l.addWidget(self.timeline_slider)
        self.timeline_label=QLabel("Computed parameter keyframes; no optical-time interpolation");l.addWidget(self.timeline_label)
        b=QPushButton("Render local MP4");b.clicked.connect(self.start_video);l.addWidget(b);lower.addTab(video_panel,"Animation")
        self.dock("Analysis",lower,Qt.DockWidgetArea.BottomDockWidgetArea)
        project_menu=self.menuBar().addMenu("Project")
        for action in self.toolbar.actions():
            if action.text() and not action.isSeparator():project_menu.addAction(action)
        view_menu=self.menuBar().addMenu("View")
        for dock in self.dock_widgets:view_menu.addAction(dock.toggleViewAction())
        view_menu.addSeparator();focus=view_menu.addAction("Focus plot");focus.triggered.connect(self.focus_plot)
        if self.compact_plot:self.focus_plot()
        self.compare_canvas=FigureCanvasQTAgg(Figure(figsize=(8,4)));self.tabs.addTab(self.compare_canvas,"Comparison")
        self.statusBar().showMessage("Local CPU • SI • No network required")
        self.refresh();self.undo_stack.setClean()

    def action(self,title,fn,key=None):
        a=QAction(title,self);a.triggered.connect(fn)
        if key:a.setShortcut(QKeySequence(key))
        self.toolbar.addAction(a);return a

    def dock(self,title,widget,area):
        d=QDockWidget(title,self);d.setObjectName(title);d.setWidget(widget);self.addDockWidget(area,d);self.dock_widgets.append(d);return d

    def focus_plot(self):
        for dock in self.dock_widgets:dock.hide()
        self.statusBar().showMessage("Plot focus • restore Components, Inspector or Analysis from View")

    def current(self):
        i=max(0,self.experiments.currentIndex());return self.project.experiments[i]

    def data(self):return self.project.model_dump(mode="json")

    def current_dict(self,data):return data["experiments"][max(0,self.experiments.currentIndex())]

    def commit(self,data,title):
        try:new=validate(data)
        except Exception as e:self.error(e);return False
        if new==self.project:return True
        self.undo_stack.push(Revision(self,self.project,new,title));return True

    def apply_revision(self,p):
        self.project=p;self.revision+=1;self.result=None;self.timeline=[];self.timeline_slider.setRange(0,0);self.refresh()
        self.statusBar().showMessage("Revision updated; run to recompute")

    def refresh(self):
        selected=self.experiments.currentText();self.experiments.blockSignals(True);self.experiments.clear()
        self.experiments.addItems([e.id for e in self.project.experiments]);self.experiments.setCurrentIndex(max(0,self.experiments.findText(selected)));self.experiments.blockSignals(False)
        self.editor.setPlainText(json.dumps(self.data(),ensure_ascii=False,indent=2))
        self.refresh_objects();self.redraw()

    def refresh_objects(self):
        e=self.current();mode=e.mode;self.palette.clear()
        kinds={"ray":["single","point_fan","collimated_line","mirror","interface","lens","stop","detector","circle","prism"],
               "scalar_wave":["detector","slit","double_slit","circle","annulus","rectangle","amplitude_grating","phase_grating","lens","source-component"],
               "polarization":["polarizer","quarter_wave","half_wave","retarder","ensemble-mode"],"paraxial":["space","lens","surface","interface"]}
        self.palette.addItems(kinds[mode]);self.objects.clear()
        data=self.current_dict(self.data())
        for field in ("sources","elements","planes","steps","components","ensemble"):
            for i,obj in enumerate(data.get(field,[])):
                self.objects.addItem(f"{field}:{i}  {obj.get('id',obj.get('kind','source'))}")
        if self.objects.count():self.objects.setCurrentRow(0)

    def selection(self):
        item=self.objects.currentItem()
        if item is None:return None
        field,i=item.text().split("  ",1)[0].split(":");return field,int(i)

    def select_object(self,_=None):
        sel=self.selection()
        if sel:
            field,i=sel;obj=self.current_dict(self.data())[field][i];self.selected_id=obj.get("id")
            self.inspector.setPlainText(json.dumps(obj,indent=2));self.properties.set_values(obj)
        else:self.inspector.clear();self.properties.set_values({});self.selected_id=None

    def apply_component(self):
        sel=self.selection()
        if not sel:return
        try:
            data=self.data();field,i=sel;self.current_dict(data)[field][i]=self.properties.values() if self.property_tabs.currentIndex()==0 else json.loads(self.inspector.toPlainText())
            self.commit(data,"Edit optical component")
        except Exception as e:self.error(e)

    def edit_settings(self):
        data=self.data();e=self.current_dict(data)
        settings={k:v for k,v in e.items() if k not in ("id","mode","elements","sources","planes","steps","components","ensemble")}
        dialog=QDialog(self);dialog.setWindowTitle("Experiment settings (SI internally)");dialog.resize(500,500)
        layout=QVBoxLayout(dialog);form=PropertyForm();form.set_values(settings);layout.addWidget(form)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);layout.addWidget(buttons)
        if dialog.exec():
            try:e.update(form.values());self.commit(data,"Edit experiment settings")
            except Exception as exc:self.error(exc)

    def apply_json(self):
        try:self.commit(json.loads(self.editor.toPlainText()),"Edit project source")
        except Exception as e:self.error(e)

    def add_component(self):
        data=self.data();e=self.current_dict(data);kind=self.palette.currentText();ident=kind+"-"+uuid.uuid4().hex[:6]
        mode=e["mode"]
        if mode=="ray":
            z0,z1,x0,x1=e["bounds_m"];z=(z0+z1)/2;x=(x0+x1)/2;h=(x1-x0)*.12
            if kind in ("single","point_fan","collimated_line"):
                field="sources";obj={"id":ident,"kind":kind,"p":[z0+(z1-z0)*.1,x],"count":1 if kind=="single" else 21,"spread_rad":.3,"width_m":h}
            else:
                field="elements";obj={"id":ident,"kind":kind,"a":[z,x-h],"b":[z,x+h]}
                if kind in ("circle","prism"):
                    if not any(m["id"]=="glass" for m in data["materials"]):data["materials"].append({"id":"glass","kind":"constant","n":1.5})
                    obj={"id":ident,"kind":kind,"inside":"glass","outside":"vacuum"}
                    if kind=="circle":obj.update(center=[z,x],radius_m=h/2)
                    else:obj.update(vertices=[[z-h/2,x-h/2],[z+h/2,x],[z-h/2,x+h/2]])
        elif mode=="scalar_wave":
            if kind=="source-component":
                field="components";obj={"id":ident,"source":copy.deepcopy(e["source"]),"phase_rad":0.,"weight":1.}
                e[field].append(obj);self.commit(data,"Insert source component");return
            field="planes";obj={"id":ident,"kind":kind,"z_m":e["planes"][-1]["z_m"] if e["planes"] else 0.}
            if kind!="detector" and e["propagation"]["method"] in ("fraunhofer","focal_plane"):
                obj["z_m"]=0.;e[field].insert(0,obj);self.commit(data,"Insert pupil element");return
        elif mode=="polarization":
            if kind=="ensemble-mode":field="ensemble";obj={"id":ident,"vector":[[1.,0.],[0.,0.]],"weight":1.}
            else:field="elements";obj={"id":ident,"kind":kind,"angle_rad":0.}
        else:field="steps";obj={"kind":kind,"distance_m":.1}
        e[field].append(obj);self.commit(data,"Insert "+kind)

    def selected_components(self):
        found=[]
        for item in self.objects.selectedItems():
            field,i=item.text().split("  ",1)[0].split(":");found.append((field,int(i)))
        return found or ([self.selection()] if self.selection() else [])

    def transform_components(self,rotation=0.,scale=1.):
        if self.current().mode!="ray":self.error("Rotation and scaling apply to ray geometry");return
        data=self.data();e=self.current_dict(data);c,s=math.cos(rotation),math.sin(rotation);R=np.array([[c,-s],[s,c]])
        for field,i in self.selected_components():
            obj=e[field][i]
            if "a" in obj:keys=["a","b"];points=np.array([obj[k] for k in keys]);center=points.mean(axis=0);points=(points-center)@R.T*scale+center
            elif "vertices" in obj:
                points=np.array(obj["vertices"]);center=points.mean(axis=0);obj["vertices"]=((points-center)@R.T*scale+center).tolist();continue
            elif "center" in obj:obj["radius_m"]*=scale;continue
            elif "p" in obj:obj["angle_rad"]+=rotation;obj["width_m"]*=scale;continue
            else:continue
            for key,point in zip(keys,points):obj[key]=point.tolist()
        self.commit(data,"Transform optical geometry")

    def rotate_component(self):
        v,ok=QInputDialog.getDouble(self,"Rotate","Angle (degrees)",0.,-360.,360.,3)
        if ok:self.transform_components(math.radians(v))

    def resize_component(self):
        v,ok=QInputDialog.getDouble(self,"Resize","Scale factor",1.,.01,100.,3)
        if ok:self.transform_components(scale=v)

    def duplicate(self):
        sel=self.selection()
        if not sel:return
        data=self.data();field,i=sel;e=self.current_dict(data);obj=copy.deepcopy(e[field][i])
        if "id" in obj:obj["id"]=obj["id"]+"-"+uuid.uuid4().hex[:4]
        if e["mode"]=="ray":
            if "a" in obj:
                for k in ("a","b"):obj[k][0]+=.01
            elif "center" in obj:obj["center"][0]+=.01
            elif "vertices" in obj:
                for v in obj["vertices"]:v[0]+=.01
            elif "p" in obj:obj["p"][0]+=.01
        e[field].insert(i+1,obj);self.commit(data,"Duplicate component")

    def delete(self):
        sel=self.selection()
        if not sel:return
        data=self.data();field,i=sel;self.current_dict(data)[field].pop(i);self.commit(data,"Delete component")

    def reorder(self,delta):
        sel=self.selection()
        if not sel:return
        data=self.data();field,i=sel;arr=self.current_dict(data)[field];j=i+delta
        if 0<=j<len(arr):arr[i],arr[j]=arr[j],arr[i];self.commit(data,"Reorder components")

    def change_experiment(self,_=None):
        if self.experiments.currentIndex()<0:return
        self.revision+=1;self.result=None;self.timeline=[];self.timeline_slider.setRange(0,0);self.refresh_objects();self.redraw()

    def redraw(self,*_):
        if self.canvas:
            self.canvas._draw_pending=False
            self.plotlayout.removeWidget(self.nav);self.nav.hide();self.nav.deleteLater()
            self.plotlayout.removeWidget(self.canvas);self.canvas.hide();self.canvas.deleteLater()
        if self.result:
            plane=self.plane.currentText() or None
            if self.result.manifest["mode"]=="scalar_wave" and plane not in self.result.arrays:plane=None
            fig=figure(self.result,plane=plane,size=(7,8) if self.compact_plot else (8,4.5),dpi=110,scale=self.scale.currentText(),stacked=self.compact_plot)
        else:
            fig=Figure(figsize=(8,4.5),layout="constrained");ax=fig.add_subplot(111)
            e=self.current()
            if e.mode=="ray":
                data=self.current_dict(self.data())
                for obj in data["elements"]:
                    if "a" in obj:xx,yy=np.asarray([obj["a"],obj["b"]]).T;ax.plot(xx,yy,lw=3,picker=6,label=obj["id"])
                    elif "vertices" in obj:
                        vs=obj["vertices"]+[obj["vertices"][0]];xx,yy=np.asarray(vs).T;ax.plot(xx,yy,label=obj["id"])
                    else:
                        from matplotlib.patches import Circle
                        ax.add_patch(Circle(obj["center"],obj["radius_m"],fill=False,label=obj["id"]))
                for s in data["sources"]:ax.scatter(*s["p"],marker=">",label=s["id"])
                z0,z1,x0,x1=e.bounds_m;ax.set(xlim=(z0,z1),ylim=(x0,x1),xlabel="z (m)",ylabel="x (m)",title="Editable bench — select component and drag");ax.set_aspect("equal")
                if len(data["elements"])+len(data["sources"])<12:ax.legend(fontsize=7)
            else:ax.text(.5,.5,"Configure the experiment, then Run",ha="center",va="center",transform=ax.transAxes);ax.axis("off")
        self.canvas=FigureCanvasQTAgg(fig);self.canvas.setMinimumSize(160,160);self.nav=NavigationToolbar2QT(self.canvas,self)
        self.plotlayout.addWidget(self.nav);self.plotlayout.addWidget(self.canvas,1)
        self.canvas.mpl_connect("button_press_event",self.press_plot);self.canvas.mpl_connect("button_release_event",self.release_plot)

    def press_plot(self,event):
        if event.inaxes is None or event.xdata is None or self.nav.mode:return
        if self.result and self.result.manifest["mode"]=="scalar_wave" and event.inaxes==self.canvas.figure.axes[0]:
            from .numeric import axes
            plane=self.plane.currentText() or list(self.result.arrays)[-1];f=self.result.intensity(plane);x,y=axes(f.grid)
            i=int(np.argmin(abs(y-event.ydata)));j=int(np.argmin(abs(x-event.xdata)));v=f.values[i,j]
            self.probe.setText(f"x={x[j]:.6g} m; y={y[i]:.6g} m; I={v:.6g}" + ("; phase undefined" if self.result.record.get("representation")=="intensity_grid" else f"; U={self.result.field(plane).values[i,j]:.6g}"));return
        if self.current().mode=="ray" and event.inaxes==self.canvas.figure.axes[0] and self.selection():
            self.drag=(event.xdata,event.ydata,self.selected_components(),self.revision)
            if self.result:
                rows=self.result.record["segments"]
                if rows:
                    p=np.array([event.xdata,event.ydata])
                    def dist(r):
                        a=np.array(r["start_m"]);b=np.array(r["end_m"]);v=b-a
                        return np.linalg.norm(p-a-v*np.clip((p-a)@v/max(v@v,1e-30),0,1))
                    hit=min(rows,key=dist);events=[e for e in self.result.record["events"] if e["ray_id"]==hit["id"]]
                    self.probe.setText(f"{hit['id']}: {hit['power_W']:.5g} W; OPL {hit['opl_m']:.5g} m; "+str(events))
                    for line in list(event.inaxes.lines):
                        if line.get_gid()=="selected-ray":line.remove()
                    from .ray_selection import related_segments
                    related=related_segments(rows,hit["id"])
                    for row in rows:
                        if row["id"] in related:
                            xy=np.array([row["start_m"],row["end_m"]]);line,=event.inaxes.plot(xy[:,0],xy[:,1],color="#007f99",lw=2,zorder=10);line.set_gid("selected-ray")
                    self.canvas.draw_idle()

    def release_plot(self,event):
        if self.drag is None:return
        x,y,sel,rev=self.drag;self.drag=None
        if rev!=self.revision or event.xdata is None or event.ydata is None:return
        dz,dx=event.xdata-x,event.ydata-y
        if abs(dz)+abs(dx)<1e-9:return
        if self.snap.isChecked():dz,dx=round(dz/.001)*.001,round(dx/.001)*.001
        data=self.data()
        def shift(p):return [p[0]+dz,p[1]+dx]
        for field,i in sel:
            obj=self.current_dict(data)[field][i]
            for k in ("a","b","p","center"):
                if k in obj:obj[k]=shift(obj[k])
            if "vertices" in obj:obj["vertices"]=[shift(p) for p in obj["vertices"]]
        self.commit(data,"Translate component")

    def start_worker(self,operation):
        if self.thread is not None:return
        self.stop=threading.Event();self.thread=QThread();self.worker=Worker(self.revision,operation,self.stop)
        self.worker.moveToThread(self.thread);self.thread.started.connect(self.worker.execute)
        self.worker.progress.connect(self.on_progress)
        self.worker.finished.connect(self.finished);self.worker.finished.connect(self.thread.quit)
        self.worker.finished.connect(self.worker.deleteLater);self.thread.finished.connect(self.thread_done)
        self.run_action.setEnabled(False);self.cancel_action.setEnabled(True);self.progress.setValue(0);self.thread.start()

    @Slot(float)
    def on_progress(self,p):self.progress.setValue(int(p*100))

    def start_run(self):
        p=self.project;e=self.current().id
        self.start_worker(lambda cancel,progress:run(p,e,cancel=cancel,progress=progress))

    def cancel(self):
        if self.stop:self.stop.set();self.statusBar().showMessage("Cancellation pending")

    @Slot(int,object,object)
    def finished(self,revision,result,error):
        if revision!=self.revision or (self.stop and self.stop.is_set()):self.statusBar().showMessage("Stale or cancelled result discarded");return
        if error:self.statusBar().showMessage(error);self.diagnostics.setPlainText(error);return
        if hasattr(result,"manifest"):
            self.add_history(result)
        elif isinstance(result,dict) and "timeline" in result:
            self.timeline=result["timeline"];self.timeline_slider.setRange(0,len(self.timeline)-1);self.timeline_slider.setValue(0);self.preview_frame(0)
        elif isinstance(result,list):
            self.sweep_rows=result;self.sweep_table.setRowCount(len(result))
            for i,row in enumerate(result):
                for j,v in enumerate((row.get("value"),row.get("status"),row.get("metric",row.get("reason")))):
                    self.sweep_table.setItem(i,j,QTableWidgetItem(str(v)))
            self.diagnostics.setPlainText(json.dumps(result,indent=2,default=str))
        else:self.diagnostics.setPlainText(json.dumps(result,indent=2,default=str))
        self.statusBar().showMessage("Operation completed")

    def thread_done(self):
        self.thread.deleteLater();self.thread=None;self.worker=None;self.stop=None
        self.run_action.setEnabled(True);self.cancel_action.setEnabled(False)

    def show_result(self,r):
        self.result=r;self.plane.blockSignals(True);self.plane.clear()
        if r.arrays:self.plane.addItems(list(r.arrays));self.plane.setCurrentIndex(self.plane.count()-1)
        self.plane.blockSignals(False);record=r.record
        self.diagnostics.setPlainText(json.dumps({k:v for k,v in record.items() if k not in ("segments","events")},indent=2,ensure_ascii=False));self.redraw()

    def add_history(self,result):
        self.history.append(result);self.runs.blockSignals(True)
        self.runs.addItem(result.manifest["experiment_id"]+" • "+result.manifest["run_id"][:8])
        while len(self.history)>1 and (len(self.history)>32 or sum(r.memory_bytes for r in self.history)>256*1024**2):
            self.history.pop(0);self.runs.takeItem(0)
        self.runs.blockSignals(False);self.runs.setCurrentRow(len(self.history)-1);self.show_result(result)

    def select_run(self,index):
        if 0<=index<len(self.history):self.show_result(self.history[index])

    def seal_history(self):
        if self.result is None:self.error("Compute or select a result first");return
        parent=QFileDialog.getExistingDirectory(self,"Choose run parent directory")
        if parent:
            try:
                from .storage import seal_run
                m=self.result.manifest;dest=Path(parent)/m["run_id"]
                seal_run(dest,m,self.result.arrays);self.statusBar().showMessage(str(dest))
            except Exception as e:self.error(e)

    def open_history(self):
        path=QFileDialog.getExistingDirectory(self,"Open sealed run")
        if path:
            try:self.add_history(open_run(path))
            except Exception as e:self.error(e)

    def pin_reference(self):
        if self.result is None:self.error("Select a computed run");return
        self.reference=self.result;self.statusBar().showMessage("Reference pinned: "+self.reference.manifest["run_id"][:8])

    def compare(self):
        a,b=self.reference,self.result
        if a is None or b is None:self.error("Pin a reference, then select a result");return
        if a.manifest["mode"]!=b.manifest["mode"]:self.error("Comparison requires the same scientific model");return
        fig=self.compare_canvas.figure;fig.clear();ax=fig.add_subplot(111)
        mode=a.manifest["mode"]
        if mode=="scalar_wave":
            if a.record["normalization"]!=b.record["normalization"]:self.error("Comparison requires matching normalization");return
            for r,label in ((a,"Reference"),(b,"Selected")):
                plane=list(r.arrays)[-1];x,y=r.profile(plane);ax.plot(x,y,label=f"{label} • {r.record['wavelength_m']*1e9:.2f} nm")
            ax.set(xlabel="x (m)",ylabel="Intensity (W/m²)" if a.record["normalization"]=="power_W" else "Normalized intensity")
        elif mode=="ray":
            for r,label in ((a,"Reference"),(b,"Selected")):
                for name,d in r.record["detectors"].items():
                    dx=d["length_m"]/len(d["bins_W"]);ax.step((np.arange(len(d["bins_W"]))+.5)*dx,np.array(d["bins_W"])/dx,label=label+" "+name)
            ax.set(xlabel="Detector coordinate (m)",ylabel="Line power density (W/m)")
        elif mode=="polarization":
            for r,label,offset in ((a,"Reference",-.18),(b,"Selected",.18)):
                ax.bar(np.arange(4)+offset,r.record["elements"][-1]["stokes"],width=.36,label=label)
            ax.set_xticks(range(4),["S0","S1","S2","S3"])
        else:
            for r,label,offset in ((a,"Reference",-.18),(b,"Selected",.18)):
                names=["image_distance_m","effective_focal_m","back_focal_m"]
                ax.bar(np.arange(3)+offset,[r.record[k] if r.record[k] is not None else np.nan for k in names],width=.36,label=label)
            ax.set_xticks(range(3),["Image","Effective focal","Back focal"]);ax.set_ylabel("Distance (m)")
        if ax.has_data():ax.legend()
        else:ax.text(.5,.5,"No comparable detector data",ha="center",transform=ax.transAxes)
        ax.grid(alpha=.2);fig.tight_layout();self.compare_canvas.draw();self.tabs.setCurrentWidget(self.compare_canvas)
        def compact(r):
            return {"id":r.manifest["experiment_id"],"hash":r.manifest["configuration_sha256"],"metrics":r.record.get("metrics",r.record.get("elements",r.record.get("matrix"))),"units":"SI"}
        self.diagnostics.setPlainText(json.dumps({"reference":compact(a),"comparison":compact(b)},indent=2))

    def compute_timeline(self):
        try:
            from .sweeps import timeline_frames
            spec=json.loads(self.sweep_json.toPlainText());spec["experiment"]=self.current().id;p=self.project
            self.start_worker(lambda cancel,progress:{"timeline":timeline_frames(p,spec,cancel,progress)})
        except Exception as e:self.error(e)

    def preview_frame(self,i):
        if 0<=i<len(self.timeline):
            self.show_result(self.timeline[i]);self.timeline_label.setText(f"Computed keyframe {i+1}/{len(self.timeline)} (display index)")
            self.tabs.setCurrentWidget(self.plot)

    def start_sweep(self):
        try:
            spec=json.loads(self.sweep_json.toPlainText());spec["experiment"]=self.current().id
            path=QFileDialog.getExistingDirectory(self,"Choose sweep parent directory")
            if not path:return
            p=self.project;dest=Path(path)/("sweep-"+uuid.uuid4().hex[:8])
            self.start_worker(lambda cancel,progress:sweep(p,spec,dest,cancel,progress))
        except Exception as e:self.error(e)

    def start_video(self):
        if self.result is None:self.error("Compute a result first");return
        path,_=QFileDialog.getSaveFileName(self,"Render MP4","","MP4 (*.mp4)")
        if not path:return
        try:
            spec=json.loads(self.video_spec.toPlainText());r=self.result
            frames=self.timeline.copy() if self.timeline else (self.history.copy() if spec.get("use_history") else None)
            self.start_worker(lambda cancel,progress: str(render_video(r,path,seconds=spec.get("seconds",10),fps=spec.get("fps",30),cancel=cancel,progress=progress,frames=frames)))
        except Exception as e:self.error(e)

    def export_dialog(self):
        if self.result is None:self.error("Compute a result first");return
        fmt,ok=QInputDialog.getItem(self,"Export","Format",["svg","png","csv","json","npz","events","detector","metrics"],0,False)
        if not ok:return
        suffix="csv" if fmt in ("events","detector","metrics") else fmt
        path,_=QFileDialog.getSaveFileName(self,"Export","result."+suffix,f"{suffix.upper()} (*.{suffix})")
        if path:
            try:export(self.result,fmt,path,plane=self.plane.currentText() or None)
            except Exception as e:self.error(e)

    def maybe_save(self):
        if self.undo_stack.isClean():return True
        answer=QMessageBox.question(self,"Unsaved project","Save changes?",QMessageBox.StandardButton.Save|QMessageBox.StandardButton.Discard|QMessageBox.StandardButton.Cancel)
        if answer==QMessageBox.StandardButton.Cancel:return False
        if answer==QMessageBox.StandardButton.Save:return self.save()
        return True

    def new_project(self):
        if not self.maybe_save():return
        mode,ok=QInputDialog.getItem(self,"New optical project","Model",["ray","scalar_wave","polarization","paraxial"],0,False)
        if ok:self.path=None;self.apply_revision(default_project(mode));self.undo_stack.clear();self.undo_stack.setClean()

    def open_project(self):
        if not self.maybe_save():return
        path,_=QFileDialog.getOpenFileName(self,"Open optical project",self.settings.value("last_path",""),"AetherOptics (*.json)")
        if path:
            try:self.apply_revision(load_project(path));self.path=Path(path);self.settings.setValue("last_path",path);self.undo_stack.clear();self.undo_stack.setClean()
            except Exception as e:self.error(e)

    def save(self):
        if self.path is None:return self.save_as()
        try:save_project(self.project,self.path);self.undo_stack.setClean();return True
        except Exception as e:self.error(e);return False

    def save_as(self):
        path,_=QFileDialog.getSaveFileName(self,"Save optical project","project.aopt.json","AetherOptics (*.json)")
        if not path:return False
        old=self.path;self.path=Path(path)
        if self.save():return True
        self.path=old;return False

    def error(self,e):QMessageBox.warning(self,"AetherOptics",str(e))

    def closeEvent(self,event):
        if self.thread is not None:self.cancel();event.ignore();self.statusBar().showMessage("Wait for cancellation before closing");return
        if self.maybe_save():event.accept()
        else:event.ignore()

def launch(path=None):
    app=QApplication.instance() or QApplication([])
    w=Studio(load_project(path) if path else None);w.path=Path(path) if path else None;w.show()
    return app.exec()
