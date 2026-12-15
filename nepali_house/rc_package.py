"""Generate the RC drawing sheets and calculation book from the same results."""
import copy
import json
import math
import shutil
import subprocess
import tempfile
import unicodedata
from pathlib import Path

import ezdxf

from .output_paths import project_stem
from .structural_drawing import (draw_sheets, section_key, section_points, link_outlines,
                                 link_description, bar_groups, group_callout, leader_path)


def consolidate_columns(report):
    """Use one reinforcement mark for split segments at the same plan location."""
    from .rc_checks import column_bars, column_links
    groups = {}
    for r in report["iterations"][-1]["members"]:
        g = r["geometry"]
        if g["kind"] == "column":
            x, y = g["start"][:2]
            groups.setdefault((g["story"], round(x, 4), round(y, 4), r["width_mm"], r["depth_mm"]), []).append(r)
    for (*_, w, d), rows in groups.items():
        bars = None
        if all(r.get("bars") for r in rows):
            bars = column_bars(w, d, max(r.get("required_mm2", 0) for r in rows))
            links = column_links(max(max(r.get("shear_mm2_per_m", 0), r.get("minor_shear_mm2_per_m", 0))
                                     for r in rows), w, d, bars)
            if bars and links:
                bars["trial_links"] = links
            else:
                bars = None
        for r in rows:
            r["bars"] = bars


def check_footing_locations(b, report):
    from shapely.geometry import Polygon, box
    footings = report.get("surface_foundation_checks", {}).get("footings", [])
    plot = Polygon(b.plot_poly) if b.plot_poly else box(0, 0, b.brief.plot_width, b.brief.plot_depth)
    ox, oy = b.grid.xs[0], b.grid.ys[0]
    footprints = []
    for f in footings:
        if not f.get("size_m"):
            continue
        x, y, h = ox + f["x"], oy + f["y"], f["size_m"] / 2
        shape = box(x-h, y-h, x+h, y+h)
        f["location_notes"] = [] if plot.covers(shape) else ["Outside property boundary"]
        footprints.append((f, shape))
    for i, (a, pa) in enumerate(footprints):
        for c, pc in footprints[i+1:]:
            if pa.intersection(pc).area > 1e-6:
                a["location_notes"].append("Overlaps " + c["tag"])
                c["location_notes"].append("Overlaps " + a["tag"])


def preliminary_report(b):
    """Frame geometry only. No reinforcement is inferred without ETABS results."""
    from .agents.etabs import structural_model
    s = structural_model(b)
    members = []
    levels = [(s["names"][k], (k-1)*s["fh"], k*s["fh"], s["nodes"], s["segs"])
              for k in range(1, s["nfl"]+1)]
    if s["mumty"]:
        z = s["nfl"] * s["fh"]
        levels.append(("MUMTY", z, z+s["mh"], s["mumty_nodes"], s["mumty_segs"]))
    for story, z0, z1, nodes, segs in levels:
        def point(n, z):
            return [s["xs"][n[0]], s["ys"][n[1]], z]
        for n in nodes:
            members.append({"frame": f"C{n}_{story}", "group": "column", "width_mm": round(s["col"]*1000),
                            "depth_mm": round(s["col"]*1000), "bars": None,
                            "geometry": {"kind": "column", "story": story, "start": point(n,z0), "end": point(n,z1)}})
        for a, c in segs:
            depths = s["mumty_beam_depths"] if story=="MUMTY" else s["floor_beam_depths"]
            d = round(depths[(a,c)]*1000)
            members.append({"frame": f"B{a}_{c}_{story}", "group": f"beam_{d}", "width_mm": 230,
                            "depth_mm": d, "bars": None,
                            "geometry": {"kind": "beam", "story": story, "start": point(a,z1), "end": point(c,z1)}})
    return {"status": "analysis_pending", "design_code": s["code"], "iterations": [{"iteration": 0, "members": members}]}


def tex_text(value):
    s = unicodedata.normalize("NFKD", str(value)).encode("ascii", "replace").decode("ascii")
    escapes = {"\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "#": r"\#", "$": r"\$",
               "%": r"\%", "&": r"\&", "_": r"\_", "^": r"\textasciicircum{}", "~": r"\textasciitilde{}"}
    return "".join(escapes.get(c, c) for c in s)


