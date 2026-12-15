"""ETABSAgent: builds the designed building directly in ETABS through the CSI ETABS API (ETABSv1, via comtypes)
and saves it as an .EDB model.

What goes into the model (units kN, m):
  * stories    : one per full floor (floor_height) + a MUMTY story over the stair bay
  * grids      : the same A, B, C ... / 1, 2, 3 ... lines as the drawings (origin at grid A-1)
  * materials  : M20 concrete and HYSD500 rebar from the ETABS India material library
  * sections   : columns, beams (depth span / 12, min 350 mm), 125 mm slab; cracked-section modifiers
                 NBC 105 cl. 3.4 Table 3-1 (beams 0.35, columns 0.70, shear 0.40)
  * frame      : columns at every corner of a built bay (L / T / stepped footprints included), fixed at the base;
                 beams on every edge of a built bay at every floor level; floor slabs per bay, with stairs as
                 inclined shell flights and landing shells connected to adjacent floor levels
  * loads      : Dead (self weight), SDL (floor / roof finish, false ceiling, brick walls drawn on each floor as beam
                 line loads minus windows / doors, half-bay partitions, parapets, stair waist and step loads),
                 Live / LiveStorage / LiveRoof / LiveStair by room use (IS 875 or NBC 103), IS 875 horizontal/vertical
                 parapet alternatives and balcony-edge line loads, separate 4.5 kN stair point-load pattern,
                 EQX / EQY for ULS and SLS
  * mass       : self weight + SDL + 0.3 live + 0.6 storage live, roof live nil (NBC 105 cl. 5.2, Table 5-1)
  * cases      : Modal (12 modes) + linear static per pattern; NBC 105 cl. 3.6.1 combinations for ULS and SLS,
                 the ULS ones selected for concrete design; concrete design code IS 456:2000

API calls follow the ETABS 21 API reference (CSI API ETABS v1.chm). The user-coefficient seismic loads, the mass
source and the design combinations have no direct API function and are set through ETABS's database tables
(the same tables as Display > Tables), whose keys and fields were read from ETABS 21.
"""
import glob
import json
import math
import os

from .base import Agent

GAMMA_BRICK = 19.0                 # kN/m3 brick masonry with plaster (NBC 102 order of magnitude)
GAMMA_RCC = 25.0
FLOOR_FINISH = 1.0                 # kN/m2 screed + tiles
ROOF_FINISH = 1.5                  # kN/m2 waterproofing + screed + tiles
CEILING = {"none": 0.0, "pvc": 0.10, "gypsum": 0.20, "wooden": 0.30}
LIVE = {                           # kN/m2, NBC 103 style values for residential buildings
    "default": 2.0, "stair": 3.0, "lobby": 3.0, "passage": 3.0, "balcony": 3.0, "verandah": 3.0,
    "shop": 4.0, "godown": 5.0, "store": 2.5, "parking": 2.5, "open_terrace": 1.5, "roof": 1.5,
}
LIVE_IS875 = {                     # kN/m2, IS 875 (Part 2):1987, Table 1 (dwelling houses)
    "default": 2.0, "toilet": 2.0, "stair": 3.0, "lobby": 3.0, "passage": 3.0,
    "balcony": 3.0, "verandah": 3.0, "store": 3.0,
}
IS875_PARAPET_LIVE_KN_M = 0.35     # Table 3: private dwelling parapets, landings and balconies
IS875_ROOF_PARAPET_LIVE_KN_M = 0.75  # Table 3: roof parapets and handrails
IS875_BALCONY_EDGE_KN_M = 1.5     # Table 1: concentrated balcony load at outer edge
ETABS_LOAD_STANDARDS = {
    "IS875": "IS 875 (Part 2):1987 - India",
    "NBC103": "NBC 103 - Nepal",
}
OPEN_TYPES = {"verandah", "balcony", "open_terrace", "light_well"}
DOOR_H, WIN_H = 2.1, 1.5

# ETABS API enumerations (ETABSv1)
KN_M_C = 6
MAT_CONCRETE, MAT_REBAR = 2, 6
SLAB, SHELL_THIN = 0, 1
LP_DEAD, LP_SUPERDEAD, LP_LIVE, LP_QUAKE = 1, 2, 3, 5
DIR_GRAVITY = 10
DIR_X, DIR_Y = 4, 5
DIAPH_DEFINED = 3
CNAME_CASE = 0


class ETABSError(Exception):
    pass


def find_etabs_installs():
    """ETABS.exe of every installed ETABS, newest first."""
    found = []
    for root in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramW6432", ""),
                 r"C:\Program Files"):
        if root:
            found += glob.glob(os.path.join(root, "Computers and Structures", "ETABS*", "ETABS.exe"))
    out = sorted({os.path.normpath(p) for p in found}, key=lambda p: (len(p), p), reverse=True)
    return out


def resolve_etabs_exe(location=None):
    """ETABS.exe from a user location: the exe itself, its folder, or the API help file / ETABSv1.dll inside the
    folder. None = newest installed ETABS. Raises ETABSError with a plain message."""
    if not location:
        found = find_etabs_installs()
        if not found:
            raise ETABSError("No ETABS found in C:\\Program Files\\Computers and Structures. Select ETABS.exe.")
        return found[0]
    p = os.path.normpath(str(location).strip().strip('"'))
    if os.path.isfile(p) and os.path.basename(p).lower() != "etabs.exe":
        p = os.path.dirname(p)                    # e.g. the API help file or ETABSv1.dll
    if os.path.isdir(p):
        p = os.path.join(p, "ETABS.exe")
    if not os.path.isfile(p):
        raise ETABSError(f"ETABS.exe not found at '{p}'. Select the ETABS folder (with ETABS.exe in it).")
    return p


def beam_depth(span):
    # rounded: 14 * 0.025 is 0.35000000000000003
    return round(max(0.35, math.ceil(span / 12 / 0.025 - 1e-9) * 0.025), 3)


def _on(q0, q1, a, c, eps=1e-4):
    """opening q0-q1 lies on segment a-c (collinear and inside)"""
    (ax, ay), (cx, cy) = a, c
    if abs(ax - cx) < eps:
        if abs(q0[0] - ax) > eps or abs(q1[0] - ax) > eps:
            return False
        lo, hi = sorted((ay, cy))
        return lo - eps <= min(q0[1], q1[1]) and max(q0[1], q1[1]) <= hi + eps
    if abs(q0[1] - ay) > eps or abs(q1[1] - ay) > eps:
        return False
    lo, hi = sorted((ax, cx))
    return lo - eps <= min(q0[0], q1[0]) and max(q0[0], q1[0]) <= hi + eps


