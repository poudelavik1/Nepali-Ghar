"""Developed architectural section through the stair and its adjoining room."""
import math

from ezdxf.enums import TextEntityAlignment

from .agents.access import stair_geometry
from .agents.elevation import PLINTH, DOOR_H


def draw_house_section(b, doc, report=None, origin=None):
    """Unfold the two flights and the adjoining room at the floor landing.

    The room and return flight are projected into the section for readability.
    Their dimensions come from the plan. Section stations are local labels.
    """
    stair=next((r for r in b.rooms if r.type=="stair" and r.rect),None)
    if stair is None:
        return
    geo=stair_geometry(b,stair)
    vertical=geo["vertical"]
    side=geo["floor_side"]
    sign=1 if side in ("bottom","left") else -1
    axis=1 if vertical else 0
    cross_axis=1-axis
    x0,y0,x1,y1=stair.rect
    ht=b.rules["structure"]["wall_thickness"]/2
    inner=(x0+ht,y0+ht,x1-ht,y1-ht)
    length,width=(inner[3]-inner[1],inner[2]-inner[0]) if vertical else (inner[2]-inner[0],inner[3]-inner[1])
    if min(length,width)<=0:
        return
    start=(inner[1] if sign>0 else inner[3]) if vertical else (inner[0] if sign>0 else inner[2])
    clo,chi=(x0,x1) if vertical else (y0,y1)
    # Prefer the side with the most stair-to-room openings.
    openings=[o["seg"] for o in b.open_edges if o.get("kind")=="stair"]
    high=sum(abs(p[0][cross_axis]-chi)<1e-5 for p in openings)
    low=sum(abs(p[0][cross_axis]-clo)<1e-5 for p in openings)
    out=1 if high>=low else -1
    edge=chi if out>0 else clo
    grid=b.grid.xs if vertical else b.grid.ys
    candidates=[v for v in grid if (v-edge)*out>1e-5]
    if not candidates:
        return
    far=min(candidates,key=lambda v:abs(v-edge))
    room_w=abs(far-edge)
    landing=max((float(v) for v in b.stair_landing.values()),default=1.0)
    mid=min(max(0.9,width/2),1.2)
    landing=max(0.0,min(landing,length-mid-0.5))
    if length-mid<=landing:
        return
    from ezdxf import bbox
    ext=bbox.extents(doc.modelspace())
    ox,oy=origin if origin is not None else (ext.extmax.x+10 if ext.has_data else 100,-30)
    for layer,color in (("HS_CUT",7),("HS_BEYOND",8),("HS_NOTE",2)):
        if layer not in doc.layers:
            doc.layers.add(layer,color=color)
    m=doc.modelspace()
    def line(a,c,layer="HS_CUT"):
        m.add_line((ox+a[0],oy+a[1]),(ox+c[0],oy+c[1]),dxfattribs={"layer":layer})
    def box(a,z,c,top,layer="HS_CUT"):
        for p,q in (((a,z),(c,z)),((c,z),(c,top)),((c,top),(a,top)),((a,top),(a,z))):
            line(p,q,layer)
    def hatch(a,z,c,top):
        # Short diagonal strokes clipped to the sectioned material.
        h=top-z
        if h<=0:
            return
        x=a-h
        while x<c:
            lo=max(a,x)
            hi=min(c,x+h)
            if hi>lo:
                line((lo,z+lo-x),(hi,z+hi-x),"HS_BEYOND")
            x+=0.18
    def text(value,x,y,h=0.19,center=False):
        e=m.add_text(str(value),height=h,dxfattribs={"layer":"HS_NOTE"})
        e.set_placement((ox+x,oy+y),align=TextEntityAlignment.MIDDLE_CENTER if center else TextEntityAlignment.LEFT)
    def dash(a,c):
        d=math.dist(a,c)
        if d<1e-8:
            return
        for i in range(0,math.ceil(d/0.25),2):
            def p(t):
                return (a[0]+(c[0]-a[0])*t/d,a[1]+(c[1]-a[1])*t/d)
            line(p(i*.25),p(min(d,(i+1)*.25)),"HS_BEYOND")
    def plan_point(t,s):
        v=start+sign*t
        cross=(clo+ht)+s
        return (cross,v) if vertical else (v,cross)

    fh=b.rules["floor_height"]
    slab=b.rules.get("slab_depth",0.125)
    waist=b.brief.stair_waist_mm/1000
    stair_at_floor={r.floor:r.id for r in b.rooms if r.type=="stair" and r.rect}
    rooms_by_id={r.id:r for r in b.rooms}
    landing_exits={}
    for opening in b.open_edges:
        level=opening["floor"]
        if opening.get("kind")!="stair" or stair_at_floor.get(level) not in opening["rooms"]:
            continue
        if not all(abs(p[cross_axis]-edge)<1e-5 for p in opening["seg"]):
            continue
        target=next((rooms_by_id[r] for r in opening["rooms"] if r!=stair_at_floor[level]),None)
        if target:
            landing_exits[level]=target
    roof=PLINTH+b.brief.floors*fh
    head=b.rules.get("mumty_height",2.7) if b.brief.terrace_floor else 0
    top=roof+head
    col=b.rules["structure"]["column_size"]
    right=length+room_w
    # Local stations identify the unfolded section, and are not plan grid labels.
    for x,tag in ((0,"A"),(length,"B"),(right,"C")):
        dash((x,-b.brief.foundation_depth_m-0.5),(x,top+1.0))
        m.add_circle((ox+x,oy+top+1.35),0.26,dxfattribs={"layer":"HS_NOTE"})
        text(tag,x,top+1.35,0.23,True)
    text("DEVELOPED SECTION A-A  |  STAIR AND ADJOINING ROOM",0,top+2.25,0.3)
    text("Flights and room unfolded at landing. Stations A-C are local.",0,top+1.85)
    line((-0.7,0),(right+0.7,0))
    text("Ground level",right+0.8,0)
    for level in range(b.brief.floors+1):
        z=PLINTH+level*fh
        slab_start=0 if level==b.brief.floors and not b.brief.terrace_floor else length-landing
        box(slab_start,z-slab,right,z)
        hatch(slab_start,z-slab,right,z)
        if level in landing_exits and level<b.brief.floors:
            name=landing_exits[level].type.replace("_"," ")
            text(f"Landing exit to {name}",length+.22,z+.3,.16)
        if level==b.brief.floors:
            label="Roof / terrace"
        else:
            label=b.floor_name(level)
        line((-1.7,z),(-0.3,z),"HS_NOTE")
        text(label,-1.9-max(1.2,len(label)*.16),z)
        # Show the adjoining room as seen beyond the developed stair.
        room=None
        if level<b.n_floors:
            for r in b.rooms_on(level):
                if not r.rect or r.type=="stair":
                    continue
                lo,hi=(r.rect[0],r.rect[2]) if vertical else (r.rect[1],r.rect[3])
                alo,ahi=(r.rect[1],r.rect[3]) if vertical else (r.rect[0],r.rect[2])
                t0,t1=sorted(((alo-start)*sign,(ahi-start)*sign))
                if lo-1e-5<=edge+out*.01<=hi+1e-5 and t0<landing and t1>0:
                    room=r
                    break
        if room and room.type not in ("open_terrace","balcony","verandah"):
            text(room.type.replace("_"," ").upper(),length+room_w/2,z+fh-0.35,0.17,True)
            # Project a real door in the far end wall of this room when present.
            doors=[]
            for door in b.doors:
                if door["floor"]!=level or room.id not in (door.get("room"),door.get("to")):
                    continue
                p,q=door["p0"],door["p1"]
                if abs(p[axis]-q[axis])>1e-5:
                    continue
                t=(p[axis]-start)*sign
                u,v=sorted(((p[cross_axis]-edge)*out,(q[cross_axis]-edge)*out))
                if t>=landing and u>=0 and v<=room_w+1e-5:
                    doors.append((t,u,v))
            if doors:
                _,u,v=max(doors)
                a,c=length+u,length+v
                for p,q in (((a,z),(a,z+DOOR_H)),((a,z+DOOR_H),(c,z+DOOR_H)),((c,z+DOOR_H),(c,z))):
                    line(p,q,"HS_BEYOND")
                box(a+0.06,z+0.06,c-0.06,z+DOOR_H-0.06,"HS_BEYOND")
                if c-a>0.3:
                    line((a+0.06,z+DOOR_H/2),(c-0.06,z+DOOR_H/2),"HS_BEYOND")
        if level==b.brief.floors or (not b.brief.terrace_floor and level==b.brief.floors-1):
            continue
        half=fh/2
        risers=max(2,round(fh/.167))
        n=(risers+risers%2)//2
        run=length-mid-landing
        low_x=length-landing
        high_x=mid
        # First flight goes left to the half landing.
        p=(low_x,z)
        for k in range(n):
            q=(low_x-k*run/n,z+(k+1)*half/n)
            line(p,q)
            p=(low_x-(k+1)*run/n,q[1])
            line(q,p)
        slope=waist*math.hypot(1,half/run)
        line((low_x,z-slope),(high_x,z+half-slope))
        line((low_x,z-slope),(low_x,z-slab))
        box(0,z+half-slab,mid,z+half)
        hatch(0,z+half-slab,mid,z+half)
        line((high_x,z+half-slope),(high_x,z+half-slab))
        # Return flight is unfolded to the right, ending at the floor landing.
        p=(high_x,z+half)
        for k in range(n):
            q=(high_x+k*run/n,z+half+(k+1)*half/n)
            line(p,q)
            p=(high_x+(k+1)*run/n,q[1])
            line(q,p)
        line((high_x,z+half-slope),(low_x,z+fh-slope))
        line((low_x,z+fh-slope),(low_x,z+fh-slab))
    if b.brief.terrace_floor:
        # Show the roof enclosure and the route out to the open terrace.
        # Station A is occupied by the projected column, which is drawn below.
        x=length
        bottom=roof+min(DOOR_H,head) if b.brief.floors in landing_exits else roof
        if bottom<top:
            box(x-2*ht,bottom,x,top)
        if bottom>roof:
            # The opening is projected in this developed section.
            line((x-2*ht,bottom),(x,bottom),"HS_BEYOND")
            arrow_y=roof+.39
            line((x-.6,arrow_y),(x+.45,arrow_y),"HS_NOTE")
            line((x+.45,arrow_y),(x+.29,arrow_y+.09),"HS_NOTE")
            line((x+.45,arrow_y),(x+.29,arrow_y-.09),"HS_NOTE")
            text("Terrace exit",x+.55,arrow_y-.055,.16)
        roof_left=min(-0.15,-col/2)
        box(roof_left,top,length+0.15,top+0.1)
        hatch(roof_left,top,length+0.15,top+0.1)
        box(roof_left,top+0.1,roof_left+.115,top+0.4)
        box(length+0.035,top+0.1,length+0.15,top+0.4)
        line((length+.15,top+.1),(length+.45,top+.1),"HS_NOTE")
        text("Stair-head roof",length+.52,top+.05)
        if b.brief.floors in landing_exits and landing_exits[b.brief.floors].type=="open_terrace":
            parapet=b.rules.get("parapet",0.9)
            box(right-ht,roof,right,roof+parapet)
            hatch(right-ht,roof,right,roof+parapet)
            text("Open terrace",length+(right-length)/2,roof+1.08,.19,True)
    # Show the support and footing at each corresponding plan station.
    feet=(report or {}).get("surface_foundation_checks",{}).get("footings",[])
    depth=b.brief.foundation_depth_m
    def station_xy(t,cross):
        v=start+sign*t
        return (cross,v) if vertical else (v,cross)
    stations=((0,station_xy(length,edge)),(length,station_xy(0,edge)),
              (right,station_xy(0,far)))
    for station,(x,xy) in enumerate(stations):
        local=(xy[0]-b.grid.xs[0],xy[1]-b.grid.ys[0])
        f=min(feet,key=lambda v:math.dist(local,(v["x"],v["y"])),default=None)
        if f and math.dist(local,(f["x"],f["y"]))>0.25:
            f=None
        size=f.get("size_m") if f else None
        h=f.get("trial_thickness_m") if f else None
        w=size or max(1.2,col*3)
        h=h or 0.4
        box(x-w/2,-depth,x+w/2,-depth+h)
        hatch(x-w/2,-depth,x+w/2,-depth+h)
        # One outline closes the projected support at the footing and at its
        # roof bearing. Keep the terrace exit clear at the other station.
        bearing_level=top if station==0 and b.brief.terrace_floor else roof-slab
        m.add_lwpolyline([(ox+x-col/2,oy-depth+h),(ox+x+col/2,oy-depth+h),
                          (ox+x+col/2,oy+bearing_level),(ox+x-col/2,oy+bearing_level)],
                         close=True,dxfattribs={"layer":"HS_CUT"})
        text((f"{f['tag']}  {size:.2f} m" if size else "Trial pending"),x,-depth-0.3,0.16,True)
    text("Footings projected. Trial sizes where available; verify structural plan.",0,-depth-0.75)
    frame_left,frame_right=-6.2,max(right+4,13.5)
    frame_bottom,frame_top=-depth-2.05,top+2.95
    box(frame_left,frame_bottom,frame_right,frame_top,"HS_BEYOND")
    line((frame_left,frame_bottom+.7),(frame_right,frame_bottom+.7),"HS_BEYOND")
    text("A-01  |  DEVELOPED BUILDING SECTION  |  SCHEMATIC",
         frame_left+.35,frame_bottom+.25,.2)
    # Coordinate the developed section trace on every plan containing this stair.
    pts=[plan_point(landing,width/4),plan_point(length-mid,width/4),
         plan_point(length-mid,3*width/4),plan_point(landing,3*width/4)]
    for floor in range(b.n_floors):
        room=next((r for r in b.rooms_on(floor) if r.type=="stair" and r.rect),None)
        if room is None or any(abs(a-c)>1e-5 for a,c in zip(room.rect,stair.rect)):
            continue
        dx=floor*(b.brief.plot_width+8)
        for a,c in zip(pts,pts[1:]):
            dist=math.dist(a,c)
            for i in range(0,math.ceil(dist/0.3),2):
                def at(t):
                    return (dx+a[0]+(c[0]-a[0])*t/dist,a[1]+(c[1]-a[1])*t/dist)
                if dist>1e-8:
                    m.add_line(at(i*.3),at(min(dist,(i+1)*.3)),dxfattribs={"layer":"HS_NOTE"})
        for p in (pts[0],pts[-1]):
            e=m.add_text("A",height=0.25,dxfattribs={"layer":"HS_NOTE"})
            e.set_placement((dx+p[0]+0.12,p[1]+0.12))