def section_tex(r):
    kind, w, d, bars = r["geometry"]["kind"], r["width_mm"], r["depth_mm"], r.get("bars")
    scale = 4.0 / max(w, d)
    W, H = w*scale, d*scale
    out = [r"\begin{tikzpicture}[x=1cm,y=1cm]", f"\\draw[thick] (0,0) rectangle ({W:.3f},{H:.3f});"]
    if bars:
        diameter = bars["trial_links"]["diameter_mm"]
        c = (40+diameter/2)*scale
        for outline in link_outlines(kind,w,d,bars):
            path = " -- ".join(f"({x*scale:.4f},{y*scale:.4f})" for x,y in outline)
            out.append(f"\\draw[green!45!black,line width=0.45pt,line join=round] {path} -- cycle;")
        for x, y, dia in section_points(kind, w, d, bars):
            out.append(f"\\fill[red!70!black] ({x*scale:.3f},{y*scale:.3f}) circle ({dia*scale/2:.3f}cm);")
        groups=bar_groups(kind,w,d,bars)
        for j,(name,pts) in enumerate(groups):
            yy=H+0.7-j*(H+1.4)/max(1,len(groups)-1)
            junction=f"({W+0.7:.3f},{yy:.3f})"
            label,pts=group_callout(name,pts)
            for x,y,_ in pts:
                path=leader_path(name,(x*scale,y*scale),W,H,(W+0.7,yy),0.2)
                coords=" -- ".join(f"({a:.3f},{b:.3f})" for a,b in path)
                out.append(r"\draw[thin] "+coords+";")
            out.append(f"\\node[right] at {junction} {{{label}}};")
        link=bars["trial_links"]
        ly=H*0.28 if kind=="column" else H/2
        legs=(f"V{link.get('legs_vertical',2)}/H{link.get('legs_horizontal',2)}"
              if kind=="column" else f"{link.get('legs',2)}L")
        out.append(f"\\draw[green!45!black,->] ({W+0.7:.3f},{ly:.3f}) node[right]{{{link['diameter_mm']} mm {legs} @ {link['spacing_mm']} mm}} -- ({W-c:.3f},{ly:.3f});")
    else:
        out.append(f"\\node at ({W/2:.3f},{H/2:.3f}) {{Pending}};")
    out += [f"\\node[below] at ({W/2:.3f},-1.5) {{{w} x {d} mm}};", r"\end{tikzpicture}"]
    return "\n".join(out)


