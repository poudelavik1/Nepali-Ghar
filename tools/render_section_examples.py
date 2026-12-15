"""Generate illustrative RC section cards. These are not construction designs."""
from pathlib import Path

import ezdxf
from ezdxf.enums import TextEntityAlignment

from nepali_house.rc_checks import beam_bars, beam_links, column_bars, column_links
from nepali_house.structural_drawing import (
    bar_groups, group_callout, link_description, link_segments, section_points,
)


def main():
    doc=ezdxf.new("R2000")
    doc.header["$INSUNITS"]=4
    for name,color in (("CONCRETE",7),("STEEL",5),("LINKS",3),("NOTES",2)):
        doc.layers.add(name,color=color)
    m=doc.modelspace()
    def line(a,b,layer):
        m.add_line(a,b,dxfattribs={"layer":layer})
    def text(s,x,y,h=18):
        e=m.add_text(s,height=h,dxfattribs={"layer":"NOTES"})
        e.set_placement((x,y),align=TextEntityAlignment.LEFT)
    def card(kind,w,d,bars,ox):
        def p(x,y):
            return (ox+x,y)
        corners=[p(0,0),p(w,0),p(w,d),p(0,d)]
        for a,b in zip(corners,corners[1:]+corners[:1]):
            line(a,b,"CONCRETE")
        link=bars["trial_links"]
        c=40+link["diameter_mm"]/2
        corners=[p(c,c),p(w-c,c),p(w-c,d-c),p(c,d-c)]
        for a,b in zip(corners,corners[1:]+corners[:1]):
            line(a,b,"LINKS")
        for a,b in link_segments(kind,w,d,bars):
            line(p(*a),p(*b),"LINKS")
        for x,y,dia in section_points(kind,w,d,bars):
            m.add_circle(p(x,y),dia/2,dxfattribs={"layer":"STEEL"})
        for i,(name,pts) in enumerate(bar_groups(kind,w,d,bars)):
            label,pts=group_callout(name,pts)
            target=p(w+110,d+70-i*(d+140)/2)
            for x,y,_ in pts:
                start=p(x,y)
                if name in ("Top","Bottom"):
                    yy=d+25 if name=="Top" else -25
                    line(start,p(x,yy),"NOTES")
                    line(p(x,yy),p(w+25,yy),"NOTES")
                    line(p(w+25,yy),target,"NOTES")
                else:
                    line(start,target,"NOTES")
            text(label,*target)
        text(f"{link['diameter_mm']} mm {link_description(kind,bars)} @ {link['spacing_mm']} mm",
             ox+w+110,-140,16)
        text(f"{kind.upper()}  {w} x {d} mm",ox,d+160,24)
        text("Illustrative trial - verify hooks and confinement",ox,-200,16)
    col=column_bars(450,600,0)
    col["trial_links"]=column_links(500,450,600,col)
    beam=beam_bars(450,700,1200,link=12,min_count=4)
    links=beam_links(5000,beam["effective_depth_mm"],beam["diameter_mm"],4)
    links["crosstie_bar_indices"]=[1,beam["count"]-2]
    card("column",450,600,col,0)
    card("beam",450,700,{"top":beam,"bottom":dict(beam),"trial_links":links},1250)
    dest=Path(__file__).resolve().parents[1]/"samples"/"RC_Detailing_Examples.dxf"
    doc.saveas(dest)
    print(dest)


if __name__=="__main__":
    main()
