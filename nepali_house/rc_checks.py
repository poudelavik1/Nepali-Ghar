"""Preliminary reinforcement checks for rectangular RC moment frames.

NBC 105:2025 Annex A, 4.1 and 4.2. These checks do not establish
capacity design, joint shear, confinement, anchorage or serviceability.
Dimensions and areas in this module are mm and mm².
"""
import math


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


def beam_bars(width, depth, required, fck=20, fy=500, cover=40, link=8):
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
        for count in range(2, 9):
            area = count * bar_area(dia)
            occupied = count * dia + (count - 1) * max(25, dia)
            if occupied <= width - 2 * (cover + link) and max(required, minimum) <= area <= maximum:
                choices.append((area, count, dia, d))
    if not choices:
        return None
    area, count, dia, d = min(choices)
    return {"count": count, "diameter_mm": dia, "area_mm2": area,
            "ratio": area / (width * d), "effective_depth_mm": d}


def beam_links(required_mm2_per_m, effective_depth, smallest_bar):
    """Screen a two-leg link against reported shear demand and end spacing.

    Capacity design shear and torsion detailing must be checked separately.
    """
    limit = min(effective_depth / 4, 8 * smallest_bar, 100)
    for dia in (8, 10, 12):
        for spacing in (100, 75):
            if spacing <= limit and 2 * bar_area(dia) * 1000 / spacing >= required_mm2_per_m:
                return {"diameter_mm": dia, "legs": 2, "spacing_mm": spacing}
    return None


def column_links(required_mm2_per_m, width, depth):
    """Screen two legs per direction for shear and ordinary link spacing.

    Special confinement and crossties are outside this preliminary check.
    """
    for dia in (8, 10, 12):
        for spacing in (150, 125, 100, 75):
            if spacing <= min(width, depth) / 2 and 2 * bar_area(dia) * 1000 / spacing >= required_mm2_per_m:
                return {"diameter_mm": dia, "legs_per_direction": 2, "spacing_mm": spacing}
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
