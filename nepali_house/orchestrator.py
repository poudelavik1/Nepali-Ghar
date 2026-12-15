"""Orchestrator: runs the agents in order and loops on feedback until the design passes or can't improve.

Site -> Structure(grid) -> Daylight(pre) -> Program -> Layout(+Vastu) -> Vastu(door) -> Daylight(windows)
     -> Access(doors) -> CodeCheck -> Structure(check) -> Cost -> [feedback] -> Drafting + Elevation
"""
import copy
from pathlib import Path

import yaml

from .model import Brief, Building, Road, Neighbour
from .output_paths import owner_output_dir, project_stem
from .agents.site import SiteAgent
from .agents.structure import StructureAgent
from .agents.daylight import DaylightAgent
from .agents.program import ProgramAgent
from .agents.layout import LayoutAgent
from .agents.vastu import VastuAgent
from .agents.access import AccessAgent
from .agents.code_check import CodeCheckAgent
from .agents.cost import CostAgent
from .agents.outdoor import OutdoorAgent
from .agents.drafting import DraftingAgent
from .agents.elevation import ElevationAgent

RULES = Path(__file__).parent / "rules"

CEILING_DOWN = {"wooden": "gypsum", "gypsum": "pvc", "pvc": "none"}
# premium extras, in the order they are left out when the plot can't fit them (before any bedroom)
PREMIUM_EXTRAS = [("utility_room", "the utility / laundry room"),
                  ("walk_in_closet", "the walk-in closet"),
                  ("ensuite_every_bedroom", "the extra en-suite toilets")]
FINISH_DOWN = {"premium": "standard", "standard": "basic"}


FT = 0.3048


def load_brief(path):
    return brief_from_dict(yaml.safe_load(open(path, encoding="utf-8")))


def _merge(base, over):
    """put the values of `over` into `base`, going into nested dicts (premium overrides)"""
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _merge(base[k], v)
        else:
            base[k] = copy.deepcopy(v)


ROAD_TYPES = ("dead_end", "inner", "main", "highway")


class BriefError(ValueError):
    """A missing or impossible value in the house file / dashboard form, worded for the owner."""


def _number(v):
    """float, or None when empty / not a number / NaN / infinite"""
    import math
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _check_lengths(d):
    """Stop early on empty or impossible lengths. An empty road width used to become NaN and end up as
    'nan' coordinates in the DXF, which AutoCAD rejects as 'Invalid or incomplete DXF input'."""
    probs = []
    pts = d.get("plot_polygon") or d.get("points")
    if pts:
        for i, p in enumerate(pts):
            name = p.get("name", f"P{i + 1}") if isinstance(p, dict) else f"P{i + 1}"
            xy = (p.get("x", p.get("E", p.get("e"))), p.get("y", p.get("N", p.get("n")))) if isinstance(p, dict) \
                else tuple(p)
            if any(_number(v) is None for v in xy):
                probs.append(f"Land point {name}: enter both x and y.")
        for i, e in enumerate(d.get("edges") or []):
            if e.get("kind") == "road" and (_number(e.get("width")) or 0) <= 0:
                probs.append(f"Edge {i + 1} is a road: enter its road width (more than 0).")
    else:
        for k, label in (("plot_width", "Plot width"), ("plot_depth", "Plot depth")):
            if (_number(d.get(k)) or 0) <= 0:
                probs.append(f"{label}: enter a length more than 0.")
        for r in d.get("roads") or []:
            if (_number(r.get("width")) or 0) <= 0:
                probs.append(f"Road on the {r.get('side', '?')} side: enter its road width (more than 0).")
    # road types: known name; a highway needs its right-of-way (set road by road by the Department of Roads)
    roads = [(f"Edge {i + 1}", e) for i, e in enumerate(d.get("edges") or []) if e.get("kind") == "road"] \
        if pts else [(f"Road on the {r.get('side', '?')} side", r) for r in d.get("roads") or []]
    for label, r in roads:
        t = str(r.get("type") or "")
        if t and t not in ROAD_TYPES:
            probs.append(f"{label}: road type must be one of {', '.join(ROAD_TYPES)} (not '{t}').")
        if t == "highway" and (_number(r.get("row")) or 0) <= 0 and _number(r.get("setback")) is None:
            probs.append(f"{label} is a highway: enter its right-of-way (RoW) from the Department of Roads.")
    if str(d.get("soil_type") or "D").upper() not in ("A", "B", "C", "D"):
        probs.append(f"soil_type must be A, B, C or D (NBC 105 cl. 4.1.3), not '{d.get('soil_type')}'.")
    for key, default in (("allowable_bearing_kpa", 0), ("foundation_depth_m", 1.5),
                         ("soil_unit_weight_kn_m3", 18)):
        value = _number(d.get(key, default))
        if value is None or value < 0 or (key != "allowable_bearing_kpa" and value == 0):
            probs.append(f"{key} must be a valid positive value (bearing capacity may be 0 if unknown).")
    stair_waist = _number(d.get("stair_waist_mm", 200))
    if stair_waist is None or not 100 <= stair_waist <= 500:
        probs.append("Stair waist thickness must be between 100 and 500 mm.")
    z = _number(d.get("seismic_zone"))
    if d.get("seismic_zone") not in (None, "", 0) and (z is None or not 0.1 <= z <= 0.6):
        probs.append("seismic_zone (NBC 105 zone factor Z) must be between 0.1 and 0.6 - see Table 4-5.")
    if str(d.get("footprint") or "auto") not in ("auto", "rectangle"):
        probs.append(f"footprint must be auto or rectangle (not '{d.get('footprint')}').")
    if str(d.get("daylight_strategy") or "double_height") not in ("double_height", "light_well"):
        probs.append(f"daylight_strategy must be double_height or light_well (not '{d.get('daylight_strategy')}').")
    if str(d.get("parking") or "none") not in ("none", "inside", "open_sky"):
        probs.append(f"Parking must be none, inside or open_sky (not '{d.get('parking')}').")
    if probs:
        raise BriefError("Please fix these inputs: " + " ".join(probs))


