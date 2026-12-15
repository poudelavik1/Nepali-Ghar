"""Grid-line reinforcement elevations for the structural DXF."""
import math
from collections import defaultdict

from .rc_checks import beam_grid_line, beam_stirrup_schedule


def beam_schedules(records):
    groups = defaultdict(list)
    for record in records:
        if record["geometry"]["kind"] == "beam":
            groups[record["group"]].append(record)
    return {group: beam_stirrup_schedule(rows) for group, rows in groups.items()}


def stirrup_positions(span_mm, schedule):
    """Return link locations from the near joint face, including zone transitions."""
    inset = min(schedule["first_link_mm"], span_mm/2)
    lo, hi = inset, span_mm-inset
    end = schedule["end_length_mm"]
    fine = schedule["end_spacing_mm"]
    limits = [(lo, hi, fine)]
    if lo < end < span_mm-end < hi:
        limits = [(lo,end,fine),(end,span_mm-end,schedule["middle_spacing_mm"]),
                  (span_mm-end,hi,fine)]
    positions = [lo]
    for start, stop, spacing in limits:
        count = math.ceil(max(0,stop-start)/spacing)
        positions.extend(start+(stop-start)*i/count for i in range(1,count+1))
    return positions


def draw_exterior_hook(line, face_x, bar_y, into, vertical, depth, scale, check):
    """Show the trial horizontal leg and a schematic turn into the joint."""
    run = max(0,min(check["required_mm"],check["available_mm"]))*scale/1000
    tail = min(check["hook_mm"]*scale/1000,.25*depth)
    radius = min(.045,run/5,tail/2)
    if radius <= 0:
        return
    bend_start = face_x+into*(run-radius)
    line((face_x,bar_y),(bend_start,bar_y),"RC_BARS")
    point=(bend_start,bar_y)
    for i in range(1,9):
        angle=i*math.pi/16
        next_point=(bend_start+into*radius*math.sin(angle),
                    bar_y+vertical*radius*(1-math.cos(angle)))
        line(point,next_point,"RC_HOOK")
        point=next_point
    line(point,(face_x+into*run,bar_y+vertical*(radius+tail)),"RC_HOOK")


