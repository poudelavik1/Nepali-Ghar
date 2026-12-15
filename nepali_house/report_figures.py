"""Schematic reinforcement figures for the calculation report."""


def footing_figure(f):
    """Plan and section, with bar marks tied to the footing trial."""
    size = f.get("size_m")
    h = f.get("trial_thickness_m")
    dia = f.get("bar_diameter_mm")
    spacing = f.get("bar_spacing_mm")
    if not (size and h):
        return ""
    parts = [r"\begin{center}\begin{tikzpicture}[x=1cm,y=1cm,font=\small]",
             r"\draw[thick] (0,0) rectangle (2.8,2.8);",
             r"\draw[thick,fill=gray!20] (1.05,1.05) rectangle (1.75,1.75);",
             r"\node[above] at (1.4,2.8) {Plan};",
             r"\node[below] at (1.4,0) {" + f"{size*1000:.0f} mm square" + "};"]
    if dia:
        parts += [r"\foreach \p in {0.3,0.65,...,2.5} {\draw[red!75!black] (\p,0.2)--(\p,2.6) (0.2,\p)--(2.6,\p);}",
                  r"\draw[->] (3.55,3.15)--(2.3,2.35);",
                  r"\node[anchor=west] at (3.6,3.15) {FB1: bottom bars, each way};",
                  r"\node[anchor=west] at (3.6,2.8) {" + f"{dia} mm @ {spacing} mm" + "};"]
    parts += [r"\draw[thick] (4,0.1) rectangle (8.1,0.8);",
              r"\draw[thick,fill=gray!20] (5.7,0.8) rectangle (6.4,1.9);",
              r"\node[above] at (6.05,1.9) {Column};",
              r"\node[below] at (6.05,0.1) {" + f"Section, h = {h*1000:.0f} mm" + "};"]
    if dia:
        parts += [r"\draw[red!75!black,thick] (4.25,0.3)--(7.85,0.3);",
                  r"\foreach \x in {4.4,4.8,...,7.6} {\fill[red!75!black] (\x,0.37) circle (0.045);}",
                  r"\draw[->] (8.4,1.25)--(7.55,0.37);",
                  r"\node[anchor=west] at (8.4,1.25) {FB1};",
                  r"\node[anchor=west] at (8.4,0.85) {75 mm cover};"]
    else:
        parts.append(r"\node at (6.05,0.45) {Steel pending};")
    parts.append(r"\end{tikzpicture}\par\footnotesize Schematic only. Bar ends and anchorage require detailing.\end{center}")
    return " ".join(parts)


def stair_figure(s):
    """Typical section and transverse bar indication for a stair flight or landing."""
    t = s.get("trial")
    flight = s["kind"].startswith("flight")
    parts = [r"\begin{center}\begin{tikzpicture}[x=1cm,y=1cm,font=\small]"]
    if flight:
        parts += [r"\draw[thick] (0,0)--(4,2.4)--(4,1.85)--(0,-0.55)--cycle;"]
        steps = "(0,0)" + "".join(f"--({4*i/8:.2f},{2.4*(i+1)/8:.2f})--({4*(i+1)/8:.2f},{2.4*(i+1)/8:.2f})" for i in range(8))
        parts.append(r"\draw[thick] " + steps + ";")
        top, bottom = "(0.2,0)--(3.8,2.16)", "(0.2,-0.31)--(3.8,1.85)"
        top_point, bottom_point = "(3,1.68)", "(2.8,1.25)"
        title = "Longitudinal section"
    else:
        parts.append(r"\draw[thick] (0,0) rectangle (4,0.55);")
        top, bottom = "(0.2,0.43)--(3.8,0.43)", "(0.2,0.12)--(3.8,0.12)"
        top_point, bottom_point = "(3,0.43)", "(2.8,0.12)"
        title = "Landing section"
    if t:
        parts += [r"\draw[red!75!black,thick] " + top + " " + bottom + ";",
                  r"\draw[->] (5.0,2.7)--" + top_point + ";",
                  r"\node[anchor=west] at (5,2.7) {T1: top bars};",
                  r"\draw[->] (5.0,0.7)--" + bottom_point + ";",
                  r"\node[anchor=west] at (5,0.7) {B1: bottom bars};",
                  r"\node[anchor=west] at (5,1.7) {" + f"{t['diameter_mm']} mm @ {t['spacing_mm']} mm" + "};",
                  r"\node[anchor=west] at (5,1.3) {" + f"{t['cover_mm']} mm cover" + "};"]
    else:
        parts.append(r"\node[anchor=west] at (4.4,1.1) {Reinforcement pending};")
    parts.append(r"\end{tikzpicture}\par\footnotesize " + title +
                 r" (schematic). Trial bars shown along the section. Transverse bars, supports and anchorage require detailing.\end{center}")
    return " ".join(parts)


