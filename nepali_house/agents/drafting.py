"""DraftingAgent: turns the building model into a DXF drawing set (metres). Opens in AutoCAD / LibreCAD."""
import math

import ezdxf
from ezdxf.enums import TextEntityAlignment

from .base import Agent
from ..units import ft_in

NICE = {"living": "LIVING ROOM", "flat_living": "LIVING CUM DINING", "dining": "DINING", "kitchen": "KITCHEN",
        "master_bed": "MASTER BED", "bed": "BED ROOM", "guest_bed": "GUEST BED", "family": "FAMILY ROOM",
        "toilet": "TOILET", "puja": "PUJA", "store": "STORE", "shop": "SHOP", "parking": "PARKING",
        "stair": "STAIR", "godown": "SHOP GODOWN", "study": "STUDY / MULTIPURPOSE", "lobby": "LOBBY", "passage": "PASSAGE", "open_terrace": "OPEN TERRACE", "verandah": "VERANDAH", "balcony": "OPEN BALCONY",
        "dress": "DRESS / W.I.C.", "utility": "UTILITY / LAUNDRY", "double_height": "DOUBLE HEIGHT"}
LAYERS = {"PLOT": 7, "SETBACK": 3, "ROAD": 8, "GRID": 8, "COLUMN": 1, "WALL": 7, "DOOR": 4, "WINDOW": 5,
          "FURNITURE": 6, "CEILING": 30, "TEXT": 7, "DIM": 2, "STAIR": 7, "TITLE": 7, "GARDEN": 3,
          "PARKING": 4}
HT = 0.10   # half wall thickness (230 mm wall => 0.115, draw 0.115)
OPEN = {"verandah", "balcony"}


def subtract(lo, hi, cuts):
    """[lo,hi] minus list of (a,b) intervals -> list of intervals"""
    segs = [(lo, hi)]
    for a, b_ in cuts:
        a, b_ = min(a, b_), max(a, b_)
        nxt = []
        for s0, s1 in segs:
            if b_ <= s0 or a >= s1:
                nxt.append((s0, s1))
                continue
            if a > s0: nxt.append((s0, a))
            if b_ < s1: nxt.append((b_, s1))
        segs = nxt
    return [s for s in segs if s[1] - s[0] > 1e-4]


