"""DaylightAgent: keeps the house well lit.

pre():  before layout - finds bays with no outside wall and reserves a light well if needed.
post(): after layout  - sizes windows on outside walls (and light-well walls), prefers N/E light,
        flags any habitable room that cannot get daylight.
"""
from .base import Agent
from .site import SiteAgent

LIT_TYPES = {"living", "flat_living", "dining", "kitchen", "master_bed", "bed", "guest_bed", "family", "shop", "study"}
VENT_TYPES = {"toilet", "utility"}
# preference for window direction in Nepal's climate: north = soft even light, east = morning sun,
# south = winter sun (shade it), west = hot afternoon glare
DIR_PREF = {"N": 3, "NE": 3, "E": 3, "SE": 2, "S": 2, "NW": 1, "SW": 0, "W": 0}


class DaylightAgent(Agent):
    name = "DaylightAgent"
    window_ratio = {"high": 0.20, "normal": 0.12}   # window area / floor area target
    window_height = 1.5
    vent_size = (0.6, 0.6)
    end_clear_extra = 0.15  # solid wall beyond the column face

    @staticmethod
    def strategy(b):
        dd = b.rules.get("daylight_design", {})
        return b.brief.daylight_strategy or dd.get("default_strategy", "light_well")

    def pre(self, b, well_choice=0, dh_choice=0):
        """Find 'dark' bays: no outside wall where a window is allowed (interior bays, or bays whose only
        outside wall is a blank boundary wall shared with a neighbour).
        Strategy double_height (default): the ground-floor living room becomes a double-height room with tall
        windows, lighting the dark bays next to it. dh_choice picks among its ranked positions; past the last
        one (or when the house can't have one) a light well is used. well_choice picks the light-well bay;
        past the last candidate, no light well is made."""
        g = b.grid
        from ..footprint import cells as built_cells, lit_sides
        dark = [c for c in sorted(built_cells(b)) if not lit_sides(b, c)]
        b.interior_cells = dark
        b.well_candidates = []
        if not dark:
            self.say(b, "Every bay has an outside wall where windows are allowed.")
            return
        if b.brief.daylight == "high" and self.strategy(b) == "double_height":
            if self._double_height(b, dark, dh_choice):
                return
        if b.brief.daylight == "high":
            cells = set(built_cells(b))

            def keeps_floor_connected(w):
                """True if the other bays still form one piece around the well (no floor cut in two)"""
                rest = cells - {w}
                start = next(iter(rest))
                seen, todo = {start}, [start]
                while todo:
                    i, j = todo.pop()
                    for n in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
                        if n in rest and n not in seen:
                            seen.add(n)
                            todo.append(n)
                return len(seen) == len(rest)

            def score(c):   # floor stays in one piece, lights the most dark bays, then central
                i, j = c
                nbrs = sum((i + di, j + dj) in dark for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)))
                return (keeps_floor_connected(c), nbrs, -abs(i - (g.nx - 1) / 2) - abs(j - (g.ny - 1) / 2))
            b.well_candidates = sorted(dark, key=score, reverse=True)
            if well_choice >= len(b.well_candidates):
                self.say(b, f"{len(dark)} bay(s) can't have windows. No light well this time (every position "
                            "was tried): only stair / toilet / store go in those bays.")
                return
            well = b.well_candidates[well_choice]
            b.light_wells = [well]
            self.say(b, f"{len(dark)} bay(s) can't have windows (interior or blank neighbour wall). "
                        f"Reserving bay {well} as a light well (skylight / courtyard) through all floors.")
        else:
            self.say(b, f"{len(dark)} dark bay(s): only stair/toilet/store go there.")

    def _double_height(self, b, dark, choice):
        """Pick the bay for a double-height living room: a front bay (the living room is on the main road side)
        with an outside wall where windows are allowed, next to dark bays that its tall windows can light.
        Returns False when the house can't have one (then a light well is used)."""
        br, g = b.brief, b.grid
        dd = b.rules.get("daylight_design", {}).get("double_height", {})
        why = None
        if br.floors < 2:
            why = "a single-storey house"
        elif br.use_type == "mixed":
            why = "mixed use (the living room is above the shops)"
        elif br.style == "village":
            why = "the village style (the front bay is the verandah)"
        if why:
            self.say(b, f"Double-height room not used for {why} -> light well instead.")
            return False
        R = b.rules
        fh, slab = R["floor_height"], R["slab_depth"]
        head = fh + (fh - slab - dd.get("head_below_upper_slab", 0.45))      # tall window head above floor 0
        depth = dd.get("lit_depth_factor", 2.0) * head
        main = next(r for r in br.roads if r.main).side
        nbrs = lambda c: [(c[0] + di, c[1] + dj) for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1))]
        from ..footprint import cells as built_cells, lit_sides
        cands = []
        for c in sorted(built_cells(b)):
            sides = set(SiteAgent.edge_sides_of_cell(b, c))
            win = set(lit_sides(b, c))
            if c in dark or main not in sides or not win:
                continue
            cr = g.cell_rect(c)                                            # this bay's own outside walls
            wall_line = {"left": lambda p: abs(p[0] - cr[0]), "right": lambda p: abs(cr[2] - p[0]),
                         "bottom": lambda p: abs(p[1] - cr[1]), "top": lambda p: abs(cr[3] - p[1])}
            lit = []
            for n in nbrs(c):
                if n not in dark:
                    continue
                r = g.cell_rect(n)
                ctr = ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2)
                if min(wall_line[s](ctr) for s in win) <= depth:            # inside the tall window's lit depth
                    lit.append(n)
            if lit:
                best_dir = max(DIR_PREF.get(b.side_facing[s], 1) for s in win)
                cands.append(((len(lit), best_dir), c, lit))
        cands.sort(key=lambda t: t[0], reverse=True)
        if choice >= len(cands):
            if cands or choice == 0:
                self.say(b, "No front bay can light the dark bays as a double-height room -> light well instead.")
            return False
        _, cell, lit = cands[choice]
        b.double_height = {"cell": cell, "borrowed": lit, "candidates": [t[1] for t in cands], "head": head}
        left = [c for c in dark if c not in lit]
        self.say(b, f"{len(dark)} bay(s) can't have windows. Living room in bay {cell} made DOUBLE HEIGHT (open to "
                    f"the first floor) with tall windows up to {head:.2f} m: they light about {depth:.1f} m deep, "
                    f"so bay(s) {lit} get daylight through internal glazed openings."
                    + (f" Bay(s) {left} stay dark: stair / toilet / store only." if left else ""))
        return True

    def lit_cells(self, b, floor=None):
        """Bays where a habitable room gets daylight: allowed outside wall, next to a light well, or (ground and
        first floor) lit through the double-height room."""
        g = b.grid
        ok = set()
        borrowed = set(b.double_height.get("borrowed", [])) if floor in (0, 1) else set()
        from ..footprint import cells as built_cells
        for c in sorted(built_cells(b)):
            if c in b.light_wells:
                continue
            i, j = c
            if c not in b.interior_cells or c in borrowed or any(
                    (i + di, j + dj) in b.light_wells for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                ok.add(c)
        return ok

    def post(self, b):
        end_clear = b.rules["structure"]["column_size"] / 2 + self.end_clear_extra
        x0, y0, x1, y1 = b.buildable
        ratio = self.window_ratio.get(b.brief.daylight, 0.12)
        if b.premium.get("daylight_ratio"):            # premium design: bigger windows
            ratio = max(ratio, b.premium["daylight_ratio"])
        g = b.grid
        well_rects = [g.cell_rect(c) for c in b.light_wells]
        dsn = b.rules.get("daylight_design", {})        # (not "dd": that name loops over doors below)
        dh = b.double_height
        dh_rect = g.cell_rect(dh["cell"]) if dh else None
        dh_sill = dsn.get("double_height", {}).get("window_sill", 0.9)
        dh_tall = (dh.get("head", 0) - dh_sill) if dh else 0
        eps = 1e-6
        for r in b.rooms:
            if r.rect is None or r.type not in LIT_TYPES | VENT_TYPES:
                continue
            rx0, ry0, rx1, ry1 = r.rect
            edges = []   # (side_name, p0, p1, onto)
            self.window_height = 1.22 if b.brief.style == "village" else 1.5
            # outside-wall pieces of this room (any house shape); only where the bylaws allow windows
            from ..footprint import outside_pieces, window_ok
            edges = [(sd, q0, q1, "outside") for sd in ("left", "right", "bottom", "top")
                     for q0, q1 in outside_pieces(b, r.rect, sd) if window_ok(b, q0, q1, sd)]
            is_dh_living = bool(dh) and r.floor == 0 and r.type == "living" and r.cell == dh["cell"]
            if is_dh_living:
                # tall windows only on the double-height bay's stretch of wall (the living room may have grown
                # into a neighbouring bay that has a floor above it); the rest gets ordinary windows
                split = []
                for side, p0, p1, onto in edges:
                    k = 0 if p0[1] == p1[1] else 1
                    lo, hi = sorted((p0[k], p1[k]))
                    # the wall must lie on the double-height bay's own edge (not a side wall of a merged bay)
                    across = (dh_rect[1], dh_rect[3]) if k == 0 else (dh_rect[0], dh_rect[2])
                    if not any(abs(p0[1 - k] - v) < eps for v in across):
                        split.append((side, p0, p1, onto))
                        continue
                    dlo, dhi = (dh_rect[0], dh_rect[2]) if k == 0 else (dh_rect[1], dh_rect[3])
                    pt = lambda v: (v, p0[1]) if k == 0 else (p0[0], v)
                    for a_, c_, kind_ in ((lo, min(hi, dlo), "outside"), (max(lo, dlo), min(hi, dhi), "tall"),
                                          (max(lo, dhi), hi, "outside")):
                        if c_ - a_ > 0.6:
                            split.append((side, pt(a_), pt(c_), kind_))
                edges = split
            opens = [(o.rect, o.type) for o in b.rooms_on(r.floor) if o.type in ("verandah", "balcony")]
            if dh and r.floor in (0, 1) and not is_dh_living and r.type != "double_height":
                opens.append((dh_rect, "double height"))      # borrowed light from the double-height room
            for (wx0, wy0, wx1, wy1), onto in [(w, "light well") for w in well_rects] + opens:
                if abs(rx1 - wx0) < eps and ry0 < wy1 and ry1 > wy0:
                    edges.append(("right", (rx1, max(ry0, wy0)), (rx1, min(ry1, wy1)), onto))
                if abs(rx0 - wx1) < eps and ry0 < wy1 and ry1 > wy0:
                    edges.append(("left", (rx0, max(ry0, wy0)), (rx0, min(ry1, wy1)), onto))
                if abs(ry1 - wy0) < eps and rx0 < wx1 and rx1 > wx0:
                    edges.append(("top", (max(rx0, wx0), ry1), (min(rx1, wx1), ry1), onto))
                if abs(ry0 - wy1) < eps and rx0 < wx1 and rx1 > wx0:
                    edges.append(("bottom", (max(rx0, wx0), ry0), (min(rx1, wx1), ry0), onto))
            if r.type == "shop":   # shop front = shutter on road side, no window needed
                continue
            if not edges:
                sev = "error" if (r.type in LIT_TYPES and b.brief.daylight == "high") else "warning"
                self.issue(b, sev, f"{r.id} ({b.floor_name(r.floor)}) has no outside wall or light well - "
                                   "no daylight.", fix_hint=f"needs_light:{r.id}")
                continue
            # rank edges: compass preference, then length
            edges.sort(key=lambda e: (5 if e[3] == "tall" else
                                      DIR_PREF.get(b.side_facing[e[0]], 1) if e[3] == "outside" else
                                      (2.5 if e[3] in ("verandah", "balcony") else
                                       2.2 if e[3] == "double height" else 2),
                                      abs(e[2][0] - e[1][0]) + abs(e[2][1] - e[1][1])), reverse=True)
            area = (rx1 - rx0) * (ry1 - ry0)
            if r.type in VENT_TYPES:
                need_len = self.vent_size[0]
                kind = "ventilator"
            else:
                need_len = ratio * area / self.window_height
                kind = "window"
            # put windows on the best edges until the target length is met (max 2 edges); with extra_windows
            # every other allowed outside wall gets one too; the double-height living gets tall windows
            extra = bool(dsn.get("extra_windows")) and kind == "window"
            got = 0.0
            for side, p0, p1, onto in (edges if (extra or is_dh_living) else edges[:2]):
                # free stretch of this wall: avoid the main entrance door
                horiz = p0[1] == p1[1]
                k = 0 if horiz else 1
                lo, hi = sorted((p0[k], p1[k]))
                lo, hi = lo + end_clear, hi - end_clear
                stretches = [(lo, hi)]
                blockers = []
                if r.floor == 0 and b.entrance and b.entrance.get("room") == r.id:
                    blockers.append(b.entrance)
                blockers += [d for d in getattr(b, "doors", []) if d["floor"] == r.floor and r.id in (d["room"], d["to"])]
                for dd in blockers:
                    q0, q1 = dd["p0"], dd["p1"]
                    on = abs(q0[1 - k] - p0[1 - k]) < 1e-6 and abs(q1[1 - k] - p0[1 - k]) < 1e-6
                    if not on:
                        continue
                    a, c = sorted((q0[k], q1[k]))
                    a, c = a - 0.3, c + 0.3
                    new = []
                    for s0, s1 in stretches:
                        new += [(x, y) for x, y in ((s0, min(s1, a)), (max(s0, c), s1)) if y - x > 0]
                    stretches = new
                if not stretches:
                    continue
                s0, s1 = max(stretches, key=lambda t: t[1] - t[0])
                w_max = b.premium.get("max_window_width", 1.83 if b.brief.style == "village" else 2.4)  # 6' / 8'
                tall = onto == "tall"
                if tall:
                    w = min(s1 - s0, max(w_max, 3.0))          # big tall window, full free stretch up to 10'
                elif got >= need_len - 1e-3:
                    if onto != "outside":
                        continue
                    w = min(s1 - s0, 1.2)                       # additional window on another outside wall
                    if w < 0.9:
                        continue
                else:
                    w = min(need_len - got, s1 - s0, w_max)
                if w < 0.6:
                    continue
                mid = (s0 + s1) / 2
                fixed = p0[1 - k]
                if horiz:
                    a, c = (mid - w / 2, fixed), (mid + w / 2, fixed)
                else:
                    a, c = (fixed, mid - w / 2), (fixed, mid + w / 2)
                rec = {"floor": r.floor, "room": r.id, "p0": a, "p1": c, "side": side,
                       "dir": b.side_facing[side] if onto in ("outside", "tall") else onto, "kind": kind,
                       "width": w}
                if tall:
                    rec.update(tall=True, sill=dh_sill, height=dh_tall)
                b.windows.append(rec)
                got += w
                if got >= need_len - 1e-3 and not (extra or is_dh_living):
                    break
            if r.type in LIT_TYPES and got < need_len - 0.05:
                self.issue(b, "warning", f"{r.id}: window {got:.2f} m wide is short of the "
                                         f"{need_len:.2f} m target for a well-lit room.")
        n = len([w for w in b.windows if w["kind"] == "window"])
        nt = len([w for w in b.windows if w.get("tall")])
        nb = len([w for w in b.windows if w["dir"] == "double height"])
        self.say(b, f"Placed {n} windows ({int(ratio * 100)}% of floor area target"
                    + (", plus extra windows on every other allowed outside wall" if dsn.get("extra_windows") else "")
                    + f") and {len(b.windows) - n} toilet ventilators; north/east walls preferred, west avoided."
                    + (f" {nt} tall window(s) {dh_tall:.2f} m high in the double-height living room; {nb} internal "
                       "glazed opening(s) borrow its light." if dh else ""))
