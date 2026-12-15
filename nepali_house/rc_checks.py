"""Preliminary reinforcement checks for rectangular RC moment frames.

NBC 105:2025 Annex A, 4.1 and 4.2. These checks do not establish
capacity design, joint shear, confinement, anchorage or serviceability.
Dimensions and areas in this module are mm and mm².
"""
import math
from itertools import combinations


def bar_area(diameter):
    return math.pi * diameter ** 2 / 4


def column_bars(width, depth, required):
    """Find an equal diameter bar arrangement for a rectangular column."""
    gross = width * depth
    target = max(required, 0.01 * gross)
    choices = []
    for count in range(8, 25, 4):
        for dia in (12, 16, 20, 25, 28, 32):
            area = count * bar_area(dia)
            bars_per_face = count // 4 + 1
            fits = all((side - 2 * (40 + 8) - bars_per_face * dia) /
                       (bars_per_face - 1) >= max(25, dia) for side in (width, depth))
            if fits and target <= area <= 0.04 * gross:
                choices.append((area, count, dia))
    if not choices:
        return None
    area, count, dia = min(choices)
    return {"count": count, "diameter_mm": dia, "area_mm2": area, "ratio": area / gross}


def beam_bars(width, depth, required, fck=20, fy=500, cover=40, link=8, min_count=2):
    """Screen one face for a single layer with minimum clear bar spacing.

    Effective depth is estimated from the trial bar diameter. Aggregate size,
    anchorage, continuity and capacity design require separate checks.
    """
    choices = []
    for dia in (12, 16, 20, 25, 28, 32):
        d = depth - cover - link - dia / 2
        if d <= 0:
            continue
        minimum = 0.24 * math.sqrt(fck) / fy * width * d
        maximum = 0.025 * width * d
        for count in range(min_count, 9):
            area = count * bar_area(dia)
            occupied = count * dia + (count - 1) * max(25, dia)
            if occupied <= width - 2 * (cover + link) and max(required, minimum) <= area <= maximum:
                choices.append((area, count, dia, d))
    if not choices:
        return None
    area, count, dia, d = min(choices)
    return {"count": count, "diameter_mm": dia, "area_mm2": area,
            "ratio": area / (width * d), "effective_depth_mm": d}


def beam_links(required_mm2_per_m, effective_depth, smallest_bar, legs=2):
    """Screen a two-leg link against reported shear demand and end spacing.

    Capacity design shear and torsion detailing must be checked separately.
    """
    if legs not in (2,4):
        raise ValueError("Only two- and four-leg trial arrangements are supported")
    limit = min(effective_depth / 4, 8 * smallest_bar, 100)
    for dia in (8, 10, 12):
        for spacing in (100, 75):
            if spacing <= limit and legs * bar_area(dia) * 1000 / spacing >= required_mm2_per_m:
                return {"diameter_mm": dia, "legs": legs, "spacing_mm": spacing,
                        "type": "closed stirrup" if legs == 2 else "closed stirrup with two crossties"}
    return None


def beam_side_face(width, depth, link_dia):
    """IS 456 26.5.1.3 web-depth screen for a rectangular beam."""
    if depth<=750:
        return None
    limit=min(300,width)
    for dia in (8,10,12,16,20):
        edge=40+link_dia+dia/2
        span=depth-2*edge
        if span<=0:
            continue
        n=max(1,math.ceil(span/limit)-1)
        if 2*n*bar_area(dia)>=0.001*width*depth:
            return {"diameter_mm":dia,"count_per_face":n,
                    "y_mm":[edge+span*i/(n+1) for i in range(1,n+1)],
                    "x_mm":[edge,width-edge]}
    return None


def beam_grid_line(start, end):
    """Identify an X- or Y-aligned line by its perpendicular coordinate."""
    dx, dy = abs(end[0]-start[0]), abs(end[1]-start[1])
    if dx > 1e-6 and dy <= 1e-6:
        return "X", round(start[1], 5)
    if dy > 1e-6 and dx <= 1e-6:
        return "Y", round(start[0], 5)
    return None


def beam_line_reinforcement(width, depth, records):
    """Choose one cage that screens against every member on the grid line."""
    top = max(r["top_required_mm2"]+r["torsion_required_mm2"] for r in records)
    bottom = max(r["bottom_required_mm2"]+r["torsion_required_mm2"] for r in records)
    shear = max(r["shear_mm2_per_m"]+r["torsion_transverse_mm2_per_m"] for r in records)
    top_bar = beam_bars(width, depth, max(top, bottom/4), link=12)
    bottom_bar = beam_bars(width, depth, max(bottom, top/2), link=12)
    if not top_bar or not bottom_bar:
        return None
    links = beam_links(shear, min(top_bar["effective_depth_mm"], bottom_bar["effective_depth_mm"]),
                       min(top_bar["diameter_mm"], bottom_bar["diameter_mm"]))
    if not links:
        common = beam_bars(width, depth, max(top, bottom), link=12, min_count=4)
        if not common:
            return None
        links = beam_links(shear, common["effective_depth_mm"], common["diameter_mm"], legs=4)
        if not links:
            return None
        top_bar, bottom_bar = common, dict(common)
        links["crosstie_bar_indices"] = [1, common["count"]-2]
    bars = {"top": top_bar, "bottom": bottom_bar, "trial_links": links}
    side = beam_side_face(width, depth, links["diameter_mm"])
    if side:
        bars["side_face"] = side
    return bars


