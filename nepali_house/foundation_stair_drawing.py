"""Foundation and staircase sheets based on the model geometry and trial checks."""
import math

import ezdxf
from ezdxf.enums import TextEntityAlignment
from shapely.geometry import Polygon, LineString, box
from shapely.ops import unary_union

LAYERS = {"FD_OUTLINE": 7, "FD_GRID": 8, "FD_DIM": 3, "FD_BAR": 1, "FD_DIST": 4, "FD_TEXT": 7,
          "FD_CONCEPT": 6}


def draw_foundation_stairs(doc, b, report, origin=(0, 0)):
    from .agents.etabs import structural_model
    s = structural_model(b)
    m = doc.modelspace()
    for layer, color in LAYERS.items():
        if layer not in doc.layers:
            doc.layers.add(layer, color=color)
    ox, top = origin

    def line(a, c, layer="FD_OUTLINE"):
        m.add_line(a, c, dxfattribs={"layer": layer})

    def poly(pts, layer="FD_OUTLINE", close=True):
        m.add_lwpolyline(pts, close=close, dxfattribs={"layer": layer})

    def rect(x, y, w, h, layer="FD_OUTLINE"):
        poly([(x,y),(x+w,y),(x+w,y+h),(x,y+h)], layer)

    def txt(value, x, y, h=0.18, center=False, right=False):
        e = m.add_text(str(value), height=h, dxfattribs={"layer": "FD_TEXT"})
        alignment = TextEntityAlignment.MIDDLE_CENTER if center else TextEntityAlignment.LEFT
        e.set_placement((x,y), align=TextEntityAlignment.RIGHT if right else alignment)

    def circle(x,y,r,layer="FD_GRID"):
        m.add_circle((x,y),r,dxfattribs={"layer": layer})

    def dashed(a,c,segment=0.35):
        length=math.dist(a,c)
        if length < 1e-8:
            return
        n=math.ceil(length/segment)
        for i in range(0,n,2):
            p=lambda t: (a[0]+(c[0]-a[0])*t/length,a[1]+(c[1]-a[1])*t/length)
            line(p(i*segment),p(min((i+1)*segment,length)),"FD_GRID")

    def dim_h(a,c,y,label):
        line((a,y),(c,y),"FD_DIM")
        for x in (a,c):
            line((x-0.12,y-0.12),(x+0.12,y+0.12),"FD_DIM")
        txt(label,(a+c)/2,y+0.16,0.15,True)

    def dim_v(a,c,x,label):
        line((x,a),(x,c),"FD_DIM")
        for y in (a,c):
            line((x-0.12,y-0.12),(x+0.12,y+0.12),"FD_DIM")
        txt(label,x+0.15,(a+c)/2,0.15)

    def frame(y,w,h,title,sheet,note):
        rect(ox,y-h,w,h)
        rect(ox,y-h,w,1.4)
        txt(b.brief.name+"  |  Owner: "+(b.brief.owner or "Not specified"),ox+0.3,y-h+0.82,0.21)
        txt(title+"  |  "+sheet+"  |  PRELIMINARY - ENGINEER REVIEW",ox+0.3,y-h+0.25,0.18)
        txt(note,ox+0.4,y-0.65,0.24)

    data=report.get("surface_foundation_checks", {})
    arrangements=data.get("foundation_layout", {}).get("arrangements", [])
    review_marks={pad: item["mark"] for item in arrangements for pad in item["pads"]}
    footings=data.get("footings", [])
    if not footings:
        bases={}
        for r in report["iterations"][-1]["members"]:
            g=r["geometry"]
            if g["kind"] != "column":
                continue
            for p in (g["start"],g["end"]):
                if abs(p[2]) < 1e-5:
                    bases[tuple(round(v,4) for v in p[:2])]=r["width_mm"]/1000
        footings=[{"tag":f"F{i}","x":xy[0],"y":xy[1],"column_m":size,"status":"design pending"}
                  for i,(xy,size) in enumerate(sorted(bases.items()),1)]
    cols={}
    for r in report["iterations"][-1]["members"]:
        g=r["geometry"]
        if g["kind"] == "column":
            for p in (g["start"],g["end"]):
                if abs(p[2]) < 1e-5:
                    cols[tuple(round(v,4) for v in p[:2])]=r["width_mm"]/1000
    xs,ys=s["xs"],s["ys"]
    margin=max([f.get("size_m") or 0 for f in footings]+[1])/2+1.8
    pw=max(xs)-min(xs)+2*margin+2
    concept_height=1.15+len(arrangements)*0.8 if arrangements else 0
    ph=max(max(ys)-min(ys)+2*margin+4, 6+len(footings)*0.43+concept_height)
    sheet_w=max(27,pw+13)
    groups={}
    for f in footings:
        key=(f.get("size_m"),f.get("trial_thickness_m"),f.get("column_m",cols.get((round(f["x"],4),round(f["y"],4)),s["col"])),
             f.get("bar_diameter_mm"),f.get("bar_spacing_mm"),f["tag"] in review_marks)
        groups.setdefault(key,[]).append(f)
    detail_rows=math.ceil(len(groups)/2)
    height=ph+detail_rows*8+3
    frame(top,sheet_w,height,"Foundation plan and sections","F-01","FOUNDATION PLAN  |  Grid dimensions in mm")
    panel_bottom=top-ph+0.55
    rect(ox+0.3,panel_bottom,pw-0.4,top-1.15-panel_bottom)
    rect(ox+pw+0.1,panel_bottom,sheet_w-pw-0.4,top-1.15-panel_bottom)
    px=ox+margin+0.6-min(xs)
    py=top-2.0-margin-max(ys)
    for x in xs:
        dashed((px+x,py+min(ys)-margin+0.3),(px+x,py+max(ys)+margin-0.3))
    for y in ys:
        dashed((px+min(xs)-margin+0.3,py+y),(px+max(xs)+margin-0.3,py+y))
    for i,x in enumerate(xs):
        for y in (py+min(ys)-margin+0.2,py+max(ys)+margin-0.2):
            circle(px+x,y,0.25); txt(chr(65+i) if i<26 else str(i+1),px+x,y,0.17,True)
    for i,y in enumerate(ys):
        for x in (px+min(xs)-margin+0.2,px+max(xs)+margin-0.2):
            circle(x,py+y,0.25); txt(str(i+1),x,py+y,0.17,True)
    for a,c in zip(xs,xs[1:]):
        dim_h(px+a,px+c,py+max(ys)+margin-0.8,f"{(c-a)*1000:.0f}")
    for a,c in zip(ys,ys[1:]):
        dim_v(py+a,py+c,px+min(xs)-margin+0.8,f"{(c-a)*1000:.0f}")
    positions={f["tag"]: (px+f["x"],py+f["y"]) for f in footings}
    pad_shapes={}
    for f in footings:
        if size := f.get("size_m"):
            x,y=positions[f["tag"]]
            half=size/2
            pad_shapes[f["tag"]]=box(x-half,y-half,x+half,y+half)
    combined_pads=set()
    labels_on_left=set()
    for item in arrangements:
        if item["type"] in ("Combined footing", "Boundary-constrained combined footing"):
            tags=item["pads"]
            xmin,ymin,xmax,ymax=item["rectangle_m"]
            rect(px+xmin,py+ymin,xmax-xmin,ymax-ymin,"FD_CONCEPT")
            combined_pads.update(tags)
            txt(item["mark"],px+(xmin+xmax)/2,py+(ymin+ymax)/2-0.32,0.18,True)
        elif item["type"] == "Strap footing":
            for a,c in item["links"]:
                start,end=positions[a],positions[c]
                dx,dy=end[0]-start[0],end[1]-start[1]
                length=math.hypot(dx,dy)
                if length < 1e-8:
                    continue
                labels_on_left.add(a if dx > 0 else c)
                # The offset makes both beam edges readable. Beam sizing is pending.
                offset=(-dy/length*0.18,dx/length*0.18)
                pads=pad_shapes[a].union(pad_shapes[c])
                for side in (-1,1):
                    edge=LineString([(x+side*offset[0],y+side*offset[1]) for x,y in (start,end)])
                    visible=edge.difference(pads)
                    segments=[visible] if visible.geom_type == "LineString" else visible.geoms
                    for segment in segments:
                        if segment.length > 1e-8:
                            poly(list(segment.coords),"FD_CONCEPT",close=False)
    for f in footings:
        tag=f["tag"]
        x,y=positions[tag]
        size=f.get("size_m")
        col=f.get("column_m",cols.get((round(f["x"],4),round(f["y"],4)),s["col"]))
        if size and tag not in combined_pads:
            rect(x-size/2,y-size/2,size,size)
        rect(x-col/2,y-col/2,col,col)
        right=tag in labels_on_left
        label_x=x-(col/2+0.10) if right else x+col/2+0.10
        txt(tag,label_x,y+col/2+0.10,0.17,right=right)
        if tag in review_marks and tag not in combined_pads:
            txt(review_marks[tag],label_x,y+col/2+0.34,0.15,right=right)
    sx, sy = ox+pw+0.3, top-2.2
    txt("ISOLATED TRIAL PAD SCHEDULE", sx, sy, 0.24)
    inp=data.get("foundation_inputs", {})
    txt(f"Bearing {inp.get('bearing_kpa', 150):.0f} kPa  |  {inp.get('bearing_source', 'assumed/unverified')}",
        sx, sy-0.5, 0.17)
    txt("Mark    B x B (mm)     h (mm)     Bottom EW     Review", sx, sy-1.1, 0.17)
    for i,f in enumerate(footings):
        size, h = f.get("size_m"), f.get("trial_thickness_m")
        bars = (f"{f['bar_diameter_mm']} @ {f['bar_spacing_mm']}" if f.get("bar_diameter_mm") else "pending")
        txt(f"{f['tag']:5}    " + (f"{size*1000:.0f} x {size*1000:.0f}" if size else "pending") +
            (f"     {h*1000:.0f}" if h else "     --") + "       " + bars + "      " + review_marks.get(f["tag"], ""),
            sx, sy-1.65-i*0.43, 0.16)
    schedule_end=sy-2.1-len(footings)*0.43
    txt("EW = each way. Trial sizes require site verification.", sx, schedule_end, 0.15)
    if arrangements:
        txt("MAGENTA OUTLINES SHOW COMBINED BASES AND STRAP BEAMS.",sx,schedule_end-0.5,0.16)
        txt("CONCEPT ONLY. FOOTPRINTS AND BEAM SIZES PENDING.",sx,schedule_end-0.75,0.16)
    for i,item in enumerate(arrangements):
        row=schedule_end-1.15-i*0.8
        txt(f"{item['mark']}  {item['type']}",sx,row,0.16)
        note="  |  GRID-ALIGNED SUPPORT PENDING" if item["type"] == "Strap footing review" else ""
        if design := item.get("design"):
            note=f"  |  {design['length_x_m']*1000:.0f} x {design['length_y_m']*1000:.0f} mm trial"
            if item["crosses_property_line"] or item["footprint_conflicts"]:
                note+="  |  FOOTPRINT CONFLICT"
        txt(", ".join(item["pads"])+note,sx,row-0.25,0.14)
    y0=top-ph
    txt("Trial sizes use "+str(data.get("foundation_inputs",{}).get("bearing_source","unverified bearing"))+
        ". Tie beams and boundary solutions require design.",ox+0.4,y0+0.2,0.17)
    base_checks={c["location"].removeprefix("base into "):c
                 for c in report.get("development_length",[])
                 if c["category"]=="column" and c["target"]=="Ld tension"
                 and c["location"].startswith("base into ") and c["available_mm"] is not None}
    for i,(key,items) in enumerate(groups.items()):
        size,h,col,dia,spacing,review=key
        x=ox+(i%2)*sheet_w/2+0.35
        y=y0-0.5-(i//2)*8
        w=sheet_w/2-0.7
        rect(x,y-7.5,w,7.5)
        line((x,y-0.8),(x+w,y-0.8))
        tags=", ".join(f["tag"] for f in items)
        txt(("ISOLATED TRIAL ONLY  " if review else "SECTION  ")+tags[:65],x+0.2,y-0.5,0.2)
        checks=[base_checks[f["tag"]] for f in items if f["tag"] in base_checks]
        if checks:
            from .development_length import check_label
            worst=max(checks,key=lambda c:c["required_mm"]-c["available_mm"])
            txt("Column base Ld, governing: "+check_label(worst),x+0.2,y-1.15,0.15)
        # Section is schematic, with dimensions taken from the trial where available.
        bw=min(w-2,5.5)
        bh=0.9
        sx=x+(w-bw)/2
        sy=y-4.8
        rect(sx,sy,bw,bh)
        rect(sx+bw/2-0.35,sy+bh,0.7,2.1)
        line((sx-0.2,sy-0.18),(sx+bw+0.2,sy-0.18),"FD_GRID")
        if dia:
            line((sx+0.25,sy+0.2),(sx+bw-0.25,sy+0.2),"FD_BAR")
            for k in range(9):
                circle(sx+0.35+(bw-0.7)*k/8,sy+0.26,0.045,"FD_BAR")
        dim_h(sx,sx+bw,sy-0.55,f"{size*1000:.0f}" if size else "Width pending")
        txt((f"Trial thickness {h*1000:.0f} mm" if h else "Thickness pending")+"  |  NTS",x+0.2,y-6.1,0.17)
        txt((f"Bottom bars {dia} dia @ {spacing} mm EW, trial" if dia else "Reinforcement design pending"),
            x+0.2,y-6.7,0.17)
        check=items[0].get("anchorage")
        if check:
            from .development_length import check_label
            dim_h(sx+bw/2+0.35,sx+bw-0.25,sy+0.55,"Available straight")
            txt("Bottom bar Ld (available/required): "+check_label(check),x+0.2,y-7.15,0.14)
        else:
            txt("Bottom bar development length pending.",x+0.2,y-7.15,0.14)
    next_top=top-height-2
    by_story={}
    for area in s["stair_areas"]:
        by_story.setdefault(area["story"],{}).setdefault(area["kind"],[]).append(area["corners"])
    slab_checks={(r["story"],r["kind"]):r for r in data.get("slabs",[])}
    for idx,(story,parts) in enumerate(by_story.items(),1):
        pts=[p for polys in parts.values() for poly_ in polys for p in poly_]
        xmin,xmax=min(p[0] for p in pts),max(p[0] for p in pts)
        ymin,ymax=min(p[1] for p in pts),max(p[1] for p in pts)
        plan_h=ymax-ymin+5
        flights=[k for k in parts if k.startswith("flight")]
        stair_w=max(18,xmax-xmin+5)
        sh=plan_h+8+3
        frame(next_top,stair_w,sh,"Staircase plan and sections",f"ST-{idx:02d}",
              "STAIRCASE  |  "+story+"  |  Plan and longitudinal sections")
        ybase=next_top-plan_h
        rect(ox+0.3,ybase,stair_w-0.6,plan_h-1.15)
        txt("STAIR PLAN",ox+0.55,next_top-1.65,0.19)
        tx=ox+(stair_w-(xmax-xmin))/2-xmin
        ty=next_top-2.2-ymax
        for kind,polys in parts.items():
            shape=unary_union([Polygon([(p[0],p[1]) for p in q]) for q in polys])
            shapes=list(shape.geoms) if hasattr(shape,"geoms") else [shape]
            for shp in shapes:
                poly([(tx+x,ty+y) for x,y in list(shp.exterior.coords)[:-1]])
                rp=shp.representative_point()
                txt(kind,tx+rp.x,ty+rp.y,0.16,True)
            if kind.startswith("flight"):
                allp=[p for q in polys for p in q]
                lo,hi=min(p[2] for p in allp),max(p[2] for p in allp)
                low=[p for p in allp if abs(p[2]-lo)<1e-5]
                high=[p for p in allp if abs(p[2]-hi)<1e-5]
                a=tuple(sum(p[k] for p in low)/len(low) for k in (0,1))
                c=tuple(sum(p[k] for p in high)/len(high) for k in (0,1))
                dx,dy=c[0]-a[0],c[1]-a[1]
                length=math.hypot(dx,dy)
                if length > 0:
                    ux,uy=dx/length,dy/length
                    trial=(slab_checks.get((story,kind)) or {}).get("trial")
                    if trial:
                        # Plan projection of trial bars. The same trial is screened
                        # on both faces and in both directions.
                        nx,ny=-uy,ux
                        cover=(trial["cover_mm"]+trial["diameter_mm"]/2)/1000
                        inside=shape.buffer(-cover,join_style=2)
                        if not inside.is_empty:
                            ts=[p[0]*ux+p[1]*uy for p in allp]
                            ns=[p[0]*nx+p[1]*ny for p in allp]
                            def clipped(p,q,layer):
                                cut=inside.intersection(LineString([p,q]))
                                segments=list(cut.geoms) if hasattr(cut,"geoms") else [cut]
                                for seg in segments:
                                    if seg.geom_type=="LineString" and seg.length>1e-5:
                                        coords=list(seg.coords)
                                        line((tx+coords[0][0],ty+coords[0][1]),
                                             (tx+coords[-1][0],ty+coords[-1][1]),layer)
                            spacing=trial["spacing_mm"]/1000
                            nlo,nhi=min(ns),max(ns)
                            count=max(1,math.ceil((nhi-nlo)/spacing))
                            for k in range(count):
                                n=nlo+(k+0.5)*(nhi-nlo)/count
                                clipped((ux*min(ts)+nx*n,uy*min(ts)+ny*n),
                                        (ux*max(ts)+nx*n,uy*max(ts)+ny*n),"FD_BAR")
                            slope=math.hypot(1,(hi-lo)/length)
                            count=max(1,math.ceil((max(ts)-min(ts))*slope/spacing))
                            for k in range(count):
                                t=min(ts)+(k+0.5)*(max(ts)-min(ts))/count
                                clipped((ux*t+nx*nlo,uy*t+ny*nlo),
                                        (ux*t+nx*nhi,uy*t+ny*nhi),"FD_DIST")
                    line((tx+a[0],ty+a[1]),(tx+c[0],ty+c[1]),"FD_DIM")
                    for sign in (-1,1):
                        line((tx+c[0],ty+c[1]),(tx+c[0]-0.25*ux+sign*0.12*uy,
                                                 ty+c[1]-0.25*uy-sign*0.12*ux),"FD_DIM")
        txt("Plan: arrows indicate upward travel. Section bars are preliminary.",ox+0.4,ybase+0.3,0.17)
        txt("Plan bars: red = longitudinal L1, cyan = transverse D1 (trial where available).",
            ox+0.4,ybase+0.65,0.15)
        for j,kind in enumerate(flights):
            allp=[p for q in parts[kind] for p in q]
            lo,hi=min(p[2] for p in allp),max(p[2] for p in allp)
            low=[p for p in allp if abs(p[2]-lo)<1e-5]
            high=[p for p in allp if abs(p[2]-hi)<1e-5]
            a=[sum(p[k] for p in low)/len(low) for k in (0,1)]
            c=[sum(p[k] for p in high)/len(high) for k in (0,1)]
            run=math.dist(a,c); rise=hi-lo
            if run < 0.01 or rise < 0.01:
                continue
            yy=ybase-4.2
            xx=ox+1.0+j*stair_w/2
            panel_x=ox+0.3+j*stair_w/2
            rect(panel_x,ybase-7.7,stair_w/2-0.6,7.35)
            line((panel_x,ybase-0.95),(panel_x+stair_w/2-0.6,ybase-0.95))
            scale=min(1.35,(stair_w/2-2)/run,3.0/(rise+s["stair_t"]*2))
            R,H=run*scale,rise*scale
            thick=s["stair_t"]*math.hypot(1,rise/run)*scale
            n=max(1,round(s["fh"]/0.167))
            if n%2: n+=1
            n//=2
            pts=[(xx,yy),(xx,yy-thick),(xx+R,yy+H-thick),(xx+R,yy+H)]
            poly(pts)
            step=[(xx,yy)]
            for k in range(n):
                step.extend([(xx+k*R/n,yy+(k+1)*H/n),(xx+(k+1)*R/n,yy+(k+1)*H/n)])
            poly(step,close=False)
            trial=(slab_checks.get((story,kind)) or {}).get("trial")
            if trial:
                # Offset perpendicular to the waist, including cover and bar radius.
                # The section is schematic and ends before the support anchorage zone.
                offset=(trial["cover_mm"]+trial["diameter_mm"]/2)/1000
                vertical_offset=offset*math.hypot(1,rise/run)*scale
                inset=min(R/4,offset*scale)
                def bar_y(dx, face):
                    return yy+H*dx/R + (-vertical_offset if face=="top" else -thick+vertical_offset)
                for face in ("top","bottom"):
                    line((xx+inset,bar_y(inset,face)),
                         (xx+R-inset,bar_y(R-inset,face)),"FD_BAR")
            txt(f"SECTION {j+1}-{j+1}  {kind}  |  NTS",panel_x+0.25,ybase-0.77,0.19)
            dim_h(xx,xx+R,yy-thick-0.55,f"Run {run*1000:.0f} mm")
            label=(f"Trial {trial['diameter_mm']} dia @ {trial['spacing_mm']} mm"
                   if trial else "Reinforcement pending / revise section")
            txt(f"Rise {rise*1000:.0f} mm  |  Waist {s['stair_t']*1000:.0f} mm",xx,yy-thick-1.05,0.16)
            txt(label, xx, yy-thick-1.45, 0.16)
            if trial:
                txt("T1 top / B1 bottom bars, along flight",xx,yy-thick-1.85,0.15)
                txt(f"Cover {trial['cover_mm']} mm  |  Anchorage to be designed",xx,yy-thick-2.2,0.15)
        next_top-=sh+2
    return next_top


def write_detail_dxf(b, report, path):
    doc=ezdxf.new("R2000",setup=True)
    doc.header["$INSUNITS"]=6
    draw_foundation_stairs(doc,b,report)
    doc.saveas(str(path))
    return str(path)