def structural_model(b, load_standard="IS875"):
    """The structural model of the designed building as plain data (no ETABS needed)."""
    from ..footprint import cells as built_cells
    from ..seismic import nbc105
    if load_standard not in ETABS_LOAD_STANDARDS:
        raise ETABSError(f"Unknown ETABS gravity load standard '{load_standard}'.")
    R, br, g = b.rules, b.brief, b.grid
    live_values = {**LIVE, **LIVE_IS875} if load_standard == "IS875" else LIVE
    if load_standard == "IS875":
        live_values["roof"] = 1.5 if br.terrace_floor else 0.75
    seis = nbc105(b)
    fh, nfl = R["floor_height"], br.floors
    built = built_cells(b)
    ox, oy = g.xs[0], g.ys[0]
    st = next((r for r in b.rooms if r.type == "stair" and r.cell), None)
    stair_cell = st.cell if st else None
    wells = set(b.light_wells)
    dh_cell = b.double_height["cell"] if b.double_height else None
    ext_t = R["structure"]["wall_thickness"]
    int_t = R["structure"].get("internal_wall_thickness", ext_t)
    col = max(R["structure"]["column_size"], 0.35 if nfl <= 4 else 0.40)
    slab_t = R.get("slab_depth", 0.125)
    stair_t = br.stair_waist_mm / 1000
    mumty = br.terrace_floor and stair_cell is not None
    mh = R.get("mumty_height", 2.7)
    names = {k: f"Story{k}" for k in range(1, nfl + 1)}

    nodes = sorted({(i + di, j + dj) for (i, j) in built for di in (0, 1) for dj in (0, 1)})
    segs = set()
    for (i, j) in built:
        segs |= {((i, j), (i + 1, j)), ((i, j + 1), (i + 1, j + 1)), ((i, j), (i, j + 1)), ((i + 1, j), (i + 1, j + 1))}
    segs = sorted(segs)
    mumty_nodes, mumty_segs = [], []
    if mumty:
        i, j = stair_cell
        mumty_nodes = sorted({(i, j), (i + 1, j), (i, j + 1), (i + 1, j + 1)})
        mumty_segs = sorted({((i, j), (i + 1, j)), ((i, j + 1), (i + 1, j + 1)), ((i, j), (i, j + 1)),
                             ((i + 1, j), (i + 1, j + 1))})
    span_of = lambda s: abs(g.xs[s[1][0]] - g.xs[s[0][0]]) + abs(g.ys[s[1][1]] - g.ys[s[0][1]])
    bsec = lambda d: f"B230X{round(d * 1000)}"
    from ..rc_checks import beam_grid_line

    def uniform_depths(spans):
        lines = {}
        keys = {}
        for segment in spans:
            a, c = segment
            key = beam_grid_line((g.xs[a[0]],g.ys[a[1]]), (g.xs[c[0]],g.ys[c[1]]))
            keys[segment] = key
            lines[key] = max(lines.get(key,0), beam_depth(span_of(segment)))
        return {segment: lines[key] for segment,key in keys.items()}

    floor_depths = uniform_depths(segs)
    mumty_depths = uniform_depths(mumty_segs)
    depths = sorted(set(floor_depths.values()) | set(mumty_depths.values()))
    csec = f"C{round(col * 1000)}X{round(col * 1000)}"

    def has_slab(c, k):
        return not (c in wells or c == stair_cell or (k == 1 and c == dh_cell))
    slabs = {k: [c for c in sorted(built) if has_slab(c, k)] for k in range(1, nfl + 1)}

    def room_at(f, x, y):
        rs = [r for r in b.rooms_on(f) if r.rect and r.rect[0] - 1e-6 <= x <= r.rect[2] + 1e-6
              and r.rect[1] - 1e-6 <= y <= r.rect[3] + 1e-6]
        return min(rs, key=lambda r: (r.rect[2] - r.rect[0]) * (r.rect[3] - r.rect[1])) if rs else None

    # line loads: walls standing on the beams of level k are the walls of floor k
    line_loads = []                                 # wall/parapet dead loads on supporting beams
    wall_frame_loads = parapet_frame_loads = 0
    parapet_live_loads = []                         # (segment, story, nx, ny, kN/m, load height)
    parapet_vertical_live_loads = []                # Table 3 vertical alternative to the horizontal action
    balcony_edge_live_loads = []                    # alternative vertical line load on balcony outer edges

    def parapet_normal(vert, ina, inb):
        if ina == inb:
            return 0.0, 0.0
        if vert:
            return (1.0 if ina else -1.0), 0.0
        return 0.0, (1.0 if ina else -1.0)

    for k in range(1, nfl + 1):
        f, on_roof = k, (k == nfl)
        for s in segs:
            (i0, j0), (i1, j1) = s
            x0, y0, x1, y1 = g.xs[i0], g.ys[j0], g.xs[i1], g.ys[j1]
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2
            vert = abs(x0 - x1) < 1e-9
            pa = (mx - 0.05, my) if vert else (mx, my - 0.05)
            pb = (mx + 0.05, my) if vert else (mx, my + 0.05)
            ca = (i0 - 1, j0) if vert else (i0, j0 - 1)
            ina, inb = ca in built, (i0, j0) in built
            depth, Lseg = floor_depths[s], span_of(s)
            is_parapet = False
            if on_roof:
                ra = room_at(f, *pa) if (ina and br.terrace_floor) else None
                rb = room_at(f, *pb) if (inb and br.terrace_floor) else None
                enclosed = lambda r: r is not None and r.type not in OPEN_TYPES
                if enclosed(ra) or enclosed(rb):
                    h = mh - depth
                    t = ext_t if (not ina or not inb or not (enclosed(ra) and enclosed(rb))) else int_t
                elif ina != inb:
                    h, t = R.get("parapet", 1.0), 0.115           # parapet on the roof edge
                    is_parapet = True
                else:
                    continue
                q = GAMMA_BRICK * t * h
            else:
                ra = room_at(f, *pa) if ina else None
                rb = room_at(f, *pb) if inb else None
                if ina and inb:
                    if ra is None or rb is None or ra.id == rb.id:
                        continue
                    if any(o["floor"] == f and set(o["rooms"]) == {ra.id, rb.id} for o in getattr(b, "open_edges", [])):
                        continue
                    if ra.type in OPEN_TYPES and rb.type in OPEN_TYPES:
                        continue
                    t = int_t
                else:
                    r_in = ra or rb
                    if r_in is None or r_in.type in ("verandah", "balcony"):
                        if r_in is not None and r_in.type == "balcony":
                            line_loads.append((s, names[k], GAMMA_BRICK * 0.115 * 1.0))   # balcony railing
                            parapet_frame_loads += 1
                            if load_standard == "IS875":
                                nx, ny = parapet_normal(vert, ina, inb)
                                q_live = IS875_PARAPET_LIVE_KN_M
                                parapet_live_loads.append((s, names[k], nx, ny, q_live, R.get("parapet", 1.0)))
                                parapet_vertical_live_loads.append((s, names[k], q_live))
                                balcony_edge_live_loads.append((s, names[k], IS875_BALCONY_EDGE_KN_M))
                        continue
                    if r_in.type == "shop":
                        continue                                  # shutter front
                    t = ext_t
                h = fh - depth
                opening = 0.0
                for wd in b.windows:
                    if wd["floor"] == f and _on(wd["p0"], wd["p1"], (x0, y0), (x1, y1)):
                        opening += wd["width"] * (WIN_H if wd["kind"] == "window" else 0.6)
                for dd in list(getattr(b, "doors", [])) + ([b.entrance] if f == 0 and b.entrance else []):
                    if dd.get("floor", 0) == f and "p0" in dd and _on(dd["p0"], dd["p1"], (x0, y0), (x1, y1)):
                        opening += math.dist(dd["p0"], dd["p1"]) * DOOR_H
                q = GAMMA_BRICK * t * max(0.0, h * Lseg - opening) / Lseg
            if q > 0.05:
                line_loads.append((s, names[k], q))
                if is_parapet:
                    parapet_frame_loads += 1
                    if load_standard == "IS875":
                        nx, ny = parapet_normal(vert, ina, inb)
                        q_live = IS875_ROOF_PARAPET_LIVE_KN_M
                        parapet_live_loads.append((s, names[k], nx, ny, q_live, h))
                        parapet_vertical_live_loads.append((s, names[k], q_live))
                else:
                    wall_frame_loads += 1
    for s in mumty_segs:
        line_loads.append((s, "MUMTY", GAMMA_BRICK * 0.115 * 0.3))       # small parapet on the mumty roof
        parapet_frame_loads += 1
        if load_standard == "IS875":
            (i0, j0), (i1, j1) = s
            vert = i0 == i1
            cell_i, cell_j = stair_cell
            if vert:
                nx = -1.0 if i0 == cell_i else 1.0
                ny = 0.0
            else:
                nx = 0.0
                ny = -1.0 if j0 == cell_j else 1.0
            parapet_live_loads.append((s, "MUMTY", nx, ny, IS875_ROOF_PARAPET_LIVE_KN_M, 0.3))
            parapet_vertical_live_loads.append((s, "MUMTY", IS875_ROOF_PARAPET_LIVE_KN_M))

    # area loads per slab
    area_sdl, area_live = [], []                    # (cell, story, kN/m2[, pattern])
    for k, cs in slabs.items():
        f, is_roof = k, (k == nfl)
        for c in cs:
            x0, y0, x1, y1 = g.cell_rect(c)
            A = (x1 - x0) * (y1 - y0)
            sdl = ROOF_FINISH if is_roof else FLOOR_FINISH
            live, pat = (live_values["roof"], "LiveRoof") if is_roof else (live_values["default"], "Live")
            rs = [r for r in b.rooms_on(f) if r.cell == c] if not (is_roof and not br.terrace_floor) else []
            if rs:
                live = max(live_values.get(r.type, live_values["default"]) for r in rs)
                if any(r.type == "godown" for r in rs):
                    pat = "LiveStorage"                 # storage: lambda 0.6 (NBC 105 Table 5-1)
                elif is_roof and all(r.type == "open_terrace" for r in rs):
                    pat = "LiveRoof"                    # open roof: nil in the seismic weight
                elif load_standard == "IS875" and any(r.type == "balcony" for r in rs):
                    pat = "LiveBalcony"
                else:
                    pat = "Live"
                if br.ceiling != "none" and any(r.type not in OPEN_TYPES for r in rs) and not is_roof:
                    sdl += CEILING.get(br.ceiling, 0.0)
                halves = [r for r in rs if r.size == "half"]
                if len({r.id for r in halves}) >= 2 or (len(halves) == 1 and len(rs) >= 2):
                    Lp = (x1 - x0) if (y1 - y0) >= (x1 - x0) else (y1 - y0)   # partition between the halves
                    hp = (mh if is_roof else fh) - slab_t
                    sdl += GAMMA_BRICK * int_t * hp * Lp / A
            area_sdl.append((c, names[k], sdl))
            area_live.append((c, names[k], live, pat))

    # Model the dog-legged stair inside its planned bay. Landing outside edges extend to column
    # grid lines, and mid-height support columns are split so the landing shells share real joints.
    stair_areas, stair_point_loads, stair_base_supports = [], [], []
    stair_support_columns = set()
    stair_room = next((r for r in b.rooms if r.type == "stair" and r.cell == stair_cell and r.rect), None)
    if stair_room and stair_cell is not None:
        from .access import stair_geometry
        geo = stair_geometry(b, stair_room)
        x0, y0, x1, y1 = stair_room.rect
        half_wall = ext_t / 2
        x0, y0, x1, y1 = x0 + half_wall, y0 + half_wall, x1 - half_wall, y1 - half_wall
        vertical = geo["vertical"]
        if vertical:
            length, width = y1 - y0, x1 - x0
            pxy = (lambda t, s: (x0 + s, y0 + t)) if geo["floor_side"] == "bottom" \
                else (lambda t, s: (x0 + s, y1 - t))
        else:
            length, width = x1 - x0, y1 - y0
            pxy = (lambda t, s: (x0 + t, y0 + s)) if geo["floor_side"] == "left" \
                else (lambda t, s: (x1 - t, y0 + s))

        def stair_xyz(t, s, z):
            px, py = pxy(t, s)
            return (px - ox, py - oy, z)

        cell_i, cell_j = stair_cell
        cell_columns = [(g.xs[cell_i + di] - ox, g.ys[cell_j + dj] - oy)
                        for di, dj in ((0, 0), (1, 0), (1, 1), (0, 1))]
        s_start, s_end = stair_xyz(0, 0, 0), stair_xyz(0, width, 0)
        sx, sy = s_end[0] - s_start[0], s_end[1] - s_start[1]
        pair_candidates = []
        for ai, a in enumerate(cell_columns):
            for c in cell_columns[ai + 1:]:
                dx, dy = c[0] - a[0], c[1] - a[1]
                if (abs(dx) <= 1e-7 if abs(sx) <= 1e-7 else abs(dy) <= 1e-7):
                    pair_candidates.append((a, c))

        def support_pair(t):
            midpoint = stair_xyz(t, width / 2, 0)
            a, c = min(pair_candidates, key=lambda pair:
                       math.dist(((pair[0][0] + pair[1][0]) / 2,
                                  (pair[0][1] + pair[1][1]) / 2), midpoint[:2]))
            if (c[0] - a[0]) * sx + (c[1] - a[1]) * sy < 0:
                a, c = c, a
            stair_support_columns.update((a, c))
            return a, c

        floor_support_pair = support_pair(0.0)

        landing = max((float(v) for v in getattr(b, "stair_landing", {}).values()), default=1.0)
        mid_len = min(max(0.9, width / 2), 1.2)
        landing = max(0.0, min(landing, length - mid_len - 0.5))
        t_end, run = length - mid_len, length - mid_len - landing
        if width <= 0 or run <= 0.5:
            raise ETABSError("The planned stair bay is too small for structural stair flights and landings.")
        mid_support_pair = support_pair(length)

        def landing_xyz(t, s, z):
            pair = floor_support_pair if abs(t) <= 1e-8 else mid_support_pair
            u = min(1.0, max(0.0, s / width))
            return (pair[0][0] + (pair[1][0] - pair[0][0]) * u,
                    pair[0][1] + (pair[1][1] - pair[0][1]) * u, z)
        landing_s = sorted({0.0, width / 2, width,
                            width / 4 - 0.15, width / 4 + 0.15,
                            3 * width / 4 - 0.15, 3 * width / 4 + 0.15})
        if landing_s[0] < -1e-8 or landing_s[-1] > width + 1e-8 \
                or any(landing_s[k + 1] - landing_s[k] <= 0 for k in range(len(landing_s) - 1)):
            raise ETABSError("The stair width is too narrow for structural landings and the IS 875 load patch.")

        # Floor-level landing in the stair opening, at Base and each full-floor slab elevation.
        for level in range(nfl + 1):
            if landing <= 0.05:
                continue
            z = level * fh
            story = "Base" if level == 0 else names[level]
            for si in range(len(landing_s) - 1):
                s0, s1 = landing_s[si], landing_s[si + 1]
                area = {"kind": "floor landing", "story": story, "z": z,
                        "corners": [landing_xyz(0, s0, z), stair_xyz(landing, s0, z),
                                    stair_xyz(landing, s1, z), landing_xyz(0, s1, z)],
                        "sdl": FLOOR_FINISH, "live": live_values["stair"],
                        "diaphragm": level > 0}
                stair_areas.append(area)
                if level == 0:
                    stair_base_supports.extend(area["corners"])

        if not stair_base_supports:
            stair_base_supports.extend(stair_xyz(landing, s, 0.0) for s in
                                       (0.0, width / 4 - 0.15, width / 4 + 0.15, width / 2))

        risers = max(2, int(round(fh / 0.167)))
        if risers % 2:
            risers += 1
        riser_h = fh / risers
        qstep = 0.5 * riser_h * GAMMA_RCC + FLOOR_FINISH  # steps + finish per horizontal projected area
        for level in range(nfl):
            z0, z1 = level * fh, (level + 1) * fh
            zm = (z0 + z1) / 2
            half_rise = (z1 - z0) / 2
            cos_slope = run / math.hypot(run, half_rise)
            # Mid-landing between the two flights.
            for si in range(len(landing_s) - 1):
                s0, s1 = landing_s[si], landing_s[si + 1]
                stair_areas.append({"kind": "mid landing", "story": names[level + 1], "z": zm,
                                    "corners": [stair_xyz(t_end, s0, zm), landing_xyz(length, s0, zm),
                                                landing_xyz(length, s1, zm), stair_xyz(t_end, s1, zm)],
                                    "sdl": FLOOR_FINISH, "live": live_values["stair"], "diaphragm": False})

            # Two inclined waist-slab shells per storey. The 3x3 mesh creates a 0.3 m square
            # horizontal-projection panel at the centre of each flight for the IS 875 point-load case.
            tm = (landing + t_end) / 2
            for flight, s0, s1 in ((1, 0.0, width / 2), (2, width / 2, width)):
                sm = (s0 + s1) / 2
                t_edges = [landing, tm - 0.15, tm + 0.15, t_end]
                s_edges = [s0, sm - 0.15, sm + 0.15, s1]
                if any(t_edges[k + 1] - t_edges[k] <= 0 for k in range(3)) \
                        or any(s_edges[k + 1] - s_edges[k] <= 0 for k in range(3)):
                    raise ETABSError("The stair flight is too short or narrow for the IS 875 0.3 m load patch.")
                for ti in range(3):
                    for si in range(3):
                        ta, tb = t_edges[ti], t_edges[ti + 1]
                        sa, sb = s_edges[si], s_edges[si + 1]
                        if flight == 1:
                            za = z0 + (zm - z0) * (ta - landing) / run
                            zb = z0 + (zm - z0) * (tb - landing) / run
                        else:
                            za = zm + (z1 - zm) * (t_end - ta) / run
                            zb = zm + (z1 - zm) * (t_end - tb) / run
                        area = {"kind": f"flight {flight}", "story": names[level + 1],
                                "corners": [stair_xyz(ta, sa, za), stair_xyz(tb, sa, zb),
                                            stair_xyz(tb, sb, zb), stair_xyz(ta, sb, za)],
                                "sdl": qstep * cos_slope, "live": live_values["stair"] * cos_slope,
                                "diaphragm": False}
                        if load_standard == "IS875" and ti == 1 and si == 1:
                            area["point_pattern"] = flight
                            area["point_load_q"] = 50.0 * cos_slope  # 4.5 kN over 0.3 x 0.3 m projected area
                        stair_areas.append(area)
                if load_standard == "IS875":
                    stair_point_loads.append(flight)

    stair_point_loads = sorted(set(stair_point_loads))
    stair_info = {"flights": 2 * nfl if stair_room else 0,
                  "landings": (nfl + (nfl + 1 if landing > 0.05 else 0)) if stair_room else 0,
                  "column_joints": (2 * nfl + (2 * (nfl + 1) if landing > 0.05 else 0)) if stair_room else 0,
                  "udl_kn_m2": live_values["stair"],
                  "point_load_kn": 4.5 if load_standard == "IS875" and stair_point_loads else 0.0,
                  "point_load_patches": 2 * nfl if load_standard == "IS875" and stair_room else 0}
    if mumty:
        area_sdl.append((stair_cell, "MUMTY", ROOF_FINISH))
        area_live.append((stair_cell, "MUMTY", 0.75, "LiveRoof"))

    # NBC 105 seismic weight, combinations
    lam = seis["live"] if seis else 0.3
    lam_s = seis["live_storage"] if seis else 0.6
    lam_r = seis["roof_live_in_weight"] if seis else 0.0
    LIVES = ["Live", "LiveStorage", "LiveRoof"] + (["LiveStair"] if stair_areas else [])
    if load_standard == "IS875" and any(pat == "LiveBalcony" for _, _, _, pat in area_live):
        LIVES.append("LiveBalcony")
    if parapet_live_loads:
        LIVES.append("LiveParapet")
    if parapet_vertical_live_loads:
        LIVES.append("LiveParapetVertical")
    if balcony_edge_live_loads:
        LIVES.append("LiveBalconyEdge")
    EQ = [(f"EQ{d}-{ls}", d, ls) for ls in ("ULS", "SLS") for d in ("X", "Y")]
    dead = [("Dead", 1), ("SDL", 1)]
    live_l = [("Live", lam), ("LiveStorage", lam_s), ("LiveRoof", lam)]
    if stair_areas:
        live_l.append(("LiveStair", lam))
    if "LiveBalcony" in LIVES:
        live_l.append(("LiveBalcony", lam))
    normal_live = [lv for lv in LIVES if lv not in ("LiveBalconyEdge", "LiveParapetVertical")]
    combos = [("1.2DL+1.5LL", [("Dead", 1.2), ("SDL", 1.2)] + [(lv, 1.5) for lv in normal_live], True)]
    combos.append(("SLS: Gravity", dead + [(lv, 1.0) for lv in normal_live], False))
    if balcony_edge_live_loads:
        balcony_live = [lv for lv in normal_live if lv != "LiveBalcony"] + ["LiveBalconyEdge"]
        combos.append(("1.2DL+1.5LL:BalconyEdge",
                       [("Dead", 1.2), ("SDL", 1.2)] + [(lv, 1.5) for lv in balcony_live], True))
    if parapet_vertical_live_loads:
        vertical_parapet_live = [lv for lv in normal_live if lv != "LiveParapet"] + ["LiveParapetVertical"]
        combos.append(("1.2DL+1.5LL:ParapetVertical",
                       [("Dead", 1.2), ("SDL", 1.2)] + [(lv, 1.5) for lv in vertical_parapet_live], True))
    if stair_point_loads:
        for flight in stair_point_loads:
            point_live = [lv for lv in LIVES if lv not in
                          ("LiveStair", "LiveBalconyEdge", "LiveParapetVertical")]
            point_live.append(f"LiveStairPoint{flight}")
            combos.append((f"1.2DL+1.5LL:Stair{flight}Point",
                           [("Dead", 1.2), ("SDL", 1.2)] + [(lv, 1.5) for lv in point_live], True))
    for nm, d, ls in EQ:
        for sg, sn in ((1, "+"), (-1, "-")):
            combos.append((f"{ls}: DL+LL{sn}EQ{d}", dead + live_l + [(nm, sg)], ls == "ULS"))

    stories = [(names[k], fh, True, "None") for k in range(1, nfl + 1)]
    if mumty:
        stories.append(("MUMTY", mh, True, "None"))
    return {
        "xs": [x - ox for x in g.xs], "ys": [y - oy for y in g.ys], "fh": fh, "nfl": nfl, "stories": stories,
        "names": names, "mumty": mumty, "mh": mh, "stair_cell": stair_cell, "nodes": nodes, "segs": segs,
        "mumty_nodes": mumty_nodes, "mumty_segs": mumty_segs, "slabs": slabs, "col": col, "csec": csec,
        "depths": depths, "bsec": bsec, "span_of": span_of, "slab_t": slab_t, "stair_t": stair_t,
        "floor_beam_depths": floor_depths, "mumty_beam_depths": mumty_depths,
        "line_loads": line_loads,
        "area_sdl": area_sdl, "area_live": area_live, "stair_areas": stair_areas,
        "parapet_live_loads": parapet_live_loads,
        "parapet_vertical_live_loads": parapet_vertical_live_loads,
        "balcony_edge_live_loads": balcony_edge_live_loads,
        "wall_frame_loads": wall_frame_loads, "parapet_frame_loads": parapet_frame_loads,
        "stair_point_loads": stair_point_loads, "stair_base_supports": stair_base_supports,
        "stair_support_columns": stair_support_columns,
        "stair": stair_info, "load_standard": load_standard,
        "foundation": {"bearing_kpa": br.allowable_bearing_kpa or 150.0, "depth_m": br.foundation_depth_m,
                       "soil_weight": br.soil_unit_weight_kn_m3,
                       "bearing_source": ("geotechnical input" if br.bearing_verified and br.allowable_bearing_kpa > 0
                                          else "assumed/unverified")},
        "seis": seis, "LIVES": LIVES, "EQ": EQ, "combos": combos,
        "mass": [("SDL", 1), ("Live", lam), ("LiveStorage", lam_s), ("LiveRoof", lam_r)]
                + ([("LiveStair", lam)] if stair_areas else [])
                + ([("LiveBalcony", lam)] if "LiveBalcony" in LIVES else []),
        "top_story": "MUMTY" if mumty else names[nfl],
        "cracked": seis["cracked"] if seis else {"beam": 0.35, "column": 0.70, "shear": 0.40},
        "code": R["structure"].get("concrete_design_code", "IS 456:2000"),
    }