def brief_from_dict(d):
    """Brief from a plain dict (house file or dashboard form). Lengths are in d['units'] (m or ft)."""
    import copy
    d = copy.deepcopy(d)
    d.pop("etabs_version", None)         # old house files: the .e2k export was replaced by the ETABS API (v0.13)
    _check_lengths(d)
    # units: every length in the brief is in these units (m or ft); converted to metres here
    u = str(d.pop("units", "m")).lower()
    k = FT if u in ("ft", "feet", "foot") else 1.0
    if u not in ("m", "metre", "meter", "ft", "feet", "foot"):
        raise ValueError(f"units must be m or ft, not {u}")
    pts = d.get("plot_polygon") or d.pop("points", None)
    if pts:
        names = []
        conv = []
        for i, p_ in enumerate(pts):
            if isinstance(p_, dict):
                x = p_.get("x", p_.get("E", p_.get("e")))
                y = p_.get("y", p_.get("N", p_.get("n")))
                names.append(str(p_.get("name", f"P{i + 1}")))
            else:
                x, y = p_
                names.append(f"P{i + 1}")
            conv.append([float(x) * k, float(y) * k])
        d["plot_polygon"] = conv
        d["point_names"] = names
        for e in d.get("edges", []):
            for key in ("width", "row", "setback"):
                if key in e and e[key] is not None:
                    e[key] = float(e[key]) * k
    for key in ("plot_width", "plot_depth"):
        if key in d:
            d[key] = float(d[key]) * k
    for r in d.get("roads", []):
        r["width"] = float(r["width"]) * k
        for key in ("row", "setback"):
            if _number(r.get(key)) is not None:
                r[key] = float(r[key]) * k
            else:
                r.pop(key, None)
    d["units"] = "ft" if k != 1.0 else "m"
    d["roads"] = [Road(**r) for r in d.get("roads", [])]
    d["neighbours"] = [Neighbour(**n) for n in d.get("neighbours", [])]
    return Brief(**d)


