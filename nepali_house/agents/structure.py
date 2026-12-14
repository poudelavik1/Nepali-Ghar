"""StructureAgent: proposes the column grid first (rooms snap to it), checks the frame after layout."""
import math

from .base import Agent
from ..model import Grid


class StructureAgent(Agent):
    name = "StructureAgent"

    def run(self, b):
        """Propose a regular column grid inside the buildable area."""
        s = b.rules["structure"]
        # Keep the architectural drawing and ETABS model on the same starting sections.
        s["column_size"] = max(s["column_size"], 0.35 if b.brief.floors <= 4 else 0.40)
        x0, y0, x1, y1 = b.buildable
        L, B = x1 - x0, y1 - y0
        nx = max(1, math.ceil(L / s["max_span"]))
        ny = max(1, math.ceil(B / s["max_span"]))
        xs = [x0 + L * k / nx for k in range(nx + 1)]
        ys = [y0 + B * k / ny for k in range(ny + 1)]
        if b.brief.style == "village":
            # front bay 8 ft (2.44 m) for the verandah / balcony, the rest split evenly
            vb = 2.44
            main = next(r for r in b.brief.roads if r.main).side

            def split(a, c, front_at_start):
                rest = (c - a) - vb
                n = max(1, math.ceil(rest / s["max_span"]))
                if front_at_start:
                    return [a] + [a + vb + rest * k / n for k in range(n + 1)]
                return [a + rest * k / n for k in range(n + 1)] + [c]
            if main in ("bottom", "top"):
                ys = split(y0, y1, main == "bottom")
            else:
                xs = split(x0, x1, main == "left")
            self.say(b, "Village style: 8'-0\" front bay on the road side for verandah / balcony.")
        xs, ys = self._fit_stair(b, xs, ys)
        b.grid = Grid(xs, ys)
        self._footprint(b)
        from ..footprint import cells as built_cells
        b.stair_cells = [c for c in sorted(built_cells(b)) if self.stair_fits(b, b.grid.cell_rect(c))]
        nx, ny = len(xs) - 1, len(ys) - 1
        sx = sorted({round(xs[k + 1] - xs[k], 2) for k in range(nx)})
        sy = sorted({round(ys[k + 1] - ys[k], 2) for k in range(ny)})
        self.say(b, f"Column grid {nx + 1} x {ny + 1} lines, bays {'/'.join(f'{v:.2f}' for v in sx)} x "
                    f"{'/'.join(f'{v:.2f}' for v in sy)} m, "
                    f"{(nx + 1) * (ny + 1)} columns, initial size {s['column_size'] * 1000:.0f} mm. "
                    f"Same grid on every floor (no floating columns).")
        if b.brief.style != "village" and min(L / nx, B / ny) < s["min_span"]:
            self.say(b, "Note: one bay direction is below the preferred minimum span; rooms may feel narrow.")

    # house shape ----------------------------------------------------------------------------
    @staticmethod
    def footprint_mode(b):
        return b.brief.footprint or b.rules.get("footprint", {}).get("default", "rectangle")

    def _footprint(self, b):
        """Irregular plots: build only the bays that fit inside the setbacks (the grid may cover more than the
        largest rectangle), keeping ground coverage within the limit. Rectangular plots start with every bay."""
        from shapely.geometry import box
        from ..footprint import connected
        b.footprint = []
        if self.footprint_mode(b) != "auto" or b.buildable_poly is None:
            return
        g = b.grid
        bp = b.buildable_poly.buffer(0.02)
        inside = [c for c in g.cells() if bp.contains(box(*g.cell_rect(c)))]
        if len(inside) == len(g.cells()):
            return
        area = lambda cs: sum((g.cell_rect(c)[2] - g.cell_rect(c)[0]) * (g.cell_rect(c)[3] - g.cell_rect(c)[1])
                              for c in cs)
        cap = next(x["max"] for x in b.rules["ground_coverage"] if b.plot_area <= x["max_plot_m2"]) * b.plot_area
        main = next(r for r in b.brief.roads if r.main).side
        rear_key = {"bottom": lambda c: -c[1], "top": lambda c: c[1], "left": lambda c: -c[0],
                    "right": lambda c: c[0]}[main]
        keep = list(inside)
        while area(keep) > cap and len(keep) > 1:             # ground coverage: drop bays from the back
            opts = [c for c in keep if connected(set(keep) - {c})]
            if not opts:
                break
            keep.remove(min(opts, key=rear_key))
        if not connected(keep) or len(keep) < b.rules.get("footprint", {}).get("min_bays", 4):
            self.say(b, "House shape: the bays inside the setbacks don't form one piece -> rectangle kept.")
            b.footprint = []
            return
        b.footprint = sorted(keep)
        self.say(b, f"House shape follows the plot: {len(keep)} of {len(g.cells())} bays built "
                    f"({area(keep):.1f} m2 footprint), the rest of the grid lies outside the setbacks.")

    def trim_for_program(self, b, keep_back=0):
        """Fewer rooms than bays: drop spare bays (back corners first) so the house becomes an L / stepped shape
        with more open land. Never drops a bay on the main road side, the last stair bay, a light well or the
        double-height bay, and keeps the house in one piece. keep_back = bays to keep after a failed layout.
        Returns the number of bays dropped."""
        from ..footprint import cells as built_cells, connected, cell_outside_sides
        if self.footprint_mode(b) != "auto":
            return 0
        F = b.rules.get("footprint", {})
        cs = set(built_cells(b))
        need = max(sum(2 if r.size == "full" else 1 for r in b.rooms_on(f)) for f in range(b.n_floors))
        need += F.get("spare_half_bays", 3)
        fixed = set(b.light_wells) | ({b.double_height["cell"]} if b.double_height else set())
        main = next(r for r in b.brief.roads if r.main).side
        rear_key = {"bottom": lambda c: c[1], "top": lambda c: -c[1], "left": lambda c: c[0],
                    "right": lambda c: -c[0]}[main]
        dropped = []
        while True:
            if 2 * (len(cs) - 1 - len(b.light_wells)) < need or len(cs) - 1 < F.get("min_bays", 4):
                break
            stairs = [c for c in cs if c in getattr(b, "stair_cells", [])]
            opts = []
            for c in cs:
                if c in fixed or main in cell_outside_sides(b, c) or (stairs == [c]):
                    continue
                rest = cs - {c}
                if not connected(rest):
                    continue
                n_out = len([1 for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)) if (c[0] + di, c[1] + dj) not in cs])
                if n_out < 2:
                    continue                                  # only corner bays: keeps an L / stepped outline
                opts.append(c)
            if not opts:
                break
            c = max(opts, key=lambda c: (rear_key(c), -abs(c[0] - (b.grid.nx - 1) / 2) if main in ("bottom", "top")
                                         else -abs(c[1] - (b.grid.ny - 1) / 2)))
            cs.remove(c)
            b.footprint = sorted(cs)
            dropped.append(c)
        for _ in range(min(keep_back, len(dropped))):         # a failed layout asked for some bays back
            cs.add(dropped.pop())
        if not dropped:
            b.footprint = [] if len(cs) == len(b.grid.cells()) else sorted(cs)
            return 0
        b.footprint = sorted(cs)
        b.stair_cells = [c for c in getattr(b, "stair_cells", []) if c in cs]
        self.say(b, f"House shape: the rooms need fewer bays than the grid has -> {len(dropped)} spare corner "
                    f"bay(s) {dropped} left open (garden / yard), house is {len(cs)} bays.")
        return len(dropped)

    # stair bay ------------------------------------------------------------------------------
    @staticmethod
    def stair_need(b, across):
        """centre-line length a dog-legged stair bay needs, for a bay `across` m wide (centre-lines):
        floor landing 1.0 m + 8 treads x 250 mm + mid landing (flight width, 0.9..1.2 m) + wall"""
        from .access import FLIGHT_TREADS, TREAD
        wall = b.rules["structure"]["wall_thickness"]
        flight = b.rules["structure"].get("stair_min_flight", 0.9)
        mid = max(flight, min((across - wall) / 2, 1.2))
        return 1.0 + FLIGHT_TREADS * TREAD + mid + wall

    @classmethod
    def stair_fits(cls, b, rect):
        """a dog-legged stair fits this bay: long enough along its long side, and two flights of the
        minimum width (0.9 m, premium 1.0 m) side by side across it"""
        x0, y0, x1, y1 = rect
        long_, short = max(x1 - x0, y1 - y0), min(x1 - x0, y1 - y0)
        wall = b.rules["structure"]["wall_thickness"]
        flight = b.rules["structure"].get("stair_min_flight", 0.9)
        return long_ + 1e-6 >= cls.stair_need(b, short) and short - wall >= 2 * flight - 1e-6

    def _fit_stair(self, b, xs, ys):
        """With equal bays a small house gets bays too short for a real stair (e.g. 3.2 m where 4.4 m is needed).
        Then one row (or column) of bays is made long enough for the stair, at the back away from the road
        (at the front for mixed use, where the stair opens onto the street), and the rest is shared equally.
        Keeps every span <= max_span and every other span usable."""
        s = b.rules["structure"]
        spans = lambda v: [v[k + 1] - v[k] for k in range(len(v) - 1)]
        if any(self.stair_fits(b, (xs[i], ys[j], xs[i + 1], ys[j + 1]))
               for i in range(len(xs) - 1) for j in range(len(ys) - 1)):
            return xs, ys
        wall = b.rules["structure"]["wall_thickness"]
        min_other = b.rules["rooms"]["habitable"]["min_width"] + wall + 0.2   # a bedroom still fits across
        main = next(r for r in b.brief.roads if r.main).side
        village = b.brief.style == "village"
        best = None
        for axis in ("y", "x"):
            v, other = (ys, xs) if axis == "y" else (xs, ys)
            need = self.stair_need(b, max(spans(other)))
            sp = spans(v)
            if need > s["max_span"] + 1e-9 or len(sp) < 2:
                continue
            # rear end = away from the main road; a village front bay stays as it is
            rear_last = main in (("bottom",) if axis == "y" else ("left",))
            front_fixed = village and main in (("bottom", "top") if axis == "y" else ("left", "right"))
            fixed = {0 if rear_last else len(sp) - 1} if front_fixed else set()
            free = [k for k in range(len(sp)) if k not in fixed]
            if len(free) < 2:
                continue
            # mixed use: the residents' stair opens onto the street, so its bay goes at the front
            at_rear = b.brief.use_type != "mixed"
            big = free[-1] if rear_last == at_rear else free[0]
            other_len = (sum(sp[k] for k in free) - need) / (len(free) - 1)
            if other_len < min_other:
                continue
            new = [sp[k] if k in fixed else (need if k == big else other_len) for k in range(len(sp))]
            if best is None or other_len > best[0]:
                best = (other_len, axis, new, need)
        if best is None:
            self.say(b, "Note: no bay can be made long enough for a full dog-legged stair on this plot.")
            return xs, ys
        other_len, axis, new, need = best
        v = ys if axis == "y" else xs
        lines = [v[0]]
        for d in new:
            lines.append(lines[-1] + d)
        lines[-1] = v[-1]
        self.say(b, f"Stair bay: equal bays were too short for a dog-legged stair -> one "
                    f"{'row' if axis == 'y' else 'column'} of bays made {need:.2f} m for the stair, "
                    f"the others {other_len:.2f} m.")
        return (xs, lines) if axis == "y" else (lines, ys)

    def check(self, b):
        s = b.rules["structure"]
        g = b.grid
        x0, y0, x1, y1 = b.buildable
        L, B = max(x1 - x0, y1 - y0), min(x1 - x0, y1 - y0)
        if L / B > s["max_plan_aspect"]:
            self.issue(b, "warning", f"Footprint aspect ratio {L / B:.1f} > {s['max_plan_aspect']}: "
                                     "consider a seismic separation joint (NBC 105).")
        # soft storey: shops with open shutters on the ground floor, walls above
        shops = [r for r in b.rooms_on(0) if r.type == "shop"]
        if shops:
            self.issue(b, "warning",
                       f"{len(shops)} shop(s) with open shutters on the ground floor under walled floors = "
                       "soft-storey risk. Keep the rear and side infill walls full height, avoid removing "
                       "walls later, and run a proper NBC 105 analysis (ETABS / OpenSeesPy).")
        # stair core eccentricity -> torsion
        stair = next((r for r in b.rooms if r.type == "stair"), None)
        if stair and stair.cell:
            i, j = stair.cell
            if i in (0, g.nx - 1) and j in (0, g.ny - 1) and g.nx * g.ny > 4:
                self.issue(b, "info", "Stair core sits in a corner bay: if the stair walls are RCC, "
                                      "check torsional irregularity.")
        from ..footprint import reentrant_projections, is_full
        if not is_full(b):
            px, py = reentrant_projections(b)
            lim = b.rules.get("footprint", {}).get("reentrant_limit", 0.15)
            dirs = [f"{d} {v:.0%}" for d, v in (("X", px), ("Y", py)) if v > lim]
            if dirs:
                self.issue(b, "warning", f"L / stepped plan: re-entrant corner irregularity in {' and '.join(dirs)} "
                                         f"(projection > {lim:.0%} of the plan size, NBC 105:2020 cl. 5.5.2.2) - "
                                         "provide a seismic separation joint at the corner or analyse the building "
                                         "as irregular (3D model, torsion and diaphragm checked).")
            else:
                self.say(b, f"L / stepped plan: inside-corner projections X {px:.0%} / Y {py:.0%} <= {lim:.0%} - "
                            "no re-entrant corner irregularity (NBC 105:2020 cl. 5.5.2.2).")
        if b.double_height:
            self.issue(b, "info", f"Double-height room in bay {b.double_height['cell']}: first-floor slab left out "
                                  "there - keep the beams on all four sides at first-floor level (they tie the "
                                  "columns and edge the opening) and check the slab opening in the NBC 105 model.")
        self.say(b, "Frame check done (preliminary, not a substitute for analysis).")
