"""Continuous concrete outlines and break marks for structural joint details."""
import math


def opposite_beam(beam, point, other_end, candidates):
    """Find the single collinear span continuing through this end at the same level."""
    dx, dy = other_end[0]-point[0], other_end[1]-point[1]
    matches = []
    for candidate in candidates:
        if candidate is beam:
            continue
        g = candidate["geometry"]
        for start, end in ((g["start"], g["end"]), (g["end"], g["start"])):
            if math.dist(start, point) > 1e-4:
                continue
            ux, uy = end[0]-point[0], end[1]-point[1]
            if (abs(end[2]-point[2]) <= 1e-4 and dx*ux+dy*uy < 0
                    and abs(dx*uy-dy*ux) < 1e-5):
                matches.append(candidate)
    return matches[0] if len(matches) == 1 else None


def through_bar_faces(beam, other):
    if not other or other["depth_mm"] != beam["depth_mm"]:
        return set()
    bars, opposite = beam.get("bars"), other.get("bars")
    if not bars or not opposite:
        return set()
    return {face for face in ("top", "bottom") if bars[face] == opposite[face]}


def same_column_bars(lower, upper):
    if not lower or not upper or not lower.get("bars") or not upper.get("bars"):
        return False
    if any(lower[key] != upper[key] for key in ("width_mm", "depth_mm")):
        return False
    return ({key: val for key, val in lower["bars"].items() if key != "trial_links"}
            == {key: val for key, val in upper["bars"].items() if key != "trial_links"})


def column_joint_outline(line, left, right, bottom, top, member_bottom, member_top,
                         left_arm=None, right_arm=None):
    """Draw a cut column with open, monolithic member connections at its faces."""
    width = right-left
    for a,b in ((left,left_arm),(right,right_arm)):
        if b is None:
            line((a,bottom),(a,top))
        else:
            line((a,bottom),(a,member_bottom))
            line((a,member_top),(a,top))
            if a != b:
                line((a,member_bottom),(b,member_bottom))
                line((a,member_top),(b,member_top))
    for z in (bottom,top):
        points=[(left,z),(left+.34*width,z),(left+.44*width,z-.27*width),
                (left+.57*width,z+.27*width),(left+.64*width,z),(right,z)]
        for a,b in zip(points,points[1:]):
            line(a,b)


def modeled_slab_cells(b):
    from .agents.etabs import structural_model

    model=structural_model(b)
    slabs={model["names"][k]:set(cells) for k,cells in model["slabs"].items()}
    if model["mumty"]:
        slabs["MUMTY"]={model["stair_cell"]}
    thickness={story:100 if story=="MUMTY" else round(model["slab_t"]*1000) for story in slabs}
    return slabs,thickness


def beam_slab_sides(geometry, grid_x, grid_y, cells):
    """Find the slab on either side of a model beam in the direction of the cut."""
    a,b=geometry["start"],geometry["end"]
    dx,dy=b[0]-a[0],b[1]-a[1]
    x,y=(a[0]+b[0])/2,(a[1]+b[1])/2
    tol=1e-4
    sides = [False,False]
    for i,j in cells:
        x0,x1,y0,y1=grid_x[i],grid_x[i+1],grid_y[j],grid_y[j+1]
        if abs(dy)<tol and x0+tol<x<x1-tol and min(abs(y-y0),abs(y-y1))<tol:
            side=dx*((y0+y1)/2-y)
        elif abs(dx)<tol and y0+tol<y<y1-tol and min(abs(x-x0),abs(x-x1))<tol:
            side=-dy*((x0+x1)/2-x)
        else:
            continue
        sides[int(side>0)]=True
    return tuple(sides)


def beam_slab_outline(line, x, y, width, depth, slab_depth, sides):
    """Draw the sectioned beam and slab as a continuous concrete outline."""
    top=y+depth
    soffit=top-slab_depth
    line((x,y),(x+width,y))
    for side,edge,sign in ((sides[0],x,-1),(sides[1],x+width,1)):
        line((edge,y),(edge,soffit if side else top))
        if not side:
            continue
        tip=edge+sign*.55
        line((edge,soffit),(tip,soffit))
        points=[(tip,soffit),(tip,soffit+slab_depth*.32),
                (tip-sign*.09,soffit+slab_depth*.46),(tip+sign*.09,soffit+slab_depth*.56),
                (tip,soffit+slab_depth*.7),(tip,top)]
        for a,b in zip(points,points[1:]):
            line(a,b)
    line((x-(.55 if sides[0] else 0),top),(x+width+(.55 if sides[1] else 0),top))


def draw_slab_column_joints(origin_x, slabs, slab_thickness, box, line, text, title, panel):
    """Show slab-to-frame projections based on the slab cells in the model."""
    cases={}
    for story,cells in slabs.items():
        for i,j in sorted({(p+di,q+dj) for p,q in cells
                           for di,dj in ((0,0),(0,1),(1,0),(1,1))}):
            for axis,negative,positive in (
                ("X",((i-1,j-1),(i-1,j)),((i,j-1),(i,j))),
                ("Y",((i-1,j-1),(i,j-1)),((i-1,j),(i,j)))):
                sides=(any(c in cells for c in negative),any(c in cells for c in positive))
                if not any(sides):
                    continue
                thickness=slab_thickness[story]
                cases.setdefault((thickness,*sides),(story,f"{chr(65+i)}/{j+1}",axis))
    if not cases:
        return
    top=-65
    width=27.6
    height=3.1+7.3*((len(cases)+1)//2)
    bottom=top-height
    box(origin_x,bottom,width,height)
    title(origin_x,bottom,width,"Slab-column joint details","SJ-01")
    text("SLAB-COLUMN JOINT DETAILS | ADJACENT SLAB PROJECTIONS",origin_x+.35,top-.65,.26)
    line((origin_x,top-1),(origin_x+width,top-1),"RC_SHEETS")
    for index,((thickness,left,right),(story,grid,axis)) in enumerate(sorted(cases.items())):
        x=origin_x+.4+(index%2)*13.55
        y=top-1.25-(index//2+1)*7.3
        name="Slab both sides" if left and right else ("Slab to left" if left else "Slab to right")
        panel(x,y,13.25,7,f"SJ-{index+1:02d} | {name}")
        text(f"Example {story} | Grid {grid} | {axis} projection",x+.3,y+5.55,.19)
        col_left,col_right=x+5.85,x+7.25
        slab_top=y+3.65
        slab_bottom=slab_top-thickness/250
        column_joint_outline(line,col_left,col_right,y+1.8,y+5,
                             slab_bottom,slab_top,x+2 if left else None,x+11.1 if right else None)
        label_x=x+2 if left else x+8.4
        text(f"{thickness} mm slab",label_x,slab_top+.25,.18)
        text("Slab meets the beam-column frame at this level.",x+.3,y+.95,.17)
        text("Projection, NTS. See framing plan and slab reinforcement sheets.",x+.3,y+.46,.15)