def beam_stirrup_schedule(records):
    """Screen one end/middle link schedule against the whole-line ETABS envelope."""
    if not records or any(not r.get("bars") or r.get("errors") for r in records):
        return None
    first = records[0]
    bars = first["bars"]
    link = bars["trial_links"]
    keys = ("shear_mm2_per_m", "torsion_transverse_mm2_per_m")
    if any(r["bars"] != bars or r["width_mm"] != first["width_mm"]
           or r["depth_mm"] != first["depth_mm"] or any(k not in r for k in keys) for r in records):
        return None
    diameter = link["diameter_mm"]
    depths = [first["depth_mm"]-40-diameter-bars[face]["diameter_mm"]/2
              for face in ("top","bottom")]
    demand = max(sum(r[k] for k in keys) for r in records)
    # IS 456 minimum shear steel, with the stress used in the minimum limited to 415 MPa.
    minimum = 0.4*first["width_mm"]*1000/(0.87*415)
    steel = link.get("legs",2)*bar_area(diameter)*1000
    end = link["spacing_mm"]
    limit = min(min(depths)/2,steel/max(demand,minimum))
    if not math.isfinite(limit) or end>limit:
        return None
    # Retain the existing link spacing where the envelope includes torsion.
    middle = end if any(r[keys[1]]>0 for r in records) else max(end,25*math.floor(limit/25))
    return {"end_length_mm":2*max(depths), "end_spacing_mm":end, "middle_spacing_mm":middle,
            "diameter_mm":diameter,"legs":link.get("legs",2),"first_link_mm":50}


def column_crossties(side, hoop_dia, bar_dia, count):
    """Select peripheral bar centres for ties across a rectangular hoop side."""
    cover=40
    outer=side-2*cover
    if outer<=300:
        return []
    edge=cover+hoop_dia+bar_dia/2
    bars=[edge+(side-2*edge)*i/(count//4) for i in range(1,count//4)]
    ends=(cover+hoop_dia/2,side-cover-hoop_dia/2)
    for n in range(1,len(bars)+1):
        valid=[]
        for chosen in combinations(bars,n):
            pts=(ends[0],)+chosen+(ends[1],)
            gaps=[b-a for a,b in zip(pts,pts[1:])]
            if max(gaps)<=300:
                valid.append((max(gaps)-min(gaps),chosen))
        if valid:
            return list(min(valid)[1])
    return None


def column_links(required_mm2_per_m, width, depth, bars):
    """Rectangular hoop and crosstie trial under NBC 105:2025 4.2.3/4.3.

    Uses uniform critical-zone spacing and a rectangular-core confinement
    screen. Capacity shear, joint detailing and hook fabrication remain open.
    """
    if not bars:
        return None
    db=bars["diameter_mm"]
    count=bars["count"]
    core_w,core_d=width-80,depth-80
    if min(core_w,core_d)<=0:
        return None
    acc=core_w*core_d
    # 4.3.3 limits the individual rectangular hoop dimension h to 300 mm.
    h=min(300,max(core_w,core_d))
    max_spacing=min(width/4,depth/4,8*db,100)
    for dia in (8, 10, 12):
        per_face=count//4+1
        if any((side-2*(40+dia)-per_face*db)/(per_face-1)<max(25,db)
               for side in (width,depth)):
            continue
        vertical=column_crossties(width,dia,db,count)
        horizontal=column_crossties(depth,dia,db,count)
        if vertical is None or horizontal is None:
            continue
        nv,nh=2+len(vertical),2+len(horizontal)
        for spacing in (150,125,100,90,85,80,75,70,65,60,50):
            if spacing>max_spacing or min(nv,nh)*bar_area(dia)*1000/spacing<required_mm2_per_m:
                continue
            ash=max(0.18*spacing*h*(20/500)*(width*depth/acc-1),0.05*spacing*h*(20/500))
            if min(nv,nh)*bar_area(dia)<ash:
                continue
            return {"diameter_mm":dia,"spacing_mm":spacing,"type":"closed rectangular hoop",
                    "legs_per_direction":min(nv,nh),"legs_vertical":nv,"legs_horizontal":nh,
                    "crosstie_vertical_x_mm":vertical,"crosstie_horizontal_y_mm":horizontal,
                    "confinement_ash_mm2":ash,"uniform_critical_spacing_trial":True}
    return None


def next_section(kind, width, depth, clear_span_mm=None):
    """Bounded trial sizes in 50 mm increments. Reanalysis is required."""
    if kind == "column":
        return (width + 50, depth + 50) if max(width, depth) < 650 else None
    limit = (clear_span_mm / 4) if clear_span_mm else 0
    if depth > limit:
        return None
    next_depth = (depth // 50 + 1) * 50
    next_width = (width // 50 + 1) * 50
    if next_depth <= min(750, limit):
        return width, next_depth
    if next_width <= 400:
        return next_width, depth
    return None
