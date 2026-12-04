"""Headless data-driven publication composition, without Qt or pyplot."""
import numpy as np
from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg
from .numeric import axes

def figure(result,plane=None,reveal=1.,size=(12,6.75),dpi=160,scale="linear",stacked=False):
    m=result.manifest;r=m["record"];mode=m["mode"];e=m["configuration"]["experiment"]
    fig=Figure(figsize=size,dpi=dpi,layout="constrained",facecolor="#f4f7fa")
    FigureCanvasAgg(fig)
    fig.suptitle("AETHEROPTICS  /  "+e["id"].replace("-"," ").upper(),fontsize=12 if stacked else 15,fontweight="bold",color="#18354b")
    if mode=="ray":
        ax=fig.add_subplot(211 if stacked else 121);bx=fig.add_subplot(212 if stacked else 122)
        for obj in e["elements"]:
            k=obj["kind"];color={"mirror":"#4d6378","lens":"#008c92","detector":"#bd781b","stop":"#212931","interface":"#6588bf"}.get(k,"#6588bf")
            if k=="circle":
                from matplotlib.patches import Circle
                ax.add_patch(Circle(obj["center"],obj["radius_m"],facecolor="#a4d5e8",alpha=.4,edgecolor=color))
            elif k=="prism":
                from matplotlib.patches import Polygon
                ax.add_patch(Polygon(obj["vertices"],facecolor="#a4d5e8",alpha=.4,edgecolor=color))
            else:
                x,y=np.array([obj["a"],obj["b"]]).T;ax.plot(x,y,lw=3,color=color)
            if k=="circle":p=obj["center"]
            elif k=="prism":p=np.mean(obj["vertices"],axis=0)
            else:p=np.mean([obj["a"],obj["b"]],axis=0)
            ax.annotate(obj["id"],p,xytext=(4,4),textcoords="offset points",fontsize=8)
        from matplotlib.collections import LineCollection
        rows=r["segments"];count=len(rows)*max(0.,min(1.,reveal))
        # Display-only deterministic decimation; raw records/ledgers are untouched.
        total=int(np.ceil(count));indices=np.arange(total)
        if total>4000:indices=np.unique(np.linspace(0,total-1,4000,dtype=int))
        lines=[];colors=[]
        for i in indices:
            row=rows[i];f=max(0.,min(1.,count-i))
            p=np.array(row["start_m"]);q=p+f*(np.array(row["end_m"])-p)
            lines.append([p,q]);colors.append((.70,.36,.09,.25+.65*min(1.,row["power_W"]**.25)))
        if lines:ax.add_collection(LineCollection(lines,colors=colors,linewidths=.8))
        if total>4000:ax.text(.01,.98,f"Display sample: {len(indices)}/{total} segments; full ledger retained",transform=ax.transAxes,va="top",fontsize=8)
        z0,z1,x0,x1=e["bounds_m"];ax.set(xlim=(z0,z1),ylim=(x0,x1),xlabel="z (m)",ylabel="x (m)",title="Planar optical bench");ax.set_aspect("equal",adjustable="box");ax.axhline(0,color=".7",ls="--",lw=.6)
        if r["detectors"]:
            for name,d in r["detectors"].items():
                bins=np.asarray(d["bins_W"]);dx=d["length_m"]/len(bins)
                bx.step((np.arange(len(bins))+.5)*dx,bins/dx,where="mid",label=name)
            bx.legend();bx.set(xlabel="Screen coordinate (m)",ylabel="Line power density (W/m)",title="Detector")
        else:
            labels=["escaped","absorbed","terminal_detectors","pruned","unresolved"]
            bx.barh(labels,[r["ledger"][k] for k in labels]);bx.set(xlabel="Power (W)",title="Power ledger")
        if reveal<1:ax.text(.01,.01,"Explanatory ray reveal",transform=ax.transAxes,fontsize=8)
    elif mode=="scalar_wave":
        plane=plane or list(r["planes"])[-1];f=result.intensity(plane);x,y=axes(f.grid);I=f.values
        ax=fig.add_subplot(211 if stacked else 121);bx=fig.add_subplot(212 if stacked else 122)
        ext=[x[0]-f.grid.dx_m/2,x[-1]+f.grid.dx_m/2,y[0]-f.grid.dy_m/2,y[-1]+f.grid.dy_m/2]
        unit="W/m²" if f.normalization=="power_W" else "normalized intensity"
        if scale=="phase" and r.get("representation")!="intensity_grid":
            u=result.field(plane).values
            image=np.ma.masked_where(~result.phase_mask(plane),np.angle(u));label="Phase (rad)";cmap="twilight"
        elif scale=="log":
            peak=I.max();image=10*np.log10(np.maximum(I/peak,1e-8)) if peak else np.full(I.shape,-80.);label="Relative intensity (dB; floor −80)";cmap="magma"
        else:image=I;label=unit;cmap="magma"
        if scale=="phase" and r.get("representation")=="intensity_grid":label=unit+" (phase undefined)"
        im=ax.imshow(image,origin="lower",extent=ext,cmap=cmap,interpolation="nearest",aspect="equal")
        if scale=="log":im.set_clim(-80,0)
        fig.colorbar(im,ax=ax,label=label);ax.set(xlabel="x (m)",ylabel="y (m)",title=plane)
        px,py=result.profile(plane);bx.plot(px,py,color="#008c92");bx.set(xlabel="x (m)",ylabel=unit,title="Central intensity profile")
        bx.text(.04,.96,f"λ₀ = {f.wavelength_m*1e9:.2f} nm\nIntegral = {r['metrics'][plane]['power']:.5g}",transform=bx.transAxes,va="top")
    elif mode=="polarization":
        ax=fig.add_subplot(211 if stacked else 121);bx=fig.add_subplot(212 if stacked else 122)
        rows=r["elements"];j=min(len(rows)-1,int(max(0.,min(1.,reveal))*(len(rows)-1)))
        for k,style in ((0,"--"),(j,"-")):
            ell=rows[k]["ellipse"]
            if ell is not None:
                x,y=np.array(ell).T;ax.plot(x,y,style,label=rows[k]["id"])
        if ax.lines:ax.legend()
        else:ax.text(.5,.5,"Incoherent mixture / zero state",ha="center",transform=ax.transAxes)
        ax.set(xlabel="Ex (normalized)",ylabel="Ey (normalized)",title="Polarization ellipse");ax.set_aspect("equal")
        bx.bar(["S0","S1","S2","S3"],rows[j]["stokes"],color=["#18354b","#008c92","#bd781b","#6588bf"]);bx.set(title=rows[j]["id"],ylabel="Stokes (normalized)")
    else:
        ax=fig.add_subplot(111);ax.axis("off")
        mat=np.array(r["matrix"])
        ax.table(cellText=[[f"{x:.8g}" for x in row] for row in mat],loc="center",cellLoc="center",bbox=[.35,.35,.3,.3])
        ax.text(.5,.78,"Reduced-angle ABCD matrix",ha="center",fontsize=18)
        ax.text(.5,.18,f"Image distance: {r['image_distance_m']} m   |   Magnification: {r['magnification']}",ha="center")
    status="Sampling/model warnings: "+", ".join(r.get("warnings",[])) if r.get("warnings") else "Declared model • SI axes • CPU computation"
    fig.supxlabel(status,fontsize=8,color="#526473")
    for a in fig.axes:a.tick_params(labelsize=8);a.grid(alpha=.15)
    return fig
