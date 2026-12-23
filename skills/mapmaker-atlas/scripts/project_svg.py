"""Project normalized UV points and polylines on a MapMaker clip grid, without depth occlusion."""
import csv
import json
import argparse
from pathlib import Path
from xml.etree import ElementTree as ET
import numpy as np

def project(uv,grid,w,h):
    uv=np.asarray(uv,dtype=float)
    if uv.ndim!=2 or uv.shape[1]!=2 or not np.isfinite(uv).all() or (uv<0).any() or (uv>1).any():
        raise ValueError("Clip geometry to the DEM first. Expected finite Nx2 UV in [0,1].")
    size=np.array(grid.shape[1::-1])-1
    s=uv*size
    ij=np.minimum(s.astype(int),size-1)
    x,y=ij.T
    u,v=(s-ij).T
    q=1-u-v
    z=grid[y,x+1]*np.minimum(u,1-v)[:,None]+grid[y+1,x]*np.minimum(v,1-u)[:,None]
    z+=grid[y,x]*np.maximum(q,0)[:,None]+grid[y+1,x+1]*np.maximum(-q,0)[:,None]
    if not np.isfinite(z).all() or np.any(z[:,2]<=1e-6):
        raise ValueError("Invalid clip coordinates")
    return (z[:,:2]/z[:,2:3]*[1,-1]+1)*[w*.5,h*.5]

def densify(uv,grid):
    # Split at vertical, horizontal and triangle diagonal boundaries, before perspective divide.
    s=uv*(np.array(grid.shape[1::-1])-1)
    tt=[np.arange(len(s),dtype=float)]
    for axis in (s[:,0],s[:,1],s.sum(axis=1)):
        a,b=axis[:-1],axis[1:]
        lo=np.floor(np.minimum(a,b))+1
        count=np.maximum(0,np.ceil(np.maximum(a,b))-lo).astype(int)
        idx=np.repeat(np.arange(len(a)),count)
        edge=lo[idx]+np.arange(len(idx))-np.repeat(count.cumsum()-count,count)
        tt.append(idx+(edge-a[idx])/(b[idx]-a[idx]))
    t=np.unique(np.concatenate(tt))
    i=t.astype(int)
    return uv[i]+(uv[np.minimum(i+1,len(uv)-1)]-uv[i])*(t-i)[:,None]

def crop(points,w,h):
    # Parametric viewport clipping only. Do not cut a path at a projected self-crossing.
    last=None
    for (x,y),(a,b) in zip(points[:-1],points[1:]):
        lo,hi=0.,1.
        dx,dy=a-x,b-y
        for p,q in ((-dx,x),(dx,w-x),(-dy,y),(dy,h-y)):
            if p<0: lo=max(lo,q/p)
            elif p>0: hi=min(hi,q/p)
            elif q<0: hi=-1
        if hi<=lo or (dx==dy==0):
            if dx or dy: last=None
            continue
        start=(x+lo*dx,y+lo*dy)
        end=(x+hi*dx,y+hi*dy)
        s="%.3f,%.3f"%start
        e="%.3f,%.3f"%end
        if s==e:continue
        if s!=last:yield "M"+s
        yield "L"+e
        last=e

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("grid",type=Path)
    ap.add_argument("data",type=Path)
    ap.add_argument("out",type=Path,help="New output directory")
    a=ap.parse_args()
    grid=np.load(a.grid,mmap_mode="r",allow_pickle=False)
    if grid.ndim!=3 or grid.shape[2]!=3 or min(grid.shape[:2])<2:raise ValueError("Expected rows,columns,3")
    data=json.loads(a.data.read_text(encoding="utf-8-sig"))
    w,h=data["size"]
    if not all(isinstance(z,int) and z>0 for z in (w,h)):raise ValueError("Invalid canvas")
    items=data["features"]
    if not items:raise ValueError("Empty input")
    roots={};groups={};ids=set();audit=[]
    for f in items:
        key=str(f["id"]);name=f["name"];group=f["group"];kind=f["kind"]
        if not key or key in ids or not group or not name or kind not in ("point","line"):
            raise ValueError("Missing field, duplicate id or invalid kind: "+key)
        ids.add(key)
        if kind not in roots:
            svg=ET.Element("svg",xmlns="http://www.w3.org/2000/svg",width=f"{w}px",height=f"{h}px",viewBox=f"0 0 {w} {h}")
            ET.SubElement(svg,"rect",id="画板定位_透明",width=str(w),height=str(h),fill="none",stroke="none")
            roots[kind]=svg
        if (kind,group) not in groups:
            groups[kind,group]=ET.SubElement(roots[kind],"g",id="组_"+group)
        node=groups[kind,group]
        gid="对象_"+key
        if any(c.isspace() for c in gid+group):raise ValueError("Use whitespace-free ids and group keys")
        x=y="";path=""
        if kind=="point":
            x,y=project([f["uv"]],grid,w,h)[0]
            visible=0<=x<w and 0<=y<h
        else:
            uv=np.array(f["uv"],float)
            if len(uv)<2:raise ValueError(key+" needs at least two vertices")
            project(uv,grid,w,h)
            path=" ".join(crop(project(densify(uv,grid),grid,w,h),w,h))
            visible=bool(path)
        audit.append([kind,group,key,name,x,y,"图内" if visible else "图外或退化"])
        if not visible:continue
        g=ET.SubElement(node,"g",id=gid)
        ET.SubElement(g,"title").text=name
        if kind=="point":
            ET.SubElement(g,"circle",cx=f"{x:.3f}",cy=f"{y:.3f}",r="3.5",fill="#087571",stroke="#ffffff")
        else:
            width=float(f.get("width",2))
            if not np.isfinite(width) or width<=0:raise ValueError("Invalid width")
            ET.SubElement(g,"path",d=path,fill="none",stroke="#379ecd",**{"stroke-width":str(width),"stroke-linecap":"round","stroke-linejoin":"round"})
    a.out.mkdir(parents=True,exist_ok=False)
    for kind,svg in roots.items():
        ET.ElementTree(svg).write(a.out/(kind+".svg"),encoding="utf-8",xml_declaration=True)
    with (a.out/"audit.csv").open("w",encoding="utf-8-sig",newline="") as fp:
        writer=csv.writer(fp)
        writer.writerow(["类型","组","编号","名称","X_px","Y_px","范围"])
        writer.writerows(audit)
    print("Features",len(audit),"visible",sum(t[-1]=="图内" for t in audit))
if __name__=="__main__":
    main()
