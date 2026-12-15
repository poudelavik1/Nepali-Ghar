"""Markdown report + PNG preview."""
from pathlib import Path

from .footprint import house_polygon
from .units import ft_in, m2_to_aana
from .output_paths import owner_output_dir, project_stem


def write_report(b, orch, out_dir):
    br, c = b.brief, b.cost
    out = owner_output_dir(br, out_dir) / f"{project_stem(br)}_report.md"
    L = [f"# {br.name}", "",
         f"- Plot: {br.plot_width:.2f} x {br.plot_depth:.2f} m ({m2_to_aana(b.plot_area):.2f} aana), "
         f"**{b.facing}-facing**, use: **{br.use_type}**, {br.floors} floors"
         f"{' + terrace/mumty' if br.terrace_floor else ''}",
         f"- Setbacks: " + ", ".join(f"{s} {v:.2f} m ({b.side_kind.get(s)}, {b.side_facing.get(s)})"
                                     for s, v in b.setbacks.items()),
         ("- House shape: rectangle" if not b.footprint else
          f"- House shape: L / stepped, {len(b.footprint)} of {len(b.grid.cells())} grid bays built "
          f"({house_polygon(b).area:.1f} m2 footprint)"),
         f"- Windows allowed on: {', '.join(sorted(b.window_sides))}; inner bays lit by: "
         + (f"double-height living room in bay {b.double_height['cell']} (tall windows, lights bays "
            f"{b.double_height['borrowed']})" if b.double_height else
            f"light well {b.light_wells}" if b.light_wells else "none needed"),
         f"- Finish {br.finish}, false ceiling {br.ceiling}, kitchen {br.kitchen_style}, Vastu {br.vastu_mode}",
         f"- Design level: **{br.design_level}**" + (
             f" (floor height {b.rules['floor_height']:.2f} m, stair flights >= "
             f"{b.rules['structure'].get('stair_min_flight', 0.9):.2f} m, rules/premium.yaml)"
             if br.design_level == "premium" else ""), ""]
    from .seismic import nbc105
    sz = nbc105(b) if b.grid else None
    if sz:
        L += [f"## Seismic design coefficients ({sz['code']}, Equivalent Static Method)", "",
              f"- Site: zone factor Z = {sz['Z']} (Table 4-5), soil type {sz['soil']} (cl. 4.1.3), importance "
              f"factor I = {sz['I']} (Table 4-6) - **confirm these for the actual site**",
              f"- Period: T1 = 1.25 x 0.075 x H^0.75 = {sz['T1']:.3f} s with H = {sz['H']:.2f} m (cl. 5.1.2, 5.1.3)",
              f"- Spectral shape Ch(T1) = {sz['Ch']:.3f}, elastic spectrum C(T1) = Ch Z I = {sz['C']:.4f} (cl. 4.1)",
              f"- Ultimate limit state: Cd = C / (R_mu x Omega_u) = {sz['C']:.4f} / ({sz['R_mu']:g} x "
              f"{sz['omega_u']:g}) = **{sz['Cd_uls']:.4f}** (cl. 6.1.1, Table 5-2 RC moment frame)",
              f"- Serviceability limit state: Cd = 0.20 C / Omega_s = **{sz['Cd_sls']:.4f}** (cl. 4.2, 6.1.2)",
              f"- Height exponent k = {sz['k']:.2f} (cl. 6.3); accidental eccentricity +/- {sz['ecc']} b (cl. 5.7)",
              f"- Cracked sections (cl. 3.4, Table 3-1): beams {sz['cracked']['beam']} EcIg, columns "
              f"{sz['cracked']['column']} EcIg, shear {sz['cracked']['shear']} EcAw",
              f"- Seismic weight: DL + {sz['live']} LL ({sz['live_storage']} for storage), roof live nil "
              "(cl. 5.2, Table 5-1); combinations 1.2DL + 1.5LL, DL + lambda LL + E (cl. 3.6.1)",
              f"- Check in ETABS: inter-storey drift <= {sz['drift_uls']} (ULS, deflections x R_mu) and "
              f"<= {sz['drift_sls']} (SLS) (cl. 5.6), irregularities (cl. 5.5)",
              "- Values from NBC 105:2020 - check against NBC 105:2025. The ETABS model (built through the ETABS API) uses all of these.",
              ""]
    od = getattr(b, "outdoor", None) or {}
    if od:
        pk = od.get("parking")
        L += ["## Open land, parking and garden", "",
              f"- Open land outside the house and the road right-of-way: {od.get('open_area', 0):.1f} m2"
              + (f" (road widening strip {od['road_strip']:.1f} m2 kept free)" if od.get("road_strip") else ""),
              "- Parking: " + ({"inside": "inside the house, ground floor", "open_sky": "open sky, beside the house"}
                               .get(pk["kind"]) + " ({:.1f} x {:.1f} m)".format(pk["rect"][2] - pk["rect"][0],
                                                                                pk["rect"][3] - pk["rect"][1])
                               if pk else "none")]
        if od.get("garden"):
            g = od["garden"]
            L += [f"- Mini garden: {g[2] - g[0]:.2f} x {g[3] - g[1]:.2f} m = {(g[2] - g[0]) * (g[3] - g[1]):.1f} m2,"
                  " next to the parking; keep it as soil and plants (not paved)"]
        L += [""]
    if c:
        L += ["## Cost estimate (planning level, NPR)", "", "| Item | NPR |", "|---|---:|"]
        for k in ("structure_finish", "false_ceiling", "modular_kitchen", "open_terrace", "light_wells",
                  "contingency", "total"):
            L.append(f"| {k.replace('_', ' ')} | {c[k]:,.0f} |")
        L += ["", f"Built-up: {c['built_up_sqft']:,.0f} sq ft"
              + (f"; budget NPR {br.budget_npr:,.0f}" if br.budget_npr else ""), ""]
    if getattr(b, "cost_options", None):
        L += ["## Finish x false-ceiling options (NPR lakh, same plan)", "",
              "| Finish \\ Ceiling | none | PVC | gypsum | wooden |", "|---|---:|---:|---:|---:|"]
        for fin in ("basic", "standard", "premium"):
            row = [o for o in b.cost_options if o["finish"] == fin]
            L.append(f"| {fin} | " + " | ".join(
                (f"**{o['total'] / 1e5:,.1f}**" if (o['finish'], o['ceiling']) == (br.finish, br.ceiling)
                 else f"{o['total'] / 1e5:,.1f}") + (" ✓" if br.budget_npr and o['total'] <= br.budget_npr else "")
                for o in row) + " |")
        L += [""]
    L += ["## Rooms", "", "| Floor | Room | Size | Zone | Vastu |", "|---|---|---|---|---|"]
    for r in sorted(b.rooms, key=lambda r: (r.floor, r.type)):
        if r.rect:
            w, d = r.rect[2] - r.rect[0], r.rect[3] - r.rect[1]
            L.append(f"| {b.floor_name(r.floor)} | {r.id} | {ft_in(w)} x {ft_in(d)} | {r.zone} | "
                     f"{'' if r.vastu_score is None else r.vastu_score} |")
    changes = getattr(orch, "changes", [])
    if changes:
        L += ["", "## Changes made to fit your plot", ""] + [f"- {m}" for m in changes]
    advice = orch.advice(b) if hasattr(orch, "advice") else []
    if advice:
        L += ["", "## No valid design yet - what you can change", ""] + [f"- {m}" for m in advice]
    L += ["", "## Issues", ""]
    L += [f"- **{i.severity}** ({i.agent}): {i.message}" for i in b.issues] or ["- none"]
    L += ["", "## Agent log (all rounds)", "", "```"]
    for h in orch.history:
        L += h
    L += [b.log[-1] if b.log else "", "```"]
    out.write_text("\n".join(L), encoding="utf-8", newline="\n")   # LF on every OS (Windows would write CRLF)
    return out


