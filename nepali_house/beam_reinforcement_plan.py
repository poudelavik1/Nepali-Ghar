"""Storey plans with the individual top and bottom trial beam bars."""
import math

from .structural_drawing import section_points


def draw_beam_reinforcement_plans(origin_x, beam_details, stories, grid_x, grid_y,
                                 schedules, box, line, text, title):
    sheet_top = -65
    for story_index,(story,items) in enumerate(stories.items(),1):
        details = [(mark,r) for level,mark,_,r,_ in beam_details if level==story]
        if not details:
            continue
        columns = {}
        for r,_ in items:
            g = r["geometry"]
            if g["kind"]=="column":
                columns[tuple(round(v,4) for v in g["start"][:2])] = (r["width_mm"]/1000,r["depth_mm"]/1000)
        points = [p for _,r in details for p in (r["geometry"]["start"],r["geometry"]["end"])]
        xmin,xmax = min(p[0] for p in points),max(p[0] for p in points)
        ymin,ymax = min(p[1] for p in points),max(p[1] for p in points)
        scale = min(2,19/max(xmax-xmin,ymax-ymin,1))
        view_width = max(11,(xmax-xmin)*scale+3)
        width = 2*view_width+15.8
        height = max((ymax-ymin)*scale+6.8,4.8+len(details)*.44)
        x,y=origin_x,sheet_top-height
        box(x,y,width,height)
        title(x,y,width,f"Beam reinforcement plan | {story}",f"BR-{story_index:02d}")
        text(f"BEAM REINFORCEMENT PLAN | {story}",x+.35,sheet_top-.62,.28)
        line((x,sheet_top-1),(x+width,sheet_top-1),"RC_SHEETS")
        for j,face in enumerate(("top","bottom")):
            left=x+.35+j*(view_width+.2)
            box(left,y+2.25,view_width,height-3.53)
            text(f"{face.upper()} LONGITUDINAL BARS",left+.25,sheet_top-1.82,.21)
            ox,oy=left+1.4-xmin*scale,y+3.4-ymin*scale
            def xy(point):
                return (ox+point[0]*scale,oy+point[1]*scale)
            for i,value in enumerate(grid_x):
                if xmin-.0001<=value<=xmax+.0001:
                    line(xy((value,ymin-.25)),xy((value,ymax+.36)),"RC_GRID")
                    ax,ay=xy((value,ymax+.4))
                    text(chr(65+i),ax,ay,.17,True)
            for i,value in enumerate(grid_y):
                if ymin-.0001<=value<=ymax+.0001:
                    line(xy((xmin-.3,value)),xy((xmax+.3,value)),"RC_GRID")
                    ax,ay=xy((xmin-.44,value))
                    text(str(i+1),ax,ay,.17,True)
            for mark,r in details:
                g=r["geometry"]
                a,c=g["start"],g["end"]
                length=math.dist(a[:2],c[:2])
                ux,uy=(c[0]-a[0])/length,(c[1]-a[1])/length
                nx,ny=-uy,ux
                w=r["width_mm"]/1000
                for offset in (-w/2,w/2):
                    line(xy((a[0]+nx*offset,a[1]+ny*offset)),
                         xy((c[0]+nx*offset,c[1]+ny*offset)),"RC_FRAME")
                bars=r.get("bars")
                if bars:
                    def support_inset(p):
                        section=columns.get(tuple(round(v,4) for v in p[:2]),(0,0))
                        return (abs(ux)*section[0]+abs(uy)*section[1])/2
                    near,far=support_inset(a),support_inset(c)
                    pts=section_points("beam",r["width_mm"],r["depth_mm"],bars)
                    target=(max if face=="top" else min)(p[1] for p in pts)
                    if near+far<length:
                        for px,py,_ in pts:
                            if abs(py-target)>1e-5:
                                continue
                            off=px/1000-w/2
                            line(xy((a[0]+ux*near+nx*off,a[1]+uy*near+ny*off)),
                                 xy((c[0]-ux*far+nx*off,c[1]-uy*far+ny*off)),"RC_BARS")
                label=xy(((a[0]+c[0])/2+nx*(w/2+.2),(a[1]+c[1])/2+ny*(w/2+.2)))
                text(mark,*label,.17,True)
            for (cx,cy),(w,d) in columns.items():
                ax,ay=xy((cx-w/2,cy-d/2))
                box(ax,ay,w*scale,d*scale,"RC_FRAME")
        sx=x+2*view_width+.95
        top=sheet_top-1.28
        box(sx,y+2.25,width-(sx-x)-.35,top-y-2.25)
        text("BEAM BAR SCHEDULE | ALL DIMENSIONS IN mm",sx+.25,top-.55,.2)
        offsets=(.25,2.1,4.35,6.6,8.8)
        for off,heading in zip(offsets,("Mark","Top bars","Bottom bars","Side bars","Links dia / legs / c/c")):
            text(heading,sx+off,top-1.03,.17)
        for i,(mark,r) in enumerate(details):
            row_y=top-1.53-.44*i
            bars=r.get("bars")
            values=[mark]
            if bars:
                values.extend(f"{bars[face]['count']} x {bars[face]['diameter_mm']}" for face in ("top","bottom"))
                side=bars.get("side_face")
                values.append(f"{side['count_per_face']} x {side['diameter_mm']}/face" if side else "-")
                link=bars["trial_links"]
                schedule=schedules.get(r["group"])
                end=link["spacing_mm"]
                middle=schedule["middle_spacing_mm"] if schedule else end
                spacing=str(end) if end==middle else f"{end} / {middle} / {end}"
                values.append(f"{link['diameter_mm']} / {link.get('legs',2)}L / {spacing}")
            else:
                values.append("Pending")
            for off,value in zip(offsets,values):
                text(value,sx+off,row_y,.16)
        text("Bar runs show the trial layout between supports. Verify anchorage and cutoffs. See GE sheets for link zones.",
             x+.35,y+1.7,.17)
        sheet_top=y-1.2
