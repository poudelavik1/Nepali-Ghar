"""Draw preliminary RC framing and reinforcement sheets in the project DXF."""
import json
import math
from pathlib import Path

import ezdxf
from ezdxf.enums import TextEntityAlignment

from .output_paths import project_stem

LAYERS = {"RC_FRAME": 7, "RC_BARS": 1, "RC_LINKS": 3, "RC_LABELS": 7,
          "RC_SHEETS": 8, "RC_GRID": 8, "RC_DIM": 4, "RC_HOOK": 6}


def section_points(kind, width, depth, bars, cover=40):
    """Bar centres in mm measured from the lower left of a section."""
    if not bars:
        return []
    if kind == "column":
        dia, n = bars["diameter_mm"], bars["count"]
        edge = cover + bars.get("trial_links", {}).get("diameter_mm", 8) + dia / 2
        per = n // 4 + 1
        xs = [edge + (width - 2 * edge) * i / (per - 1) for i in range(per)]
        ys = [edge + (depth - 2 * edge) * i / (per - 1) for i in range(per)]
        return [(x, y, dia) for x in xs for y in (ys[0], ys[-1])] + [
            (x, y, dia) for x in (xs[0], xs[-1]) for y in ys[1:-1]]
    points = []
    link = bars.get("trial_links", {}).get("diameter_mm", 8)
    for face in ("top", "bottom"):
        row = bars[face]
        dia, count = row["diameter_mm"], row["count"]
        edge = cover + link + dia / 2
        y = depth - edge if face == "top" else edge
        points.extend((edge + (width - 2 * edge) * i / (count - 1), y, dia) for i in range(count))
    side=bars.get("side_face")
    if side:
        points.extend((x,y,side["diameter_mm"]) for x in side["x_mm"] for y in side["y_mm"])
    return points


def crosstie_paths(kind, w, d, bars, cover=40):
    """Internal crossties with schematic hook tails, in millimetres."""
    if not bars:
        return []
    link=bars["trial_links"]
    c=cover+link["diameter_mm"]/2
    paths=[]
    if kind=="column":
        for x in link.get("crosstie_vertical_x_mm",[]):
            paths.append([(x+25,c+25),(x,c),(x,d-c),(x-25,d-c-25)])
        for y in link.get("crosstie_horizontal_y_mm",[]):
            paths.append([(c+25,y-25),(c,y),(w-c,y),(w-c-25,y+25)])
    elif link.get("legs",2)>2:
        pts=section_points(kind,w,d,bars)
        top_y=max(y for _,y,_ in pts)
        top=sorted(x for x,y,_ in pts if abs(y-top_y)<1e-5)
        for index in link.get("crosstie_bar_indices",[]):
            x=top[index]
            paths.append([(x+25,c+25),(x,c),(x,d-c),(x-25,d-c-25)])
    return paths


def link_segments(kind, w, d, bars, cover=40):
    return [(a,b) for path in crosstie_paths(kind,w,d,bars,cover)
            for a,b in zip(path,path[1:])]


def hoop_path(kind, width, depth, bars, cover=40):
    """Centreline of a rounded hoop with two inward hook tails."""
    diameter = bars["trial_links"]["diameter_mm"]
    c = cover+diameter/2
    pts = section_points(kind,width,depth,bars,cover)
    # Keep the illustrative corner wrap close to the corner bars.
    radius = min(min(width-2*c,depth-2*c)/4, diameter+min(p[2] for p in pts)/2)
    tail = max(65,6*diameter)
    x0,x1,y0,y1 = c,width-c,c,depth-c

    def arc(x,y,start,stop):
        return [(x+radius*math.cos(math.radians(start+(stop-start)*i/12)),
                 y+radius*math.sin(math.radians(start+(stop-start)*i/12))) for i in range(13)]

    closure = (x0+radius,y1-radius)
    # Sweep from the first inward tail clockwise around the cage to the second.
    first = arc(*closure,225,90)
    last = arc(*closure,180,45)
    limit = min(tail,(x1-x0)/2,(y1-y0)/2)
    inset = limit/math.sqrt(2)
    return ([(first[0][0]+inset,first[0][1]-inset)] + first
            + arc(x1-radius,y1-radius,90,0)
            + arc(x1-radius,y0+radius,0,-90)
            + arc(x0+radius,y0+radius,-90,-180)
            + last + [(last[-1][0]+inset,last[-1][1]-inset)])


