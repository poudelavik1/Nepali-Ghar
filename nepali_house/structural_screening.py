"""Preliminary RC screening from ETABS shell forces and support reactions.

All forces use kN, m. Trial reinforcement uses M20, Fe500 and mm.
These calculations require independent structural and geotechnical review.
"""
import math


def slab_trial(moment, thickness):
    """Conservative equal-face flexural strip screen; moment in kNm/m."""
    if not math.isfinite(moment) or moment < 0 or thickness <= 0:
        return None
    fck, fy, b, cover = 20, 500, 1000, 25
    for dia in (8, 10, 12, 16):
        # Use the inner of two orthogonal bar layers for both directions.
        d = thickness - cover - 1.5 * dia
        if d <= 0:
            continue
        xu_max = 0.46 * d
        for spacing in (300, 275, 250, 225, 200, 175, 150, 125, 100, 75):
            if spacing > min(3 * d, 300):
                continue
            area = math.pi * dia**2 / 4 * 1000 / spacing
            xu = 0.87 * fy * area / (0.36 * fck * b)
            capacity = 0.87 * fy * area * (d - 0.42 * xu) / 1e6
            if area >= 0.0012 * b * thickness and xu <= xu_max and capacity >= moment:
                return {"diameter_mm": dia, "spacing_mm": spacing, "area_mm2_per_m": area,
                        "effective_depth_mm": d, "capacity_knm_per_m": capacity,
                        "cover_mm": cover}
    return None


def footing_trial(rows, column_m, inputs, ultimate_rows=None):
    """Trial square footing, full contact, M20/Fe500, 75 mm cover.

    Uniform maximum net pressure bounds flexure and shear demands. This
    screen excludes unbalanced moment punching, anchorage and settlement.
    """
    bearing = inputs.get("bearing_kpa") or 150.0
    depth = inputs["depth_m"]
    source = inputs.get("bearing_source", "assumed/unverified")
    result = {"status": "no feasible trial", "size_m": None, "bearing_kpa": bearing,
              "bearing_source": source, "column_m": column_m}
    if not rows:
        result["status"] = "reactions unavailable"
        return result
    result["max_service_p_kn"] = max(r["p"] for r in rows)
    result["max_abs_mx_knm"] = max(abs(r["mx"]) for r in rows)
    result["max_abs_my_knm"] = max(abs(r["my"]) for r in rows)
    ultimate_rows = ultimate_rows or []
    if any("fx" not in r or "fy" not in r for r in rows + ultimate_rows):
        result["status"] = "horizontal reactions required; rerun ETABS"
        return result

    def moment_bound(row):
        # Transfer the column-base reaction to the assumed bearing plane.
        # Absolute terms conservatively envelope either horizontal direction.
        return abs(row["mx"]) + depth * abs(row["fy"]) + abs(row["my"]) + depth * abs(row["fx"])

    for step in range(8, 61):
        width = step / 10
        if width < column_m + 0.3:
            continue
        for h_cm in range(40, min(150, int(depth * 100)) + 1, 5):
            h = h_cm / 100
            weight = 25 * h + inputs["soil_weight"] * max(0, depth - h)
            pressures = []
            for row in rows:
                avg = row["p"] / width**2 + weight
                bend = 6 * moment_bound(row) / width**3
                pressures.append((avg + bend, avg - bend, row["case"]))
            qmax, _, governing = max(pressures, key=lambda x: x[0])
            qmin = min(p[1] for p in pressures)
            if qmax > bearing or qmin < 0 or any(r["p"] <= 0 for r in rows):
                continue
            common = dict(size_m=width, trial_thickness_m=h, qmax_kpa=qmax,
                          qmin_kpa=qmin, governing_case=governing)
            if not ultimate_rows:
                result.update(common, status="bearing screen only")
                return result
            if any(r["p"] <= 0 for r in ultimate_rows):
                continue
            q = max(r["p"] / width**2 + 6 * moment_bound(r) / width**3
                    for r in ultimate_rows)
            a = (width - column_m) / 2
            moment = q * a**2 / 2
            for dia in (12, 16, 20, 25):
                d_mm = h * 1000 - 75 - 1.5 * dia
                d_m = d_mm / 1000
                if d_mm <= 0 or column_m + d_m >= width:
                    continue
                one_way = q * max(0, a - d_m) / d_mm
                punching = q * (width**2 - (column_m + d_m)**2) / (4 * (column_m + d_m) * d_mm)
                if one_way > 0.28 or punching > 0.25 * math.sqrt(20):
                    continue
                for spacing in range(300, 74, -25):
                    area = math.pi * dia**2 / 4 * 1000 / spacing
                    xu = 0.87 * 500 * area / (0.36 * 20 * 1000)
                    capacity = 0.87 * 500 * area * (d_mm - 0.42 * xu) / 1e6
                    if (area >= max(0.0012 * 1000 * h * 1000, 0.0015 * 1000 * d_mm)
                            and xu <= 0.46 * d_mm and capacity >= moment):
                        result.update(common, status="preliminary structural screen", moment_knm_per_m=moment,
                                      one_way_mpa=one_way, punching_mpa=punching, cover_mm=75,
                                      bar_diameter_mm=dia, bar_spacing_mm=spacing, area_mm2_per_m=area)
                        return result
    return result


def refresh_foundations(report, brief):
    """Recalculate from saved ETABS reactions when geotechnical inputs change."""
    data = report.get("surface_foundation_checks")
    if not data or not data.get("footings"):
        raise ValueError("Run ETABS analysis to obtain column base reactions first.")
    inputs = {"bearing_kpa": brief.allowable_bearing_kpa or 150.0,
              "depth_m": brief.foundation_depth_m, "soil_weight": brief.soil_unit_weight_kn_m3,
              "bearing_source": ("geotechnical input" if brief.bearing_verified and brief.allowable_bearing_kpa > 0
                                 else "assumed/unverified")}
    column = max(r["width_mm"] for r in report["iterations"][-1]["members"]
                 if r["geometry"]["kind"] == "column") / 1000
    updated = []
    for old in data["footings"]:
        service, ultimate = old.get("reactions", []), old.get("ultimate_reactions", [])
        trial = footing_trial(service, old.get("column_m", column), inputs, ultimate)
        updated.append(dict(trial, tag=old["tag"], x=old["x"], y=old["y"],
                            reactions=service, ultimate_reactions=ultimate))
    data["footings"] = updated
    data["foundation_inputs"] = inputs
