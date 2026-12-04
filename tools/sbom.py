"""Inventory of installed distributions, without guessed license IDs."""
import importlib.metadata as md,json,sys
from pathlib import Path
from urllib.parse import quote

def main(path):
    components=[]
    for d in sorted(md.distributions(),key=lambda d:(d.metadata.get("Name") or "").lower()):
        name=d.metadata.get("Name")
        if not name:continue
        row={"type":"library","name":name,"version":d.version,"purl":f"pkg:pypi/{quote(name.lower().replace('_','-'))}@{quote(d.version)}"}
        expression=d.metadata.get("License-Expression")
        lic=d.metadata.get("License")
        classifiers=[x for x in d.metadata.get_all("Classifier",[]) if x.startswith("License ::")]
        if expression:row["licenses"]=[{"expression":expression}]
        elif lic and lic.strip().upper()!="UNKNOWN":row["licenses"]=[{"license":{"name":lic.strip()[:500]}}]
        elif classifiers:row["licenses"]=[{"license":{"name":classifiers[0]}}]
        if d.metadata.get("Home-page"):row["properties"]=[{"name":"pypi:homepage","value":d.metadata["Home-page"]}]
        components.append(row)
    Path(path).write_text(json.dumps({"bomFormat":"CycloneDX","specVersion":"1.5","version":1,"components":components},indent=2),encoding="utf-8")

if __name__=="__main__":main(sys.argv[1])