class ETABSAgent(Agent):
    name = "ETABSAgent"

    def _surface_foundation_checks(self, M, S, bases, slabs, stairs, column_size):
        from ..structural_screening import footing_trial, slab_trial
        result = {"status": "preliminary", "footings": [], "slabs": [], "issues": [],
                  "foundation_inputs": S["foundation"]}
        try:
            self._ok(M.SelectObj.ClearSelection(), "clear selection")
            for p in bases:
                self._ok(M.PointObj.SetSelected(p, True), "select base joint")
            self._ok(M.Results.Setup.DeselectAllCasesAndCombosForOutput(), "clear results")
            for nm, _, strength in S["combos"]:
                self._ok(M.Results.Setup.SetComboSelectedForOutput(nm), "select reaction combination")
            strength_cases = {nm for nm, _, strength in S["combos"] if strength}
            r = M.Results.JointReact("", 3, 0, *([[] for _ in range(11)]))
            self._ok(r, "base reactions")
            reactions = {p: [] for p in bases}
            ultimate = {p: [] for p in bases}
            for i in range(r[0]):
                p = str(r[1][i])
                if p not in reactions:
                    continue
                values = [float(r[j][i]) for j in (6, 7, 8, 9, 10)]
                if not all(math.isfinite(v) for v in values):
                    raise ValueError("Non-finite base reaction")
                case = str(r[3][i])
                target = ultimate if case in strength_cases else reactions
                target[p].append(dict(zip(("fx", "fy", "p", "mx", "my"), values), case=case))
            for n, (p, xy) in enumerate(sorted(bases.items(), key=lambda x: x[1]), 1):
                rows = reactions[p]
                trial = footing_trial(rows, column_size / 1000, S["foundation"], ultimate[p])
                result["footings"].append(dict(trial, tag=f"F{n}", x=xy[0], y=xy[1], reactions=rows,
                                               ultimate_reactions=ultimate[p]))
            if any(not f["reactions"] for f in result["footings"]):
                result["issues"].append("Some column base reactions are unavailable.")
        except Exception as ex:
            result["issues"].append(f"Footing reactions unavailable: {ex}")
        try:
            self._ok(M.SelectObj.ClearSelection(), "clear selection")
            self._ok(M.Results.Setup.DeselectAllCasesAndCombosForOutput(), "clear results")
            for nm, _, strength in S["combos"]:
                if strength:
                    self._ok(M.Results.Setup.SetComboSelectedForOutput(nm), "select strength combination")
            areas = {}
            for (_, story), nm in slabs.items():
                areas[nm] = (story, "floor slab", 100 if story == "MUMTY" else round(S["slab_t"] * 1000))
            for nm, area in stairs:
                areas[nm] = (area["story"], area["kind"], round(S["stair_t"] * 1000))
            for nm in areas:
                self._ok(M.AreaObj.SetSelected(nm, True), "select shell")
            r = M.Results.AreaForceShell("", 3, 0, *([[] for _ in range(23)]))
            self._ok(r, "shell forces")
            groups = {}
            for i in range(r[0]):
                nm = str(r[1][i])
                if nm not in areas:
                    continue
                key = areas[nm]
                m11, m22, m12, v13, v23 = (float(r[j][i]) for j in (14, 15, 16, 20, 21))
                if not all(math.isfinite(v) for v in (m11, m22, m12, v13, v23)):
                    raise ValueError("Non-finite shell force")
                g = groups.setdefault(key, {"moment_knm_per_m": 0, "shear_kn_per_m": 0, "stations": 0})
                g["moment_knm_per_m"] = max(g["moment_knm_per_m"], abs(m11) + abs(m12), abs(m22) + abs(m12))
                g["shear_kn_per_m"] = max(g["shear_kn_per_m"], abs(v13), abs(v23))
                g["stations"] += 1
            for (story, kind, thickness), g in sorted(groups.items()):
                trial = slab_trial(g["moment_knm_per_m"], thickness)
                result["slabs"].append(dict(g, story=story, kind=kind, thickness_mm=thickness, trial=trial,
                                            status="flexure screen only" if trial else "resize or review"))
            if len(groups) != len(set(areas.values())):
                result["issues"].append("Some slab or stair shell results are missing.")
        except Exception as ex:
            result["issues"].append(f"Slab and stair forces unavailable: {ex}")
        finally:
            M.SelectObj.ClearSelection()
            M.Results.Setup.DeselectAllCasesAndCombosForOutput()
        return result

    def _seismic_checks(self, M, S):
        """Read final analysis results. Missing results never count as a pass."""
        checks = {"reference": "NBC 105:2025 5.1, 5.5 and 7.3",
                  "method": "Equivalent static; modal results are diagnostic",
                  "issues": [], "modes": [], "drifts": []}
        seis = S["seis"]
        checks["method_applicability"] = ("Height criterion within 15 m (3.2.1)" if seis["H"] <= 15 else
                                          "Review 3.2.1 period or regularity criteria; consider dynamic analysis")
        try:
            self._ok(M.Results.Setup.DeselectAllCasesAndCombosForOutput(), "clear results")
            self._ok(M.Results.Setup.SetCaseSelectedForOutput("Modal"), "select modal")
            r = M.Results.ModalParticipatingMassRatios(0, *([[] for _ in range(16)]))
            self._ok(r, "modal mass participation")
            if not r[0]:
                raise ValueError("No modal participation results")
            for i in range(r[0]):
                vals = [float(r[j][i]) for j in (3, 4, 5, 6, 8, 9)]
                if not all(math.isfinite(v) for v in vals):
                    raise ValueError("Non-finite modal results")
                mode = dict(zip(("period_s", "ux", "uy", "sum_ux", "sum_uy"), vals[1:]))
                # Eigen cases can return StepNum = 0 for every row.
                mode["mode"] = i + 1
                checks["modes"].append(mode)
            last = checks["modes"][-1]
            checks["mass_status"] = ("90% reached in X and Y" if min(last["sum_ux"], last["sum_uy"]) >= 0.90
                                     else "More modes or model review required")
            checks["empirical_period_s"] = seis["T1"]
            checks["period_note"] = "Compare translational Rayleigh period with 1.25 times empirical period per 5.1; mode 1 may be torsional."
        except Exception as ex:
            checks["mass_status"] = "Unavailable"
            checks["issues"].append(f"Modal results: {ex}")
        try:
            self._ok(M.Results.Setup.DeselectAllCasesAndCombosForOutput(), "clear results")
            for nm, _, _ in S["EQ"]:
                self._ok(M.Results.Setup.SetCaseSelectedForOutput(nm), f"select {nm}")
            r = M.Results.StoryDrifts(0, *([[] for _ in range(9)]))
            self._ok(r, "story drifts")
            if not r[0]:
                raise ValueError("No story drift results")
            for i in range(r[0]):
                case, raw = str(r[2][i]), abs(float(r[6][i]))
                if not math.isfinite(raw):
                    raise ValueError("Non-finite drift")
                uls = "ULS" in case
                if not uls and "SLS" not in case:
                    continue
                design = raw * (seis["R_mu"] if uls else 1)
                limit = seis["drift_uls" if uls else "drift_sls"]
                checks["drifts"].append({"story": str(r[1][i]), "case": case, "direction": str(r[5][i]),
                                         "raw_ratio": raw, "design_ratio": design, "limit": limit,
                                         "status": "within limit" if design <= limit else "revise layout"})
            if not checks["drifts"]:
                raise ValueError("No ULS or SLS drift results")
        except Exception as ex:
            checks["issues"].append(f"Drift results: {ex}")
        finally:
            M.Results.Setup.DeselectAllCasesAndCombosForOutput()
        checks["status"] = ("review required" if checks["issues"] or
                            seis["H"] > 15 or
                            checks.get("mass_status") != "90% reached in X and Y" or
                            any(d["status"] == "revise layout" for d in checks["drifts"])
                            else "screen within limits")
        return checks

    def _design_iterations(self, M, path, columns, beams, S, pick, geometry):
        """Run ETABS design and resize section groups, reanalysing every change.

        The JSON records preliminary checks and outstanding engineering review.
        All ETABS areas are in m² with the model's kN, m units.
        """
        from ..rc_checks import beam_grid_line, beam_line_reinforcement, column_bars, column_links, next_section

        groups = {"column": {"kind": "column", "width": round(S["col"] * 1000),
                             "depth": round(S["col"] * 1000), "frames": list(columns)}}
        for name, (depth, span) in beams.items():
            g = geometry[name]
            grid_line = beam_grid_line(g["start"], g["end"])
            key = (f"beam_{g['story']}_{grid_line[0]}_{grid_line[1]:g}"
                   if grid_line else f"beam_{name}")
            group = groups.setdefault(key, {"kind": "beam", "width": 230, "depth": round(depth * 1000),
                                            "frames": [], "span_mm": float("inf")})
            group["frames"].append(name)
            group["span_mm"] = min(group["span_mm"], span * 1000)
        history = []
        report_path = os.path.splitext(path)[0] + "_RC_checks.json"
        status = "review_required"
        for iteration in range(1, 7):
            self._ok(M.DesignConcrete.StartDesign(), "concrete frame design")
            records, failed = [], set()
            results_unavailable = False
            max_beam_dia = 0
            for key, group in groups.items():
                w, d = group["width"], group["depth"]
                first_record = len(records)
                for name in group["frames"]:
                    record = {"frame": name, "group": key, "width_mm": w, "depth_mm": d}
                    record["geometry"] = geometry[name]
                    try:
                        if group["kind"] == "column":
                            r = M.DesignConcrete.GetSummaryResultsColumn(name, 0, *([[] for _ in range(12)]))
                            self._ok(r, f"column design results {name}")
                            if r[0] <= 0 or len(r) < 14:
                                raise ValueError("no column stations")
                            options, areas, ratios = list(r[2]), list(r[5]), list(r[6])
                            errors, warnings = list(r[11]), list(r[12])
                            if not options or not all(len(r[i]) == len(options) for i in (3, 5, 6, 8, 10)):
                                raise ValueError("incomplete column results")
                            if any(not math.isfinite(float(a)) or float(a) < 0 for a in areas):
                                raise ValueError("invalid column reinforcement results")
                            required = max((float(a) * 1e6 for a in areas), default=0)
                            ratio = max((float(v) for v, opt in zip(ratios, options) if opt == 1), default=None)
                            if ratio is not None and (not math.isfinite(ratio) or ratio < 0):
                                raise ValueError("invalid column PMM ratio")
                            bars = column_bars(w, d, required) if all(opt == 2 for opt in options) else None
                            shear = max(map(float, r[8]), default=0) * 1e6
                            minor = max(map(float, r[10]), default=0) * 1e6
                            if any(not math.isfinite(v) or v < 0 for v in (shear, minor)):
                                raise ValueError("invalid column shear results")
                            links = column_links(max(shear, minor), w, d, bars)
                            if bars and links:
                                bars["trial_links"] = links
                            else:
                                bars = None
                            record.update(required_mm2=required, pmm_ratio=ratio,
                                          shear_mm2_per_m=shear, minor_shear_mm2_per_m=minor,
                                          controlling_pmm_combos=sorted(set(map(str, r[4]))))
                            if ratio is not None and ratio > 1:
                                bars = None
                        else:
                            r = M.DesignConcrete.GetSummaryResultsBeam(name, 0, *([[] for _ in range(14)]))
                            self._ok(r, f"beam design results {name}")
                            if r[0] <= 0 or len(r) < 16:
                                raise ValueError("no beam stations")
                            errors, warnings = list(r[13]), list(r[14])
                            if not r[1] or not all(len(r[i]) == len(r[1]) for i in (2, 4, 6, 8, 10, 12)):
                                raise ValueError("incomplete beam results")
                            if any(not math.isfinite(float(v)) or float(v) < 0
                                   for i in (4, 6, 8, 10, 12) for v in r[i]):
                                raise ValueError("invalid beam reinforcement results")
                            top = max(map(float, r[4]), default=0) * 1e6
                            bottom = max(map(float, r[6]), default=0) * 1e6
                            torsion = max(map(float, r[10]), default=0) * 1e6
                            shear = max(map(float, r[8]), default=0) * 1e6
                            torsion_shear = max(map(float, r[12]), default=0) * 1e6
                            bars = None
                            record.update(top_required_mm2=top, bottom_required_mm2=bottom,
                                          torsion_required_mm2=torsion,
                                          shear_mm2_per_m=shear, torsion_transverse_mm2_per_m=torsion_shear,
                                          controlling_top_combos=sorted(set(map(str, r[3]))),
                                          controlling_bottom_combos=sorted(set(map(str, r[5]))))
                            if w < 200 or d > (group["span_mm"] - groups["column"]["width"]) / 4:
                                record["dimension_error"] = "Beam width or clear span depth limit exceeded"
                                failed.add(key)
                        record.update(bars=bars, errors=[str(x) for x in errors if x],
                                      warnings=[str(x) for x in warnings if x])
                        if (group["kind"]=="column" and not bars) or record["errors"]:
                            failed.add(key)
                    except (ValueError, TypeError, IndexError, ETABSError) as ex:
                        record["errors"] = [str(ex)]
                        failed.add(key)
                        if isinstance(ex, (TypeError, IndexError, ETABSError)):
                            results_unavailable = True
                    records.append(record)
                if group["kind"]=="beam":
                    line_records = records[first_record:]
                    shared = None if key in failed else beam_line_reinforcement(w,d,line_records)
                    if shared is None:
                        failed.add(key)
                    else:
                        max_beam_dia = max(max_beam_dia, shared["top"]["diameter_mm"],
                                           shared["bottom"]["diameter_mm"])
                    for record in line_records:
                        record["bars"] = shared
            # Beam bar diameter governs the column joint dimension in Annex A 4.2.1.
            if min(groups["column"]["width"], groups["column"]["depth"]) < 20 * max_beam_dia:
                failed.add("column")
            seismic = self._seismic_checks(M, S)
            if any(d["status"] == "revise layout" for d in seismic["drifts"]):
                failed.add("column")
            history.append({"iteration": iteration, "failed_groups": sorted(failed), "members": records,
                            "seismic_status": seismic["status"]})
            if results_unavailable:
                status = "results_unavailable_engineer_review_required"
                break
            if not failed:
                status = "screen_complete_engineer_review_required"
                break
            if iteration == 6:
                break
            changes = {}
            for key in sorted(failed):
                g = groups[key]
                clear = max(0, g.get("span_mm", 0) - groups["column"]["width"])
                size = next_section(g["kind"], g["width"], g["depth"], clear)
                if size is None:
                    continue
                changes[key] = size
            if not changes:
                break
            self._ok(M.SetModelIsLocked(False), "unlock model for resizing")
            for key, (w, d) in changes.items():
                g = groups[key]
                section = f"RC_{g['kind']}_{w}X{d}"
                self._ok(M.PropFrame.SetRectangle(section, "M20", d / 1000, w / 1000), section)
                ck = S["cracked"]
                stiffness = ck[g["kind"]]
                self._ok(M.PropFrame.SetModifiers(section, [1, ck["shear"], ck["shear"], 1,
                                                            stiffness, stiffness, 1, 1]), "section modifiers")
                if g["kind"] == "column":
                    self._ok(M.PropFrame.SetRebarColumn(section, "HYSD500", "HYSD500", 1, 1, 0.04, 4,
                                                       3, 3, pick(16), pick(8), 0.15, 2, 2, True), "column steel")
                else:
                    self._ok(M.PropFrame.SetRebarBeam(section, "HYSD500", "HYSD500", 0.04, 0.04,
                                                     0, 0, 0, 0), "beam steel")
                for name in g["frames"]:
                    self._ok(M.FrameObj.SetSection(name, section), f"resize {name}")
                g.update(width=w, depth=d)
            self._ok(M.File.Save(path), "save resized model")
            self._ok(M.Analyze.RunAnalysis(), "reanalyse resized model")
        report = {"status": status, "design_code": S["code"], "reference": "NBC 105:2025 Annex A 4.1, 4.2",
                  "beam_grid_line_rule": True,
                  "limitations": ["Preliminary reinforcement screening only. Verify shear capacity design, confinement, "
                                  "joint shear, strong column weak beam, anchorage, drift, deflection and foundations.",
                                  "Suggested bars are not assigned as final reinforcement. Resized ETABS sections "
                                  "are not reflected in the architectural DXF."], "iterations": history}
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2, allow_nan=False)
        return {"status": status, "iterations": len(history), "report": report_path}

    # ------------------------------------------------------------------------------------------ connection
    @staticmethod
    def _helper():
        try:
            import comtypes.client
            import comtypes
        except ImportError:
            raise ETABSError("The Python package 'comtypes' is needed to drive ETABS: pip install comtypes")
        try:
            helper = comtypes.client.CreateObject("ETABSv1.Helper")
            return helper.QueryInterface(comtypes.gen.ETABSv1.cHelper)
        except Exception as ex:
            raise ETABSError(f"The ETABS API is not registered on this computer ({ex}). Install ETABS, or run "
                             "RegisterETABS.exe from the ETABS folder.")

    @staticmethod
    def _ok(r, what):
        code = r[-1] if isinstance(r, (list, tuple)) else r
        if code != 0:
            raise ETABSError(f"ETABS API call failed: {what} (return code {code}).")
        return r

    def _table(self, M, key, fields, rows, what):
        """write rows into an ETABS database table (Display > Tables) and apply them"""
        data = [str(v) for row in rows for v in row]
        r = M.DatabaseTables.SetTableForEditingArray(key, 0, list(fields), len(rows), data)
        self._ok(r, f"{what}: table '{key}'")
        r = M.DatabaseTables.ApplyEditedTables(True, 0, 0, 0, 0, "")
        nfatal, nerr = r[0], r[1]
        if nfatal or nerr:
            raise ETABSError(f"{what}: ETABS rejected the table '{key}': {r[4][:400]}")

    # ------------------------------------------------------------------------------------------ build
    def build(self, b, path, exe=None, attach=False, visible=False, run=False, keep_open=False,
              load_standard="IS875", design=False):
        """Build the model in ETABS and save it to `path` (.EDB). exe = ETABS.exe to start (None = newest installed);
        attach = use the ETABS that is already open. Returns a summary dict."""
        S = structural_model(b, load_standard=load_standard)
        helper = self._helper()
        started = False
        if attach:
            try:
                E = helper.GetObject("CSI.ETABS.API.ETABSObject")
            except Exception:
                raise ETABSError("No open ETABS found to attach to - open ETABS first, or untick 'attach'.")
        else:
            exe = exe or (find_etabs_installs() or [None])[0]
            if not exe or not os.path.isfile(exe):
                raise ETABSError(f"ETABS.exe not found at '{exe}'. Select the ETABS program in the settings.")
            try:
                E = helper.CreateObject(exe)
            except Exception as ex:
                raise ETABSError(f"Could not start ETABS from {exe}: {ex}")
            try:
                self._ok(E.ApplicationStart(), "start ETABS")
            except Exception as ex:
                raise ETABSError(f"Could not start ETABS or connect to its API: {ex}") from ex
            started = True
            if not visible:
                E.Hide()
        try:
            summary = self._model(E.SapModel, S, os.path.abspath(path), run or design, design)
            summary["exe"] = exe if not attach else "(attached)"
            stair = summary["stair"]
            stair_note = (f"; stair {stair['flights']} flights / {stair['landings']} landings, "
                          f"{stair['column_joints']} joints connected to columns, "
                          f"{stair['udl_kn_m2']:.1f} kN/m² live UDL")
            if stair["point_load_kn"]:
                stair_note += f" and {stair['point_load_kn']:.1f} kN point load per flight"
            parapet_q = "/".join(f"{q:.2f}" for q in summary["parapet_live_load_values_kn_m"]) or "0"
            self.say(b, f"ETABS model built through the API and saved: {summary['path']} - {summary['columns']} "
                        f"columns, {summary['beams']} beams, {summary['slabs']} floor slabs, "
                        f"{summary['wall_frame_loads']} wall and {summary['parapet_frame_loads']} parapet/rail "
                        f"beam line loads, IS 875 parapet horizontal loads "
                        f"{parapet_q} kN/m "
                        f"with separate vertical alternatives, "
                        f"balcony edge {summary['balcony_edge_live_load_kn_m']:.2f} kN/m, "
                        f"{summary['base_fixed_supports']} fixed base joints; "
                        f"{ETABS_LOAD_STANDARDS[S['load_standard']]} gravity loads{stair_note}; "
                        f"seismic Cd {S['seis']['Cd_uls']:.3f} / {S['seis']['Cd_sls']:.3f}"
                        + (f"; analysed, first period {summary['T1_etabs']:.3f} s" if summary.get("T1_etabs") else ""))
            b.etabs = summary
            return summary
        finally:
            if started and not keep_open:
                try:
                    E.ApplicationExit(False)
                except Exception:
                    pass
            elif started and keep_open and not visible:
                E.Unhide()
            # ETABS creates a Windows icon sidecar beside the model.
            # Keep the model and all requested deliverables intact.
            from pathlib import Path
            try:
                Path(path).with_suffix(".ico").unlink(missing_ok=True)
            except OSError:
                pass

    def _model(self, M, S, path, run, design=False):
        ok = self._ok
        xs, ys, fh = S["xs"], S["ys"], S["fh"]
        ok(M.InitializeNewModel(KN_M_C), "new model (kN, m)")
        ok(M.File.NewGridOnly(S["nfl"], fh, fh, len(xs), len(ys), 1.0, 1.0), "grid-only model")

        # grid lines at the designed (uneven) positions, labelled as in the drawings
        key = "Grid Definitions - Grid Lines"
        v, flds, n, data, r = M.DatabaseTables.GetTableForEditingArray(key, "", 0, [], 0, [])
        ok(r, "read grid lines")
        flds, data = list(flds), list(data)
        nf = len(flds)
        rows = [data[k * nf:(k + 1) * nf] for k in range(n)]
        it = {"X": iter(enumerate(xs)), "Y": iter(enumerate(ys))}
        for row in rows:
            d = "X" if row[flds.index("LineType")].upper().startswith("X") else "Y"
            idx, val = next(it[d])
            row[flds.index("ID")] = chr(65 + idx) if d == "X" else str(idx + 1)
            row[flds.index("Ordinate")] = f"{val:.4f}"
        self._table(M, key, flds, rows, "grid lines")

        # stories (bottom to top): floors + mumty
        st = S["stories"]
        ok(M.Story.SetStories_2(0.0, len(st), [s[0] for s in st], [s[1] for s in st], [s[2] for s in st],
                                [s[3] for s in st], [False] * len(st), [0.0] * len(st), [-1] * len(st)), "stories")
        z_of = {s[0]: sum(x[1] for x in st[:k + 1]) for k, s in enumerate(st)}
        z_of["Base"] = 0.0

        # materials from the ETABS India library, sections, cracked-section modifiers
        ok(M.PropMaterial.AddMaterial("M20", MAT_CONCRETE, "India", "Indian", "M20", "M20"), "material M20")
        ok(M.PropMaterial.AddMaterial("HYSD500", MAT_REBAR, "India", "Indian", "HYSD Grade 500", "HYSD500"),
           "material HYSD500")
        ck = S["cracked"]
        col, csec = S["col"], S["csec"]
        ok(M.PropFrame.SetRectangle(csec, "M20", col, col), f"column section {csec}")
        ok(M.PropFrame.SetModifiers(csec, [1, ck["shear"], ck["shear"], 1, ck["column"], ck["column"], 1, 1]),
           "column modifiers")
        n_r, bars, r = M.PropRebar.GetNameList(0, [])
        bars = list(bars)
        pick = lambda d: next((x for x in bars if x.replace("d", "").replace("#", "").strip() == str(d)),
                              bars[0] if bars else str(d))
        ok(M.PropFrame.SetRebarColumn(csec, "HYSD500", "HYSD500", 1, 1, 0.04, 4, 3, 3, pick(16), pick(8), 0.15,
                                      2, 2, True), "column rebar")
        for d in S["depths"]:
            nm = S["bsec"](d)
            ok(M.PropFrame.SetRectangle(nm, "M20", d, 0.23), f"beam section {nm}")
            ok(M.PropFrame.SetModifiers(nm, [1, ck["shear"], ck["shear"], 1, ck["beam"], ck["beam"], 1, 1]),
               "beam modifiers")
            ok(M.PropFrame.SetRebarBeam(nm, "HYSD500", "HYSD500", 0.04, 0.04, 0, 0, 0, 0), "beam rebar")
        slab = f"S{round(S['slab_t'] * 1000)}"
        ok(M.PropArea.SetSlab(slab, SLAB, SHELL_THIN, "M20", S["slab_t"]), "slab property")
        ok(M.PropArea.SetSlab("S100", SLAB, SHELL_THIN, "M20", 0.1), "mumty slab property")
        ok(M.PropArea.SetSlab("StairWaist", SLAB, SHELL_THIN, "M20", S["stair_t"]), "stair waist slab property")
        if M.Diaphragm.SetDiaphragm("D1", False) != 0:           # the template model may already have D1
            ok(M.Diaphragm.SetDiaphragm("D2", False), "rigid diaphragm")
            diaph = "D2" if "D1" not in list(M.Diaphragm.GetNameList(0, [])[1]) else "D1"
        else:
            diaph = "D1"

        # frame objects
        X = lambda n: xs[n[0]]
        Y = lambda n: ys[n[1]]
        beam_name, area_name = {}, {}
        column_frames, beam_frames, frame_geometry = [], {}, {}
        ncol = nbeam = 0
        base_fixed = set()
        column_bases = {}
        levels = [(S["names"][k], z_of[S["names"][k - 1]] if k > 1 else 0.0) for k in range(1, S["nfl"] + 1)]
        if S["mumty"]:
            levels.append(("MUMTY", z_of[S["names"][S["nfl"]]]))
        for story, z0 in levels:
            z1 = z_of[story]
            nodes = S["mumty_nodes"] if story == "MUMTY" else S["nodes"]
            segs = S["mumty_segs"] if story == "MUMTY" else S["segs"]
            support_columns = {tuple(round(v, 5) for v in xy) for xy in S["stair_support_columns"]}
            for n in nodes:
                xy = (round(X(n), 5), round(Y(n), 5))
                zcuts = [z0, z1]
                if story != "MUMTY" and xy in support_columns and S["stair_areas"]:
                    zcuts.insert(1, (z0 + z1) / 2)
                for seg_i, (za, zb) in enumerate(zip(zcuts, zcuts[1:])):
                    suffix = f"_{seg_i + 1}" if len(zcuts) > 2 else ""
                    nm, r = M.FrameObj.AddByCoord(X(n), Y(n), za, X(n), Y(n), zb, "", csec,
                                                  f"C{n[0]}_{n[1]}_{story}{suffix}")
                    ok(r, f"column at {n} {story}{suffix}")
                    column_frames.append(nm)
                    frame_geometry[nm] = {"kind": "column", "story": story, "start": [X(n), Y(n), za],
                                          "end": [X(n), Y(n), zb]}
                    ncol += 1
                    if abs(za) < 1e-6:             # fixed base
                        p1, p2, r = M.FrameObj.GetPoints(nm, "", "")
                        for p in (p1, p2):
                            x_, y_, zp, r = M.PointObj.GetCoordCartesian(p, 0, 0, 0)
                            if abs(zp) < 1e-6:
                                ok(M.PointObj.SetRestraint(p, [True] * 6), "base restraint")
                                base_fixed.add(p)
                                column_bases[p] = (x_, y_)
            for s in segs:
                depth = (S["mumty_beam_depths"] if story == "MUMTY" else S["floor_beam_depths"])[s]
                nm, r = M.FrameObj.AddByCoord(X(s[0]), Y(s[0]), z1, X(s[1]), Y(s[1]), z1, "",
                                              S["bsec"](depth), f"B{s[0][0]}{s[0][1]}{s[1][0]}{s[1][1]}_{story}")
                ok(r, f"beam {s} {story}")
                beam_name[(s, story)] = nm
                beam_frames[nm] = (depth, S["span_of"](s))
                frame_geometry[nm] = {"kind": "beam", "story": story,
                                      "start": [X(s[0]), Y(s[0]), z1], "end": [X(s[1]), Y(s[1]), z1]}
                nbeam += 1
        # slabs
        nslab = 0
        cell_story = [(c, S["names"][k]) for k, cs in S["slabs"].items() for c in cs]
        if S["mumty"]:
            cell_story.append((S["stair_cell"], "MUMTY"))
        for c, story in cell_story:
            i, j = c
            z = z_of[story]
            r = M.AreaObj.AddByCoord(4, [xs[i], xs[i + 1], xs[i + 1], xs[i]], [ys[j], ys[j], ys[j + 1], ys[j + 1]],
                                     [z] * 4, "", "S100" if story == "MUMTY" else slab, f"F{i}{j}_{story}")
            ok(r, f"slab {c} {story}")
            nm = r[3]                                    # returns X, Y, Z, Name, ret
            ok(M.AreaObj.SetDiaphragm(nm, diaph), "slab diaphragm")
            area_name[(c, story)] = nm
            nslab += 1

        # Inclined flight shells, mid-landings, and level landings. Landing edge coordinates match the
        # neighboring floor slabs and perimeter beams so the stair is connected through the storeys.
        stair_area_names = []
        for idx, area in enumerate(S["stair_areas"]):
            pts = area["corners"]
            r = M.AreaObj.AddByCoord(4, [p[0] for p in pts], [p[1] for p in pts], [p[2] for p in pts],
                                     "", "StairWaist", f"Stair{idx + 1}")
            ok(r, f"stair {area['kind']} {idx + 1}")
            nm = r[3]
            if area.get("diaphragm"):
                ok(M.AreaObj.SetDiaphragm(nm, diaph), "stair floor landing diaphragm")
            stair_area_names.append((nm, area))

        # load patterns (a blank model already has Dead and Live)
        n_p, pats, r = M.LoadPatterns.GetNameList(0, [])
        pats = list(pats)
        want = [("Dead", LP_DEAD, 1), ("SDL", LP_SUPERDEAD, 0), ("Live", LP_LIVE, 0), ("LiveStorage", LP_LIVE, 0),
                ("LiveRoof", LP_LIVE, 0)]
        if S["stair_areas"]:
            want.append(("LiveStair", LP_LIVE, 0))
        if S["parapet_live_loads"]:
            want.append(("LiveParapet", LP_LIVE, 0))
        if S["parapet_vertical_live_loads"]:
            want.append(("LiveParapetVertical", LP_LIVE, 0))
        if S["balcony_edge_live_loads"]:
            want.append(("LiveBalconyEdge", LP_LIVE, 0))
        if any(pat == "LiveBalcony" for _, _, _, pat in S["area_live"]):
            want.append(("LiveBalcony", LP_LIVE, 0))
        want += [(f"LiveStairPoint{flight}", LP_LIVE, 0) for flight in S["stair_point_loads"]]
        want += [(e[0], LP_QUAKE, 0) for e in S["EQ"]]
        for nm, t, sw in want:
            if nm in pats:
                ok(M.LoadPatterns.SetLoadType(nm, t), f"pattern {nm}")
                ok(M.LoadPatterns.SetSelfWTMultiplier(nm, sw), f"pattern {nm} self weight")
            else:
                ok(M.LoadPatterns.Add(nm, t, sw, True), f"pattern {nm}")

        # NBC 105 seismic: user coefficient with +/- ecc (no direct API function: database table)
        seis = S["seis"]
        if seis:
            rows = []
            for nm, d, ls in S["EQ"]:
                x = "Yes" if d == "X" else "No"
                y = "Yes" if d == "Y" else "No"
                cd = seis["Cd_uls"] if ls == "ULS" else seis["Cd_sls"]
                rows.append([nm, "No", x, x, x, y, y, y, f"{seis['ecc']}", S["top_story"], "Base", "", "", "",
                             f"{cd:.5f}", f"{seis['k']:.4f}"])
            self._table(M, "Load Pattern Definitions - Auto Seismic - User Coefficient",
                        ["Name", "IsAuto", "XDir", "XDirPlusE", "XDirMinusE", "YDir", "YDirPlusE", "YDirMinusE",
                         "EccRatio", "TopStory", "BotStory", "OverStory", "OverDiaph", "OverEcc", "C", "K"],
                        rows, "NBC 105 seismic loads")

        # loads
        for s, story, q in S["line_loads"]:
            ok(M.FrameObj.SetLoadDistributed(beam_name[(s, story)], "SDL", 1, DIR_GRAVITY, 0, 1, q, q),
               f"wall load {s} {story}")
        for s, story, q in S["balcony_edge_live_loads"]:
            ok(M.FrameObj.SetLoadDistributed(beam_name[(s, story)], "LiveBalconyEdge", 1,
                                             DIR_GRAVITY, 0, 1, q, q),
               "IS 875 balcony-edge alternative live load")
        for s, story, nx, ny, q, h in S["parapet_live_loads"]:
            frame = beam_name[(s, story)]
            if nx:
                ok(M.FrameObj.SetLoadDistributed(frame, "LiveParapet", 1, DIR_X, 0, 1, nx * q, nx * q),
                   "IS 875 horizontal parapet/balustrade load X")
                ok(M.FrameObj.SetLoadDistributed(frame, "LiveParapet", 2, DIR_Y, 0, 1, nx * q * h, nx * q * h),
                   "IS 875 parapet load eccentric moment Y")
            if ny:
                ok(M.FrameObj.SetLoadDistributed(frame, "LiveParapet", 1, DIR_Y, 0, 1, ny * q, ny * q),
                   "IS 875 horizontal parapet/balustrade load Y")
                ok(M.FrameObj.SetLoadDistributed(frame, "LiveParapet", 2, DIR_X, 0, 1, -ny * q * h, -ny * q * h),
                   "IS 875 parapet load eccentric moment X")
        for s, story, q in S["parapet_vertical_live_loads"]:
            ok(M.FrameObj.SetLoadDistributed(beam_name[(s, story)], "LiveParapetVertical", 1,
                                             DIR_GRAVITY, 0, 1, q, q),
               "IS 875 vertical parapet/balustrade alternative load")
        for c, story, q in S["area_sdl"]:
            if (c, story) in area_name:
                ok(M.AreaObj.SetLoadUniform(area_name[(c, story)], "SDL", q, DIR_GRAVITY), f"finish load {c}")
        for c, story, q, pat in S["area_live"]:
            if (c, story) in area_name:
                ok(M.AreaObj.SetLoadUniform(area_name[(c, story)], pat, q, DIR_GRAVITY), f"live load {c}")
        for nm, area in stair_area_names:
            ok(M.AreaObj.SetLoadUniform(nm, "SDL", area["sdl"], DIR_GRAVITY), f"stair dead load {area['kind']}")
            ok(M.AreaObj.SetLoadUniform(nm, "LiveStair", area["live"], DIR_GRAVITY),
               f"stair live load {area['kind']}")
            if "point_pattern" in area:
                pat = f"LiveStairPoint{area['point_pattern']}"
                ok(M.AreaObj.SetLoadUniform(nm, pat, area["point_load_q"], DIR_GRAVITY),
                   f"IS 875 stair 0.3 m point-load patch, flight {area['point_pattern']}")
        if S["stair_base_supports"]:
            npt, pnames, r = M.PointObj.GetNameList(0, [])
            ok(r, "list stair/base joints")
            coords = {}
            for p in pnames:
                x, y, z, r = M.PointObj.GetCoordCartesian(p, 0, 0, 0)
                ok(r, f"read stair/base joint {p}")
                coords.setdefault((round(x, 4), round(y, 4), round(z, 4)), []).append(p)
            for xyz in S["stair_base_supports"]:
                candidates = coords.get(tuple(round(v, 4) for v in xyz), [])
                if len(candidates) != 1:
                    raise ETABSError(f"Stair base support at {xyz} did not resolve to one merged ETABS joint.")
                ok(M.PointObj.SetRestraint(candidates[0], [True] * 6), "fixed stair base support")
                base_fixed.add(candidates[0])

        # mass source: self weight + SDL + lambda live, roof live nil (NBC 105 cl. 5.2)
        rows = [["MsSrc1", "Yes", "Yes", "No", "Yes", "Yes", "Yes", "Yes", "No", "0", "0", pat, f"{sf}"]
                for pat, sf in S["mass"] if sf]
        self._table(M, "Mass Source Definition",
                    ["Name", "IsDefault", "IncLateral", "IncVertical", "LumpMass", "SourceSelf", "SourceAdded",
                     "SourceLoads", "MoveMass", "RatioX", "RatioY", "LoadPattern", "Multiplier"],
                    rows, "mass source")

        # modal case, combinations, concrete design
        ok(M.LoadCases.ModalEigen.SetCase("Modal"), "modal case")
        ok(M.LoadCases.ModalEigen.SetNumberModes("Modal", 36, 1), "modal modes")
        for nm, parts, strength in S["combos"]:
            ok(M.RespCombo.Add(nm, 0), f"combination {nm}")
            for case, sf in parts:
                ok(M.RespCombo.SetCaseList(nm, CNAME_CASE, case, sf), f"combination {nm}: {case}")
        ok(M.DesignConcrete.SetCode(S["code"]), f"concrete design code {S['code']}")
        self._table(M, "Concrete Frame Design Load Combination Data", ["ComboType", "ComboName"],
                    [["Strength", nm] for nm, parts, strength in S["combos"] if strength], "design combinations")

        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        ok(M.File.Save(path), f"save {path}")
        out = {"path": path, "columns": ncol, "beams": nbeam, "slabs": nslab, "line_loads": len(S["line_loads"]),
               "wall_frame_loads": S["wall_frame_loads"], "parapet_frame_loads": S["parapet_frame_loads"],
               "parapet_live_load_values_kn_m": sorted({q for _, _, _, _, q, _ in S["parapet_live_loads"]}),
               "balcony_edge_live_load_kn_m": IS875_BALCONY_EDGE_KN_M if S["balcony_edge_live_loads"] else 0.0,
               "stair": {**S["stair"], "shell_areas": len(stair_area_names)},
               "base_fixed_supports": len(base_fixed), "load_standard": S["load_standard"],
               "column": S["csec"], "beam_sections": [S["bsec"](d) for d in S["depths"]], "seismic": S["seis"]}
        if run:
            ok(M.Analyze.RunAnalysis(), "run analysis")
            M.Results.Setup.DeselectAllCasesAndCombosForOutput()
            M.Results.Setup.SetCaseSelectedForOutput("Modal")
            r = M.Results.ModalPeriod(0, [], [], [], [], [], [], [])
            if r[-1] == 0 and r[0]:
                out["T1_etabs"] = float(r[4][0])
            if design:
                result = self._design_iterations(M, path, column_frames, beam_frames, S, pick, frame_geometry)
                out["rc_design"] = result
            out["seismic_checks"] = self._seismic_checks(M, S)
            if design:
                from pathlib import Path
                report_path = Path(result["report"])
                report = json.loads(report_path.read_text(encoding="utf-8"))
                column_size = max((r["width_mm"] for r in report["iterations"][-1]["members"]
                                   if r["geometry"]["kind"] == "column"), default=round(S["col"] * 1000))
                checks = self._surface_foundation_checks(M, S, column_bases, area_name, stair_area_names, column_size)
                report["seismic_checks"] = out["seismic_checks"]
                report["surface_foundation_checks"] = checks
                report_path.write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
                out["surface_foundation_checks"] = checks
            ok(M.File.Save(path), "save after analysis")
        return out
