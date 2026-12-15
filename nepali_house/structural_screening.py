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


def footing_trial(rows, column_m, inputs):
    """Square footing bearing-only screen using concurrent service reactions.

    Assumes gross allowable bearing, full contact, uniform backfill and a
    0.5 m trial thickness. Thickness and reinforcement are not designed.
    """
    bearing = inputs["bearing_kpa"]
    depth = inputs["depth_m"]
    thickness = min(0.5, depth)
    result = {"status": "bearing input required" if bearing <= 0 else "no feasible trial",
              "size_m": None, "trial_thickness_m": thickness}
    if not rows:
        result["status"] = "reactions unavailable"
        return result
    result["max_service_p_kn"] = max(r["p"] for r in rows)
    result["max_abs_mx_knm"] = max(abs(r["mx"]) for r in rows)
    result["max_abs_my_knm"] = max(abs(r["my"]) for r in rows)
    if bearing <= 0:
        return result
    weight = 25 * thickness + inputs["soil_weight"] * max(0, depth - thickness)
    for step in range(8, 61):
        width = step / 10
        if width < column_m + 0.3:
            continue
        pressures = []
        for row in rows:
            avg = row["p"] / width**2 + weight
            bend = 6 * (abs(row["mx"]) + abs(row["my"])) / width**3
            pressures.append((avg + bend, avg - bend, row["case"]))
        qmax, _, governing = max(pressures, key=lambda x: x[0])
        qmin = min(p[1] for p in pressures)
        if qmax <= bearing and qmin >= 0 and all(r["p"] > 0 for r in rows):
            result.update(status="bearing screen only", size_m=width, qmax_kpa=qmax,
                          qmin_kpa=qmin, governing_case=governing)
            break
    return result
