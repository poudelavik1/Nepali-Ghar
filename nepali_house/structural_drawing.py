"""Draw preliminary RC framing and reinforcement sheets in the project DXF."""
import json
from pathlib import Path

import ezdxf
from ezdxf.enums import TextEntityAlignment

from .output_paths import project_stem

LAYERS = {"RC_FRAME": 7, "RC_BARS": 1, "RC_LINKS": 3, "RC_LABELS": 7, "RC_SHEETS": 8}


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
    return points


def section_key(record):
    return (record["geometry"]["kind"], record["width_mm"], record["depth_mm"],
            json.dumps(record.get("bars"), sort_keys=True))


def detail_label(kind, bars):
    if not bars:
        return ["Reinforcement pending analysis"]
    def bar_text(row):
        return f"{row['count']} x {row['diameter_mm']} dia"
    link = bars["trial_links"]
    links = f"{link['diameter_mm']} dia links @ {link['spacing_mm']} mm (trial)"
    return ([f"Top: {bar_text(bars['top'])}", f"Bottom: {bar_text(bars['bottom'])}", links]
            if kind == "beam" else [f"Longitudinal: {bar_text(bars)}", links, "Crossties and confinement to be designed"])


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

    xs = [p[0] for r in records for p in (r["geometry"]["start"], r["geometry"]["end"])]
    ys = [p[1] for r in records for p in (r["geometry"]["start"], r["geometry"]["end"])]
    if not xs:
        return
    xmin, ymin = min(xs), min(ys)
    width, height = max(18, max(xs)-xmin+6), max(16, max(ys)-ymin+7)
    for index, (story, items) in enumerate(stories.items()):
        x, y = index * (width+2), -65-height
        box(x, y, width, height)
        title(x, y, width, f"Framing plan {story}", f"S-{index+1:02d}")
        ox, oy = x+3-xmin, y+3-ymin
        seen_columns = set()
        for r, tag in items:
            g = r["geometry"]
            a, c = g["start"], g["end"]
            if g["kind"] == "beam":
                line((ox+a[0], oy+a[1]), (ox+c[0], oy+c[1]))
                text(tag, ox+(a[0]+c[0])/2, oy+(a[1]+c[1])/2+0.25, 0.19, True)
            else:
                key = (round(a[0], 4), round(a[1], 4), tag)
                if key in seen_columns:
                    continue
                seen_columns.add(key)
                w, d = r["width_mm"]/1000, r["depth_mm"]/1000
                box(ox+a[0]-w/2, oy+a[1]-d/2, w, d, "RC_FRAME")
                text(tag, ox+a[0]+0.25, oy+a[1]+0.3, 0.19)
        text("See slab and stair screening schedule", x+0.3, y+1.7, 0.18)

    top = -70-height
    for index, (tag, r) in enumerate(cards.items()):
        x, y = (index % 3) * 12, top - (index // 3 + 1) * 7
        box(x, y, 11.7, 6.7)
        kind, w, d, bars = r["geometry"]["kind"], r["width_mm"], r["depth_mm"], r.get("bars")
        text(f"{tag}  {kind.upper()} SECTION  {w} x {d} mm", x+0.25, y+6.15, 0.27)
        scale = min(4/ max(w, d), 2.4 / max(w, d))
        sx, sy = x+0.7, y+3.05
        box(sx, sy, w*scale, d*scale, "RC_FRAME")
        if bars:
            cover = 40 * scale
            box(sx+cover, sy+cover, (w-80)*scale, (d-80)*scale, "RC_LINKS")
            for bx, by, dia in section_points(kind, w, d, bars):
                m.add_circle((sx+bx*scale, sy+by*scale), dia*scale/2, dxfattribs={"layer": "RC_BARS"})
            # An enlarged schematic elevation shows the direction of the bars and links.
            ex, ey = x+4.7, y+3.05
            if kind == "beam":
                ew, eh = 5.8, 1.35
                box(ex, ey, ew, eh, "RC_FRAME")
                for yy in (ey+0.18, ey+eh-0.18):
                    line((ex+0.15, yy), (ex+ew-0.15, yy), "RC_BARS")
                for k in range(9):
                    xx = ex+0.25+k*(ew-0.5)/8
                    line((xx, ey+0.12), (xx, ey+eh-0.12), "RC_LINKS")
            else:
                ew, eh = 1.35, 2.5
                box(ex+1, ey, ew, eh, "RC_FRAME")
                for xx in (ex+1.18, ex+1+ew-0.18):
                    line((xx, ey+0.12), (xx, ey+eh-0.12), "RC_BARS")
                for k in range(8):
                    yy = ey+0.2+k*(eh-0.4)/7
                    line((ex+1.12, yy), (ex+1+ew-0.12, yy), "RC_LINKS")
            text("Elevation schematic", ex, y+2.8, 0.18)
        for j, label in enumerate(detail_label(kind, bars)):
            text(label, x+0.3, y+2.55-j*0.43, 0.21)
        if bars:
            text("Section enlarged. Verify cover and anchorage.", x+0.3, y+0.45, 0.18)
    text("RC SECTION SCHEDULE  |  Preliminary trial reinforcement", 0, top+0.3, 0.3)
    data = report.get("surface_foundation_checks")
    if data:
        bottom = top - ((len(cards) + 2) // 3 + 2) * 7
        text("FOUNDATION AND SLAB SCREENING  |  Engineer review required", 0, bottom+0.5, 0.3)
        for i, f in enumerate(data["footings"]):
            x, y = (i % 3)*12, bottom-(i//3+1)*7
            box(x, y, 11.7, 6.7)
            text(f"{f['tag']}  ISOLATED FOOTING", x+0.3, y+6.1, 0.25)
            text(f"Grid coordinates {f['x']:.2f}, {f['y']:.2f} m", x+0.3, y+5.6, 0.2)
            if f.get("size_m"):
                box(x+0.8, y+2.1, 2.5, 2.5, "RC_FRAME")
                box(x+1.8, y+3.1, 0.5, 0.5, "RC_FRAME")
                text("Plan schematic", x+4, y+4.2, 0.2)
                text(f"{f['size_m']:.2f} x {f['size_m']:.2f} m trial", x+4, y+3.7, 0.22)
                text(f"qmax {f['qmax_kpa']:.1f} kPa", x+4, y+3.2, 0.2)
                text(", ".join(f.get("location_notes", [])) or "Bearing screen only", x+0.3, y+1.1, 0.2)
            else:
                text(f["status"], x+0.3, y+3.5, 0.23)
        bottom -= ((len(data["footings"])+2)//3+1)*7
        for i, s in enumerate(data["slabs"]):
            x, y = (i % 3)*12, bottom-(i//3+1)*7
            box(x, y, 11.7, 6.7)
            text(f"{s['story']}  {s['kind']}", x+0.3, y+6.1, 0.25)
            text(f"Thickness {s['thickness_mm']} mm", x+0.3, y+5.6, 0.2)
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