def stair_plan_figure(t):
    """Plan projection of the trial longitudinal and transverse stair bars."""
    return (r"\begin{center}\begin{tikzpicture}[x=1cm,y=1cm,font=\small] "
            r"\draw[thick] (0,0) rectangle (4,1.6); "
            r"\foreach \y in {0.2,0.4,...,1.4} {\draw[red!75!black,thick] (0.15,\y)--(3.85,\y);} "
            r"\foreach \x in {0.3,0.6,...,3.6} {\draw[blue!70!black] (\x,0.15)--(\x,1.45);} "
            r"\draw[->] (4.4,1.8)--(3.4,1.4); "
            r"\node[anchor=west] at (4.45,1.8) {L1: longitudinal}; "
            r"\draw[->] (4.4,0.65)--(3.3,0.65); "
            r"\node[anchor=west] at (4.45,0.65) {D1: transverse}; "
            r"\node[anchor=west] at (4.45,1.25) {" + f"{t['diameter_mm']} mm @ {t['spacing_mm']} mm" +
            r"}; \node[below] at (2,0) {Plan, trial bar directions}; "
            r"\end{tikzpicture}\par\footnotesize Both faces use the same screening trial. "
            r"Verify support bars, laps and anchorage in the final detail.\end{center}")


def draw_pdf_details(pdf, report):
    """Draw labelled details when a TeX compiler is unavailable."""
    data=report.get("surface_foundation_checks") or {}
    items=[("footing",f) for f in data.get("footings",[]) if f.get("size_m")]
    items += [("stair",s) for s in data.get("slabs",[])
              if s["kind"].startswith("flight") or s["kind"] in ("mid landing","floor landing")]
    if not items:
        return
    from reportlab.lib.pagesizes import A4
    _,height=A4
    def text(x,y,s,size=10):
        pdf.setFillColorRGB(0,0,0)
        pdf.setFont("Helvetica",size)
        pdf.drawString(x,y,str(s))
    def line(x,y,a,b,red=False):
        pdf.setStrokeColorRGB(*((.7,0,0) if red else (0,0,0)))
        pdf.line(x,y,a,b)
    for i,(kind,item) in enumerate(items):
        if i%3==0:
            text(45,height-45,"Foundation and staircase reinforcement",16)
        y=height-105-(i%3)*235
        if kind=="footing":
            text(45,y,f"{item['tag']}  |  Isolated footing",13)
            size,h=item["size_m"],item["trial_thickness_m"]
            text(45,y-17,f"Trial {size*1000:.0f} x {size*1000:.0f} x {h*1000:.0f} mm")
            pdf.setStrokeColorRGB(0,0,0)
            pdf.rect(55,y-142,95,95)
            pdf.rect(91,y-106,23,23)
            pdf.rect(210,y-123,150,30)
            pdf.rect(273,y-93,24,31)
            text(80,y-158,"Plan")
            text(260,y-140,"Section")
            if item.get("bar_diameter_mm"):
                for v in range(63,146,12):
                    line(v,y-135,v,y-54,True)
                    line(62,y-142+v-55,143,y-142+v-55,True)
                line(217,y-116,353,y-116,True)
                pdf.setFillColorRGB(.7,0,0)
                for v in range(222,354,12):
                    pdf.circle(v,y-112,2,stroke=0,fill=1)
                line(365,y-86,344,y-112)
                text(370,y-86,"FB1: bottom bars")
                text(370,y-102,f"{item['bar_diameter_mm']} mm @ {item['bar_spacing_mm']} mm")
                text(370,y-118,"Each way, 75 mm cover")
        else:
            text(45,y,f"{item['story']}  |  {item['kind']}",13)
            if item["kind"].startswith("flight"):
                line(55,y-130,255,y-42)
                line(55,y-145,255,y-57)
                line(55,y-130,55,y-145)
                line(255,y-42,255,y-57)
                for k in range(8):
                    x=55+25*k
                    z=y-130+11*k
                    line(x,z,x,z+11)
                    line(x,z+11,x+25,z+11)
            else:
                pdf.setStrokeColorRGB(0,0,0)
                pdf.rect(55,y-110,200,30)
            t=item.get("trial")
            if t:
                if item["kind"].startswith("flight"):
                    line(65,y-129,245,y-50,True)
                    line(65,y-139,245,y-60,True)
                    line(270,y-52,210,y-66)
                    line(270,y-96,210,y-80)
                else:
                    line(63,y-85,247,y-85,True)
                    line(63,y-105,247,y-105,True)
                text(275,y-52,"T1: top bars")
                text(275,y-96,"B1: bottom bars")
                text(275,y-120,f"{t['diameter_mm']} mm @ {t['spacing_mm']} mm")
                text(275,y-136,f"{t['cover_mm']} mm cover")
            else:
                text(275,y-90,"Reinforcement pending")
        text(45,y-192,"Schematic only. Verify anchorage, supports and detailing.")
        if i%3==2 or i==len(items)-1:
            pdf.showPage()
    flights=[s for s in data.get("slabs",[]) if s["kind"].startswith("flight") and s.get("trial")]
    for i,s in enumerate(flights):
        if i%4==0:
            text(45,height-45,"Stair reinforcement plans",16)
        y=height-110-(i%4)*170
        t=s["trial"]
        text(45,y,f"{s['story']}  |  {s['kind']}",13)
        pdf.setStrokeColorRGB(0,0,0)
        pdf.rect(55,y-100,190,75)
        for v in range(32,98,9):
            line(60,y-v,240,y-v,True)
        pdf.setStrokeColorRGB(0,0,.7)
        for u in range(65,241,12):
            pdf.line(u,y-95,u,y-30)
        text(260,y-42,"L1: longitudinal, red")
        text(260,y-60,"D1: transverse, blue")
        text(260,y-78,f"{t['diameter_mm']} mm @ {t['spacing_mm']} mm, trial")
        text(260,y-96,"Both faces screened. Verify anchorage.")
        if i%4==3 or i==len(flights)-1:
            pdf.showPage()
