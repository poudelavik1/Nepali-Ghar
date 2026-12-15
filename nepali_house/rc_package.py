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
    """Screen centered trial pads and identify foundation arrangements to design."""
    from shapely.geometry import LineString, Point, Polygon, box
    from shapely.ops import nearest_points
    from .structural_screening import combined_footing_screen

    data = report.get("surface_foundation_checks")
    if not data:
        return
    plot = Polygon(b.plot_poly) if b.plot_poly else box(0, 0, b.brief.plot_width, b.brief.plot_depth)
    ox, oy = b.grid.xs[0], b.grid.ys[0]
    gap_limit = boundary_limit = 0.30  # Preliminary layout screens, in metres.
    tolerance = 1e-6
    footprints, centers, pads, boundary, close_pairs = {}, {}, {}, {}, []
    arrangements, edge_alternatives = [], []
    data["foundation_layout"] = {"pad_gap_screen_m": gap_limit, "boundary_screen_m": boundary_limit,
                                 "arrangements": arrangements, "edge_alternatives": edge_alternatives}
    for f in data.get("footings", []):
        f["location_notes"] = []
        f["foundation_arrangement"] = "Sizing pending"
        if not f.get("size_m"):
            continue
        x, y, h = ox + f["x"], oy + f["y"], f["size_m"] / 2
        shape = box(x-h, y-h, x+h, y+h)
        tag = f["tag"]
        pads[tag], footprints[tag], centers[tag] = f, shape, (x, y)
        f["foundation_arrangement"] = "Isolated trial"
        clearance = shape.distance(plot.boundary)
        if not plot.covers(shape):
            f["location_notes"].append("Outside property boundary")
            boundary[tag] = "centered trial pad crosses the property line"
        elif clearance + tolerance < boundary_limit:
            f["location_notes"].append(f"{clearance:.3f} m clear to property line")
            boundary[tag] = f"centered trial pad has {clearance:.3f} m clear to the property line"

    def add_arrangement(mark, kind, tags, links, reason):
        arrangements.append({"mark": mark, "type": kind, "pads": tags, "links": links, "reason": reason})
        for tag in tags:
            pads[tag]["foundation_arrangement"] = mark

    def rectangular_trial(tags):
        xmin = min(footprints[tag].bounds[0] for tag in tags)
        ymin = min(footprints[tag].bounds[1] for tag in tags)
        xmax = max(footprints[tag].bounds[2] for tag in tags)
        ymax = max(footprints[tag].bounds[3] for tag in tags)
        rectangle = box(xmin, ymin, xmax, ymax)
        local_bounds = [xmin-ox, ymin-oy, xmax-ox, ymax-oy]
        conflicts = [tag for tag, footprint in footprints.items()
                     if tag not in tags and rectangle.intersection(footprint).area > tolerance]
        return rectangle, {"rectangle_m": local_bounds, "footprint_conflicts": conflicts,
                           "crosses_property_line": not plot.covers(rectangle),
                           "design": combined_footing_screen([pads[p] for p in tags], local_bounds,
                                                             data.get("foundation_inputs", {}))}

    neighbors = {tag: set() for tag in pads}
    trials = list(footprints.items())
    for i, (a, shape) in enumerate(trials):
        for c, other in trials[i+1:]:
            gap = shape.distance(other)
            if gap + tolerance >= gap_limit:
                continue
            overlap = shape.intersection(other).area > tolerance
            for first, second in ((a, c), (c, a)):
                note = f"Overlaps {second}" if overlap else f"{gap:.3f} m clear to {second}"
                pads[first]["location_notes"].append(note)
            neighbors[a].add(c)
            neighbors[c].add(a)
            close_pairs.append((a, c, gap, overlap))

    assigned = set()
    combined_rectangles = []
    combined_count = 0
    for tag in pads:
        if tag in assigned or not neighbors[tag]:
            continue
        component = set()
        pending = [tag]
        while pending:
            member = pending.pop()
            if member not in component:
                component.add(member)
                pending.extend(neighbors[member] - component)
        tags = [p for p in pads if p in component]
        pairs = [(a, c, gap, overlap) for a, c, gap, overlap in close_pairs if a in component]
        reason = [f"{a}/{c} overlap" if overlap else f"{a}/{c} have {gap:.3f} m clear"
                  for a, c, gap, overlap in pairs]
        reason.extend(f"{p}: {boundary[p]}" for p in tags if p in boundary)
        kind = "Boundary-constrained combined footing" if component & boundary.keys() else "Combined footing"
        combined_count += 1
        add_arrangement(f"CF-{combined_count:02d}", kind, tags, [(a, c) for a, c, _, _ in pairs], ". ".join(reason))
        rectangle, trial = rectangular_trial(tags)
        combined_rectangles.append(rectangle)
        arrangements[-1].update(trial)
        assigned.update(component)

    strap_count = 0
    interior = set(pads) - assigned - boundary.keys()
    unresolved_rows = {}
    for tag, reason in boundary.items():
        if tag in assigned:
            continue
        x, y = centers[tag]
        candidates = []
        center = Point(x, y)
        edge, _ = nearest_points(plot.boundary, center)
        inward_x, inward_y = x-edge.x, y-edge.y
        if center.distance(edge) <= tolerance:
            inset = plot.buffer(-0.01)
            if not inset.is_empty:
                inner, _ = nearest_points(inset, center)
                inward_x, inward_y = inner.x-x, inner.y-y
        inward_length = math.hypot(inward_x, inward_y)
        for other in interior:
            u, v = centers[other]
            if min(abs(x-u), abs(y-v)) > tolerance:
                continue
            link = LineString([centers[tag], centers[other]])
            if not plot.covers(center) or min(link.length, inward_length) <= tolerance:
                continue
            # The strap needs an inward lever arm to counter the edge pad eccentricity.
            inward = (u-x)*inward_x + (v-y)*inward_y
            if inward < inward_length*link.length/math.sqrt(2) - tolerance:
                continue
            if (plot.covers(link) and all(not link.intersects(rectangle) for rectangle in combined_rectangles)
                    and all(not link.intersects(shape) for p, shape in footprints.items() if p not in (tag, other))):
                candidates.append((link.length, other))
        strap_count += 1
        mark = f"SF-{strap_count:02d}"
        if candidates:
            _, other = min(candidates)
            add_arrangement(mark, "Strap footing", [tag, other], [(tag, other)], f"{tag}: {reason}")
            interior.remove(other)
        else:
            add_arrangement(mark, "Strap footing review", [tag], [],
                            f"{tag}: {reason}. No clear grid-aligned interior support")
            arrangements[-1]["isolated_review"] = plot.covers(footprints[tag])
            if inward_length > tolerance:
                axis = 0 if abs(inward_x) >= abs(inward_y) else 1
                coordinate = centers[tag][axis]
                direction = 1 if (inward_x, inward_y)[axis] > 0 else -1
                unresolved_rows.setdefault((axis, round(coordinate, 6), direction), set()).add(tag)

    # A row alternative may include an adjacent available pad if that improves bearing.
    # Keep these trials separate from the selected layout until an engineer reviews them.
    for (axis, coordinate, _), unresolved in unresolved_rows.items():
        if len(unresolved) < 2:
            continue
        row = sorted((tag for tag in pads if abs(centers[tag][axis]-coordinate) <= tolerance),
                     key=lambda tag: centers[tag][1-axis])
        eligible = unresolved | interior
        for i in range(len(row)-1):
            for j in range(i+2, len(row)+1):
                tags = row[i:j]
                if not eligible.issuperset(tags) or len(unresolved.intersection(tags)) < 2:
                    continue
                rectangle, trial = rectangular_trial(tags)
                if (trial["crosses_property_line"] or trial["footprint_conflicts"]
                        or any(rectangle.intersects(other) for other in combined_rectangles)):
                    continue
                edge_alternatives.append({"mark": f"ALT-{len(edge_alternatives)+1:02d}", "pads": tags,
                                          "edge_clearance_m": rectangle.distance(plot.boundary), **trial})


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
    out = [r"\begin{tikzpicture}[x=1cm,y=1cm]"]
    slab = r.get("slab_section")
    if kind=="beam" and slab and any(slab[1]):
        from .joint_drawing import beam_slab_outline

        def section_edge(a,b):
            out.append(f"\\draw[thick] ({a[0]:.3f},{a[1]:.3f}) -- ({b[0]:.3f},{b[1]:.3f});")

        beam_slab_outline(section_edge,0,0,W,H,slab[0]*scale,slab[1])
        out.append(f"\\node[below] at ({W/2:.3f},-0.28) {{Slab {slab[0]} mm}};")
    else:
        out.append(f"\\draw[thick] (0,0) rectangle ({W:.3f},{H:.3f});")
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
    checks=report.get("development_length",[])
    if checks:
        lines += [r"\section*{Bar development and anchorage}",
                  r"Trial materials are M20 concrete and unbundled Fe500 deformed bars. "
                  r"IS 456:2000 clauses 26.2.1 and 34.2.4.3 give $L_d=\phi(0.87 f_y)/(4\tau_{bd})$. "
                  r"The bond stress is 1.92 MPa in tension and 2.40 MPa in compression. "
                  r"For exterior beam joints, NBC 105:2025 Annex A 4.4.2 gives "
                  r"$l_{dh}=f_y\phi/(4.85\sqrt{f_{ck}})$ with a $12\phi$ end hook inside the confined core. "
                  r"The joint screen compares the horizontal target to column depth along the beam minus 40 mm cover.",
                  r"Column-base depth is footing thickness less bottom cover. Footing bottom-bar length "
                  r"is measured from the column face to the bar end in each direction, using the centred trial geometry. "
                  r"Geometry fits means that the indicated dimension fits the target. "
                  r"Confirm bend fit, hook orientation, actual bar routing, continuation, splices and congestion.",
                  r"\small\begin{longtable}{p{3.75cm}p{3.1cm}lrrrl}",
                  r"\toprule Member & Location & Target & Dia. & Req. & Avail. & Result \\",
                  r" & & & mm & mm & mm & \\ \midrule \endhead"]
        for c in checks:
            req=str(c["required_mm"]) + (f"+{c['hook_mm']}$^*$" if c["hook_mm"] else "")
            available=c["available_mm"] if c["available_mm"] is not None else "--"
            lines.append(f"{tex_text(c['member'])} & {tex_text(c['location'])} & "
                         f"{tex_text(c['target'])} & {c['diameter_mm']} & {req} & {available} & "
                         f"{tex_text(c['status'])} " + r"\\")
        lines += [r"\bottomrule\end{longtable}\normalsize",
                  r"$^*$ The second number is the required hook tail. The available dimension is horizontal."]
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
    checks = report.get("development_length",[])
    if checks:
        from .development_length import check_label
        for i,c in enumerate(checks):
            if i%40==0:
                label(45,page_h-50,"Bar development and anchorage | M20 / Fe500",15)
                label(45,page_h-70,"IS 456 26.2.1 and 34.2.4.3 | NBC 105:2025 Annex A 4.4.2",9)
            label(45,page_h-95-(i%40)*17,
                  f"{c['member']} {c['location']} | {c['target']} | {check_label(c)}",8)
            if i%40==39 or i==len(checks)-1:
                pdf.showPage()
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
    from .development_length import DevelopmentLengthAgent
    report["development_length"] = DevelopmentLengthAgent().run(report)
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
    return {"tex": str(tex), "pdf": str(pdf), "details_dxf": str(details), "latex_compiled": compiled,
            "development_length": report["development_length"]}