def link_outlines(kind, width, depth, bars):
    """Represent the steel with paired fine outlines, including at bends."""
    radius = bars["trial_links"]["diameter_mm"]/2
    paths = [hoop_path(kind,width,depth,bars), *crosstie_paths(kind,width,depth,bars)]
    for path in paths:
        sides = ([],[])
        for i,(x,y) in enumerate(path):
            a = path[max(0,i-1)]
            b = path[min(i+1,len(path)-1)]
            dx,dy = b[0]-a[0],b[1]-a[1]
            length = math.hypot(dx,dy)
            if length <= 1e-8:
                continue
            nx,ny = -dy*radius/length,dx*radius/length
            sides[0].append((x+nx,y+ny))
            sides[1].append((x-nx,y-ny))
        if sides[0]:
            yield sides[0] + list(reversed(sides[1]))


def link_description(kind, bars):
    link=bars["trial_links"]
    if kind=="beam":
        n=link.get("legs",2)
        return f"{n}L closed stirrup" if n==2 else f"{n}L stirrup + crossties"
    v,h=link.get("legs_vertical",2),link.get("legs_horizontal",2)
    return f"Rectangular hoop, V{v}/H{h} legs"


def bar_groups(kind,w,d,bars):
    pts=section_points(kind,w,d,bars)
    top=[p for p in pts if p[1]>d/2 and p[1]>max(q[1] for q in pts)-1e-5]
    bottom=[p for p in pts if abs(p[1]-min(q[1] for q in pts))<1e-5]
    middle=[p for p in pts if p not in top and p not in bottom]
    groups=[("Top",top),("Bottom",bottom)]
    if middle:
        groups.insert(1,("Side",middle))
    return [(name,points) for name,points in groups if points]


def group_callout(name,pts):
    if name=="Side":
        return f"{len(pts)//2} x {pts[0][2]} mm each side", [p for p in pts if p[0]>min(q[0] for q in pts)]
    return f"{len(pts)} x {pts[0][2]} mm {name}", pts


def leader_path(name,p,w,h,junction,gap):
    """Route bar leaders outside the concrete outline."""
    x,y=p
    if name=="Top":
        return [(x,y),(x,h+gap),(w+gap,h+gap),junction]
    if name=="Bottom":
        return [(x,y),(x,-gap),(w+gap,-gap),junction]
    return [(x,y),(w+gap,y),junction]


def section_key(record):
    return (record["geometry"]["kind"], record["width_mm"], record["depth_mm"],
            json.dumps(record.get("bars"), sort_keys=True))


def detail_label(kind, bars):
    if not bars:
        return ["Reinforcement pending analysis"]
    def bar_text(row):
        return f"{row['count']} x {row['diameter_mm']} mm dia"
    link = bars["trial_links"]
    links = f"{link['diameter_mm']} dia @ {link['spacing_mm']} mm (trial)"
    return ([f"Top: {bar_text(bars['top'])}", f"Bottom: {bar_text(bars['bottom'])}",
             link_description(kind,bars), links]
            if kind == "beam" else [f"Longitudinal: {bar_text(bars)}", link_description(kind,bars),
                                    links, "Hook and confinement review required"])


def leg_labels(kind, x, y, w, h):
    """Section label positions for the sides of a rectangular link."""
    labels=[("L1",x-0.35,y+h/2),("L2",x+w+0.12,y+h/2)]
    if kind=="column":
        labels += [("L3",x+w/2,y+h+0.16),("L4",x+w/2,y-0.24)]
    return labels


