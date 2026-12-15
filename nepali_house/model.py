"""Shared building model. Every agent reads and edits this; no agent draws directly."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

SIDES = ("bottom", "right", "top", "left")  # plot-local drawing sides


@dataclass
class Road:
    side: str            # one of SIDES (drawing side of the plot)
    width: float         # existing road width, m
    main: bool = False   # main frontage (set by SiteAgent if not given)
    type: str = ""       # dead_end | inner | main | highway (rule file road_types); "" = default_road_type
    row: Optional[float] = None       # right-of-way (total width, m); overrides the road type's value
    setback: Optional[float] = None   # fixed front setback (m, from the plot edge); overrides everything


@dataclass
class Neighbour:
    side: str               # drawing side shared with another owner's plot
    attached: bool = False  # True = build wall on the boundary (0 setback) -> blank wall, no windows
    note: str = ""          # e.g. "3-storey house of Mr. X"


@dataclass
class Brief:
    name: str
    plot_depth: float = 0.0              # m, along drawing y (rectangular plots)
    roads: list[Road] = field(default_factory=list)
    neighbours: list[Neighbour] = field(default_factory=list)  # sides not listed and not road = neighbour, not attached
    north_deg: float = 0.0               # true north, clockwise from drawing +y (0 = north is up)
    # irregular plot: corners from the survey/naksa (m) + one entry per edge (corner i -> i+1):
    #   {kind: road, width: 4.0} | {kind: neighbour, note: ..} | {kind: neighbour, attached: true}
    plot_polygon: Optional[list] = None
    edges: Optional[list] = None
    point_names: Optional[list] = None   # names of the land points (A, B, ... or P1, P2, ...)
    units: str = "m"                     # units used in the brief (m | ft); drawings label in these units too
    plot_width: float = 0.0
    use_type: str = "residential"        # residential | mixed | rental_flats
    style: str = "urban"                 # urban | village (front verandah + balcony, back kitchen door, 9 ft floors)
    design_level: str = "standard"       # standard | premium (rules/premium.yaml: en-suites, walk-in closet, ...)
    floors: int = 2                      # full floors (ground = 1)
    terrace_floor: bool = True           # add top floor with stair cover (mumty), puja, open terrace
    vastu_mode: str = "prefer"           # strict | prefer | ignore
    bedrooms: int = 3                    # owner bedrooms (residential / mixed)
    wants_parking: bool = False          # old files: true = parking inside the house (same as parking: inside)
    parking: str = ""                    # none | inside (ground-floor bay) | open_sky (outdoor bay); "" = from wants_parking
    garden: bool = False                 # mini garden next to the parking (rules: site.garden in the rule file)
    footprint: str = ""                  # auto (L / stepped shapes when they help) | rectangle ("" = rule file)
    seismic_zone: float = 0.0            # NBC 105 zone factor Z for the site (0 = rule file), Table 4-5
    soil_type: str = ""                  # NBC 105 soil type A | B | C | D ("" = rule file), cl. 4.1.3
    importance: float = 0.0              # NBC 105 importance factor I (0 = rule file), Table 4-6

    @property
    def parking_mode(self):
        return self.parking or ("inside" if self.wants_parking else "none")
    # comfort, style and budget
    daylight: str = "high"               # high = habitable rooms must have an outside wall or light well
    daylight_strategy: str = ""          # double_height | light_well, for bays with no outside wall ("" = rule file)
    kitchen_style: str = "open"          # open (modern, open to dining, island if room allows) | closed
    ceiling: str = "gypsum"              # none | pvc | gypsum | wooden  (false ceiling)
    finish: str = "standard"             # basic | standard | premium
    budget_npr: float = 0.0              # 0 = no budget limit
    municipality: str = "kathmandu"
    owner: str = ""
    plot_area_local: str = ""            # e.g. "5-0-0-0 ropani" for cross-check
    plot_kitta: str = ""
    ward: str = ""
    allowable_bearing_kpa: float = 0.0
    foundation_depth_m: float = 1.5
    soil_unit_weight_kn_m3: float = 18.0
    bearing_verified: bool = False
    stair_waist_mm: int = 200


@dataclass
class Issue:
    agent: str
    severity: str        # error | warning | info
    message: str
    fix_hint: str = ""   # machine-readable hint the orchestrator can act on


@dataclass
class Room:
    id: str
    type: str            # living, kitchen, dining, master_bed, bed, toilet, stair, puja, store, shop, parking, family ...
    floor: int
    size: str = "full"   # full = one grid bay, half = half bay
    priority: int = 5    # 1 = must have ... 9 = drop first
    attach_to: Optional[str] = None   # e.g. toilet attached to a bedroom
    # filled by LayoutAgent
    cell: Optional[tuple[int, int]] = None
    slot: Optional[int] = None        # 0/1 for half rooms
    rect: Optional[tuple[float, float, float, float]] = None  # x0, y0, x1, y1 (m, plot coords)
    zone: Optional[str] = None
    vastu_score: Optional[int] = None


@dataclass
class Grid:
    xs: list[float]      # column-line x coordinates (m, plot coords)
    ys: list[float]      # column-line y coordinates

    @property
    def nx(self): return len(self.xs) - 1

    @property
    def ny(self): return len(self.ys) - 1

    def cells(self):
        return [(i, j) for i in range(self.nx) for j in range(self.ny)]

    def cell_rect(self, c):
        i, j = c
        return (self.xs[i], self.ys[j], self.xs[i + 1], self.ys[j + 1])

    def half_rect(self, c, s):
        x0, y0, x1, y1 = self.cell_rect(c)
        if (y1 - y0) >= (x1 - x0):           # split across the long side
            ym = (y0 + y1) / 2
            return (x0, y0, x1, ym) if s == 0 else (x0, ym, x1, y1)
        xm = (x0 + x1) / 2
        return (x0, y0, xm, y1) if s == 0 else (xm, y0, x1, y1)


@dataclass
class Building:
    brief: Brief
    rules: dict = field(default_factory=dict)
    vastu: dict = field(default_factory=dict)
    premium: dict = field(default_factory=dict)       # rules/premium.yaml (empty for standard design)
    # SiteAgent
    facing: str = ""
    side_facing: dict = field(default_factory=dict)   # drawing side -> compass
    setbacks: dict = field(default_factory=dict)      # drawing side -> m
    side_kind: dict = field(default_factory=dict)     # drawing side -> road | neighbour | attached
    window_sides: set = field(default_factory=set)    # drawing sides where windows are allowed
    road_cut: dict = field(default_factory=dict)      # rectangular plots: road side -> m kept for road widening
    outdoor: dict = field(default_factory=dict)       # OutdoorAgent: open land, parking bay, driveway, garden
    interior_cells: list = field(default_factory=list)
    buildable: Optional[tuple[float, float, float, float]] = None
    costs: dict = field(default_factory=dict)
    # StructureAgent
    grid: Optional[Grid] = None
    # DaylightAgent
    light_wells: list = field(default_factory=list)   # grid cells kept open to sky on all floors
    double_height: dict = field(default_factory=dict) # {"cell", "borrowed": [cells lit through it], "candidates"}
    footprint: list = field(default_factory=list)     # built bays (empty = every bay of the grid: a rectangle)
    windows: list = field(default_factory=list)       # dicts: floor, room, p0, p1, outward(side), kind
    cost: dict = field(default_factory=dict)          # CostAgent breakdown
    # polygon plots (local frame: house axis-aligned)
    plot_poly: Optional[list] = None
    plot_edges: Optional[list] = None
    buildable_poly: object = None
    plot_area_m2: float = 0.0
    open_space: Optional[tuple] = None
    local_rotation_deg: float = 0.0
    survey: Optional[dict] = None        # original survey points / transform, for the site plan
    # ProgramAgent / LayoutAgent
    rooms: list[Room] = field(default_factory=list)
    entrance: dict = field(default_factory=dict)      # {"room": id, "side": ..., "point": (x,y), "note": ...}
    # all agents
    issues: list[Issue] = field(default_factory=list)
    log: list[str] = field(default_factory=list)

    @property
    def n_floors(self):
        return self.brief.floors + (1 if self.brief.terrace_floor else 0)

    def floor_name(self, f):
        if self.brief.terrace_floor and f == self.n_floors - 1:
            return "TERRACE FLOOR"
        return ["GROUND FLOOR", "FIRST FLOOR", "SECOND FLOOR", "THIRD FLOOR", "FOURTH FLOOR"][f]

    @property
    def plot_area(self):
        return self.plot_area_m2 or self.brief.plot_width * self.brief.plot_depth

    def building_height(self):
        r = self.rules
        h = self.brief.floors * r["floor_height"]
        counts = r.get("mumty_counts_in_height", False)
        return h + (r.get("mumty_height", 0) if (self.brief.terrace_floor and counts) else 0)

    def rooms_on(self, f):
        return [r for r in self.rooms if r.floor == f]

    def add_issue(self, agent, severity, message, fix_hint=""):
        self.issues.append(Issue(agent, severity, message, fix_hint))

    def errors(self):
        return [i for i in self.issues if i.severity == "error"]