def readable_fonts(doc):
    """For PNG previews only (the DXF file is not changed): draw text in the 'txt' styles with Arial.
    Where AutoCAD is installed the renderer finds the real thin stroke font 'txt' and room names
    become hard to read in the pictures."""
    for s in doc.styles:
        if str(s.dxf.get("font", "")).lower().removesuffix(".shx") == "txt":
            s.dxf.font = "arial.ttf"
    return doc


def render_png(dxf_path, out_dir):
    import ezdxf
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from ezdxf.addons.drawing import RenderContext, Frontend
    from ezdxf.addons.drawing.matplotlib import MatplotlibBackend
    from ezdxf.addons.drawing.config import Configuration, BackgroundPolicy, ColorPolicy

    doc = readable_fonts(ezdxf.readfile(dxf_path))
    fig = plt.figure(figsize=(28, 20), dpi=110)
    ax = fig.add_axes([0, 0, 1, 1])
    cfg = Configuration(background_policy=BackgroundPolicy.WHITE, color_policy=ColorPolicy.BLACK,
                        lineweight_scaling=1.5)
    Frontend(RenderContext(doc), MatplotlibBackend(ax), config=cfg).draw_layout(doc.modelspace())
    p = Path(out_dir) / (Path(dxf_path).stem + ".png")
    fig.savefig(p, facecolor="white")
    plt.close(fig)
    return [p]


def render_window(dxf_path, png_path, window, width_in=16):
    """Render part of a DXF (window = xmin, xmax, ymin, ymax in metres) to PNG."""
    import ezdxf
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from ezdxf.addons.drawing import RenderContext, Frontend
    from ezdxf.addons.drawing.matplotlib import MatplotlibBackend
    from ezdxf.addons.drawing.config import Configuration, BackgroundPolicy, ColorPolicy

    doc = readable_fonts(ezdxf.readfile(str(dxf_path)))
    x0, x1, y0, y1 = window
    fig = plt.figure(figsize=(width_in, width_in * (y1 - y0) / (x1 - x0)), dpi=100)
    ax = fig.add_axes([0, 0, 1, 1])
    cfg = Configuration(background_policy=BackgroundPolicy.WHITE, color_policy=ColorPolicy.BLACK)
    Frontend(RenderContext(doc), MatplotlibBackend(ax), config=cfg).draw_layout(doc.modelspace(), finalize=False)
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    ax.set_aspect("equal")
    ax.axis("off")
    fig.savefig(str(png_path), facecolor="white")
    plt.close(fig)
    return png_path


def render_snapshots(b, dxf_path):
    """Save plan and elevation snapshots alongside the drawing."""
    dxf = Path(dxf_path)
    pitch = b.brief.plot_width + 8.0
    x0 = (-(max(p[0] for p in b.survey["pts"]) - min(p[0] for p in b.survey["pts"])) + 17
          if b.survey else -4)
    plans = render_window(dxf, dxf.with_name(dxf.stem + "_plans.png"),
                          (x0, b.n_floors * pitch, -11, b.brief.plot_depth + 5))
    elevations = render_window(dxf, dxf.with_name(dxf.stem + "_elevations.png"),
                               (-4, 4 * (b.brief.plot_width + 12), -32, -15))
    return plans, elevations