def draw_sheets(doc, b, report):
    """Append sheets below the architectural elevations. Dimensions are in metres."""
    m = doc.modelspace()
    for entity in list(m):
        if entity.dxf.layer in LAYERS:
            m.delete_entity(entity)
    for layer, color in LAYERS.items():
        if layer not in doc.layers:
            doc.layers.add(layer, color=color)

    def line(a, c, layer="RC_FRAME"):
        m.add_line(a, c, dxfattribs={"layer": layer})

    def box(x, y, w, h, layer="RC_SHEETS"):
        m.add_lwpolyline([(x, y), (x+w, y), (x+w, y+h), (x, y+h)], close=True,
                         dxfattribs={"layer": layer})

    def text(s, x, y, height=0.23, center=False):
        e = m.add_text(str(s), height=height, dxfattribs={"layer": "RC_LABELS"})
        e.set_placement((x, y), align=TextEntityAlignment.MIDDLE_CENTER if center else TextEntityAlignment.LEFT)

    records = report["iterations"][-1]["members"]
    from .development_length import check_label, development_length
    from .frame_elevation import beam_schedules, draw_exterior_hook, draw_grid_elevations, stirrup_positions
    from .joint_drawing import (beam_slab_outline, beam_slab_sides, column_joint_outline,
                                draw_slab_column_joints, modeled_slab_cells, opposite_beam,
                                same_column_bars, through_bar_faces)
    schedules = beam_schedules(records)
    tags, cards, stories = {}, {}, {}
    counts = {"beam": 0, "column": 0}
    for r in records:
        g = r["geometry"]
        kind = g["kind"]
        key = section_key(r)
        if key not in tags:
            counts[kind] += 1
            tags[key] = ("B" if kind == "beam" else "C") + str(counts[kind])
            cards[tags[key]] = r
        stories.setdefault(g["story"], []).append((r, tags[key]))

    def title(x, y, w, label, sheet):
        box(x, y, w, 1.2)
        text(f"{b.brief.name}  |  Owner: {b.brief.owner or 'Not specified'}", x+0.25, y+0.74)
        text(f"{label}  |  {sheet}  |  PRELIMINARY - ENGINEER REVIEW", x+0.25, y+0.26, 0.2)

    def panel(x, y, w, h, heading):
        box(x,y,w,h)
        line((x,y+h-.9),(x+w,y+h-.9),"RC_SHEETS")
        text(heading,x+.3,y+h-.61,.24)

    def sheet_frame(x, top, w, content_height, label, number):
        bottom=top-content_height-2.75
        box(x,bottom,w,top-bottom)
        title(x,bottom,w,label,number)
        line((x,top-1),(x+w,top-1),"RC_SHEETS")
        text(label.upper(),x+.35,top-.66,.28)
        return bottom

    def cage(r, sx, sy, scale, slab=None):
        """Draw the same concrete and reinforcement profile in any section view."""
        kind = r["geometry"]["kind"]
        w,d = r["width_mm"],r["depth_mm"]
        if slab and any(slab[1]):
            beam_slab_outline(line,sx,sy,w*scale,d*scale,slab[0]*scale,slab[1])
        else:
            box(sx,sy,w*scale,d*scale,"RC_FRAME")
        bars = r.get("bars")
        if not bars:
            return
        for outline in link_outlines(kind,w,d,bars):
            points = [(sx+px*scale,sy+py*scale) for px,py in outline]
            m.add_lwpolyline(points,close=True,dxfattribs={"layer":"RC_LINKS","lineweight":18})
        for bx,by,dia in section_points(kind,w,d,bars):
            center=(sx+bx*scale,sy+by*scale)
            radius=dia*scale/2
            m.add_circle(center,radius,dxfattribs={"layer":"RC_BARS"})
            m.add_hatch(color=256,dxfattribs={"layer":"RC_BARS"}).paths.add_edge_path().add_arc(
                center,radius,0,360)

    xs = [p[0] for r in records for p in (r["geometry"]["start"], r["geometry"]["end"])]
    ys = [p[1] for r in records for p in (r["geometry"]["start"], r["geometry"]["end"])]
    if not xs:
        return
    xmin, ymin = min(xs), min(ys)
    width, height = max(18, max(xs)-xmin+6), max(16, max(ys)-ymin+7)
    beam_details = []
    grid_x = [round(v-b.grid.xs[0], 4) for v in b.grid.xs]
    grid_y = [round(v-b.grid.ys[0], 4) for v in b.grid.ys]
    grid_letters = [chr(65+i) for i in range(len(grid_x))]
    slab_cells,slab_thickness = modeled_slab_cells(b)

    def slab_at_beam(r):
        g=r["geometry"]
        story=g["story"]
        return (slab_thickness.get(story,0),
                beam_slab_sides(g,grid_x,grid_y,slab_cells.get(story,set())))
    for index, (story, items) in enumerate(stories.items()):
        x, y = index * (width+2), -65-height
        box(x, y, width, height)
        title(x, y, width, f"Framing plan {story}", f"S-{index+1:02d}")
        ox, oy = x+3-xmin, y+3-ymin
        story_beams = [(r,tag) for r,tag in items if r["geometry"]["kind"]=="beam"]
        story_x = [p[0] for r,_ in items for p in (r["geometry"]["start"],r["geometry"]["end"])]
        story_y = [p[1] for r,_ in items for p in (r["geometry"]["start"],r["geometry"]["end"])]
        gx0,gx1,gy0,gy1 = min(story_x),max(story_x),min(story_y),max(story_y)
        for values, labels, vertical in ((grid_x,grid_letters,True),
                                          (grid_y,range(1,len(grid_y)+1),False)):
            lo,hi = (gx0,gx1) if vertical else (gy0,gy1)
            for v,label in zip(values,labels):
                if not lo-1e-4 <= v <= hi+1e-4:
                    continue
                a,c = (((ox+v,oy+gy0-.55),(ox+v,oy+gy1+.65)) if vertical else
                       ((ox+gx0-.55,oy+v),(ox+gx1+.55,oy+v)))
                linetype = "CENTER" if "CENTER" in doc.linetypes else "CONTINUOUS"
                m.add_line(a,c,dxfattribs={"layer":"RC_GRID","linetype":linetype,"ltscale":0.15})
                p = c if vertical else a
                m.add_circle(p,0.19,dxfattribs={"layer":"RC_GRID"})
                text(label,*p,0.16,True)
        beam_levels = sorted({round(r["geometry"]["start"][2],3) for r,_ in story_beams})
        if beam_levels:
            text("Beam levels (model): " + ", ".join(f"{z:+.3f} m" for z in beam_levels),
                 x+.3,y+height-.45,.19)
        seen_columns = set()
        for r, tag in items:
            g = r["geometry"]
            a, c = g["start"], g["end"]
            if g["kind"] == "beam":
                length = math.dist(a[:2],c[:2])
                if length <= 1e-6:
                    continue
                nx,ny = (a[1]-c[1])/length,(c[0]-a[0])/length
                half = r["width_mm"]/2000
                for side in (-1,1):
                    line((ox+a[0]+side*half*nx,oy+a[1]+side*half*ny),
                         (ox+c[0]+side*half*nx,oy+c[1]+side*half*ny))
                mark=f"{tag}.{len(beam_details)+1:02d}"
                beam_details.append((story,mark,tag,r,items))
                text(mark,ox+(a[0]+c[0])/2+nx*(half+.24),
                     oy+(a[1]+c[1])/2+ny*(half+.24),.18,True)
            else:
                key = (round(a[0], 4), round(a[1], 4), tag)
                if key in seen_columns:
                    continue
                seen_columns.add(key)
                w, d = r["width_mm"]/1000, r["depth_mm"]/1000
                box(ox+a[0]-w/2, oy+a[1]-d/2, w, d, "RC_FRAME")
                text(tag, ox+a[0]+0.25, oy+a[1]+0.3, 0.19)
        text("Beam marks link to longitudinal details. B number identifies section type.",
             x+0.3,y+1.7,.18)

    top = -70-height
    detail_x = len(stories)*(width+2)
    detail_step = 20
    elevation_positions = {}
    sheet_top = -65
    for index,story in enumerate(stories,1):
        details = [detail for detail in beam_details if detail[0]==story]
        if not details:
            continue
        for i,(_,mark,*_) in enumerate(details):
            elevation_positions[mark] = (detail_x+.45+(i%3)*detail_step,sheet_top-1.2-(i//3+1)*5.8)
        sheet_top = sheet_frame(detail_x,sheet_top,60.6,
                                math.ceil(len(details)/3)*5.8,
                                f"Beam longitudinal details | {story}",f"BL-{index:02d}")-1
    for story,mark,tag,r,items in beam_details:
        x,y=elevation_positions[mark]
        panel(x,y,19.7,5.55,f"{mark} | {story} | {r['width_mm']} x {r['depth_mm']} mm")
        line((x+14.45,y+.22),(x+14.45,y+4.65),"RC_SHEETS")
        text(f"SECTION A-A | {tag}",x+14.75,y+4.15,.21)
        scale=2.05/max(r["width_mm"],r["depth_mm"])
        slab=slab_at_beam(r)
        r["slab_section"]=slab
        cage(r,x+15.15,y+1.55,scale,slab)
        if any(slab[1]):
            text(f"Slab {slab[0]} mm",x+17.9,y+3.68,.15)
        g=r["geometry"]
        a,c=g["start"],g["end"]
        span=math.dist(a[:2],c[:2])
        text(f"Model level {a[2]:+.3f} m | Member {r['frame']}",x+.3,y+4.25,.19)
        left,right,z=x+1.5,x+13.2,y+2.35
        bearing = {}
        joints = {}
        faces = [left,right]
        for end,(point,other,at) in enumerate(((a,c,left),(c,a,right))):
            columns=[row for row in records if row["geometry"]["kind"]=="column"
                     and math.dist(row["geometry"]["start"][:2],point[:2])<1e-4
                     and min(row["geometry"]["start"][2],row["geometry"]["end"][2])-1e-4<=point[2]
                     <=max(row["geometry"]["start"][2],row["geometry"]["end"][2])+1e-4]
            def grid_label(v, values, labels):
                return next((str(label) for value,label in zip(values,labels) if abs(v-value)<1e-4),"?")
            grid=(f"{grid_label(point[0],grid_x,grid_letters)}/"
                  f"{grid_label(point[1],grid_y,range(1,len(grid_y)+1))}")
            text(grid,at,z-.52,.18,True)
            if columns:
                column=columns[0]
                col_left,col_right=at-.23,at+.23
                into=-1 if end==0 else 1
                adjoining=opposite_beam(r,point,other,(row for row,_ in items if row["geometry"]["kind"]=="beam"))
                stub=at+into*.85 if adjoining and adjoining["depth_mm"]==r["depth_mm"] else None
                faces[end]=col_right if end==0 else col_left
                column_joint_outline(line,col_left,col_right,z-.31,z+1.30,z,z+.86,
                                     left_arm=col_left if end==1 else stub,
                                     right_arm=col_right if end==0 else stub)
                if stub is not None:
                    line((stub,z),(stub,z+.31))
                    line((stub,z+.31),(stub-.08,z+.43))
                    line((stub-.08,z+.43),(stub+.08,z+.55))
                    line((stub+.08,z+.55),(stub,z+.64))
                    line((stub,z+.64),(stub,z+.86))
                lower=next((row for row in columns if min(row["geometry"][k][2] for k in ("start","end"))<point[2]-1e-4),None)
                upper=next((row for row in columns if max(row["geometry"][k][2] for k in ("start","end"))>point[2]+1e-4),None)
                column_matches=same_column_bars(lower,upper)
                if lower and upper and not column_matches:
                    text(f"{grid} column transition pending",at,z+1.55,.14,True)
                for bar_x in (col_left+.08,col_right-.08):
                    if column_matches:
                        line((bar_x,z-.33),(bar_x,z+1.32),"RC_BARS")
                    else:
                        if lower and lower.get("bars"):
                            line((bar_x,z-.33),(bar_x,z-.04),"RC_BARS")
                        if upper and upper.get("bars"):
                            line((bar_x,z+.90),(bar_x,z+1.32),"RC_BARS")
                bearing[end]=(abs(c[0]-a[0])*column["width_mm"]
                              +abs(c[1]-a[1])*column["depth_mm"])/(2000*span)
                joints[end]=(into,stub,adjoining)
        for level in (z,z+.86):
            line((faces[0],level),(faces[1],level),"RC_FRAME")
        for end in (0,1):
            if end not in bearing:
                line((faces[end],z),(faces[end],z+.86),"RC_FRAME")
        clear_span=span-sum(bearing.values())
        line((left,z-.64),(right,z-.64),"RC_DIM")
        for at in (left,right):
            line((at-.06,z-.71),(at+.06,z-.57),"RC_DIM")
        length_note=f"Centreline {span:.3f} m"
        if len(bearing)==2 and clear_span>0:
            length_note += f" | Clear span {clear_span:.3f} m"
        text(length_note,(left+right)/2,z-.56,.17,True)
        mid=(left+right)/2
        line((mid,z-.14),(mid,z+1.06),"RC_DIM")
        text("A-A | section at right",mid,z+1.24,.19,True)
        bars=r.get("bars")
        if bars:
            continuations={end:through_bar_faces(r, joint[2]) for end,joint in joints.items()}
            for face,offset in (("bottom",.16),("top",.70)):
                bar_y=z+offset
                ends=faces.copy()
                for end,(into,stub,_) in joints.items():
                    if face in continuations[end]:
                        ends[end]=stub+into*.06
                        continue
                    hook=next((row for row in r.get("anchorage",[])
                               if row["location"]==f"{face} end {end+1}" and row["target"]=="Ldh"),None)
                    if hook:
                        draw_exterior_hook(line,faces[end],bar_y,into,-1 if face=="top" else 1,
                                           .86,.46/(2*bearing[end]),hook)
                line((ends[0],bar_y),(ends[1],bar_y),"RC_BARS")
            notes=[]
            for face in ("top","bottom"):
                row=bars[face]
                notes.append(f"{face.title()} {row['count']} x {row['diameter_mm']} mm")
            link=bars["trial_links"]
            text("Trial longitudinal bars  |  "+"  /  ".join(notes),x+.3,y+1.03,.18)
            schedule=schedules.get(r["group"]) if len(bearing)==2 else None
            if schedule and clear_span>0:
                clear_mm=clear_span*1000
                inner_left,inner_right=faces
                for offset in stirrup_positions(clear_mm,schedule):
                    at=inner_left+offset/clear_mm*(inner_right-inner_left)
                    line((at,z+.09),(at,z+.77),"RC_LINKS")
            text(f"{link['diameter_mm']} dia {link.get('legs',2)}L stirrup",x+14.75,y+1.04,.17)
            for index,end in enumerate((1,2)):
                checks=[c for c in r.get("anchorage",[]) if c["location"].endswith(f" end {end}")]
                exterior=[c for c in checks if c["target"]=="Ldh"]
                if exterior:
                    worst=max(exterior,key=lambda c:c["required_mm"]-c["available_mm"])
                    message=f"End {end} Ldh {check_label(worst)}"
                elif continuations.get(index)=={"top","bottom"}:
                    message=f"End {end} top/bottom through (trial)"
                elif continuations.get(index):
                    face=next(iter(continuations[index]))
                    message=f"End {end} {face} through | other pending"
                elif index in joints and joints[index][2]:
                    message=f"End {end} bar transition pending"
                else:
                    message=f"End {end} anchorage detail pending"
                text(message,x+14.65,y+.65-index*.28,.125)
            if schedule and clear_span*1000>2*schedule["end_length_mm"]:
                text(f"Trial {link['diameter_mm']} dia {schedule['legs']}L | "
                     f"Ends {schedule['end_spacing_mm']} / middle {schedule['middle_spacing_mm']} mm c/c",
                     x+.3,y+.7,.18)
            else:
                text(f"{link_description('beam',bars)}, {link['diameter_mm']} mm @ "
                     f"{link['spacing_mm']} mm c/c (trial)",x+.3,y+.7,.18)
        else:
            text("Reinforcement pending",x+.3,y+1.03,.18)
            text("Steel pending",x+14.75,y+1.04,.17)
        text("Joint bars schematic. Verify transitions, splices and anchorage before detailing.",
             x+.3,y+.3,.16)
    draw_grid_elevations(detail_x+62,beam_details,stories,grid_x,grid_y,schedules,
                         box,line,text,title)
    from .beam_reinforcement_plan import draw_beam_reinforcement_plans
    draw_beam_reinforcement_plans(detail_x+115,beam_details,stories,grid_x,grid_y,schedules,
                                 box,line,text,title)
    draw_slab_column_joints(detail_x+190,slab_cells,slab_thickness,box,line,text,title,panel)
    section_positions = {}
    for kind,number in (("column","CS-01"),("beam","BS-01")):
        sections=[tag for tag,r in cards.items() if r["geometry"]["kind"]==kind]
        if not sections:
            continue
        for index,tag in enumerate(sections):
            section_positions[tag]=(.45+(index%3)*12,top-1.2-(index//3+1)*7)
        top=sheet_frame(0,top,36.6,math.ceil(len(sections)/3)*7,
                        f"{kind.title()} reinforcement sections",number)-1
    for tag,r in cards.items():
        x,y = section_positions[tag]
        kind, w, d, bars = r["geometry"]["kind"], r["width_mm"], r["depth_mm"], r.get("bars")
        view = "BEAM ENVELOPE SECTION" if kind=="beam" else "COLUMN SECTION"
        panel(x,y,11.7,6.7,f"{tag}  {view}  {w} x {d} mm")
        scale = min(4/ max(w, d), 2.4 / max(w, d))
        sx, sy = x+0.9, y+3.05
        slab=slab_at_beam(r) if kind=="beam" else None
        cage(r,sx,sy,scale,slab)
        if slab and any(slab[1]):
            text(f"Slab {slab[0]} mm | See BL for each beam",x+4.7,y+2.55,.15)
        if bars:
            link = bars["trial_links"]
            ex=x+4.7
            groups=bar_groups(kind,w,d,bars)
            for j,(name,pts) in enumerate(groups):
                ey=y+5.55-j*.75
                junction=(ex-.25,ey+.08)
                label,pts=group_callout(name,pts)
                for bx,by,_ in pts:
                    path=leader_path(name,(bx*scale,by*scale),w*scale,d*scale,
                                     (junction[0]-sx,junction[1]-sy),.12)
                    for a,c in zip(path,path[1:]):
                        line((sx+a[0],sy+a[1]),(sx+c[0],sy+c[1]),"RC_DIM")
                line(junction,(ex+.15,ey+.08),"RC_DIM")
                text(label,ex+.25,ey,0.19)
            callout_y=sy+d*scale*.35
            link_x=sx+w*scale-(40+link["diameter_mm"]/2)*scale
            line((link_x,callout_y),(ex-.45,y+3.35),"RC_DIM")
            line((ex-.45,y+3.35),(ex-.1,y+3.35),"RC_DIM")
            text(f"{link['diameter_mm']} mm @ {link['spacing_mm']} mm c/c",ex,y+3.2,0.19)
            text(link_description(kind,bars),ex,y+2.9,0.18)
            if kind=="column":
                db=bars["diameter_mm"]
                text(f"Ld tension {development_length(db)} mm | compression {development_length(db,True)} mm",
                     ex,y+2.47,.16)
                text("See report for base embedment and splice checks.",ex,y+2.12,.15)
        for j, label in enumerate(detail_label(kind, bars)):
            text(label, x+0.3, y+2.55-j*0.43, 0.21)
        if bars:
            key="Link and bar positions schematic. Verify hooks and confinement."
            text(key, x+0.3, y+0.45, 0.18)
    data = report.get("surface_foundation_checks")
    if data:
        bottom = top-1.2
        top=sheet_frame(0,top,36.6,math.ceil(len(data["footings"])/3)*7,
                        "Foundation screening details","FS-01")-1
        for i, f in enumerate(data["footings"]):
            x, y = .45+(i % 3)*12, bottom-(i//3+1)*7
            panel(x,y,11.7,6.7,f"{f['tag']}  ISOLATED FOOTING")
            text(f"Grid coordinates {f['x']:.2f}, {f['y']:.2f} m", x+0.3, y+5.4, 0.2)
            if f.get("size_m"):
                box(x+0.8, y+2.1, 2.5, 2.5, "RC_FRAME")
                box(x+1.8, y+3.1, 0.5, 0.5, "RC_FRAME")
                text("Plan schematic", x+4, y+4.2, 0.2)
                text(f"{f['size_m']:.2f} x {f['size_m']:.2f} m trial", x+4, y+3.7, 0.22)
                text(f"qmax {f['qmax_kpa']:.1f} kPa", x+4, y+3.2, 0.2)
                text(", ".join(f.get("location_notes", [])) or "Bearing screen only", x+0.3, y+1.1, 0.2)
            else:
                text(f["status"], x+0.3, y+3.5, 0.23)
        bottom=top-1.2
        sheet_frame(0,top,36.6,math.ceil(len(data["slabs"])/3)*7,
                    "Slab and stair reinforcement screening","SS-01")
        for i, s in enumerate(data["slabs"]):
            x, y = .45+(i % 3)*12, bottom-(i//3+1)*7
            panel(x,y,11.7,6.7,f"{s['story']}  {s['kind']}")
            text(f"Thickness {s['thickness_mm']} mm", x+0.3, y+5.4, 0.2)
            box(x+0.7, y+3, 4.5, 1.35, "RC_FRAME")
            trial = s.get("trial")
            if trial:
                for yy in (y+3.25, y+4.1):
                    line((x+0.9, yy), (x+5, yy), "RC_BARS")
                    for k in range(9):
                        m.add_circle((x+1+k*0.48, yy), 0.06, dxfattribs={"layer": "RC_BARS"})
                text(f"{trial['diameter_mm']} dia @ {trial['spacing_mm']} mm", x+0.3, y+2.3, 0.23)
                text("Both faces / directions, trial", x+0.3, y+1.8, 0.2)
            else:
                text("Reinforcement review required", x+0.3, y+2.3, 0.2)
            text("Section schematic; verify shear and anchorage", x+0.3, y+0.7, 0.18)