class Orchestrator:
    def __init__(self, brief: Brief, max_rounds=12):
        self.brief = brief
        self.max_rounds = max_rounds
        self.history = []
        self.asked_finish, self.asked_ceiling = brief.finish, brief.ceiling
        self.well_choice = 0          # which ranked light-well position to use (raised when a layout fails)
        self.premium_cut = 0          # how many premium extras are left out (PREMIUM_EXTRAS order)
        self.dh_choice = 0            # which ranked double-height bay to use (past the last: light well)
        self.trim_back = 0            # spare bays added back after a smaller house shape failed
        self.changes = []             # what the orchestrator changed to make the design work (for the user)

    def _new_building(self):
        # Agents rewrite the brief they get (polygon plots rotate north_deg and replace roads / plot size with
        # local-frame values; CostAgent lowers finish / ceiling). Each round works on its own copy, so those
        # changes are never applied twice. Only _react changes self.brief between rounds.
        b = Building(copy.deepcopy(self.brief))
        b.rules = yaml.safe_load(open(RULES / f"{self.brief.municipality}.yaml", encoding="utf-8"))
        b.vastu = yaml.safe_load(open(RULES / "vastu.yaml", encoding="utf-8"))
        b.costs = yaml.safe_load(open(RULES / "costs.yaml", encoding="utf-8"))
        if self.brief.design_level == "premium":
            b.premium = yaml.safe_load(open(RULES / "premium.yaml", encoding="utf-8"))
            _merge(b.rules, b.premium.get("overrides", {}))
            for key, _ in PREMIUM_EXTRAS[:self.premium_cut]:      # extras left out after a failed layout
                b.premium.setdefault("program", {})[key] = False
        elif self.brief.design_level != "standard":
            raise BriefError(f"design_level must be standard or premium, not {self.brief.design_level}")
        return b

    def design_once(self, forced_full=(), seed=0):
        b = self._new_building()
        site, struct, day = SiteAgent(), StructureAgent(), DaylightAgent()
        site.run(b)
        if b.errors():
            return b
        struct.run(b)
        day.pre(b, well_choice=self.well_choice, dh_choice=self.dh_choice)
        ProgramAgent().run(b)
        b.trimmed = struct.trim_for_program(b, keep_back=self.trim_back)   # L / stepped shape if rooms are few
        if b.trimmed:
            b.light_wells, b.double_height, b.interior_cells = [], {}, []
            day.pre(b, well_choice=self.well_choice, dh_choice=self.dh_choice)
            ProgramAgent().run(b)
        for r in b.rooms:
            if r.id in forced_full:
                r.size = "full"
        if not LayoutAgent(day).run(b, seed=seed):
            return b
        VastuAgent().run(b)
        AccessAgent().run(b)
        day.post(b)
        OutdoorAgent().run(b)
        CodeCheckAgent().run(b)
        struct.check(b)
        CostAgent().run(b)
        return b

    def run(self):
        forced_full = set()
        b = None
        seed, retries = 0, 0
        for k in range(1, self.max_rounds + 1):
            b = self.design_once(forced_full, seed=seed)
            b.log.insert(0, f"===== design round {k} =====")
            self.history.append(b.log[:])
            errs = b.errors()
            if not errs:
                b.log.append(f"[Orchestrator] Design accepted in round {k}.")
                return b
            hints = [e.fix_hint for e in errs]
            access_only = all(h.startswith(("access:", "needs_light:")) for h in hints)
            if access_only and retries < 3:
                # door / route problem after merging: try another equally good layout before cutting rooms
                retries += 1
                seed = 17 * retries + 1
                b.log.append(f"[Orchestrator] Door/route problem in this layout -> re-solving with another "
                             f"layout (seed {seed}) before changing the program.")
                self.history[-1] += [b.log[-1]]
                continue
            changed = self._react(b, errs, forced_full)
            self.history[-1] += [l for l in b.log if l.startswith("[Orchestrator]")]
            if not changed:
                b.log.append("[Orchestrator] Cannot fix remaining errors automatically - see report.")
                return b
        return b

    def advice(self, b):
        """Plain-language changes the owner can make when no valid design was found."""
        if not b.errors():
            return []
        br, out = b.brief, []
        hints = [e.fix_hint for e in b.errors()]
        undersized = sorted({e.message.split(":")[0].split("_")[0] for e in b.errors()
                             if "below NBC 206 minimum" in e.message})
        # crowded = the rooms don't fit / connect; undersized = the grid bays themselves are too small
        crowded = any(h == "infeasible" or h.startswith(("no_place:", "access:", "needs_light:", "upsize:"))
                      or h == "too_small" for h in hints)
        attached = [s for s, k in b.side_kind.items() if k == "attached"]
        if undersized:
            out.append(f"The column bays on this plot are too small for the {', '.join(undersized)} "
                       f"(NBC 206 minimum size): the house needs more width after setbacks. Check that the "
                       "plot size and road width you entered are right.")
        if (crowded or undersized) and attached:
            sides = ", ".join(attached[:-1]) + (" and " if len(attached) > 1 else "") + attached[-1]
            out.append(f"The {sides} side{'s are' if len(attached) > 1 else ' is'} set as 'built close' (blank "
                       "wall, no windows). If the neighbour's house is not right on the boundary, set it as a "
                       "normal neighbour: it keeps a 1.5 m gap but that wall can have windows, so more of "
                       "the plan can be used.")
        if crowded and b.light_wells:
            out.append("Set Daylight to 'normal': no light well is needed, so one more bay can be used.")
        if crowded and br.vastu_mode == "strict":
            out.append("Set Vastu to 'prefer' so rooms can go outside their ideal zone when needed.")
        if crowded and br.kitchen_style == "open":
            out.append("Set the kitchen to 'closed': it then doesn't have to sit right next to the dining room.")
        if crowded and br.bedrooms > 1:
            out.append(f"Ask for fewer bedrooms (now {br.bedrooms}), or add a floor to fit them.")
        if "over_budget" in hints:
            out.append("Raise the budget, choose basic finish with no false ceiling, or build fewer floors now.")
        if "reduce_floors" in hints:
            out.append("Build fewer floors: the plot / road allows less height or floor area than asked.")
        if b.buildable is None or any("too small after setbacks" in e.message for e in b.errors()):
            out.append("The plot is too small after setbacks: check the plot size and road width you entered.")
        return out or ["Check the plot size, roads and neighbour sides you entered, then try again."]

    def _react(self, b, errs, forced_full):
        """Turn agent feedback into a change of the brief / program. Returns True if something changed."""
        br = self.brief

        def say(m):
            b.log.append(f"[Orchestrator] {m}")
            self.changes.append(m)
        hints = [e.fix_hint for e in errs]
        layout_failed = any(h == "infeasible" or h.startswith(("no_place:", "access:", "needs_light:"))
                            for h in hints)
        if "parking:open_sky" in hints and br.parking_mode == "inside":
            br.parking = "open_sky"
            say("Parking does not fit inside the house -> open-sky parking beside the house instead.")
            return True
        for h in hints:
            if h.startswith("upsize:"):
                rid = h.split(":", 1)[1]
                if rid not in forced_full:
                    forced_full.add(rid)
                    say(f"{rid} too small as half bay -> make it a full bay.")
                    return True
        if ("infeasible" in hints or "too_small" in hints) and b.building_height() > 10.0 and br.floors > 1:
            br.floors -= 1
            say(f"Above 10 m the bylaws need bigger setbacks and the plot becomes too narrow -> "
                f"{br.floors} floors (stays under 10 m, keeps the smaller setback).")
            return True
        if layout_failed and getattr(b, "trimmed", 0):
            add = max(1, (b.trimmed + 1) // 2)              # half of the dropped bays at a time
            self.trim_back += add
            say(f"The smaller house shape is too tight for every room with access & daylight -> adding back "
                f"{add} of the {b.trimmed} spare bay(s).")
            return True
        if layout_failed and b.double_height:
            # the double-height room can block the plan: try another front bay, then a light well
            self.dh_choice += 1
            cands = b.double_height.get("candidates", [])
            if self.dh_choice < len(cands):
                say(f"The double-height room in bay {b.double_height['cell']} blocks the layout -> trying bay "
                    f"{cands[self.dh_choice]} instead.")
            else:
                say("No double-height position works -> using a light well for the dark bays instead.")
            return True
        if layout_failed and b.light_wells:
            # the light well can block the plan (e.g. cut a narrow floor in two): move it before cutting rooms
            self.well_choice += 1
            if self.well_choice < len(b.well_candidates):
                say(f"The light well in bay {b.light_wells[0]} blocks the layout -> trying it in bay "
                    f"{b.well_candidates[self.well_choice]} instead.")
            else:
                say("No light-well position works -> leaving it out; the dark bays take the stair, "
                    "toilets and store, and every room still gets an outside window.")
            return True
        if layout_failed and br.design_level == "premium" and self.premium_cut < len(PREMIUM_EXTRAS):
            # premium extras are nice to have: leave them out one by one before touching Vastu or bedrooms
            while self.premium_cut < len(PREMIUM_EXTRAS):
                key, name = PREMIUM_EXTRAS[self.premium_cut]
                self.premium_cut += 1
                if b.premium.get("program", {}).get(key):
                    say(f"Premium extras don't all fit on this plot -> leaving out {name}.")
                    return True
        if layout_failed:
            if br.vastu_mode == "strict":
                br.vastu_mode = "prefer"
                say("Hard rules clash with strict Vastu -> relaxing Vastu to 'prefer'.")
                return True
            if br.bedrooms > 1:
                br.bedrooms -= 1
                say(f"Not enough room for every space with access & daylight -> {br.bedrooms} bedrooms.")
                return True
        if "over_budget" in hints:
            if br.floors > 1:
                br.finish, br.ceiling = self.asked_finish, self.asked_ceiling
                br.floors -= 1
                say(f"Still over budget -> build {br.floors} floor(s) now (future floors can be added later; "
                    "design the columns/footings for the full height).")
                return True
        if "reduce_floors" in hints and br.floors > 1:
            br.floors -= 1
            say(f"FAR / light plane exceeded -> {br.floors} floors.")
            return True
        return False

    @staticmethod
    def _check_no_nan(doc):
        """AutoCAD discards a whole DXF that has one 'nan' coordinate, so never save one."""
        import math
        for layout in [doc.modelspace(), *doc.blocks]:
            for e in layout:
                for k, v in e.dxf.all_existing_dxf_attribs().items():
                    vals = v if hasattr(v, "__iter__") and not isinstance(v, str) else [v]
                    if any(isinstance(x, float) and not math.isfinite(x) for x in vals):
                        raise ValueError(f"Drawing error: {e.dxftype()} on layer {e.dxf.get('layer', '?')} has an "
                                         f"invalid {k} ({v}). The DXF was not saved; please report this.")

    def draw(self, b, out_dir):
        out = owner_output_dir(b.brief, out_dir)
        path = out / f"{project_stem(b.brief)}.dxf"
        dr = DraftingAgent()
        doc = dr.run(b, str(path))
        ElevationAgent().run(b, doc.modelspace(), origin_y=-30.0)
        from .house_section import draw_house_section
        draw_house_section(b, doc)
        self._check_no_nan(doc)
        doc.saveas(str(path))
        from .rc_package import write_package
        b.rc_package = write_package(b, path)
        return path

    def build_etabs(self, b, out_dir, exe=None, attach=False, run=False, visible=False, load_standard="IS875", design=False):
        """Build the same building in ETABS through the ETABS API and save <name>.EDB in out_dir.
        Needs ETABS installed (and licensed) on this computer; raises ETABSError with a plain message if not."""
        from .agents.etabs import ETABSAgent
        path = owner_output_dir(b.brief, out_dir) / f"{project_stem(b.brief)}.EDB"
        summary = ETABSAgent().build(b, str(path), exe=exe, attach=attach, run=run, visible=visible,
                                     load_standard=load_standard, design=design)
        dxf = path.with_suffix(".dxf")
        if design and summary.get("rc_design") and dxf.exists():
            import json
            from .rc_package import write_package
            report_path = Path(summary["rc_design"]["report"])
            report = json.loads(report_path.read_text(encoding="utf-8"))
            columns = [r for r in report["iterations"][-1]["members"] if r["geometry"]["kind"] == "column"]
            initial = b.rules["structure"]["column_size"]
            final = max((r["width_mm"] / 1000 for r in columns), default=initial)
            revision = {"initial_column_m": initial, "final_column_m": final, "room_review": []}
            if final > initial + 1e-6:
                b.rules["structure"]["column_size"] = final
                for room in b.rooms:
                    if room.rect:
                        x0, y0, x1, y1 = room.rect
                        if min(x1-x0, y1-y0) - final < 0.9:
                            revision["room_review"].append(room.id)
                self.draw(b, out_dir)
            revision["note"] = ("Column footprints updated on the existing grid. Review room, door and stair "
                                "clearances and rerun analysis if grid positions change.")
            report["layout_revision"] = revision
            from .rc_package import check_footing_locations
            check_footing_locations(b, report)
            summary["layout_revision"] = revision
            summary["surface_foundation_checks"] = report.get("surface_foundation_checks", {})
            b.rc_package = write_package(b, dxf, report)
            report["development_length"] = b.rc_package["development_length"]
            report_path.write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
            summary["rc_package"] = b.rc_package
        return summary
