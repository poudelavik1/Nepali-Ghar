"""AccessAgent: how people move through the plan.

- Stair: entered only at its floor-level end (same end every floor) through an OPENING from the
  lobby / passage / living - no room door ever opens onto the stair flights.
- Doors: every room gets a door on a wall shared with circulation (or its own bedroom for an attached
  toilet). Each door's swing is a reserved zone; a door is only accepted where its swing does not hit
  another door's swing or doorway, does not sweep over the stair, and fits inside the room.
- Passages that nothing uses become a study / store.
"""
from .base import Agent

CIRCULATION = {"lobby", "passage", "living", "dining", "family", "flat_living", "open_terrace", "balcony"}
NO_DOOR = {"passage", "open_terrace", "shop", "light_well", "stair", "lobby", "verandah", "balcony",
           "double_height"}
OPEN_SPACES = {"verandah", "balcony"}
OPEN_OK = {"living", "dining", "family", "flat_living", "study"}   # may use an open archway if no door fits
COL_CLEAR_EXTRA = 0.15  # preserve this much solid wall beyond the column face at door openings
DOOR_W = {"toilet": 0.75, "puja": 0.75, "store": 0.75, "dress": 0.75, "utility": 0.75, "default": 0.9}
ORDER = ["lobby", "passage", "living", "dining", "family", "flat_living", "open_terrace", "balcony"]
FLIGHT_TREADS, TREAD = 8, 0.25           # 3.0 m floor: 18 risers of 167 mm -> 2 flights of 9 risers


def shared_edge(a, b, eps=1e-6):
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    if abs(ax1 - bx0) < eps or abs(bx1 - ax0) < eps:
        x = ax1 if abs(ax1 - bx0) < eps else ax0
        lo, hi = max(ay0, by0), min(ay1, by1)
        if hi - lo > eps:
            return (x, lo), (x, hi)
    if abs(ay1 - by0) < eps or abs(by1 - ay0) < eps:
        y = ay1 if abs(ay1 - by0) < eps else ay0
        lo, hi = max(ax0, bx0), min(ax1, bx1)
        if hi - lo > eps:
            return (lo, y), (hi, y)
    return None


def seg_len(seg):
    (a, b_), (c, d) = seg
    return abs(c - a) + abs(d - b_)


def overlap(a, b, tol=0.02):
    return min(a[2], b[2]) - max(a[0], b[0]) > tol and min(a[3], b[3]) - max(a[1], b[1]) > tol


def inside(a, r, tol=0.02):
    return a[0] >= r[0] - tol and a[1] >= r[1] - tol and a[2] <= r[2] + tol and a[3] <= r[3] + tol


def stair_geometry(b, st):
    """floor-level half, mid-landing half and orientation of a dog-legged stair bay"""
    g = b.grid
    e = getattr(b, "stair_end", 0)
    x0, y0, x1, y1 = st.rect
    vertical = (y1 - y0) >= (x1 - x0)
    floor_side = ("bottom" if e == 0 else "top") if vertical else ("left" if e == 0 else "right")
    return {"vertical": vertical, "floor_side": floor_side,
            "floor_half": g.half_rect(st.cell, e), "mid_half": g.half_rect(st.cell, 1 - e)}


def door_swing(p0, p1, hinge_first, sign):
    """Door in opening p0-p1. hinge at p0 (hinge_first) or p1; leaf swings to +sign side of the wall
    (sign=+1 -> +x for vertical wall / +y for horizontal). Returns geometry + reserved swing box."""
    (px, py), (qx, qy) = p0, p1
    vert = abs(px - qx) < 1e-9
    w = seg_len((p0, p1))
    h = (px, py) if hinge_first else (qx, qy)
    other = (qx, qy) if hinge_first else (px, py)
    if vert:
        leaf = (h[0] + sign * w, h[1])
        box = (min(h[0], leaf[0]), min(py, qy), max(h[0], leaf[0]), max(py, qy))
    else:
        leaf = (h[0], h[1] + sign * w)
        box = (min(px, qx), min(h[1], leaf[1]), max(px, qx), max(h[1], leaf[1]))
    import math
    a1 = math.degrees(math.atan2(leaf[1] - h[1], leaf[0] - h[0])) % 360
    a2 = math.degrees(math.atan2(other[1] - h[1], other[0] - h[0])) % 360
    # arc goes counter-clockwise from start to end; pick the 90 deg sweep
    start, end = (a1, a2) if (a2 - a1) % 360 == 90 else (a2, a1)
    return {"hinge": h, "leaf": leaf, "start": start, "end": end, "box": box}


