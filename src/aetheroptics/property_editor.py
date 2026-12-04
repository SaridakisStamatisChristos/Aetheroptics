"""Unit-aware typed Qt property forms. Scientific values remain SI."""
import copy,math
from PySide6.QtWidgets import QWidget,QFormLayout,QLineEdit,QComboBox,QScrollArea,QVBoxLayout,QLabel
from PySide6.QtCore import Qt

ENUMS={
    "method":["asm","fresnel","fraunhofer","focal_plane"],
    "sampling_policy":["warn","strict"],"evanescent_policy":["decay","discard"],
    "normalization":["power_W","normalized"],"composition":["coherent","incoherent"],
    "behavior":["absorb","observe"],"polarization":["unpolarized","s","p"],
    "padding_factor":["1","2","4"]
}

def leaves(data,path=()):
    if isinstance(data,dict):
        for k,v in data.items():yield from leaves(v,path+(k,))
    elif isinstance(data,list):
        for i,v in enumerate(data):yield from leaves(v,path+(i,))
    elif type(data) in (str,int,float,bool):yield path,data

def unit_for(path):
    key=next((x for x in reversed(path) if isinstance(x,str)),"")
    if key=="wavelength_m":return 1e9,"nm"
    if key.endswith("_m") or key in ("a","b","p","center","vertices"):return 1000.,"mm"
    if key.endswith("_rad"):return 180/math.pi,"°"
    if key.endswith("_W"):return 1.,"W"
    return 1.,""

class PropertyForm(QScrollArea):
    def __init__(self,parent=None):
        super().__init__(parent);self.setWidgetResizable(True);self.data={};self.fields={}
        self.set_values({})
    def set_values(self,data):
        self.data=copy.deepcopy(data);self.fields={}
        panel=QWidget();form=QFormLayout(panel);form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        for path,value in leaves(data):
            if path[-1] in ("id","kind","mode","schema_version","units"):continue
            key=next((x for x in reversed(path) if isinstance(x,str)),"")
            factor,unit=unit_for(path)
            label="/".join(str(x) for x in path).replace("_"," ")
            if unit:label+=" ["+unit+"]"
            if isinstance(value,bool) or key in ENUMS:
                control=QComboBox()
                options=["false","true"] if isinstance(value,bool) else ENUMS[key]
                control.addItems(options);text=str(value).lower() if isinstance(value,bool) else str(value)
                if text not in options:control.addItem(text)
                control.setCurrentText(text)
            else:
                text=repr(float(value)*factor) if type(value) is float else str(value)
                control=QLineEdit(text)
            control.setAccessibleName(label);form.addRow(label,control)
            self.fields[path]=(control,value,text,factor)
        if not self.fields:form.addRow(QLabel("No editable scalar properties."))
        self.setWidget(panel)
    def values(self):
        data=copy.deepcopy(self.data)
        for path,(control,old,original,factor) in self.fields.items():
            text=control.currentText() if isinstance(control,QComboBox) else control.text()
            if text==original:continue
            if type(old) is bool:value=text=="true"
            elif type(old) is int:value=int(text)
            elif type(old) is float:
                value=float(text)/factor
                if not math.isfinite(value):raise ValueError("Nonfinite quantity at "+str(path))
            else:value=text
            target=data
            for key in path[:-1]:target=target[key]
            target[path[-1]]=value
        return data