def calculation_tex(b, report):
    last = report["iterations"][-1]["members"]
    unique = {}
    for r in last:
        key = section_key(r)
        if key not in unique:
            unique[key] = []
        unique[key].append(r)
    lines = [r"\documentclass[11pt]{article}", r"\usepackage[margin=22mm]{geometry}",
             r"\usepackage{tikz,amsmath,booktabs,longtable,hyperref}", r"\hypersetup{hidelinks}",
             r"\begin{document}", r"\begin{center}{\LARGE Reinforced concrete calculations}\par",
             tex_text(b.brief.name) + r"\par Owner: " + tex_text(b.brief.owner or "Not specified") + r"\end{center}",
             r"\section*{Design status}", tex_text(report["status"]) + r"\par",
             "Design basis for ETABS frame demands: " + tex_text(report.get("design_code", "")) + r"\par",
             r"Selected detailing checks follow NBC 105:2025 Annex A, sections 4.1 and 4.2.",
             r"Trial bars and footing sizes are preliminary. Verify joints, capacity design shear, confinement, "
             r"anchorage, serviceability and foundation design with a structural engineer.",
             r"\section*{Sizing iterations}"]
    if report.get("beam_grid_line_rule"):
        lines.append("Beams along a grid line on the same storey share a section and reinforcement trial. "
                     "Top, bottom and transverse steel are screened against the governing beam demands "
                     "along the line." + r"\par")
    for it in report["iterations"]:
        lines.append(f"Iteration {it['iteration']}: {len(it['members'])} frame segments. " +
                     "Groups requiring review: " + tex_text(", ".join(it.get("failed_groups", [])) or "none recorded") + r"\par")
    lines.append(r"\section*{Member sections}")
    counters = {"beam": 0, "column": 0}
    for (kind, w, d, _), rows in unique.items():
        counters[kind] += 1
        tag = ("B" if kind == "beam" else "C") + str(counters[kind])
        r, bars = rows[0], rows[0].get("bars")
        lines += [r"\subsection*{" + f"{tag} {kind} {w} x {d} mm" + "}",
                  section_tex(r), r"\par", f"Applies to {len(rows)} frame segments. Section diagram enlarged."]
        if kind == "column":
            lines.append(f"Gross area $A_g={w}\\times {d}={w*d}\\,\\mathrm{{mm}}^2$. "
                         f"NBC longitudinal range $0.01 A_g$ to $0.04 A_g$ is "
                         f"${0.01*w*d:.0f}$ to ${0.04*w*d:.0f}\\,\\mathrm{{mm}}^2$.")
        else:
            lines.append(r"Beam face steel is checked against the ETABS demand and the selected NBC minimum and maximum. "
                         r"The minimum ratio is $0.24\sqrt{f_{ck}}/f_y$ and the maximum is $0.025$.")
        if bars:
            if kind == "column":
                lines.append(f"Longitudinal bars {bars['count']} of {bars['diameter_mm']} mm. "
                             f"$A_s={bars['count']}\\pi({bars['diameter_mm']})^2/4={bars['area_mm2']:.1f}\\,\\mathrm{{mm}}^2$. "
                             f"Steel ratio ${100*bars['ratio']:.2f}\\%$.")
                lines.append(f"Maximum ETABS longitudinal demand ${max(x.get('required_mm2', 0) for x in rows):.1f}"
                             r"\,\mathrm{mm}^2$.")
                lines.append(f"Maximum ETABS shear steel demand is "
                             f"${max(max(x.get('shear_mm2_per_m', 0), x.get('minor_shear_mm2_per_m', 0)) for x in rows):.1f}"
                             r"\,\mathrm{mm}^2/\mathrm{m}$.")
            else:
                for face in ("top", "bottom"):
                    v = bars[face]
                    req = max(x.get(face+"_required_mm2", 0) for x in rows)
                    lines.append(f"{face.title()} bars {v['count']} of {v['diameter_mm']} mm. "
                                 f"$A_s={v['count']}\\pi({v['diameter_mm']})^2/4={v['area_mm2']:.1f}"
                                 f"\\,\\mathrm{{mm}}^2$; ETABS demand up to ${req:.1f}\\,\\mathrm{{mm}}^2$.")
                    lines.append(f"Estimated effective depth ${v['effective_depth_mm']:.1f}\\,\\mathrm{{mm}}$ and "
                                 f"provided steel ratio ${100*v['ratio']:.3f}\\%$.")
                demand = max(x.get("shear_mm2_per_m", 0) + x.get("torsion_transverse_mm2_per_m", 0) for x in rows)
                lines.append(f"Maximum combined ETABS shear and torsion steel demand "
                             f"${demand:.1f}\\,\\mathrm{{mm}}^2/\\mathrm{{m}}$.")
            link = bars["trial_links"]
            legs=min(link.get("legs_vertical",link.get("legs",2)),link.get("legs_horizontal",link.get("legs",2)))
            lines.append(f"Trial links {link['diameter_mm']} mm at {link['spacing_mm']} mm. "
                         f"{link_description(kind,bars)}. At least {legs} legs provide ${legs*math.pi*link['diameter_mm']**2/4*1000/link['spacing_mm']:.1f}"
                         r"\,\mathrm{mm}^2/\mathrm{m}$. "
                         r"Green line indicates the outer link. Red circles indicate longitudinal bars. "
                         r"Nominal cover is 40 mm. ")
            if kind == "beam":
                side=bars.get("side_face")
                if side:
                    lines.append(f"Side-face trial: {side['count_per_face']} bars of "
                                 f"{side['diameter_mm']} mm on each face. "
                                 "Based on IS 456 clause 26.5.1.3.")
                if any(x.get("torsion_required_mm2",0)>0 for x in rows):
                    lines.append("Torsion perimeter reinforcement and anchorage require separate design review.")
                lines.append(r"Vertical stirrups and any internal crossties are shown schematically. "
                             r"Verify hooks, capacity shear and end-zone spacing.")
            else:
                lines.append(r"The outer hoop and internal crossties are shown schematically. "
                             r"V and H denote vertical and horizontal legs in the section. "
                             r"Verify hook engagement, capacity shear and joint confinement.")
        else:
            lines.append(r"\textbf{Reinforcement pending.} Obtain analysis demands and complete design before detailing.")
        lines.append(r"\par")
    from .frame_elevation import beam_schedules
    schedules = {group: s for group,s in beam_schedules(last).items() if s}
    if schedules:
        lines += [r"section*{Grid-line beam reinforcement elevations}",
                  r"See the GE sheets in the structural DXF. The schedule uses NBC 105:2025 Annex A 4.1.2 and 4.1.3 "
                  r"for the trial end zones, first link position and midspan spacing limit. "
                  r"Each schedule is screened against the whole grid-line demand envelope. "
                  r"The longitudinal bar trial is carried through the drawn span. "
                  r"Verify capacity shear, torsion, additional yielding zones, development length and cutoffs.",
                  r"\begin{longtable}{lrrrr}",
                  r"\toprule Grid-line group & Link & End length & End spacing & Middle spacing \\",
                  r" & mm / legs & mm & mm & mm \\ \midrule \endhead"]
        for group,s in schedules.items():
            lines.append(f"{tex_text(group)} & {s['diameter_mm']}/{s['legs']} & {s['end_length_mm']:.0f} "
                         f"& {s['end_spacing_mm']} & {s['middle_spacing_mm']} " + r"\\")
        lines += [r"\bottomrule\end{longtable}",
                  r"End-zone lengths are measured from the support faces. If end zones overlap, keep the end spacing throughout."]
    from .screening_report import screening_tex
    lines.extend(screening_tex(report, tex_text))
    lines.append(r"\section*{Review notes} The bar positions are schematic. Verify concrete cover for exposure, bar spacing, "
                 r"development lengths, laps, joint capacity and seismic detailing against the applicable codes. "
                 r"ETABS design demands depend on the model and load combinations.\end{document}")
    return "\n".join(lines)