def clear_zone(p0, p1, depth=0.6):
    """space in front of / behind a doorway that must stay free"""
    (px, py), (qx, qy) = p0, p1
    if abs(px - qx) < 1e-9:
        return (px - depth, min(py, qy), px + depth, max(py, qy))
    return (min(px, qx), py - depth, max(px, qx), py + depth)


class AccessAgent(Agent):
    name = "AccessAgent"

    def run(self, b):
        self._place(b)
        # a passage is "needed" only if some room's door opens onto it (archways alone don't count)
        used = {d["to"] for d in b.doors} | {o["rooms"][1] for o in b.open_edges if o.get("kind") == "stair"}
        conv = 0
        top = b.n_floors - 1
        for r in b.rooms:
            if r.type == "passage" and r.id not in used and not (b.brief.terrace_floor and r.floor == top):
                from ..footprint import outside_pieces, window_ok
                lit = any(window_ok(b, q0, q1, sd) for sd in ("left", "right", "bottom", "top")
                          for q0, q1 in outside_pieces(b, r.rect, sd))
                hab = b.rules["rooms"]["habitable"]
                wall = b.rules["structure"]["wall_thickness"]
                cw, cd = r.rect[2] - r.rect[0] - wall, r.rect[3] - r.rect[1] - wall
                big = cw * cd >= hab["min_area"] and min(cw, cd) >= hab["min_width"]
                shop_next = r.floor == 0 and any(o.type == "shop" and shared_edge(r.rect, o.rect)
                                                 and seg_len(shared_edge(r.rect, o.rect)) >= 1.5
                                                 for o in b.rooms_on(0))
                r.type = "godown" if shop_next else ("study" if (lit and big) else "store")
                conv += 1
        if conv:
            self.say(b, f"{conv} unused passage bay(s) turned into shop godown / study / store rooms.")
            b.issues = [i for i in b.issues if i.agent != self.name]
            self._place(b)

    # -------------------------------------------------------------------------------------
    def _place(self, b):
        b.doors, b.open_edges, b.stair_landing = [], [], {}
        for f in range(b.n_floors):
            rooms = [r for r in b.rooms_on(f) if r.rect]
            byid = {r.id: r for r in rooms}
            reserved = []        # boxes that door leaves may not sweep into

            # 1. stair: opening at the floor-level end + keep the flights clear
            st = next((r for r in rooms if r.type == "stair"), None)
            if st:
                geo = stair_geometry(b, st)
                reserved.append(geo["mid_half"])           # flights + mid landing: no door swings here
                best = None
                for o in rooms:
                    if o.type not in CIRCULATION or o is st:
                        continue
                    seg = shared_edge(geo["floor_half"], o.rect)
                    if seg and seg_len(seg) >= 0.9:
                        on_end = self._on_side(seg, geo["floor_half"], geo["floor_side"])
                        key = (on_end, seg_len(seg))
                        if best is None or key > best[0]:
                            best = (key, seg, o, on_end)
                entr = f == 0 and b.entrance and b.entrance.get("room") == st.id
                if best:
                    b.open_edges.append({"floor": f, "seg": best[1], "rooms": (st.id, best[2].id), "kind": "stair"})
                # landing inside the stair bay unless the lobby itself is the landing (opening on the end wall)
                b.stair_landing[f] = 0.0 if (best and best[3] and not entr) else 1.0
                if not best and not entr:
                    self.issue(b, "error", f"Stair on {b.floor_name(f)} cannot be entered at its floor-level end.",
                               fix_hint="access:stair")
                if best:
                    reserved.append(clear_zone(*best[1], depth=0.9))

            # 2. main entrance swing first
            if f == 0 and b.entrance:
                er = byid[b.entrance["room"]]
                sw = self._choose_swing(b.entrance["p0"], b.entrance["p1"], er, None, reserved, prefer_owner=True,
                                        fixed=True)
                if sw:
                    b.entrance.update(sw)
                    reserved += [sw["box"], clear_zone(b.entrance["p0"], b.entrance["p1"])]
                ver = next((o for o in rooms if o.type == "verandah"), None)
                if ver:
                    b.entrance["to"] = ver.id
            # 2b. village kitchen: back door to the yard
            if b.brief.style == "village":
                for k in [r for r in rooms if r.type == "kitchen"]:
                    bd = self._back_door(b, k, reserved)
                    if bd:
                        b.doors.append(bd)
                        reserved += [bd["box"], clear_zone(bd["p0"], bd["p1"])]

            # 3. room doors: biggest rooms first, toilets last (they have the least choice)
            order = sorted([r for r in rooms if r.type not in NO_DOOR],
                           key=lambda r: (r.type == "toilet", r.attach_to is not None))
            for r in order:
                if r.type == "kitchen" and b.brief.kitchen_style == "open":
                    din = next((o for o in rooms if o.type in ("dining", "flat_living")
                                and shared_edge(r.rect, o.rect)), None)
                    if din:
                        b.open_edges.append({"floor": f, "seg": shared_edge(r.rect, din.rect),
                                             "rooms": (r.id, din.id), "kind": "kitchen"})
                        continue
                cands = []
                if r.type == "godown":
                    cands += [o for o in rooms if o.type == "shop"]
                if r.attach_to and r.attach_to in byid:
                    cands.append(byid[r.attach_to])
                cands += sorted([o for o in rooms if o is not r and o.type in CIRCULATION],
                                key=lambda o: ORDER.index(o.type))
                if f == 0 and r.type in ("toilet", "store", "godown"):
                    cands += [o for o in rooms if o.type == "shop"]
                w = DOOR_W.get(r.type, DOOR_W["default"])
                placed = None
                for o in cands:
                    seg = shared_edge(r.rect, o.rect)
                    if not seg or seg_len(seg) < w + 0.3:
                        continue
                    placed = self._try_positions(b, r, o, seg, w, reserved)
                    if placed:
                        break
                if placed:
                    b.doors.append(placed)
                    reserved += [placed["box"], clear_zone(placed["p0"], placed["p1"])]
                elif r.type in OPEN_OK and self._archway(b, r, cands, reserved, f):
                    pass
                elif r.type in ("living", "dining", "family", "flat_living"):
                    pass       # open living space: reached through archways; reachability is checked below
                else:
                    self.issue(b, "error", f"{r.id} ({b.floor_name(f)}): no door position whose swing is clear "
                                           "of other doors and the stair.", fix_hint=f"access:{r.id}")
            self._connect(b, f, rooms, reserved)
        n_st = len([o for o in b.open_edges if o.get("kind") == "stair"])
        self.say(b, f"{len(b.doors)} doors placed with clash-free swings; stair entered at its floor-level "
                    f"end on {n_st} floor(s) through an opening (no door onto the flights).")

    def _back_door(self, b, k, reserved):
        """2'-6" door from the kitchen to the back yard, on the rear outside wall"""
        main = next(r for r in b.brief.roads if r.main).side
        rear = {"bottom": "top", "top": "bottom", "left": "right", "right": "left"}[main]
        if rear not in _edge_sides(b, k):
            return None
        x0, y0, x1, y1 = k.rect
        seg = {"bottom": ((x0, y0), (x1, y0)), "top": ((x0, y1), (x1, y1)),
               "left": ((x0, y0), (x0, y1)), "right": ((x1, y0), (x1, y1))}[rear]

        class Yard:   # a virtual room outside the wall, so the swing logic can be reused
            id = "yard"
            rect = {"bottom": (x0, y0 - 3, x1, y0), "top": (x0, y1, x1, y1 + 3),
                    "left": (x0 - 3, y0, x0, y1), "right": (x1, y0, x1 + 3, y1)}[rear]
        d = self._try_positions(b, k, Yard, seg, 0.76, reserved)
        if d:
            d["to"] = "yard"
            d["kind"] = "back"
        return d

    def _connect(self, b, f, rooms, reserved):
        """Every room must be reachable from the entrance (ground floor) or the stair (upper floors).
        Walkable spaces next to each other get an archway where the route needs one."""
        walk_types = {"lobby", "passage", "living", "dining", "family", "flat_living", "open_terrace", "study",
                      "verandah", "balcony"}
        byid = {r.id: r for r in rooms}
        st = next((r for r in rooms if r.type == "stair"), None)
        walk_rect = {r.id: r.rect for r in rooms if r.type in walk_types or (f == 0 and r.type == "shop")}
        if st:
            walk_rect[st.id] = stair_geometry(b, st)["floor_half"]
        edges = {r.id: set() for r in rooms}
        edges["yard"] = set()

        def link(a, c):
            edges[a].add(c)
            edges[c].add(a)
        for d in b.doors:
            if d["floor"] == f:
                link(d["room"], d["to"])
        for o in b.open_edges:
            if o["floor"] == f:
                link(*o["rooms"])
        if f == 0:
            starts = {r.id for r in rooms if r.type in ("shop", "verandah")} | \
                     ({b.entrance["room"]} if b.entrance else set())
        else:
            starts = {st.id} if st else set()

        def reach():
            seen, todo = set(starts), list(starts)
            while todo:
                x = todo.pop()
                for y in edges[x]:
                    if y not in seen:
                        seen.add(y)
                        todo.append(y)
            return seen
        seen = reach()
        added = True
        while added:
            added = False
            for rid in [r.id for r in rooms if r.id not in seen and r.id in walk_rect]:
                for q in sorted(seen & set(walk_rect)):
                    seg = shared_edge(walk_rect[rid], walk_rect[q])
                    if not seg or seg_len(seg) < 1.0:
                        continue
                    (sx0, sy0), (sx1, sy1) = seg
                    vert = abs(sx0 - sx1) < 1e-9
                    lo, hi = (sy0, sy1) if vert else (sx0, sx1)
                    wdt = min(1.2, hi - lo - 0.2)
                    a = (lo + hi) / 2 - wdt / 2
                    p0, p1 = ((sx0, a), (sx0, a + wdt)) if vert else ((a, sy0), (a + wdt, sy0))
                    kind = "stair" if st and st.id in (rid, q) else "arch"
                    b.open_edges.append({"floor": f, "seg": (p0, p1), "rooms": (q, rid), "kind": kind})
                    link(q, rid)
                    seen = reach()
                    added = True
                    break
                if added:
                    break
        lost = [r.id for r in rooms if r.id not in seen and r.type not in ("open_terrace", "double_height")]
        for rid in lost:
            self.issue(b, "error", f"{rid} ({b.floor_name(f)}) cannot be reached from the "
                                   f"{'entrance' if f == 0 else 'stair'}.", fix_hint=f"access:{rid}")

    def _archway(self, b, r, cands, reserved, f):
        """open 1.2 m archway (no leaf, no swing) between living-type spaces"""
        col_clear = b.rules["structure"]["column_size"] / 2 + COL_CLEAR_EXTRA
        for o in cands:
            seg = shared_edge(r.rect, o.rect)
            if not seg or seg_len(seg) < 1.2 + 2 * col_clear:
                continue
            (sx0, sy0), (sx1, sy1) = seg
            vert = abs(sx0 - sx1) < 1e-9
            lo, hi = (sy0, sy1) if vert else (sx0, sx1)
            a = (lo + hi) / 2 - 0.6
            p0, p1 = ((sx0, a), (sx0, a + 1.2)) if vert else ((a, sy0), (a + 1.2, sy0))
            b.open_edges.append({"floor": f, "seg": (p0, p1), "rooms": (r.id, o.id), "kind": "arch"})
            reserved.append(clear_zone(p0, p1))
            return True
        return False

    @staticmethod
    def _on_side(seg, rect, side, e=1e-6):
        (px, py), (qx, qy) = seg
        x0, y0, x1, y1 = rect
        return {"left": abs(px - x0) < e and abs(qx - x0) < e, "right": abs(px - x1) < e and abs(qx - x1) < e,
                "bottom": abs(py - y0) < e and abs(qy - y0) < e, "top": abs(py - y1) < e and abs(qy - y1) < e}[side]

    def _try_positions(self, b, r, o, seg, w, reserved):
        col_clear = b.rules["structure"]["column_size"] / 2 + COL_CLEAR_EXTRA
        (sx0, sy0), (sx1, sy1) = seg
        vert = abs(sx0 - sx1) < 1e-9
        lo, hi = (sy0, sy1) if vert else (sx0, sx1)
        L = hi - lo
        starts = [lo + col_clear, hi - col_clear - w, lo + (L - w) / 2]
        for a in starts:
            if a < lo + col_clear - 1e-9 or a + w > hi - col_clear + 1e-9:
                continue
            p0 = (sx0, a) if vert else (a, sy0)
            p1 = (sx0, a + w) if vert else (a + w, sy0)
            if any(overlap(clear_zone(p0, p1, 0.05), z) for z in reserved):
                continue
            sw = self._choose_swing(p0, p1, r, o, reserved, prefer_owner=True)
            if sw:
                return {"floor": r.floor, "room": r.id, "to": o.id, "p0": p0, "p1": p1, **sw}
        return None

    def _choose_swing(self, p0, p1, owner, other, reserved, prefer_owner=True, fixed=False):
        """try swinging into the owner room first, then into the other room; both hinge ends"""
        sides = []
        for room in ([owner, other] if prefer_owner else [other, owner]):
            if room is None:
                continue
            cx, cy = (room.rect[0] + room.rect[2]) / 2, (room.rect[1] + room.rect[3]) / 2
            vert = abs(p0[0] - p1[0]) < 1e-9
            sign = (1 if cx > p0[0] else -1) if vert else (1 if cy > p0[1] else -1)
            sides.append((room, sign))
        for room, sign in sides:
            for hinge_first in (True, False):
                sw = door_swing(p0, p1, hinge_first, sign)
                if not inside(sw["box"], room.rect):
                    continue
                if any(overlap(sw["box"], z) for z in reserved):
                    continue
                return {**sw, "into": room.id}
        return None


def _edge_sides(b, r, e=1e-6):
    """sides of a room that are (partly) outside walls - any house shape"""
    from ..footprint import rect_outside_sides
    return rect_outside_sides(b, r.rect)