class DraftingAgent(Agent):
    name = "DraftingAgent"

    def run(self, b, path):
        self.ht = b.rules["structure"]["wall_thickness"] / 2
        self.hi = b.rules["structure"].get("internal_wall_thickness", 2 * self.ht) / 2
        self._make_schedule(b)
        # R2000 (AC1015) opens in every AutoCAD from 2000 on, LibreCAD and BricsCAD.
        # R2010 was rejected by AutoCAD 2007 ("Invalid or incomplete DXF input").
        doc = ezdxf.new("R2000", setup=True)
        doc.header["$INSUNITS"] = 6   # metres
        doc.header["$LTSCALE"] = 1.0
        doc.header["$PSLTSCALE"] = 0
        for n, c in LAYERS.items():
            doc.layers.add(n, color=c)
        doc.layers.get("SETBACK").dxf.linetype = "DASHED"
        doc.layers.get("GRID").dxf.linetype = "CENTER"
        doc.layers.get("CEILING").dxf.linetype = "DASHED"
        msp = doc.modelspace()
        br = b.brief
        from ..footprint import house_polygon, cells as built_cells
        self._hp = house_polygon(b)          # house outline (any shape) for wall corners, parapet, site plan
        self._built = built_cells(b)
        gap = 8.0
        pitch = br.plot_width + gap
        for f in range(b.n_floors):
            self.draw_floor(b, msp, f, dx=f * pitch)
        self.title_block(b, msp, 0, -9.0, b.n_floors * pitch - gap)
        if b.survey:
            pts = b.survey["pts"]
            sw = max(p[0] for p in pts) - min(p[0] for p in pts)
            self.site_plan(b, msp, -(sw + 16.0), 0.0)
        self.schedule_table(msp, b.n_floors * pitch + 1.0, br.plot_depth)
        doc.saveas(path)
        self.say(b, f"DXF written: {path}")
        return doc

    # ------------------------------------------------------------------------------------------
    def T(self, msp, s, x, y, h=0.22, layer="TEXT", align=TextEntityAlignment.MIDDLE_CENTER, rot=0):
        t = msp.add_text(s, height=h, dxfattribs={"layer": layer, "rotation": rot})
        t.set_placement((x, y), align=align)

    def L(self, msp, p, q, layer="WALL"):
        msp.add_line(p, q, dxfattribs={"layer": layer})

    def draw_floor(self, b, msp, f, dx):
        br, g = b.brief, b.grid
        if f == 0:
            self._outdoor(b, msp, dx)
        W, D = br.plot_width, br.plot_depth
        top_floor = br.terrace_floor and f == b.n_floors - 1
        off = lambda p: (p[0] + dx, p[1])

        # plot, setback, roads
        x0, y0, x1, y1 = b.buildable
        if b.plot_poly:
            self._polygon_site(b, msp, dx)
        else:
            msp.add_lwpolyline([off(p) for p in [(0, 0), (W, 0), (W, D), (0, D)]], close=True,
                               dxfattribs={"layer": "PLOT", "const_width": 0.03})
            x0, y0, x1, y1 = b.buildable
            msp.add_lwpolyline([off(p) for p in [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]], close=True,
                               dxfattribs={"layer": "SETBACK"})
            for side in ("bottom", "top", "left", "right"):
                k = b.side_kind.get(side, "")
                road = next((r for r in br.roads if r.side == side), None)
                sb = b.setbacks[side]
                label = f"{'ROAD' if road else k.upper()} SIDE ({b.side_facing[side]}) - SETBACK {sb:.2f} m"
                if road:
                    rw = road.width
                    pts = {"bottom": [(0, -rw), (W, -rw), (W, 0), (0, 0)], "top": [(0, D), (W, D), (W, D + rw), (0, D + rw)],
                           "left": [(-rw, 0), (0, 0), (0, D), (-rw, D)], "right": [(W, 0), (W + rw, 0), (W + rw, D), (W, D)]}[side]
                    msp.add_lwpolyline([off(p) for p in pts], close=True, dxfattribs={"layer": "ROAD"})
                    cx = sum(p[0] for p in pts) / 4
                    cy = sum(p[1] for p in pts) / 4
                    self.T(msp, f"{rw:.1f} m WIDE ROAD", cx + dx, cy, 0.3, "ROAD",
                           rot=90 if side in ("left", "right") else 0)
                if not road and k:
                    lx, ly, rot = {"bottom": (W / 2, sb / 2, 0), "top": (W / 2, D - sb / 2, 0),
                                   "left": (sb / 2, D / 2, 90), "right": (W - sb / 2, D / 2, 90)}[side]
                    nb = next((n for n in br.neighbours if n.side == side), None)
                    txt = "NEIGHBOUR" + (f" ({nb.note})" if nb and nb.note else "") + \
                          (" - BLANK WALL" if side not in b.window_sides else "")
                    self.T(msp, txt, lx + dx, ly, 0.16, "SETBACK", rot=rot)
                else:
                    lx, ly, rot = {"bottom": (W / 2, sb / 2, 0), "top": (W / 2, D - sb / 2, 0),
                                   "left": (sb / 2, D / 2, 90), "right": (W - sb / 2, D / 2, 90)}[side]
                    self.T(msp, label, lx + dx, ly, 0.16, "SETBACK", rot=rot)


        # grid / centre lines: dash-dot, extended past the building, bubbles at both ends
        ext, rb = 2.9, 0.35
        cl = {"layer": "GRID", "linetype": "CENTER", "ltscale": 0.12, "color": 1}
        for k, x in enumerate(g.xs):
            msp.add_line(off((x, y0 - ext)), off((x, y1 + ext)), dxfattribs=cl)
            for yy in (y1 + ext + rb,):
                msp.add_circle(off((x, yy)), rb, dxfattribs={"layer": "GRID"})
                self.T(msp, chr(65 + k), x + dx, yy, 0.28, "GRID")
        for k, y in enumerate(g.ys):
            msp.add_line(off((x0 - ext, y)), off((x1 + ext, y)), dxfattribs=cl)
            for xx in (x0 - ext - rb,):
                msp.add_circle(off((xx, y)), rb, dxfattribs={"layer": "GRID"})
                self.T(msp, str(k + 1), xx + dx, y, 0.28, "GRID")

        rooms = [r for r in b.rooms_on(f) if r.rect]
        doors = [d for d in getattr(b, "doors", []) if d["floor"] == f]
        wins = [w for w in b.windows if w["floor"] == f]
        opens = [o for o in getattr(b, "open_edges", []) if o["floor"] == f]
        ent = b.entrance if f == 0 else None

        # openings per room edge: (room_id, axis, coord) -> list of intervals
        def cuts_for(r, axis, c):
            out = []
            for d in doors:
                if d["room"] == r.id or d["to"] == r.id:
                    out += self._match(d["p0"], d["p1"], axis, c)
            for w in wins:
                if w["room"] == r.id:
                    out += self._match(w["p0"], w["p1"], axis, c)
            for o in opens:
                if r.id in o["rooms"]:
                    out += self._match(*o["seg"], axis, c)
            if ent and ent["room"] == r.id:
                out += self._match(ent["p0"], ent["p1"], axis, c)
            if r.type == "shop":   # whole road side is shutter
                for rd in br.roads:
                    seg = self._room_side_seg(r, rd.side)
                    if seg:
                        out += self._match(seg[0], seg[1], axis, c)
            return out

        ht = self.ht
        if not top_floor:
            # outer wall face around the whole footprint, cut at openings on the perimeter
            for r in rooms:
                if r.type in OPEN:
                    continue
                for side in ("bottom", "top", "left", "right"):
                    for seg in self._perimeter_pieces(b, r, side):
                        self._wall_line(msp, r, seg, side, +ht, cuts_for, dx, extend=True, b=b)
        for r in rooms:
            if r.type == "open_terrace":
                continue
            for side in ("bottom", "top", "left", "right"):
                seg = self._room_side_seg(r, side)
                on_perim = bool(self._perimeter_pieces(b, r, side))
                if r.type in OPEN and on_perim:
                    continue                       # verandah / balcony: open on the outside
                h = ht if on_perim else self.hi    # 9" outer wall, 5" partition in village style
                self._wall_line(msp, r, seg, side, -h, cuts_for, dx)
                if top_floor:      # enclosed rooms on terrace: both faces
                    self._wall_line(msp, r, seg, side, +h, cuts_for, dx)
        for r in rooms:
            if r.type == "verandah":
                self._steps(b, msp, r, dx)
            elif r.type == "balcony":
                self._railing(b, msp, r, dx)
        if top_floor:  # parapet along the house outline (any shape)
            for d_ in (0, 0.115):
                ring = self._hp.buffer(-d_, join_style=2) if d_ else self._hp
                for poly in (ring.geoms if hasattr(ring, "geoms") else [ring]):
                    msp.add_lwpolyline([off(p) for p in list(poly.exterior.coords)[:-1]], close=True,
                                       dxfattribs={"layer": "WALL"})

        # light wells
        for c in b.light_wells:
            lx0, ly0, lx1, ly1 = g.cell_rect(c)
            msp.add_lwpolyline([off(p) for p in [(lx0 + ht, ly0 + ht), (lx1 - ht, ly0 + ht), (lx1 - ht, ly1 - ht),
                                                 (lx0 + ht, ly1 - ht)]], close=True, dxfattribs={"layer": "WALL"})
            self.L(msp, off((lx0 + ht, ly0 + ht)), off((lx1 - ht, ly1 - ht)), "WINDOW")
            self.L(msp, off((lx0 + ht, ly1 - ht)), off((lx1 - ht, ly0 + ht)), "WINDOW")
            self.T(msp, "LIGHT WELL" if not top_floor else "SKYLIGHT", (lx0 + lx1) / 2 + dx, (ly0 + ly1) / 2, 0.22)

        # columns
        cs = b.rules["structure"]["column_size"] / 2
        for ii, x in enumerate(g.xs):
            for jj, y in enumerate(g.ys):
                if not any((ii + a_, jj + c_) in self._built for a_ in (-1, 0) for c_ in (-1, 0)):
                    continue                       # no built bay at this grid node (L / stepped house)
                if top_floor and not self._column_needed_on_terrace(b, x, y, rooms):
                    continue
                pts = [off(p) for p in [(x - cs, y - cs), (x + cs, y - cs), (x + cs, y + cs), (x - cs, y + cs)]]
                h = msp.add_hatch(color=1, dxfattribs={"layer": "COLUMN"})
                h.paths.add_polyline_path(pts, is_closed=True)
                msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "COLUMN"})

        # windows (3 lines), doors (leaf + arc), open kitchen edge (beam line), entrance
        for w in wins:
            self._window(msp, w, dx)
        for d in doors:
            self._door(b, msp, d, dx)
        for o in opens:
            p, q = o["seg"]
            msp.add_line(off(p), off(q), dxfattribs={"layer": "CEILING"})
        if ent:
            self._door(b, msp, ent, dx)
            mx, my = (ent["p0"][0] + ent["p1"][0]) / 2, (ent["p0"][1] + ent["p1"][1]) / 2
            nvec = {"bottom": (0, -1), "top": (0, 1), "left": (-1, 0), "right": (1, 0)}[ent["side"]]
            self.T(msp, "MAIN ENTRANCE", mx + nvec[0] * 1.6 + dx, my + nvec[1] * 1.6, 0.2, "DOOR",
                   rot=90 if nvec[0] else 0)

        # room contents and labels
        for r in rooms:
            self._contents(b, msp, r, dx, top_floor)

        # floor title + north arrow
        self.T(msp, b.floor_name(f) + " PLAN", W / 2 + dx, -2.2 if not any(rd.side == "bottom" for rd in br.roads)
               else -max(rd.width for rd in br.roads if rd.side == "bottom") - 1.2, 0.45)
        # State the measured room footprint alongside each plan title.
        from shapely.geometry import box as room_box
        from shapely.ops import unary_union
        enclosed = [room_box(*r.rect) for r in rooms if r.type not in
                    ("open_terrace", "balcony", "verandah", "double_height", "light_well", "parking")]
        area = unary_union(enclosed).area if enclosed else 0
        title_y = -2.2 if not any(rd.side == "bottom" for rd in br.roads) else -max(
            rd.width for rd in br.roads if rd.side == "bottom") - 1.2
        self.T(msp, f"Enclosed room footprint (centreline): {area:.1f} m2 / {area*10.7639:.1f} sq ft",
               W/2+dx, title_y-0.55, 0.22)
        self._grid_chains(msp, b, dx)
        if f == 0:
            self._north(msp, W + 2.5 + dx - 1.0, D + 2.0, b.brief.north_deg)
            self._dims(msp, b, dx)

    # ---- geometry helpers -------------------------------------------------------------------
    @staticmethod
    def _match(p0, p1, axis, c, eps=1e-6):
        """interval of opening p0-p1 if it lies on the line axis=c ('x' = vertical line x=c)."""
        if axis == "x" and abs(p0[0] - c) < eps and abs(p1[0] - c) < eps:
            return [(p0[1], p1[1])]
        if axis == "y" and abs(p0[1] - c) < eps and abs(p1[1] - c) < eps:
            return [(p0[0], p1[0])]
        return []

    @staticmethod
    def _room_side_seg(r, side):
        x0, y0, x1, y1 = r.rect
        return {"bottom": ((x0, y0), (x1, y0)), "top": ((x0, y1), (x1, y1)),
                "left": ((x0, y0), (x0, y1)), "right": ((x1, y0), (x1, y1))}[side]

    def _perimeter_pieces(self, b, r, side):
        """pieces of the room's side that are outside wall (any house shape)"""
        from ..footprint import outside_pieces
        return outside_pieces(b, r.rect, side)

    def _end_adjust(self, pt, tangent, outward):
        """outer wall face at the end of a piece: +1 run on (outside corner), -1 stop short (inside corner of an
        L), 0 the wall carries straight on (next room)"""
        from shapely.geometry import Point
        e = 0.05
        bo = Point(pt[0] + tangent[0] * e + outward[0] * e, pt[1] + tangent[1] * e + outward[1] * e)
        bi = Point(pt[0] + tangent[0] * e - outward[0] * e, pt[1] + tangent[1] * e - outward[1] * e)
        if self._hp.contains(bo):
            return -1
        if not self._hp.contains(bi):
            return 1
        return 0

    def _wall_line(self, msp, r, seg, side, offset, cuts_for, dx, extend=False, b=None):
        """Draw one face of the wall on a room edge. offset<0 = inside face, >0 = outside face."""
        (px, py), (qx, qy) = seg
        out = {"bottom": (0, -1), "top": (0, 1), "left": (-1, 0), "right": (1, 0)}[side]
        if py == qy:   # horizontal
            lo, hi = min(px, qx), max(px, qx)
            ins = abs(offset)
            if offset < 0:
                lo, hi = lo + ins, hi - ins
            elif extend:
                lo -= ins * self._end_adjust((lo, py), (-1, 0), out)
                hi += ins * self._end_adjust((hi, py), (1, 0), out)
            cuts = cuts_for(r, "y", py)
            y = py + out[1] * offset
            for a, c in subtract(lo, hi, cuts):
                self.L(msp, (a + dx, y), (c + dx, y))
            for a, c in cuts:   # jambs
                for xx in (a, c):
                    if lo - 1e-6 <= xx <= hi + 1e-6:
                        self.L(msp, (xx + dx, py - ins), (xx + dx, py + ins))
        else:
            lo, hi = min(py, qy), max(py, qy)
            ins = abs(offset)
            if offset < 0:
                lo, hi = lo + ins, hi - ins
            elif extend:
                lo -= ins * self._end_adjust((px, lo), (0, -1), out)
                hi += ins * self._end_adjust((px, hi), (0, 1), out)
            cuts = cuts_for(r, "x", px)
            x = px + out[0] * offset
            for a, c in subtract(lo, hi, cuts):
                self.L(msp, (x + dx, a), (x + dx, c))
            for a, c in cuts:
                for yy in (a, c):
                    if lo - 1e-6 <= yy <= hi + 1e-6:
                        self.L(msp, (px - ins + dx, yy), (px + ins + dx, yy))

    def _column_needed_on_terrace(self, b, x, y, rooms):
        for r in rooms:
            if r.type in ("open_terrace",):
                continue
            x0, y0, x1, y1 = r.rect
            if x0 - 1e-6 <= x <= x1 + 1e-6 and y0 - 1e-6 <= y <= y1 + 1e-6:
                return True
        return False

    def _window(self, msp, w, dx):
        (px, py), (qx, qy) = w["p0"], w["p1"]
        for o in (-self.ht, 0, self.ht):
            if px == qx:
                self.L(msp, (px + o + dx, py), (qx + o + dx, qy), "WINDOW")
            else:
                self.L(msp, (px + dx, py + o), (qx + dx, qy + o), "WINDOW")
        tag = self.tag.get(id(w), "W")
        mx, my = (px + qx) / 2, (py + qy) / 2
        nv = {"bottom": (0, -1), "top": (0, 1), "left": (-1, 0), "right": (1, 0)}[w["side"]]
        if w["dir"] in ("light well", "verandah", "balcony", "double height"):
            nv = (-nv[0], -nv[1])          # tag inside the room
        self._tag(msp, tag, mx + nv[0] * 0.55 + dx, my + nv[1] * 0.55, "WINDOW")

    def _door(self, b, msp, d, dx):
        """Leaf + 90 deg swing, as chosen by AccessAgent (clash-free)."""
        if "hinge" not in d:
            return
        h, leaf = d["hinge"], d["leaf"]
        w = ((leaf[0] - h[0]) ** 2 + (leaf[1] - h[1]) ** 2) ** 0.5
        self.L(msp, (h[0] + dx, h[1]), (leaf[0] + dx, leaf[1]), "DOOR")
        msp.add_arc((h[0] + dx, h[1]), w, d["start"], d["end"], dxfattribs={"layer": "DOOR"})
        t = self.tag.get(id(d))
        if t:   # tag just beyond the swing, on the leaf side
            bx0, by0, bx1, by1 = d["box"]
            cx, cy = (bx0 + bx1) / 2, (by0 + by1) / 2
            self._tag(msp, t, cx + (cx - h[0]) * 0.9 + dx, cy + (cy - h[1]) * 0.9, "DOOR")

    def _contents(self, b, msp, r, dx, top_floor):
        x0, y0, x1, y1 = r.rect
        ht = self.ht
        cx0, cy0, cx1, cy1 = x0 + ht, y0 + ht, x1 - ht, y1 - ht
        cw, cd = cx1 - cx0, cy1 - cy0
        mx, my = (x0 + x1) / 2 + dx, (y0 + y1) / 2
        F = "FURNITURE"
        furniture_boxes = []
        rect = lambda a, b_, c, d, layer=F: msp.add_lwpolyline(
            [(a + dx, b_), (c + dx, b_), (c + dx, d), (a + dx, d)], close=True, dxfattribs={"layer": layer})

        if r.type == "stair":
            self._stair(msp, b, r, dx, up=not top_floor)
        elif r.type == "kitchen":
            self._kitchen(b, msp, r, dx)
        elif r.type in ("master_bed", "bed", "guest_bed"):
            self._bed(b, msp, r, dx, (cx0, cy0, cx1, cy1))
        elif r.type == "toilet":
            self._toilet(b, msp, r, dx, (cx0, cy0, cx1, cy1))
        elif r.type in ("living", "family", "flat_living", "dining"):
            furniture_boxes = self._seating(b, msp, r, dx, (cx0, cy0, cx1, cy1))
        elif r.type == "shop":
            pass
        elif r.type == "double_height":
            # open to below: diagonals + railing set in from the edges, no floor
            for p_, q_ in (((cx0, cy0), (cx1, cy1)), ((cx0, cy1), (cx1, cy0))):
                msp.add_line((p_[0] + dx, p_[1]), (q_[0] + dx, q_[1]), dxfattribs={"layer": "WINDOW",
                                                                                   "linetype": "DASHED"})
            rect(cx0 + 0.1, cy0 + 0.1, cx1 - 0.1, cy1 - 0.1, "WINDOW")
            self.T(msp, "OPEN TO BELOW", mx, my - 0.55, 0.14)
            self.T(msp, "RAILING 1.0 m HIGH", mx, my - 0.8, 0.11)
        elif r.type == "dress":
            # wardrobes (600 mm deep) along both long walls when the room is wide enough, else one
            deep = 0.6
            if cw >= cd:
                rect(cx0, cy0, cx1, cy0 + deep)
                if cd >= 2 * deep + 0.9:
                    rect(cx0, cy1 - deep, cx1, cy1)
            else:
                rect(cx0, cy0, cx0 + deep, cy1)
                if cw >= 2 * deep + 0.9:
                    rect(cx1 - deep, cy0, cx1, cy1)
        elif r.type == "utility":
            # washing machine + deep sink against the wall
            rect(cx0, cy0, min(cx0 + 0.6, cx1), min(cy0 + 0.6, cy1))
            msp.add_circle((cx0 + 0.3 + dx, cy0 + 0.3), 0.22, dxfattribs={"layer": F})
            if cw >= 1.4:
                rect(cx0 + 0.7, cy0, min(cx0 + 1.3, cx1), min(cy0 + 0.5, cy1))
        # false ceiling outline (cove) in living areas & bedrooms
        if b.brief.ceiling != "none" and r.type in b.costs.get("ceiling_rooms", []) and cw > 1.6 and cd > 1.6:
            rect(cx0 + 0.45, cy0 + 0.45, cx1 - 0.45, cy1 - 0.45, "CEILING")

        if r.type in ("passage",) and min(cw, cd) < 1.0:
            return
        name = NICE.get(r.type, r.type.upper())
        if r.type == "kitchen" and b.brief.kitchen_style == "open":
            name = "MODULAR KITCHEN"
        if r.type == "living" and r.floor == 0 and b.double_height and r.cell == b.double_height.get("cell"):
            name = "LIVING (DOUBLE HEIGHT)"
        sz = f"{ft_in(x1 - x0)} x {ft_in(y1 - y0)}"
        ty = my - 0.35 if r.type in ("master_bed", "bed", "guest_bed") else my
        if furniture_boxes:
            # Keep the room label clear of the furniture footprint.
            candidates=[(mx,my),(mx,cy1-0.4),(mx,cy0+0.4),(mx,cy1-0.7),
                        (cx0+dx+0.6,my),(cx1+dx-0.6,my)]
            half=max(0.5,len(NICE.get(r.type,r.type))*0.055)
            for lx,ly in candidates:
                label_box=(lx-dx-half,ly-0.25,lx-dx+half,ly+0.4)
                if (label_box[0]>=cx0 and label_box[2]<=cx1 and label_box[1]>=cy0
                    and label_box[3]<=cy1 and self._free(label_box,furniture_boxes)):
                    mx,ty=lx,ly
                    break
        if r.type == "stair":
            from .access import stair_geometry
            mh = stair_geometry(b, r)["mid_half"]
            mx, ty = (mh[0] + mh[2]) / 2 + dx, (mh[1] + mh[3]) / 2
        self.T(msp, name, mx, ty + 0.2, 0.2)
        if r.type not in ("passage", "open_terrace"):
            self.T(msp, sz, mx, ty - 0.1, 0.15)
        extra = []
        if b.brief.vastu_mode != "ignore" and r.zone and r.type not in ("passage", "open_terrace", "shop", "lobby"):
            extra.append(f"[{r.zone}]")
        if b.brief.ceiling != "none" and r.type in b.costs.get("ceiling_rooms", []):
            extra.append(f"{b.brief.ceiling.upper()} F.C.")
        elif b.brief.ceiling != "none" and r.type == "toilet":
            extra.append("PVC F.C.")
        if extra:
            self.T(msp, " ".join(extra), mx, ty - 0.35, 0.13)

    # ---- open land: parking + mini garden (OutdoorAgent) -----------------------------------
    def _outdoor(self, b, msp, dx):
        od = getattr(b, "outdoor", {}) or {}
        box_ = lambda r, layer: msp.add_lwpolyline([(r[0] + dx, r[1]), (r[2] + dx, r[1]), (r[2] + dx, r[3]),
                                                    (r[0] + dx, r[3])], close=True, dxfattribs={"layer": layer})
        g = od.get("garden")
        if g:
            box_(g, "GARDEN")
            h = msp.add_hatch(color=3, dxfattribs={"layer": "GARDEN"})
            h.set_pattern_fill("GRASS", scale=0.02)
            h.paths.add_polyline_path([(g[0] + dx, g[1]), (g[2] + dx, g[1]), (g[2] + dx, g[3]), (g[0] + dx, g[3])],
                                      is_closed=True)
            cx, cy = (g[0] + g[2]) / 2 + dx, (g[1] + g[3]) / 2
            vert = (g[3] - g[1]) > (g[2] - g[0]) * 1.5
            self.T(msp, "MINI GARDEN", cx, cy + (0 if vert else 0.12), 0.16, "GARDEN", rot=90 if vert else 0)
            self.T(msp, f"{ft_in(g[2] - g[0])} x {ft_in(g[3] - g[1])}", cx + (0.22 if vert else 0),
                   cy - (0 if vert else 0.14), 0.11, "GARDEN", rot=90 if vert else 0)
        pk = od.get("parking")
        if pk and pk["kind"] == "open_sky":
            r = pk["rect"]
            box_(r, "PARKING")
            # car outline 1.8 x 4.4 m, centred in the bay along its long side
            cx, cy = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
            long_x = (r[2] - r[0]) >= (r[3] - r[1])
            hw, hl = (2.2, 0.9) if long_x else (0.9, 2.2)
            box_((cx - hw, cy - hl, cx + hw, cy + hl), "PARKING")
            self.T(msp, "PARKING (OPEN SKY)", cx + dx, cy + (0.12 if long_x else 0), 0.15, "PARKING",
                   rot=0 if long_x else 90)
            self.T(msp, f"{ft_in(r[2] - r[0])} x {ft_in(r[3] - r[1])}", cx + dx + (0 if long_x else 0.25),
                   cy - (0.14 if long_x else 0), 0.11, "PARKING", rot=0 if long_x else 90)
        dw = od.get("driveway")
        if dw is not None and not dw.is_empty:
            for poly in (dw.geoms if hasattr(dw, "geoms") else [dw]):
                pts = [(x + dx, y) for x, y in poly.exterior.coords]
                msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "PARKING", "linetype": "DASHED"})
                c = poly.centroid
                self.T(msp, "DRIVEWAY", c.x + dx, c.y, 0.13, "PARKING")

    # ---- village elements ---------------------------------------------------------------
    def _steps(self, b, msp, r, dx):
        """3 steps of 300 mm in front of the verandah on the road side (like the reference)"""
        main = next(x for x in b.brief.roads if x.main).side
        x0, y0, x1, y1 = r.rect
        for k in (1, 2, 3):
            o = 0.3 * k
            pts = {"bottom": [(x0 - o, y0), (x0 - o, y0 - o), (x1 + o, y0 - o), (x1 + o, y0)],
                   "top": [(x0 - o, y1), (x0 - o, y1 + o), (x1 + o, y1 + o), (x1 + o, y1)],
                   "left": [(x0, y0 - o), (x0 - o, y0 - o), (x0 - o, y1 + o), (x0, y1 + o)],
                   "right": [(x1, y0 - o), (x1 + o, y0 - o), (x1 + o, y1 + o), (x1, y1 + o)]}[main]
            msp.add_lwpolyline([(p[0] + dx, p[1]) for p in pts], dxfattribs={"layer": "WALL"})
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        lab = {"bottom": (mx, y0 - 0.6), "top": (mx, y1 + 0.6), "left": (x0 - 0.6, my), "right": (x1 + 0.6, my)}[main]
        self.T(msp, "STEPS", lab[0] + dx, lab[1], 0.13, rot=90 if main in ("left", "right") else 0)

    def _railing(self, b, msp, r, dx):
        """balcony railing on the open (perimeter) edges"""
        for side, seg in [(sd, sg) for sd in ("bottom", "top", "left", "right")
                          for sg in self._perimeter_pieces(b, r, side=sd)]:
            (px, py), (qx, qy) = seg
            for o in (0.03, 0.10):
                if py == qy:
                    yy = py + (o if side == "bottom" else -o)
                    self.L(msp, (px + dx, yy), (qx + dx, yy), "WALL")
                else:
                    xx = px + (o if side == "left" else -o)
                    self.L(msp, (xx + dx, py), (xx + dx, qy), "WALL")

    # ---- opening tags + schedule ------------------------------------------------------------
    def _make_schedule(self, b):
        """Group doors / windows by size -> D1.., W1.., V1 tags (main door = D1)."""
        self.tag = {}
        rows = []
        doors = [d for d in getattr(b, "doors", [])]
        groups = {}
        for d in doors:
            w = round(((d["p1"][0] - d["p0"][0]) ** 2 + (d["p1"][1] - d["p0"][1]) ** 2) ** 0.5 / 0.05) * 0.05
            groups.setdefault(w, []).append(d)
        n = 1
        if b.entrance and "p0" in b.entrance:
            w = ((b.entrance["p1"][0] - b.entrance["p0"][0]) ** 2 + (b.entrance["p1"][1] - b.entrance["p0"][1]) ** 2) ** 0.5
            self.tag[id(b.entrance)] = "D1"
            rows.append(("D1", "Door (main)", 1, f"{ft_in(w)} X 7'-0\"", "Wood, panelled"))
            n = 2
        for w in sorted(groups, reverse=True):
            t = f"D{n}"
            for d in groups[w]:
                self.tag[id(d)] = t
            back = any(d.get("kind") == "back" for d in groups[w])
            rows.append((t, "Door" + (" (back)" if back else ""), len(groups[w]), f"{ft_in(w)} X 7'-0\"", "Wood"))
            n += 1
        wh = 1.22 if b.brief.style == "village" else 1.5
        talls = [w for w in b.windows if w.get("tall")]
        if talls:
            for w in talls:
                self.tag[id(w)] = "WT1"
            hmax = max(w["height"] for w in talls)
            rows.append(("WT1", "Window (tall, double height)", len(talls),
                         f"{ft_in(max(w['width'] for w in talls))} X {ft_in(hmax)}", "Wood-Glass, transom"))
        wins = [w for w in b.windows if w["kind"] == "window" and not w.get("tall")]
        groups = {}
        for w in wins:
            groups.setdefault(round(w["width"] / 0.15) * 0.15, []).append(w)
        for k, wd in enumerate(sorted(groups, reverse=True), 1):
            for w in groups[wd]:
                self.tag[id(w)] = f"W{k}"
            rows.append((f"W{k}", "Window", len(groups[wd]), f"{ft_in(wd)} X {ft_in(wh)}", "Wood-Glass"))
        vents = [w for w in b.windows if w["kind"] == "ventilator"]
        for w in vents:
            self.tag[id(w)] = "V1"
        if vents:
            rows.append(("V1", "Ventilation", len(vents), "2'-0\" X 1'-6\"", "Wood-Glass, louvred"))
        self.schedule = rows

    def _tag(self, msp, text, x, y, layer):
        msp.add_circle((x, y), 0.24, dxfattribs={"layer": layer})
        self.T(msp, text, x, y, 0.16, layer)

    def schedule_table(self, msp, x, y):
        cols = [("S.No.", 1.0), ("Particulars", 3.2), ("Tag", 1.1), ("Nos.", 1.0), ("Size", 3.4), ("Remarks", 3.4)]
        rh = 0.55
        W = sum(c[1] for c in cols)
        rows = [tuple(c[0] for c in cols)] + [(str(i), r[1], r[0], str(r[2]), r[3], r[4])
                                              for i, r in enumerate(self.schedule, 1)]
        self.T(msp, "OPENING SCHEDULE", x + W / 2, y + 0.6, 0.35)
        for i, row in enumerate(rows):
            yy = y - i * rh
            msp.add_line((x, yy), (x + W, yy), dxfattribs={"layer": "TITLE"})
            cx = x
            for (name, w), val in zip(cols, row):
                self.T(msp, val, cx + w / 2, yy - rh / 2, 0.2, "TITLE")
                cx += w
        yb = y - len(rows) * rh
        msp.add_line((x, yb), (x + W, yb), dxfattribs={"layer": "TITLE"})
        cx = x
        for name, w in cols + [("", 0)]:
            msp.add_line((cx, y), (cx, yb), dxfattribs={"layer": "TITLE"})
            cx += w

    def _grid_chains(self, msp, b, dx):
        """grid-to-grid dimension chains above and left of every plan (ft-in)"""
        g = b.grid
        x0, y0, x1, y1 = b.buildable
        ov = {"dimtxt": 0.17, "dimasz": 0.12, "dimexe": 0.05, "dimexo": 0.1}
        ytop = y1 + 1.4
        for a, c in zip(g.xs, g.xs[1:]):
            d = msp.add_linear_dim(base=(a + dx, ytop), p1=(a + dx, y1), p2=(c + dx, y1), dimstyle="EZDXF",
                                   override=ov, dxfattribs={"layer": "DIM"}, text=ft_in(c - a))
            d.render()
        xl = x0 - 1.4
        for a, c in zip(g.ys, g.ys[1:]):
            d = msp.add_linear_dim(base=(xl + dx, a), p1=(x0 + dx, a), p2=(x0 + dx, c), angle=90, dimstyle="EZDXF",
                                   override=ov, dxfattribs={"layer": "DIM"}, text=ft_in(c - a))
            d.render()

    # ---- fixtures that keep clear of door swings -------------------------------------------
    def _swings(self, b, r):
        """Zones no furniture may enter: each door's swing, plus a clear landing in front of the door
        (rules: clearances.door_approach_depth deep, door width + 2 x door_approach_side wide), and a
        strip along open kitchen / archway edges."""
        cl = b.rules.get("clearances", {})
        depth = cl.get("door_approach_depth", 1.2)
        side = cl.get("door_approach_side", 0.3)
        edge = cl.get("open_edge_clear", 0.9)

        def approach(p0, p1, dpt, widen):
            (px, py), (qx, qy) = p0, p1
            if abs(px - qx) < 1e-9:
                return (px - dpt, min(py, qy) - widen, px + dpt, max(py, qy) + widen)
            return (min(px, qx) - widen, py - dpt, max(px, qx) + widen, py + dpt)
        boxes = []
        for d in list(getattr(b, "doors", [])) + ([b.entrance] if b.entrance and r.floor == 0 else []):
            if d.get("floor", 0) == r.floor and "box" in d:
                boxes += [d["box"], approach(d["p0"], d["p1"], depth, side)]
        for o in getattr(b, "open_edges", []):
            if o["floor"] == r.floor and r.id in o["rooms"]:
                boxes.append(approach(*o["seg"], edge, 0.0))
        return boxes

    def _free(self, box, blocked):
        from .access import overlap
        return not any(overlap(box, z) for z in blocked)

    def _rect(self, msp, box, dx, layer="FURNITURE"):
        a, b_, c, d = box
        msp.add_lwpolyline([(a + dx, b_), (c + dx, b_), (c + dx, d), (a + dx, d)], close=True,
                           dxfattribs={"layer": layer})

    def _toilet(self, b, msp, r, dx, clear):
        """WC (0.45 x 0.7 incl. front space 0.6) and basin in corners not swept by the door"""
        cx0, cy0, cx1, cy1 = clear
        blocked = self._swings(b, r)
        corners = [(cx0, cy0, 1, 1), (cx1, cy0, -1, 1), (cx0, cy1, 1, -1), (cx1, cy1, -1, -1)]
        vertical = (cy1 - cy0) >= (cx1 - cx0)
        used = []
        for kind, (sw, sd) in (("wc", (0.45, 0.7)), ("basin", (0.5, 0.45))):
            for (x, y, sx, sy) in corners:
                # WC back to the short wall, along the long side
                w_, d_ = (sw, sd) if vertical else (sd, sw)
                box = (min(x, x + sx * w_), min(y, y + sy * d_), max(x, x + sx * w_), max(y, y + sy * d_))
                use = (min(x, x + sx * w_), min(y, y + sy * (d_ + 0.5)), max(x, x + sx * w_),
                       max(y, y + sy * (d_ + 0.5))) if vertical else \
                      (min(x, x + sx * (w_ + 0.5)), min(y, y + sy * d_), max(x, x + sx * (w_ + 0.5)), max(y, y + sy * d_))
                if self._free(use, blocked + used):
                    used.append(use)
                    if kind == "wc":
                        if vertical:
                            cis = (box[0], box[1], box[2], box[1] + 0.2) if sy > 0 else (box[0], box[3] - 0.2, box[2], box[3])
                        else:
                            cis = (box[0], box[1], box[0] + 0.2, box[3]) if sx > 0 else (box[2] - 0.2, box[1], box[2], box[3])
                        self._rect(msp, cis, dx)          # cistern against the wall
                        ex, ey = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2 + (0.1 * sy if vertical else 0)
                        if not vertical:
                            ex += 0.1 * sx
                        msp.add_ellipse((ex + dx, ey), (0, 0.22) if vertical else (0.22, 0), 0.7,
                                        dxfattribs={"layer": "FURNITURE"})
                    else:
                        msp.add_circle(((box[0] + box[2]) / 2 + dx, (box[1] + box[3]) / 2), 0.18,
                                       dxfattribs={"layer": "FURNITURE"})
                    break

    def _seating(self, b, msp, r, dx, clear):
        """Place schematic furniture only where its access zone fits."""
        x0,y0,x1,y1=clear
        blocked=self._swings(b,r)
        def fits(box):
            return (box[0]>=x0 and box[1]>=y0 and box[2]<=x1 and box[3]<=y1
                    and self._free(box,blocked))
        if r.type=="dining":
            for vertical in ((y1-y0)>=(x1-x0), (y1-y0)<(x1-x0)):
                mx,my=(x0+x1)/2,(y0+y1)/2
                def box(u,v,w,h):
                    if vertical:
                        return (mx+v-h/2,my+u-w/2,mx+v+h/2,my+u+w/2)
                    return (mx+u-w/2,my+v-h/2,mx+u+w/2,my+v+h/2)
                if not fits(box(0,0,2.4,2.5)):
                    continue
                table=box(0,0,1.4,.85)
                chairs=[box(u,v,.42,.42) for u in (-.4,.4) for v in (-.68,.68)]
                for q in [table]+chairs:
                    self._rect(msp,q,dx)
                return [table]+chairs
            return []
        # Local coordinates run along the wall and inward into the room.
        options=[(x1-x0,lambda u,v:(x0+u,y0+v)),
                 (x1-x0,lambda u,v:(x0+u,y1-v)),
                 (y1-y0,lambda u,v:(x0+v,y0+u)),
                 (y1-y0,lambda u,v:(x1-v,y0+u))]
        for length,point in sorted(options,key=lambda v:v[0],reverse=True):
            if length<2.3:
                continue
            def box(a,c,v0,v1):
                p,q=point(a,v0),point(c,v1)
                return (min(p[0],q[0]),min(p[1],q[1]),max(p[0],q[0]),max(p[1],q[1]))
            u=length/2
            if not fits(box(u-1,u+1,0,2.8)):
                continue
            sofa=box(u-1,u+1,0,.85)
            table=box(u-.45,u+.45,1.3,1.8)
            for q in (sofa,table,box(u-.85,u+.85,.18,.72)):
                self._rect(msp,q,dx)
            return [sofa,table]
        return []

    def _bed(self, b, msp, r, dx, clear):
        """bed head against a wall, with its footprint + 0.6 m access clear of door swings"""
        cx0, cy0, cx1, cy1 = clear
        bw, bl = (1.8, 2.0) if r.type == "master_bed" else (1.5, 2.0)
        blocked = self._swings(b, r)
        mx, my = (cx0 + cx1) / 2, (cy0 + cy1) / 2
        opts = [("top", (mx - bw / 2, cy1 - bl, mx + bw / 2, cy1)), ("bottom", (mx - bw / 2, cy0, mx + bw / 2, cy0 + bl)),
                ("left", (cx0, my - bw / 2, cx0 + bl, my + bw / 2)), ("right", (cx1 - bl, my - bw / 2, cx1, my + bw / 2))]
        for side, box in opts:
            if box[0] < cx0 - 1e-6 or box[2] > cx1 + 1e-6 or box[1] < cy0 - 1e-6 or box[3] > cy1 + 1e-6:
                continue
            if not self._free(box, blocked):
                continue
            self._rect(msp, box, dx)
            p = 0.35
            pil = {"top": (box[0] + 0.1, box[3] - p, box[2] - 0.1, box[3] - 0.08),
                   "bottom": (box[0] + 0.1, box[1] + 0.08, box[2] - 0.1, box[1] + p),
                   "left": (box[0] + 0.08, box[1] + 0.1, box[0] + p, box[3] - 0.1),
                   "right": (box[2] - p, box[1] + 0.1, box[2] - 0.08, box[3] - 0.1)}[side]
            self._rect(msp, pil, dx)
            return

    def _stair(self, msp, b, r, dx, up=True):
        """Dog-legged stair: floor-level end (+ landing if entered from the side), two flights side by side,
        mid-landing at the far end. Same orientation on every floor."""
        from .access import stair_geometry, FLIGHT_TREADS, TREAD
        geo = stair_geometry(b, r)
        ht = self.ht
        x0, y0, x1, y1 = r.rect
        x0, y0, x1, y1 = x0 + ht, y0 + ht, x1 - ht, y1 - ht
        FL = b.stair_landing.get(r.floor, 0.0) if hasattr(b, "stair_landing") else 0.0
        S = "STAIR"
        top = b.brief.terrace_floor and r.floor == b.n_floors - 1
        has_up, has_dn = not top, r.floor > 0
        fs = geo["floor_side"]
        # local coords: t = distance from floor end along the stair, s across (0..width)
        if geo["vertical"]:
            length, width = y1 - y0, x1 - x0
            P = (lambda t, s_: (x0 + s_, y0 + t)) if fs == "bottom" else (lambda t, s_: (x0 + s_, y1 - t))
        else:
            length, width = x1 - x0, y1 - y0
            P = (lambda t, s_: (x0 + t, y0 + s_)) if fs == "left" else (lambda t, s_: (x1 - t, y0 + s_))
        ML = min(max(0.9, width / 2), 1.2)
        t_end = length - ML                       # flights end at the mid-landing
        line = lambda a, c: self.L(msp, (a[0] + dx, a[1]), (c[0] + dx, c[1]), S)
        line(P(FL, 0), P(FL, width)) if FL > 0 else None
        line(P(t_end, 0), P(t_end, width))        # mid landing edge
        line(P(FL, width / 2), P(t_end, width / 2))  # wall/railing between flights
        n = min(FLIGHT_TREADS, int((t_end - FL) / TREAD + 1e-6))
        for k in range(1, n + 1):
            t = FL + k * (t_end - FL) / (n + 1)
            if has_up: line(P(t, 0), P(t, width / 2))
            if has_dn: line(P(t, width / 2), P(t, width))
        if not has_dn:   # ground floor: other half is under-stair store / space
            self.T(msp, "U/S STORE", *((lambda p: (p[0] + dx, p[1]))(P((FL + t_end) / 2, width * 0.75))), 0.12, S,
                   rot=0 if geo["vertical"] else 90)
        if not has_up:
            pass
        for half, label, ok in ((0.25, "UP", has_up), (0.75, "DN", has_dn)):
            if not ok:
                continue
            a, c = P(FL + 0.15, width * half), P(t_end - 0.15, width * half)
            line(a, c)
            # arrow head at the mid-landing end
            ax, ay = c
            ux, uy = (c[0] - a[0]), (c[1] - a[1])
            Ln = (ux ** 2 + uy ** 2) ** 0.5 or 1
            ux, uy = ux / Ln, uy / Ln
            line((ax - 0.18 * ux - 0.1 * uy, ay - 0.18 * uy + 0.1 * ux), c)
            line((ax - 0.18 * ux + 0.1 * uy, ay - 0.18 * uy - 0.1 * ux), c)
            lp = P(FL + 0.3, width * half + 0.18)
            self.T(msp, label, lp[0] + dx, lp[1], 0.14, S)
        if FL > 0:
            lp = P(FL / 2, width / 2)
            self.T(msp, "LANDING", lp[0] + dx, lp[1], 0.12, S)

    def _kitchen(self, b, msp, r, dx):
        """Modern kitchen: L-shaped 600 mm counter on two solid walls, hob, sink at window, fridge,
        island if the room is big enough. Open side faces the dining."""
        x0, y0, x1, y1 = r.rect
        ht = self.ht
        cx0, cy0, cx1, cy1 = x0 + ht, y0 + ht, x1 - ht, y1 - ht
        F = "FURNITURE"
        open_sides = set()
        for o in getattr(b, "open_edges", []):
            if r.id in o["rooms"]:
                (px, py), (qx, qy) = o["seg"]
                if px == qx: open_sides.add("left" if abs(px - x0) < 1e-6 else "right")
                else: open_sides.add("bottom" if abs(py - y0) < 1e-6 else "top")
        win_sides = {w["side"] for w in b.windows if w["room"] == r.id}
        blocked = self._swings(b, r)          # door swings + doorway clear zones + open-plan edges
        dep = 0.6
        full = {"top": (cx0, cy1 - dep, cx1, cy1), "bottom": (cx0, cy0, cx1, cy0 + dep),
                "left": (cx0, cy0, cx0 + dep, cy1), "right": (cx1 - dep, cy0, cx1, cy1)}

        def clipped(side):
            """longest stretch of this wall's 600 mm counter that no door swing / doorway touches"""
            bx = full[side]
            horiz = side in ("top", "bottom")
            lo, hi = (bx[0], bx[2]) if horiz else (bx[1], bx[3])
            segs = [(lo, hi)]
            for z_ in blocked:
                if min(bx[2], z_[2]) - max(bx[0], z_[0]) <= 0.01 or min(bx[3], z_[3]) - max(bx[1], z_[1]) <= 0.01:
                    continue
                a_, c_ = (z_[0], z_[2]) if horiz else (z_[1], z_[3])
                segs = [p for s0, s1 in segs for p in ((s0, min(s1, a_)), (max(s0, c_), s1)) if p[1] - p[0] > 0.01]
            if not segs:
                return None
            s0, s1 = max(segs, key=lambda t: t[1] - t[0])
            return (s0, bx[1], s1, bx[3]) if horiz else (bx[0], s0, bx[2], s1)

        cands = []
        for side in ("top", "left", "right", "bottom"):
            if side in open_sides:
                continue
            c = clipped(side)
            if c:
                L = max(c[2] - c[0], c[3] - c[1])
                cands.append((L + (1.0 if side in win_sides else 0), side, c, L))
        cands.sort(reverse=True)
        counters = []
        for _, side, c, L in cands:
            if len(counters) == 2:
                break
            need = 1.2 if not counters else 0.9
            if L < need:
                continue
            if counters and {counters[0][0], side} in ({"top", "bottom"}, {"left", "right"}):
                continue   # want an L, not two parallel runs
            if counters:   # trim the second run where it meets the first (no double corner)
                o = counters[0][1]
                if min(c[2], o[2]) - max(c[0], o[0]) > 0.01 and min(c[3], o[3]) - max(c[1], o[1]) > 0.01:
                    if side in ("left", "right"):
                        c = (c[0], c[1], c[2], o[1]) if o[1] > c[1] + 0.01 else (c[0], o[3], c[2], c[3])
                    else:
                        c = (c[0], c[1], o[0], c[3]) if o[0] > c[0] + 0.01 else (o[2], c[1], c[2], c[3])
                    if max(c[2] - c[0], c[3] - c[1]) < 0.6:
                        continue
            counters.append((side, c))
        for side, (a, b_, c, d) in counters:
            msp.add_lwpolyline([(a + dx, b_), (c + dx, b_), (c + dx, d), (a + dx, d)], close=True,
                               dxfattribs={"layer": F})
        if counters:
            side, (a, b_, c, d) = counters[0]
            mx, my = (a + c) / 2, (b_ + d) / 2
            horiz = side in ("top", "bottom")
            L = (c - a) if horiz else (d - b_)
            # sink centred (under the window if there is one), hob 0.6 m from the end with most room
            if horiz:
                sx = mx if L < 1.8 else mx + 0.35
                msp.add_lwpolyline([(sx - 0.35 + dx, my - 0.2), (sx + 0.35 + dx, my - 0.2), (sx + 0.35 + dx, my + 0.2),
                                    (sx - 0.35 + dx, my + 0.2)], close=True, dxfattribs={"layer": F})
                hx = a + 0.4 if (sx - 0.35 - a) >= 0.75 else c - 0.4
                if L >= 1.5:
                    for ox, oy in ((-0.15, -0.12), (0.15, -0.12), (-0.15, 0.12), (0.15, 0.12)):
                        msp.add_circle((hx + ox + dx, my + oy), 0.08, dxfattribs={"layer": F})
            else:
                sy = my if L < 1.8 else my + 0.35
                msp.add_lwpolyline([(mx - 0.2 + dx, sy - 0.35), (mx + 0.2 + dx, sy - 0.35), (mx + 0.2 + dx, sy + 0.35),
                                    (mx - 0.2 + dx, sy + 0.35)], close=True, dxfattribs={"layer": F})
                hy = b_ + 0.4 if (sy - 0.35 - b_) >= 0.75 else d - 0.4
                if L >= 1.5:
                    for ox, oy in ((-0.12, -0.15), (0.12, -0.15), (-0.12, 0.15), (0.12, 0.15)):
                        msp.add_circle((mx + ox + dx, hy + oy), 0.08, dxfattribs={"layer": F})
        # island toward the open side - only where it clears door swings and counters (+0.9 m aisle)
        cw, cd = cx1 - cx0, cy1 - cy0
        if b.brief.kitchen_style == "open" and cw >= 3.0 and cd >= 3.0:
            vert = ("left" in open_sides or "right" in open_sides)
            hw, hd = (0.3, 0.6) if vert else (0.6, 0.3)
            base_x, base_y = (cx0 + cx1) / 2, (cy0 + cy1) / 2
            if "bottom" in open_sides: base_y = cy0 + 0.9
            if "top" in open_sides: base_y = cy1 - 0.9
            if "left" in open_sides: base_x = cx0 + 0.9
            if "right" in open_sides: base_x = cx1 - 0.9
            ka = b.rules.get("clearances", {}).get("kitchen_aisle", 1.0)
            aisle = [(c[0] - ka, c[1] - ka, c[2] + ka, c[3] + ka) for _, c in counters]
            for ix, iy in ((base_x, base_y), ((cx0 + cx1) / 2, (cy0 + cy1) / 2)):
                isl = (ix - hw, iy - hd, ix + hw, iy + hd)
                if self._free(isl, blocked + aisle) and isl[0] >= cx0 and isl[2] <= cx1 and isl[1] >= cy0 and isl[3] <= cy1:
                    self._rect(msp, isl, dx)
                    self.T(msp, "ISLAND", ix + dx, iy, 0.11, F, rot=90 if vert else 0)
                    break

    def _north(self, msp, x, y, north_deg):
        t = math.radians(north_deg)
        L = 1.2
        tip = (x + L * math.sin(t), y + L * math.cos(t))
        tail = (x - 0.5 * math.sin(t), y - 0.5 * math.cos(t))
        msp.add_circle((x, y), 0.9, dxfattribs={"layer": "TEXT"})
        msp.add_line(tail, tip, dxfattribs={"layer": "TEXT"})
        lft = (x + 0.3 * math.cos(t), y - 0.3 * math.sin(t))
        rgt = (x - 0.3 * math.cos(t), y + 0.3 * math.sin(t))
        msp.add_solid([tip, lft, rgt], dxfattribs={"layer": "TEXT"})
        self.T(msp, "N", tip[0] + 0.25 * math.sin(t), tip[1] + 0.25 * math.cos(t), 0.3)

    @staticmethod
    def _len(b, m):
        return f"{ft_in(m)} ({m:.2f} m)" if b.brief.units == "ft" else f"{m:.2f} m ({ft_in(m)})"

    def site_plan(self, b, msp, ox, oy):
        """SITE PLAN in true survey orientation: land points with coordinates, edge lengths, roads, setback
        line, house footprint, open space, north arrow. Lengths in the units of the brief."""
        sv = b.survey
        ang, mnx, mny = sv["ang"], sv["minx"], sv["miny"]
        c, s_ = math.cos(-ang), math.sin(-ang)

        def to_survey(p):                     # local frame -> survey frame
            x, y = p[0] + mnx, p[1] + mny
            return (x * c - y * s_, x * s_ + y * c)
        pts = sv["pts"]
        bx0 = min(p[0] for p in pts)
        by0 = min(p[1] for p in pts)
        S = lambda p: (p[0] - bx0 + ox, p[1] - by0 + oy)
        u = 1 / 0.3048 if b.brief.units == "ft" else 1.0
        un = "ft" if b.brief.units == "ft" else "m"
        msp.add_lwpolyline([S(p) for p in pts], close=True, dxfattribs={"layer": "PLOT", "const_width": 0.04})
        # roads + edge lengths (survey order)
        n = len(pts)
        area_sign = sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n))
        for i, e in enumerate(sv["edges"]):
            a, q = pts[i], pts[(i + 1) % n]
            ex, ey = q[0] - a[0], q[1] - a[1]
            L = math.hypot(ex, ey)
            nx, ny = (ey / L, -ex / L) if area_sign > 0 else (-ey / L, ex / L)     # outward
            ang_t = math.degrees(math.atan2(ey, ex))
            rot = ang_t if -90 < ang_t <= 90 else ang_t + 180
            mx, my = (a[0] + q[0]) / 2, (a[1] + q[1]) / 2
            if e["kind"] == "road":
                w = e["width"]
                quad = [a, q, (q[0] + nx * w, q[1] + ny * w), (a[0] + nx * w, a[1] + ny * w)]
                msp.add_lwpolyline([S(p) for p in quad], close=True, dxfattribs={"layer": "ROAD"})
                self.T(msp, f"ROAD {w * u:.1f} {un}" + (f" (RoW {e['row'] * u:.1f} {un})" if e.get("row") else ""),
                       *S((mx + nx * w / 2, my + ny * w / 2)), 0.3, "ROAD", rot=rot)
            off_ = (e["width"] if e["kind"] == "road" else 0) + 0.5
            self.T(msp, f"{sv['names'][i]}{sv['names'][(i + 1) % n]} = {L * u:.2f} {un}",
                   *S((mx + nx * off_, my + ny * off_)), 0.22, "DIM", rot=rot)
        for i, p in enumerate(pts):
            msp.add_circle(S(p), 0.12, dxfattribs={"layer": "PLOT"})
            self.T(msp, f"{sv['names'][i]} ({p[0] * u:.2f}, {p[1] * u:.2f})", S(p)[0] + 0.25, S(p)[1] + 0.3, 0.2,
                   "TEXT", align=TextEntityAlignment.LEFT)
        # setback line + house + open space
        if b.buildable_poly is not None:
            msp.add_lwpolyline([S(to_survey(p)) for p in list(b.buildable_poly.exterior.coords)[:-1]], close=True,
                               dxfattribs={"layer": "SETBACK"})
        x0, y0, x1, y1 = b.buildable
        house = [S(to_survey(p)) for p in list(self._hp.exterior.coords)[:-1]]
        msp.add_lwpolyline(house, close=True, dxfattribs={"layer": "WALL", "const_width": 0.06})
        hatch = msp.add_hatch(color=8, dxfattribs={"layer": "WALL"})
        hatch.set_pattern_fill("ANSI31", scale=0.05)
        hatch.paths.add_polyline_path(house, is_closed=True)
        hc = S(to_survey(((x0 + x1) / 2, (y0 + y1) / 2)))
        self.T(msp, "PROPOSED BUILDING", hc[0], hc[1] + 0.3, 0.3)
        from ..footprint import is_full
        self.T(msp, f"{(x1 - x0) * u:.2f} x {(y1 - y0) * u:.2f} {un}" if is_full(b) else
               f"L / stepped, {self._hp.area * u * u:.1f} {un}2", hc[0], hc[1] - 0.2, 0.22)
        if b.open_space:
            p = S(to_survey(b.open_space[:2]))
            self.T(msp, f"OPEN / PARKING {b.open_space[2]:.1f} m2", p[0], p[1], 0.2)
        # north arrow (survey north) + title + coordinate note
        W = max(p[0] for p in pts) - bx0
        D = max(p[1] for p in pts) - by0
        self._north(msp, ox + W + 3.0, oy + D + 1.0, sv["north"])
        low = min([p[1] for p in pts] + [min(pts[i][1], pts[(i + 1) % n][1]) - e["width"] - 1.0
                                          for i, e in enumerate(sv["edges"]) if e["kind"] == "road"])
        ty = low - by0 + oy - 1.0
        self.T(msp, "SITE PLAN", ox + W / 2, ty, 0.45)
        self.T(msp, f"coordinates and lengths in {un}; plot area {b.plot_area:.1f} m2 "
                    f"({b.plot_area / 31.796:.2f} aana)", ox + W / 2, ty - 0.6, 0.2)

    def _polygon_site(self, b, msp, dx):
        """irregular plot: boundary, setback (buildable) polygon, road strips, per-edge labels + lengths"""
        off = lambda p: (p[0] + dx, p[1])
        msp.add_lwpolyline([off(p) for p in b.plot_poly], close=True,
                           dxfattribs={"layer": "PLOT", "const_width": 0.03})
        bp = b.buildable_poly
        if bp is not None and not bp.is_empty:
            msp.add_lwpolyline([off(p) for p in list(bp.exterior.coords)[:-1]], close=True,
                               dxfattribs={"layer": "SETBACK"})
        for k, e in enumerate(b.plot_edges):
            (ax, ay), (bx, by) = e["p0"], e["p1"]
            nx, ny = e["normal"]
            ang = math.degrees(math.atan2(by - ay, bx - ax))
            rot = ang if -90 < ang <= 90 else ang + 180          # keep text readable
            mx, my = (ax + bx) / 2, (ay + by) / 2
            if e["kind"] == "road":
                w = e["width"]
                quad = [(ax, ay), (bx, by), (bx + nx * w, by + ny * w), (ax + nx * w, ay + ny * w)]
                msp.add_lwpolyline([off(p) for p in quad], close=True, dxfattribs={"layer": "ROAD"})
                self.T(msp, f"{w:.1f} m WIDE ROAD", mx + nx * w / 2 + dx, my + ny * w / 2, 0.3, "ROAD", rot=rot)
                label = f"{e['name']} ROAD SIDE - SETBACK {e['setback']:.2f} m"
            else:
                label = f"{e['name']} " + ("NEIGHBOUR" + (f" ({e['note']})" if e.get("note") else "")) + \
                        (" - CLOSE WALL" if e.get("attached") else f" - SETBACK {e['setback']:.2f} m")
            self.T(msp, label, mx - nx * 0.55 + dx, my - ny * 0.55, 0.15, "SETBACK", rot=rot)
            # edge length just outside the boundary
            o = 0.45 if e["kind"] != "road" else e["width"] + 0.45
            self.T(msp, self._len(b, e["length"]), mx + nx * o + dx, my + ny * o, 0.18, "DIM", rot=rot)
        for p in b.plot_poly:   # corner marks
            msp.add_circle(off(p), 0.08, dxfattribs={"layer": "PLOT"})

    def _dims(self, msp, b, dx):
        W, D = b.brief.plot_width, b.brief.plot_depth
        x0, y0, x1, y1 = b.buildable
        style = "EZDXF"
        dims = [((x0, y1), (x1, y1), y1 + 2.0, 0), ((x1, y0), (x1, y1), x1 + 0.9, 90)]
        if not b.plot_poly:
            dims = [((0, D), (W, D), D + 2.6, 0), ((W, 0), (W, D), W + 1.8, 90)] + dims
        for (p, q, base, ang) in dims:
            if ang == 0:
                d = msp.add_linear_dim(base=(p[0] + dx, base), p1=(p[0] + dx, p[1]), p2=(q[0] + dx, q[1]),
                                       dimstyle=style, override={"dimtxt": 0.2, "dimasz": 0.15},
                                       dxfattribs={"layer": "DIM"}, text=f"{q[0] - p[0]:.2f} m ({ft_in(q[0] - p[0])})")
            else:
                d = msp.add_linear_dim(base=(base + dx, p[1]), p1=(p[0] + dx, p[1]), p2=(q[0] + dx, q[1]), angle=90,
                                       dimstyle=style, override={"dimtxt": 0.2, "dimasz": 0.15},
                                       dxfattribs={"layer": "DIM"}, text=f"{q[1] - p[1]:.2f} m ({ft_in(q[1] - p[1])})")
            d.render()

    def title_block(self, b, msp, x, y, width):
        br, c = b.brief, b.cost
        h = 5.6
        msp.add_lwpolyline([(x, y), (x + width, y), (x + width, y - h), (x, y - h)], close=True,
                           dxfattribs={"layer": "TITLE", "const_width": 0.04})
        A = TextEntityAlignment.LEFT
        plot = b.plot_area
        lines = [
            f"PROJECT: {br.name.upper()}    OWNER: {br.owner or '-'}    KITTA NO.: {br.plot_kitta or '-'}    "
            f"WARD: {br.ward or '-'}    MUNICIPALITY: {b.rules.get('municipality', '')}",
            (f"PLOT: {len(b.plot_poly)}-SIDED IRREGULAR, {plot:.1f} m2 ({plot / 31.796:.2f} aana)    " if b.plot_poly else
             f"PLOT: {br.plot_width:.2f} x {br.plot_depth:.2f} m = {plot:.1f} m2 ({plot / 31.796:.2f} aana)    ") +
            f"FACING: {b.facing}    USE: {br.use_type.upper()}    FLOORS: {br.floors}"
            f"{' + TERRACE/MUMTY' if br.terrace_floor else ''}    VASTU: {br.vastu_mode.upper()}",
            f"FINISH: {br.finish.upper()}    FALSE CEILING: {br.ceiling.upper()}    KITCHEN: "
            f"{'MODERN OPEN (MODULAR)' if br.kitchen_style == 'open' else 'CLOSED'}    DAYLIGHT: {br.daylight.upper()}",
            (f"COST ESTIMATE: NPR {c['total'] / 1e5:,.1f} LAKH for {c['built_up_sqft']:,.0f} sq ft built-up "
             f"(incl. contingency)" + (f"    BUDGET: NPR {br.budget_npr / 1e5:,.1f} LAKH" if br.budget_npr else ""))
            if c else "",
            "RULES: Basic Building Construction Standards 2072, KMC Bylaws 2075, NBC 206:2024, NBC 105/205. "
            "PRELIMINARY CONCEPT - to be checked & signed by NEC-registered engineer before naksa pass.",
        ]
        for k, s in enumerate(lines):
            if s:
                self.T(msp, s, x + 0.4, y - 0.8 - k * 0.95, 0.28, "TITLE", align=A)