def draw_grid_elevations(origin_x, beam_details, stories, grid_x, grid_y, schedules,
                         box, line, text, title):
    """Draw one multi-storey frame per model grid with support and span zones."""
    beams_by_line = defaultdict(list)
    for story, mark, section, r, _ in beam_details:
        g = r["geometry"]
        key = beam_grid_line(g["start"],g["end"])
        if key:
            beams_by_line[key].append((story,mark,section,r))
    columns = [(r,tag) for rows in stories.values() for r,tag in rows
               if r["geometry"]["kind"]=="column"]
    for index, ((direction, fixed), beams) in enumerate(sorted(beams_by_line.items())):
        axis = 0 if direction=="X" else 1
        positions = grid_x if axis==0 else grid_y
        cross_grid = grid_y if axis==0 else grid_x
        base_index = min(range(len(cross_grid)),key=lambda i:abs(cross_grid[i]-fixed))
        grid_name = str(base_index+1) if axis==0 else chr(65+base_index)
        supports = [(r,tag) for r,tag in columns if abs(r["geometry"]["start"][1-axis]-fixed)<1e-4]
        points = [p for _,_,_,r in beams for p in (r["geometry"]["start"],r["geometry"]["end"])]
        points += [p for r,_ in supports for p in (r["geometry"]["start"],r["geometry"]["end"])]
        low, high = min(p[axis] for p in points), max(p[axis] for p in points)
        zmin, zmax = min(p[2] for p in points), max(p[2] for p in points)
        scale = min(2,19/max(high-low,1),22/max(zmax-zmin,1))
        w,h = 25,29
        x,y = origin_x+(index%2)*(w+1),-65-(index//2+1)*(h+1)
        xp = lambda v: x+2.1+(v-low)*scale
        yp = lambda z: y+3.2+(z-zmin)*scale
        box(x,y,w,h)
        line((x,y+h-1),(x+w,y+h-1),"RC_SHEETS")
        text(f"BEAM AND COLUMN ELEVATION | GRID {grid_name} | {direction} DIRECTION",x+.35,y+h-.65,.28)
        title(x,y,w,f"Reinforcement elevation, grid {grid_name}",f"GE-{index+1:02d}")
        text("Trial zones based on the grid-line demand envelope. Review capacity shear and joints.",
             x+.35,y+1.7,.18)
        text("Ldh = available / required horizontal length. Magenta hooks are schematic. Verify fit and splices.",
             x+.35,y+1.4,.18)
        for i,p in enumerate(positions):
            if low-1e-4<=p<=high+1e-4:
                xx=xp(p)
                line((xx,yp(zmin)-.45),(xx,yp(zmax)+1.55),"RC_GRID")
                text(chr(65+i) if axis==0 else str(i+1),xx,yp(zmax)+1.62,.21,True)
        column_sizes = defaultdict(dict)
        column_ends = defaultdict(list)
        for r,_ in supports:
            g=r["geometry"]
            for p in (g["start"],g["end"]):
                column_ends[(round(p[axis],4),round(p[2],4))].append(r)
        for r,tag in supports:
            g=r["geometry"]
            at,z0=g["start"][axis],g["start"][2]
            z1=g["end"][2]
            width=r["width_mm" if axis==0 else "depth_mm"]/1000
            for p in (g["start"],g["end"]):
                column_sizes[g["story"]][(round(at,4),round(p[2],4))]=width
            xx,yy=xp(at),yp(z0)
            half=width*scale/2
            box(xx-half,yy,2*half,(z1-z0)*scale,"RC_FRAME")
            if r.get("bars"):
                link=r["bars"]["trial_links"]
                def continuation(level):
                    return any(other is not r and other.get("bars")==r["bars"]
                               and other["width_mm"]==r["width_mm"] and other["depth_mm"]==r["depth_mm"]
                               for other in column_ends[(round(at,4),round(level,4))])
                bottom_gap=0 if continuation(z0) else .06
                top_gap=0 if continuation(z1) else .06
                for side in (-1,1):
                    bar_x=xx+side*half*.65
                    line((bar_x,yy+bottom_gap),(bar_x,yp(z1)-top_gap),"RC_BARS")
                for i in range(1, math.ceil((z1-z0)*1000/link["spacing_mm"])):
                    tie_y=yp(z0+i*link["spacing_mm"]/1000)
                    line((xx-half*.72,tie_y),(xx+half*.72,tie_y),"RC_LINKS")
            # Split column segments share a section tag. Place it near the base.
            text(tag,xx+half+.08,(yy+yp(z1))/2,.15)
        for z in sorted({round(r["geometry"]["start"][2],4) for _,_,_,r in beams}):
            text(f"{z:+.2f} m",xp(high)+.7,yp(z)-.06,.17)
        beam_ends = defaultdict(list)
        for story,_,_,r in beams:
            g=r["geometry"]
            for a,c in ((g["start"],g["end"]),(g["end"],g["start"])):
                beam_ends[(story,round(a[axis],4),round(a[2],4))].append((r,c[axis]))
        labelled_joints = set()
        for story,mark,section,r in beams:
            g=r["geometry"]
            a,c=sorted((g["start"],g["end"]),key=lambda p:p[axis])
            left,right = a[axis],c[axis]
            z=a[2]
            sizes=column_sizes[story]
            support_a=sizes.get((round(left,4),round(z,4)))
            support_b=sizes.get((round(right,4),round(z,4)))
            yy=yp(z)
            depth=r["depth_mm"]/1000*scale
            xl=xp(left+(support_a or 0)/2)
            xr=xp(right-(support_b or 0)/2)
            if xr<=xl:
                continue
            box(xl,yy-depth,xr-xl,depth,"RC_FRAME")
            text(f"{mark} / {section}",(xl+xr)/2,yy+.16,.18,True)
            span=(xr-xl)*1000/scale
            bars=r.get("bars")
            if bars:
                from .development_length import development_length
                for bar_y in (yy-depth*.8,yy-depth*.2):
                    line((xl,bar_y),(xr,bar_y),"RC_BARS")
                for p,op,face_x, support in ((a,c,xl,support_a),(c,a,xr,support_b)):
                    if not support:
                        continue
                    at=p[axis]
                    key=(story,round(at,4),round(z,4))
                    into=1 if op[axis]<at else -1
                    end=1 if p==g["start"] else 2
                    exterior={k["location"].split()[0]:k for k in r.get("anchorage",[])
                              if k["location"].endswith(f" end {end}") and k["target"]=="Ldh"}
                    neighbours=[other for other,other_end in beam_ends[key]
                                if other is not r and (other_end-at)*(op[axis]-at)<0]
                    matches = {face for face in ("top","bottom") if any(
                        other["depth_mm"]==r["depth_mm"] and (other.get("bars") or {}).get(face)==bars[face]
                        for other in neighbours)}
                    for face,bar_y in (("bottom",yy-depth*.8),("top",yy-depth*.2)):
                        if face in matches:
                            line((face_x,bar_y),(xp(at),bar_y),"RC_BARS")
                        elif face in exterior:
                            draw_exterior_hook(line,face_x,bar_y,into,-1 if face=="top" else 1,
                                               depth,scale,exterior[face])
                    if exterior:
                        governing=max(exterior.values(),key=lambda row:row["required_mm"]-row["available_mm"])
                        stop=face_x+into*min(governing["required_mm"],governing["available_mm"])*scale/1000
                        ay=yy+.78
                        line((face_x,yy+.05),(face_x,ay),"RC_DIM")
                        line((face_x,ay),(stop,ay),"RC_DIM")
                        line((stop,ay-.07),(stop,ay+.07),"RC_DIM")
                        flag=" SHORT" if governing["status"]=="Geometry short" else ""
                        label=f"Ldh {governing['available_mm']}/{governing['required_mm']} mm{flag}"
                        label_x=face_x-into*.15
                        if into==1:
                            label_x-=2.6
                        text(label,label_x,ay+.1,.14)
                        text(f"L-hook tail {governing['hook_mm']} mm req.",label_x,ay+.33,.13)
                    elif neighbours and key not in labelled_joints:
                        labelled_joints.add(key)
                        targets=[development_length(max(
                            [bars[face]["diameter_mm"]]+
                            [other["bars"][face]["diameter_mm"] for other in neighbours if other.get("bars")]
                        )) for face in ("top","bottom")]
                        text(f"Ld T/B {targets[0]}/{targets[1]} mm",xp(at),yy+.83,.14,True)
                        status="Through bars (trial)" if len(matches)==2 else "Bar transition pending"
                        text(status,xp(at),yy+1.07,.13,True)
                        line((xp(at),yy+.02),(xp(at),yy+.77),"RC_DIM")
            schedule=schedules.get(r["group"]) if support_a and support_b else None
            if not schedule:
                text("Link zones pending",(xl+xr)/2,yy-depth-.28,.15,True)
                continue
            for at in stirrup_positions(span,schedule):
                xx=xl+at/1000*scale
                line((xx,yy-depth*.9),(xx,yy-depth*.1),"RC_LINKS")
            end=schedule["end_length_mm"]
            fine=schedule["end_spacing_mm"]
            middle=schedule["middle_spacing_mm"]
            if 2*end<span:
                xx=end/1000*scale
                for at in (xl+xx,xr-xx):
                    line((at,yy-depth-.14),(at,yy+.04),"RC_DIM")
                text(f"{end:.0f} end",(xl+xl+xx)/2,yy+.44,.14,True)
                text(f"{end:.0f} end",(xr+xr-xx)/2,yy+.44,.14,True)
                spacing=f"{fine} / {middle} / {fine}" if fine!=middle else str(fine)
            else:
                spacing=str(fine)
            dim_y=yy-depth-.2
            line((xl,dim_y),(xr,dim_y),"RC_DIM")
            for xx in (xl,xr):
                line((xx-.04,dim_y-.04),(xx+.04,dim_y+.04),"RC_DIM")
            text(f"{span:.0f} mm clear",(xl+xr)/2,dim_y-.14,.15,True)
            text(f"{schedule['diameter_mm']} dia {schedule['legs']}L @ {spacing} mm c/c",
                 (xl+xr)/2,dim_y-.38,.15,True)