def fallback_pdf(path, b, report):
    """Render the same section figures when a LaTeX compiler is unavailable."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen.canvas import Canvas

    pdf = Canvas(str(path), pagesize=A4)
    _, page_h = A4
    unique = {}
    for r in report["iterations"][-1]["members"]:
        unique.setdefault(section_key(r), []).append(r)
    def label(x, y, value, size=10):
        pdf.setFillColorRGB(0, 0, 0)
        pdf.setFont("Helvetica", size)
        pdf.drawString(x, y, str(value).encode("ascii", "replace").decode("ascii"))
    for index, ((kind, w, d, _), rows) in enumerate(unique.items(), 1):
        r, bars = rows[0], rows[0].get("bars")
        label(45, page_h-48, "Reinforced concrete calculations", 18)
        label(45, page_h-70, b.brief.name + " | " + (b.brief.owner or "Owner not specified"))
        label(45, page_h-90, "Status: " + report["status"])
        label(45, page_h-125, f"Section {index}: {kind} {w} x {d} mm", 14)
        scale = 160 / max(w, d)
        x, y = 85, page_h-340
        pdf.rect(x, y, w*scale, d*scale)
        if bars:
            pdf.setStrokeColorRGB(0, .45, 0)
            pdf.setLineWidth(.45)
            for outline in link_outlines(kind,w,d,bars):
                path=pdf.beginPath()
                path.moveTo(x+outline[0][0]*scale,y+outline[0][1]*scale)
                for a,z in outline[1:]:
                    path.lineTo(x+a*scale,y+z*scale)
                path.close()
                pdf.drawPath(path)
            pdf.setLineWidth(1)
            pdf.setFillColorRGB(.75, 0, 0)
            for bx, by, dia in section_points(kind, w, d, bars):
                pdf.circle(x+bx*scale, y+by*scale, dia*scale/2, stroke=0, fill=1)
            label(x+w*scale+12, y+d*scale-10, "Top bars" if kind == "beam" else "Perimeter bars")
            label(x+w*scale+12, y+d*scale/2, link_description(kind,bars))
            if kind == "beam":
                label(x+w*scale+12, y+10, "Bottom bars")
        else:
            label(x+10, y+d*scale/2, "Pending")
        y -= 30
        label(45, y, f"Width {w} mm, depth {d} mm. Diagram enlarged.")
        y -= 22
        if bars:
            faces = ("top", "bottom") if kind == "beam" else (None,)
            for face in faces:
                v = bars[face] if face else bars
                label(45, y, f"{face or 'Longitudinal'}: {v['count']} x {v['diameter_mm']} mm, As = {v['area_mm2']:.1f} mm2")
                y -= 18
            link = bars["trial_links"]
            label(45, y, f"Trial links: {link['diameter_mm']} mm at {link['spacing_mm']} mm. Cover shown 40 mm.")
            y -= 18
            label(45, y, link_description(kind,bars) + ". Verify hooks and capacity design.")
            if kind == "column":
                y -= 18
                label(45, y, "Crossties and confinement require separate design.")
        else:
            label(45, y, "Reinforcement pending analysis.")
        y -= 35
        label(45, y, "Trial details require engineer review. Verify confinement, anchorage and joints.")
        label(45, y-18, "See structural screening and trial details for slabs, stairs and foundations.")
        label(45, 45, "PDF rendered from the same data. Editable LaTeX source accompanies this file.")
        pdf.showPage()
    # Keep the analysis results in the PDF even without a LaTeX installation.
    import textwrap
    from .screening_report import screening_tex
    sections = screening_tex(report, lambda v: str(v))
    if sections:
        y = page_h - 55
        label(45, y, "Structural screening results", 16)
        y -= 30
        for entry in sections:
            plain = entry.replace(r"\section*{", "").replace(r"\par", "").replace(r"\%", "%")
            plain = plain.replace("$", "").replace("{", "").replace("}", "")
            if "tikzpicture" in plain:
                continue
            for row in textwrap.wrap(plain, width=90) or [""]:
                if y < 50:
                    pdf.showPage()
                    y = page_h - 50
                label(45, y, row)
                y -= 15
        pdf.showPage()
    from .report_figures import draw_pdf_details
    draw_pdf_details(pdf, report)
    pdf.save()


def write_package(b, dxf_path, report=None):
    """Update DXF sheets and write the editable calculation book and PDF."""
    dxf = Path(dxf_path)
    report = copy.deepcopy(report) if report is not None else preliminary_report(b)
    failed = set(report["iterations"][-1].get("failed_groups", []))
    for row in report["iterations"][-1]["members"]:
        if row["group"] in failed or row.get("errors"):
            row["bars"] = None
    consolidate_columns(report)
    check_footing_locations(b, report)
    doc = ezdxf.readfile(dxf)
    # Refresh the developed house section with the latest footing trials.
    from .house_section import draw_house_section
    m = doc.modelspace()
    title = next((e for e in m if e.dxftype() == "TEXT" and e.dxf.layer == "HS_NOTE"
                  and e.dxf.text.startswith("DEVELOPED SECTION A-A")), None)
    section_origin = (title.dxf.insert.x, -30) if title else None
    for e in list(m):
        if e.dxf.layer in ("HS_CUT", "HS_BEYOND", "HS_NOTE"):
            m.delete_entity(e)
    draw_house_section(b, doc, report, section_origin)
    draw_sheets(doc, b, report)
    from .foundation_stair_drawing import LAYERS as detail_layers, draw_foundation_stairs, write_detail_dxf
    from ezdxf import bbox
    modelspace = doc.modelspace()
    for entity in list(modelspace):
        if entity.dxf.layer in detail_layers:
            modelspace.delete_entity(entity)
    ext = bbox.extents(modelspace)
    detail_top = ext.extmin.y - 5 if ext.has_data else -150
    draw_foundation_stairs(doc, b, report, (0, detail_top))
    doc.saveas(dxf)
    details = dxf.with_name(dxf.stem + "_foundation_staircase.dxf")
    write_detail_dxf(b, report, details)
    stem = dxf.parent / (project_stem(b.brief) + "_RC_calculations")
    tex, pdf = Path(str(stem)+".tex"), Path(str(stem)+".pdf")
    tex.write_text(calculation_tex(b, report), encoding="utf-8")
    compiler = shutil.which("pdflatex") or shutil.which("xelatex")
    compiled = False
    if compiler:
        with tempfile.TemporaryDirectory() as temp:
            try:
                result = subprocess.run([compiler, "-interaction=nonstopmode", "-halt-on-error", "-output-directory", temp,
                                         str(tex.resolve())], cwd=temp, capture_output=True, timeout=120)
                generated = Path(temp) / (tex.stem + ".pdf")
                if result.returncode == 0 and generated.exists():
                    shutil.copyfile(generated, pdf)
                    compiled = True
            except (OSError, subprocess.TimeoutExpired):
                pass
    if not compiled:
        fallback_pdf(pdf, b, report)
    return {"tex": str(tex), "pdf": str(pdf), "details_dxf": str(details), "latex_compiled": compiled}
