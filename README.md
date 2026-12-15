# Multi-Agent System for Nepali-Style House Drawing

A Python multi-agent system that designs **Nepali residential houses** and draws them as **AutoCAD DXF**:
floor plans for every floor, four elevations, an opening schedule, a cost estimate and a design report.

Each agent is responsible for one part of the design: site and bylaws, structure, daylight, program, layout, Vastu, access,
code check, cost, drafting and elevations. An orchestrator runs the agents in turn and **re-designs when one of them reports a problem**.
Examples: a room is too small, Vastu clashes with the bylaws, the house is over budget, or the setbacks become larger above 10 m.

It follows the **Nepal building construction standards (भवन निर्माण मापदण्ड)**: the 2072 basic standards,
the KMC bylaws 2075 and NBC 206:2024. It also follows Vastu, daylight rules and the owner's budget.

> ⚠️ **Concept design only.** Before naksa pass, a registered (NEC) engineer must check every drawing
> against the current ward bylaws, and the structure needs an NBC 105 analysis.

---

## Not a programmer? Start here: the dashboard

Read the **[User Guide (PDF)](docs/User_Guide_Nepali_House_Drawing_System.pdf)**. It's a step-by-step report with screenshots and needs no programming.

1. Install Python from python.org (tick **Add python.exe to PATH**).
2. Double-click **`install.bat`** (one time).
3. Double-click **`start_dashboard.bat`**. The dashboard opens in your browser at http://localhost:8501.
4. **1. Land:** choose rectangle or irregular plot, m or ft, roads and neighbours. For irregular land, type the corner points; the map preview updates as you type.
5. **2. House:** choose use, style, floors, bedrooms, Vastu, kitchen, ceiling, finish and budget (lakh).
6. **3. Layout:** press **Design my house** to generate the plan. Continue through **Structural analysis**, **Reinforcement**, **Foundation design** and **Revision and drawings**.

To get new versions, double-click **`pull_new_updates.bat`** in your Git checkout. It downloads updates from the configured remote and stops if local changes prevent a safe update. Run `install.bat` afterward if dependencies changed.

![Dashboard: land](docs/images/dashboard_land.png)
![Dashboard: results](docs/images/dashboard_results.png)

Inputs can be saved and reopened as a house file (.yaml) from the left panel. You can still drag a house file onto `make_drawing.bat` instead of using the dashboard.

---

## Sample output

### City house: east-facing, 2 storeys + mumty, strict Vastu
![Urban plans](docs/images/urban_east_facing_plans.png)
![Urban elevations](docs/images/urban_east_facing_elevations.png)

### Mixed use: shop on the ground floor, family above (ground floor)
![Mixed use ground floor](docs/images/mixed_use_ground_floor.png)

### Irregular (polygon) plot: site plan in survey orientation + optimised house frame
![Polygon plot](docs/images/polygon_site_and_ground_floor.png)

### Corner plot measured in feet, two roads
![Corner plot in feet](docs/images/polygon_corner_feet.png)

### Village house: front verandah, balcony, stair + toilet core, kitchen back door
![Village plans](docs/images/village_plans.png)
![Village elevations](docs/images/village_elevations.png)
![Opening schedule](docs/images/village_opening_schedule.png)

### Premium house: L-shaped plan, double-height living room lights the inner bays
The rooms needed fewer bays than the grid, so the back-left corner is left open as a yard (an L-shaped house).
Ground floor: living room with a tall window (WT1). First floor: the bay above is open to below, with a railing;
the rooms around it get daylight through internal glazed openings. Also en-suites, walk-in closet and laundry.
![Double-height plans](docs/images/double_height_plans.png)
![Double-height front elevation](docs/images/double_height_elevation.png)

The DXF files and reports for these examples are in [`samples/`](samples/).

---

## Features

| Area | What it does |
|---|---|
| **ETABS model (ETABS API)** | Builds the designed building directly in ETABS and saves `<name>.EDB`. Starts from 350 x 350 mm columns (400 x 400 mm for five-storey models); drawings and ETABS use the same starting section, not an approved final size. NBC 105:2025 gives a 300 mm minimum dimension for covered earthquake-resisting columns plus a `20 x beam-bar diameter` joint condition; the NBC 205:2024 low-rise guide's two/three-storey examples use 350 mm columns. Includes fixed column bases, dog-legged stair waist shells, floor and mid-landings connected to slabs and column grid joints, and stair self-weight, step, finish, and live loads. Select `IS 875 (Part 2):1987` or `NBC 103` gravity live loads in the dashboard. IS 875 mode applies residential room and stair live loads, separate 4.5 kN stair patches (instead of stair UDL for that alternative), 0.35 kN/m horizontal and vertical alternatives for private dwelling balcony rails/landings, 0.75 kN/m alternatives for roof parapets, and 1.5 kN/m balcony-edge live load as an alternative to balcony UDL. Masonry wall, parapet, and railing dead weights are applied as frame line loads to supporting beams; wall openings are deducted. Unlisted room uses keep project values. Other special concentrated loads still need review. Seismic coefficients and combinations remain NBC 105, and concrete design uses IS 456:2000. ETABS is required on Windows; analysis is optional. |
| **Dashboard** | A three-step wizard for land, house details, and design/results. Next is blocked when required inputs are invalid, no road edge is marked, the plot boundary is invalid, or measured plot area differs from the optional lalpurja area by more than 5%. The land step shows the calculated area and suggests checking m/ft, boundary measurements/order, and the correct Hill (ropani-aana-paisa-daam) or Terai (bigha-kattha-dhur) record system. Includes live map preview, house-file loading/saving, cost options, warnings and downloads. |
| **Irregular plots** | Give the land points (any number, in m or ft) and describe each edge as road, neighbour or close wall. Each edge gets its own setback (road widening to the RoW + 1.5 m, height-based neighbour setback, 1 m for a close wall). The optimiser tries aligning the house frame to every edge (preferring the road) and keeps the largest regular rectangle inside the setbacks, within ground coverage and the aspect-ratio limit. Leftover land becomes open space / parking. A **site plan** is drawn in survey orientation with point coordinates, edge lengths, roads, the setback line and the house. |
| **Road and facing** | Works out which side the road is on and the compass facing from `north_deg`. Handles corner plots. Leaves land for road widening when the road is under 6 m RoW. |
| **Bylaws** | Road setback 1.5 m from RoW. Neighbour setback depends on height and use (1.5 / 2 / 3 / 5 m). Windows only where the setback is ≥ 1.5 m. Close or attached sides get a blank wall with columns 1 m inside. Also checks ground coverage 70/60 %, FAR, the 63.5° light plane and NBC 206 minimum room sizes and clear height. |
| **Use type** | `residential`, `mixed` (shops along the road, a separate residents' stair, a shop godown behind) and `rental_flats` (one self-contained flat per floor) |
| **Style** | `urban` (city house) or `village` (8' front verandah with steps, balcony above it, decorative gable, stair + toilet core at the back, kitchen with a back door, pooja room upstairs, 9 ft floors, 9" outer and 5" inner walls) |
| **Vastu** | A 3×3 grid fixed to true north. Each room type has scores for each zone, the main door goes toward the preferred end of the road wall, and there are `strict` / `prefer` / `ignore` modes. Code and structure rules always come first. |
| **Daylight** | Windows add up to 20 % of floor area. They prefer north and east walls, avoid the west, keep clear of columns and doors, can open onto a verandah or light well, and toilets get ventilators. Every habitable room also gets a window on each of its other free outside walls. **Bays with no outside wall:** by default the ground-floor living room becomes a **double-height room** (open to the first floor, railing round the opening) with **tall windows** (0.9 m sill, head just under the first-floor slab, about 5.4 m). A window lights about 2 x its head height deep (ASHRAE 90.1 sidelighted area), so the dark bays next to it get daylight through internal glazed openings on both floors. Used for family houses of 2+ floors; otherwise, or if it can't give a workable plan, or with `daylight_strategy: light_well`, a light well is used. |
| **Structure** | A regular column grid (span ≤ 4.5 m) is laid out first and rooms snap to it. The stair sits in the same bay on every floor. Warnings for soft storeys (shops), stair-core torsion, plan aspect ratio and stair geometry. |
| **Circulation** | Every floor must be one connected route from the entrance or stair, built into the solver as a flow model. The stair is entered only at its floor-level end. Door swings never clash with each other, the stair or fixtures, and doors keep 300 mm from columns. |
| **Modern kitchen** | Open to the dining room, with an L-counter, island, sink under the window and hob. Every fixture stays clear of door swings and of the 1.2 m landing in front of each door, and the island needs a 1.0 m aisle. |
| **Premium design** | `design_level: premium` (or **Design level: Premium** in the dashboard) adds an en-suite toilet to every bedroom, a walk-in closet off the master bedroom and a utility / laundry room off the kitchen, with ~10 ft ceilings (3.15 m floors, 175 mm risers), 1.0 m stair flights, 25% window area, windows up to 10 ft wide and a 4'-0" main door. Bedrooms and the living room smaller than the premium sizes get a warning. If the plot can't fit the extras, they are left out one by one (utility, closet, extra en-suites) before any bedroom is cut. Every value is in `rules/premium.yaml`, with sources. |
| **House shape** | The house is a set of bays of one regular column grid, so it can be an L, T or stepped shape (`footprint: auto`, the default; `rectangle` keeps the old behaviour). On an irregular plot the grid can cover all the land inside the setbacks and the house uses every bay that fits (an L-shaped test plot got 196.8 m2 instead of 151.2 m2 for the largest rectangle). When the rooms need fewer bays than the grid has, spare back corners are left open as yard / garden; if that layout fails, bays are added back. Outside walls in an L's inner corner get windows only with 1.5 m to the boundary and 3 m to the house's own other wing. L shapes are checked for re-entrant corners (NBC 105:2020 cl. 5.5.2.2: a projection > 15% of the plan size in a direction = irregular in that direction; a separation joint or 3D analysis is advised). Values in `footprint:` in the rule files. |
| **Road types** | Each road can say what it is, and gets that type's right-of-way (RoW) and setback from the rule file. `dead_end`: tole lane up to 50 m, RoW 3 m + 1.0 m setback. `inner`: inner road over 50 m, RoW 4 m + 1.5 m (both KMC bylaw 2075). `main`: main road, RoW 6 m + 1.5 m (2072 basic standards; used when no type is given). `highway`: enter its RoW from the Department of Roads. A `row:` or fixed `setback:` on a road still overrides the type. On a 4 m road the front setback is 1.0 / 1.5 / 2.5 m for dead-end / inner / main. |
| **Parking and mini garden** | `parking: inside` puts a car bay on the ground floor on a road side (if the floor is full, open sky is used instead); `parking: open_sky` puts a 2.5 x 5.0 m bay on open land touching the road, and if there is no room the house is made a little smaller on the side that costs the least floor area. `garden: true` adds a mini garden (3-20 m2, at least 1 m wide) touching the parking or its driveway, never on the driveway or the entrance path. Kathmandu: on plots over 4 aana, 20% of the plot must be usable for parking, setback land outside the RoW counting (KMC building standard 2080). Both are drawn on the ground-floor plan. |
| **Budget** | Prices every finish (basic / standard / premium) × false ceiling (none / PVC / gypsum / wooden) combination and chooses the best one within budget. If even the cheapest is over budget, it drops a floor. |
| **Drawing (DXF)** | Plot, road, setbacks, grid with bubbles and dash-dot centre lines, columns, double-line walls, doors with swings, windows, tags (D1, W1, V1), opening schedule, stair with UP/DN, beds, WCs, kitchen, false-ceiling outline, dimension chains in ft-in, north arrow, title block |
| **Elevations** | Front, right, back and left, projected from the same model: windows with chajja, doors, shop shutters, verandah posts, balcony railing, gable, floor levels, parapet, mumty |

---

## Agents

```
Brief (YAML, or free text via Claude)
  │
  ▼
SiteAgent ─► StructureAgent(grid) ─► DaylightAgent(pre) ─► ProgramAgent ─► LayoutAgent (OR-Tools CP-SAT)
  ─► VastuAgent(main door) ─► AccessAgent(doors, stair, route) ─► DaylightAgent(windows)
  ─► CodeCheckAgent ─► StructureAgent(check) ─► CostAgent
  │
  ├─ errors? ─► Orchestrator changes the brief / program and runs again
  ▼
DraftingAgent (plans, tags, schedule) + ElevationAgent (4 elevations) ─► DXF + report
```

| Agent | File | Job |
|---|---|---|
| SiteAgent | `agents/site.py` | Road side, facing, setbacks, which walls may have windows, aana conversion |
| (plot polygon) | `agents/plot_polygon.py` | Edge setbacks, buildable polygon, best house frame (orientation + largest rectangle), which plot edge each wall faces |
| StructureAgent | `agents/structure.py` | Column grid (8' front bay in village style), frame checks |
| DaylightAgent | `agents/daylight.py` | Dark bays and light wells, window sizing and placement |
| ProgramAgent | `agents/program.py` | Rooms on each floor for the use type and style |
| LayoutAgent | `agents/layout.py` | CP-SAT placement of all floors together: frontage, Vastu, daylight, access, connected circulation, stair end, open kitchen, stacked toilets |
| VastuAgent | `agents/vastu.py` | Main door position and Vastu report |
| AccessAgent | `agents/access.py` | Stair openings, clash-free doors, archways, kitchen back door, reachability, leftover space → godown / study / store |
| CodeCheckAgent | `agents/code_check.py` | NBC 206 sizes, ground coverage, FAR, light plane, window setbacks, stair fit |
| OutdoorAgent | `agents/outdoor.py` | Open land around the house: entrance path, open-sky or inside parking with its driveway, mini garden next to the parking, KMC 20% parking share |
| CostAgent | `agents/cost.py` | Finish × ceiling options, fitting the budget |
| DraftingAgent | `agents/drafting.py` | DXF plans, tags, schedule, dimensions, title block |
| ElevationAgent | `agents/elevation.py` | Four elevations |
| BriefAgent (optional) | `agents/brief_llm.py` | Free-text brief → structured brief with Claude |

---

## Install and run

```bash
git clone https://github.com/poudelavik1/Nepali-Ghar
cd Nepali-Ghar
pip install -r requirements.txt

python -m streamlit run dashboard.py                        # dashboard (or start_dashboard.bat)
python -m nepali_house examples/east_facing_residential.yaml -o out --png
python -m nepali_house examples/south_facing_mixed.yaml     -o out --png
python -m nepali_house examples/village_house.yaml          -o out --png
python -m nepali_house examples/premium_family_house.yaml   -o out --png
python -m nepali_house examples/polygon_plot_metres.yaml    -o out --png
python -m nepali_house examples/polygon_corner_plot_feet.yaml -o out --png
```

The program builds the ETABS model automatically when an installation is found. To specify its location, use `--etabs "C:\Program Files\Computers and Structures\ETABS 21"`. Use `--etabs-attach` for the ETABS you have open and `--etabs-run` to run the analysis. Set the gravity load basis with `--etabs-load-standard IS875` (default) or `NBC103`. ETABS requires a Windows installation and license.

```bash
python -m nepali_house examples/south_facing_mixed.yaml -o out --etabs --etabs-run
```

For preliminary concrete member checks, use `--etabs-design` or run Structural analysis in the dashboard. This runs analysis and up to six design iterations, increasing failed section groups and analysing each revised model. The saved `<name>_RC_checks.json` records trial sizes, ETABS reinforcement demands, suggested bars and links, errors and warnings for each iteration. Column footprints in the DXF are updated to the revised size on the existing grid.

The screening uses ETABS concrete frame design and selected dimensional and reinforcement limits from [NBC 105:2025 Annex A](https://ebps.kathmandu.gov.np/UploadFiles/NBC_105_2025_Sesmic_Design.pdf). Suggested reinforcement is not assigned to the model. A structural engineer must verify capacity design shear, confinement, joints, strong column weak beam behaviour, anchorage, serviceability, slabs and foundations before construction. An unresolved screen requires manual review and redesign.

Each run writes its files under `out/<owner>/`. When the owner is blank, the project name is used for the folder. The dashboard and command line use the same folder.

- `<name>.dxf` contains the drawing.
- `<name>_plans.png` and `<name>_elevations.png` contain snapshots.
- `<name>_report.md` contains the design report.
- `<name>_RC_calculations.tex` and `<name>_RC_calculations.pdf` contain the concrete calculations, labelled section figures and trial beam link schedules.
- `<name>_foundation_staircase.dxf` contains the foundation and staircase sheets. These sheets also appear in the main DXF.
- The input file is saved in the folder alongside the drawing.
- `<name>.EDB` is saved there when ETABS is available. The RC checks report is saved there when design screening is enabled.
- `<name>.png` is an additional full preview with `--png`.

### Foundation arrangement rules

1. Screen the centered trial pads against the plot outline and each other. Use 300 mm of clear edge-to-edge distance as the project screening trigger for both checks. These values are planning assumptions.
2. Where a trial pad crosses the property line or has less than the screening clearance, look for a clear grid-aligned strap running inward to an interior pad. If one is unavailable, leave the alignment pending for engineering review.
3. Where adjacent trial pads overlap, touch, or have less than 300 mm clear, group the affected columns for a combined footing. Where the group also meets the boundary trigger, flag a boundary-constrained combined footing and verify that the shared base lies inside the property.
4. Carry the `SF` and `CF` marks into the dashboard, calculation book, and foundation DXF. Keep the isolated pad checks visible as trial inputs. Size and verify the selected arrangement, including soil bearing, settlement, concrete strength, and reinforcement, before issuing construction details.
5. Draw each combined footing as one rectangular trial outline with the column symbols inside it. Draw each grid-aligned strap with two solid edges and leave unresolved supports without a beam outline.
6. Screen combined footing bearing using concurrent service load cases and the entered gross allowable bearing pressure. Use IS 1904:2021 and IS 6403:1981 for geotechnical review. The IS 456:2000 gravity punching check uses the direct contribution at interior square columns. Complete the Clause 34 concrete design, including flexure, one-way shear, punching with moment transfer and development length, before detailing reinforcement. The workflow retains the Nepal seismic load cases and review requirements.
7. If a straight strap is unavailable, keep an isolated pad as a review option when its trial footprint lies within the plot. Confirm surveyed clearance, room for excavation and formwork, bearing and settlement. If two or more unresolved edge columns share a grid row, screen rectangular combined trials along that row, including adjacent available columns where feasible. Reject footprints that conflict with the plot or other footings, and report any loss of full soil contact or excess bearing pressure. Keep these alternatives pending until an engineer selects and designs one.

When ETABS is available, member design and sizing iterations run by default and populate the trial beam and column details. Use `--no-etabs-design` to skip that analysis. Without ETABS results, the sheets mark reinforcement as pending. The PDF is compiled from LaTeX when `pdflatex` or `xelatex` is available, with a PDF renderer as a fallback. Trial details require engineer review, including anchorage, confinement, joints, slabs, stairs and foundations.

To render a zoomed preview of part of a DXF:

```bash
python tools/preview.py "out/Ram Sharma/Sharma_Niwas.dxf" gf.png --window -3 17 -2 19
```

To use a free-text brief (needs `pip install anthropic` and `ANTHROPIC_API_KEY`):

```bash
python -m nepali_house my_brief.txt --llm -o out
```

---

## Writing a brief

```yaml
name: Sharma Niwas
owner: Ram Sharma
plot_width: 11.6            # m (drawing x)
plot_depth: 16.45           # m (drawing y)
plot_area_local: "0-6-0-0 ropani"   # cross-check with lalpurja (or "0-1-5 bigha")
north_deg: 0                # true north, clockwise from drawing +y
roads:
  - {side: right, width: 4.0, type: inner}   # side: bottom | top | left | right; type: see Road types above
neighbours:
  - {side: left, note: "Mr. Thapa"}
  - {side: bottom, attached: true}    # built close: blank wall, columns 1 m inside
use_type: residential       # residential | mixed | rental_flats
style: urban                # urban | village
design_level: standard      # standard | premium (rules/premium.yaml)
municipality: kathmandu     # rule file in nepali_house/rules/ (kathmandu | gaupalika)
floors: 2
terrace_floor: true         # stair cover (mumty) + terrace
bedrooms: 3
parking: none               # none | inside (ground-floor bay) | open_sky (bay beside the house)
garden: false               # true = mini garden next to the parking
vastu_mode: strict          # strict | prefer | ignore
daylight: high              # high | normal
daylight_strategy: double_height   # double_height | light_well (bays with no outside wall)
footprint: auto             # auto (L / stepped house when it helps) | rectangle
kitchen_style: open         # open (modular, island) | closed
ceiling: gypsum             # none | pvc | gypsum | wooden
finish: standard            # basic | standard | premium
budget_npr: 14000000        # 0 = no limit
```

### Irregular plot (polygon) brief

```yaml
units: m                      # m or ft - every length in this brief (points, road width, row, setback)
points:                       # land corners from the survey / naksa, in order around the plot
  - {name: A, x: 0.00,  y: 0.00}       # or {name: A, E: ..., N: ...}
  - {name: B, x: 13.80, y: -1.60}
  - {name: C, x: 15.20, y: 14.90}
  - {name: D, x: 6.00,  y: 17.60}
  - {name: E, x: -0.90, y: 13.20}
edges:                        # one per edge: AB, BC, CD, DE, EA
  - {kind: road, width: 4.0, row: 6.0}        # road width + required right-of-way (road offset)
  - {kind: neighbour, note: "Mr. Maharjan"}
  - {kind: neighbour, setback: 2.0}           # force a setback on this edge
  - {kind: neighbour, attached: true}         # built close: blank wall, columns 1 m inside
  - {kind: neighbour}
north_deg: 0                  # true north, clockwise from the survey +y axis
```

The floor plans are drawn square to the house (the plot boundary shows around it). The site plan
shows the land as surveyed. See `examples/polygon_plot_metres.yaml` and `examples/polygon_corner_plot_feet.yaml`.

---

## Rules (edit the YAML, not the code)

| File | Contents |
|---|---|
| `nepali_house/rules/kathmandu.yaml` | City rules, with sources: 2072 basic standards, KMC 2075, NBC 206:2024. Includes the `clearances:` walking-space rules (door landing, kitchen aisle). |
| `nepali_house/rules/gaupalika.yaml` | Rural / village rules: 9 ft floors, 9" outer and 5" inner walls |
| `nepali_house/rules/premium.yaml` | Premium design level, applied on top of the municipality file: extra rooms, floor height, stair flight width, room size targets, window area, main door. Good practice from design guidance (sources listed in the file), not a code; it never loosens a bylaw. |
| `nepali_house/rules/vastu.yaml` | Zone scores for each room type and the main-door rule for each facing |
| `nepali_house/rules/costs.yaml` | NPR per sq ft for each finish level, false-ceiling rates, modular kitchen allowance (2026 planning rates) |

Walking-space rules (in both rule files):

```yaml
clearances:
  door_approach_depth: 1.2   # clear floor in front of every door
  door_approach_side: 0.3    # extra clear width each side of the door
  kitchen_aisle: 1.0         # counter to island / opposite fixture
  open_edge_clear: 0.9       # along open kitchen-dining / archway edges
```

Ward and zone values (FAR, road class RoW, whether the mumty counts in building height) vary by municipality.
Copy a rule file, edit it, and set `municipality:` in the brief.

---

## Structural dashboard workflow

The dashboard guides you through Land, House, Layout, Structural analysis, Reinforcement, Foundation design,
and Revision and drawings.
Generate the layout first, then run the ETABS analysis and sizing. ETABS 21 and its licensed API are required for
analysis results. The reinforcement stage shows beam and column sizing iterations, preliminary floor and stair
flexure screens, and isolated footing trials. The foundation stage accepts gross allowable bearing, founding depth
and backfill unit weight. The illustrative defaults are 150 kPa, 1.5 m and 18 kN/m³. Replace them with site
geotechnical values and confirm their source. Unverified values remain marked as assumed.

Footing trials screen full-contact bearing, flexure, one-way shear and punching using ETABS reactions. Missing or
failed checks remain pending. Settlement, sliding, moment transfer, anchorage, ties and boundary solutions require
professional design review. Stair reinforcement is shown only when the flexure screen finds a trial arrangement.

The analysis reports story drift against NBC 105:2025 ULS and SLS limits, modal periods and cumulative X/Y mass
participation. The model uses equivalent-static seismic loads. Modal participation is diagnostic and a full response
spectrum analysis, where required, needs separate setup. The empirical period is reported for comparison with the
required translational Rayleigh calculation. Column sizing changes update the drawn column footprints on the
existing grid. Review room and stair clearances after resizing. Grid relocation requires a new layout and analysis.

The owner’s output folder contains the DXF, plan and elevation PNG snapshots, ETABS model, calculation PDF, editable
LaTeX and JSON results. All reinforcement and footing outputs are preliminary. Foundation ties, settlement, shear,
ductile detailing, joint capacity, serviceability and local approval require a qualified structural engineer.

### Structural drawing sheets

Open the main DXF and look below the architectural drawings for the numbered structural sheets. Follow the
same beam mark between the framing plan, reinforcement plan, longitudinal detail and section.

| Sheet prefix | Contents |
|---|---|
| `S` | Framing plan for each storey, with grid references and beam and column marks |
| `BR` | Separate top- and bottom-bar plans for each storey, with individual bars and a beam schedule |
| `BL` | Longitudinal beam details with stirrups along the span and a matching cross-section beside each detail |
| `GE` | Full-height beam and column reinforcement elevations along the X and Y grid lines, with clear spans and stirrup zones |
| `BS` and `CS` | Boxed beam and column sections with bar quantities, diameters, and rounded stirrup and hoop outlines |
| `F` and `ST` | Gridded footing plan, footing sections and schedule, plus staircase reinforcement plans and sections |
| `A-01` | Developed building section with the staircase, landings, stair-head roof and terrace exit |

Beams running in the same direction along a grid line on one storey share a section and a reinforcement
schedule. The trial uses the governing top, bottom and transverse steel demands across the beams in that
group. X and Y grid lines and different storeys are screened independently.

Beam stirrups are closer where the end-zone and demand checks require it. The middle spacing can increase
when the spacing and demand screens permit it. The current screen checks a whole-grid-line demand envelope
and retains the end spacing when the saved results include transverse torsion demand. Pasal Ghar's trial
therefore shows 75 mm centres throughout. Station-specific bar cutoffs and anchorage require detailed design.
See the [beam drafting rules](docs/beam_drafting_rules.md) and [beam and column detailing notes](docs/rc_section_detailing.md).

## Limits and roadmap

- The ETABS model is a starting point. Verify site seismic values, structural system, loads, analysis method and all NBC 105:2025 requirements. Ground-floor walls are assumed to sit on the foundation (no plinth beam in the model).

- L / stepped houses are built from whole grid bays; there are no angled walls, and the elevations show each face's outline without depth.
- Rooms are whole bays, half bays or merged bays of the grid. There are no L-shaped rooms yet.
- The dog-legged stair takes one bay; the checker warns when the bay is too short for comfortable risers.
- Costs are per-sq-ft planning rates, not a BOQ.
- The solver can return a different but equally valid layout on each run. If a layout fails the door / route check, up to 3 other layouts are tried automatically.
- Planned: sloped (CGI / tile) roofs for hill villages, cantilever balconies with checks, section drawings, IFC export, OpenSeesPy export of the frame.

---

## Changelog

- **v0.13**: **ETABS API instead of the .e2k file**: the model is built directly in ETABS through the ETABS API (`comtypes`) and saved as `.EDB`. The dashboard has an ETABS location box (ETABS.exe or its folder, found automatically), a **Build ETABS model** button and options to use the open ETABS and to run the analysis; the command line has `--etabs [PATH]`, `--etabs-attach` and `--etabs-run`. The .e2k writer, `etabs_version` and `--etabs-version` are removed (old house files with `etabs_version` still load). Checked with ETABS 21: NBC base shear = Cd x seismic weight.
- **Stair and Indian gravity loads**: ETABS now includes inclined stair waist shells, floor and mid landings, fixed supports at the stair base, floor-level landing joints at adjacent slab elevations, stair step/finish dead loads, and stair live loads. Dashboard and CLI can select IS 875 (Part 2):1987 residential gravity loads; the 3.0 kN/m² stair UDL and separate 4.5 kN / 0.3 m patch alternatives are modeled. NBC 105 seismic settings remain in use.
- **Stair-to-column joints**: floor and mid-landing outside edges extend to the stair-bay column grid; support columns are split at the mid-landing elevations so the stair shells share ETABS joints with the columns. The dashboard reports the number of stair-column joints.
- **Nepal column start size and IS 875 frame loads**: the project starts from 350 x 350 mm columns (400 x 400 mm for five-storey houses) consistently in drawings and ETABS; final dimensions must satisfy the site-specific NBC 105:2025 design and joint-bar conditions. IS 875 mode applies wall/parapet/rail dead loads to beams, separate horizontal and vertical parapet load alternatives (0.35 kN/m at dwelling balcony rails/landings, 0.75 kN/m on roof parapets), and balcony-edge live load as an alternative to balcony UDL. The dashboard guides users through land, house and design steps and blocks a >5% cadastral-area mismatch until checked.
- **v0.12**: **.e2k for your ETABS version**: 9.7, 16, 17, 18, 19, 20, 21, 22 (`etabs_version`, `--etabs-version`, dashboard). Formats checked against real exports of each version; ETABS 9.7 written in its own text format. Diaphragm also assigned on every joint (read by every version).
- **v0.11**: **NBC 105:2020 in the ETABS model**: seismic user coefficients for ULS and SLS with ±0.1b eccentricity, cracked-section modifiers, mass source per Table 5-1 (roof live nil, storage 0.6), ULS and SLS combinations; site values in the rule files, brief and dashboard; seismic section in the report. Re-entrant corner check now follows NBC 105:2020 cl. 5.5.2.2 (one direction is enough). e2k keywords corrected to match ETABS 21 exports (materials, concrete sections, area loads `UNIFF`, slab diaphragm `DIAPH`, `MASSSOURCELOAD`, `TITLE2`); duplicate beam section fixed.
- **v0.10**: **ETABS model output** (`<name>.e2k`, `agents/etabs.py`). Grids, storeys, M20 / Fe500 materials, column / beam / slab sections, the frame on the actual footprint, slab openings, wall / finish / live loads taken from the designed plan, load cases, mass source and NBC 105 combinations. It's written next to every DXF, with a download button in the dashboard. The EQX / EQY patterns are left for you to give their NBC 105 coefficients in ETABS.
- **v0.9**: **House shape follows the plot / the rooms** (`footprint: auto | rectangle`): L / T / stepped houses as a set of grid bays, polygon plots fill the land inside the setbacks, spare back corners left open when rooms are few, per-wall window rules for inner corners, re-entrant corner check, walls / columns / parapet / site plan drawn for any outline.
- **v0.8**: **Double-height living room** with tall windows instead of a light well for bays with no outside wall (`daylight_strategy`, rule file `daylight_design`), borrowed light through internal glazed openings, extra windows on every free outside wall, tall windows (WT1) in the schedule and elevations, open-to-below bay with railing on the first floor.
- **v0.7**: **Road types** per road (`dead_end` / `inner` / `main` / `highway`, KMC bylaw 2075 and the 2072 basic standards) with their own right-of-way and setback; untyped roads stay `main`. **Parking options** `none` / `inside` / `open_sky` (open-sky bay 2.5 x 5.0 m, room made beside the house when needed) and a **mini garden** next to the parking, drawn on the ground-floor plan; Kathmandu 20% parking share check (KMC 2080). New OutdoorAgent.
- **v0.6**: **Premium design level** (`design_level: premium`, `rules/premium.yaml`): en-suite toilet for every bedroom, walk-in closet, utility / laundry room, ~10 ft ceilings, 1.0 m stair flights, 25% window area, 4'-0" main door and premium room-size targets. New example `examples/premium_family_house.yaml` (sample in `samples/Shrestha_Residence.dxf`). Also: the stair bay is sized for a full dog-legged stair; a light well that blocks the layout is moved before rooms are cut; the dashboard says what was changed and what you can change; empty road widths are caught; drawings are saved as DXF R2000 (AutoCAD 2000 and later); rectangular plots over 250 m2 now keep to the 60% ground coverage.
- **v0.5**: **Dashboard** (`start_dashboard.bat` / `dashboard.py`) replaces hand-editing house files. It has tabs for Land, House and Design and results, a live map preview of the plot, drawing previews, cost options, warnings and downloads, and save / load of house files. The user guide (PDF) was rewritten around the dashboard. Fix: an empty design is no longer reported as success.
- **v0.4.2**: The user guide was rewritten as a formal report (title page, contents, lists of tables and figures, abbreviations, numbered chapters, references), in Times New Roman with justified 1.5 spacing. Published as PDF.
- **v0.4.1**: Added a PDF user guide for non-programmers, `install.bat` / `make_drawing.bat` (drag-and-drop) and two commented fill-in templates (`MY_HOUSE.yaml`, `MY_IRREGULAR_PLOT.yaml`). Fix: living, dining and family rooms no longer need a door of their own (they're open spaces reached through archways), which made some layouts fail.
- **v0.4**: Irregular plots. Land points can be named and given in **m or ft**. Each edge has a type (road with width, RoW and setback offsets; neighbour; close wall) and gets its own setback. The house frame is orientation-optimised to fit the buildable polygon within ground coverage. Windows are checked against the edge each wall actually faces. A new **site plan** shows points, coordinates, edge lengths, roads, the setback line, the house and the open space. Requires `shapely`.
- **v0.3.2**: New rule, walking space at doors. Every door gets a clear landing in front of it (default 1.2 m deep, door width + 0.3 m each side), and counters, beds, WCs and islands must stay out of it. Kitchen aisle 1.0 m, and a 0.9 m strip kept clear along open kitchen / archway edges. Values are in `clearances:` in the rule files.
- **v0.3.1**:
  - Fix: kitchen counters, sink, hob and island no longer overlap door swings, including the village kitchen's back door. Counters are clipped to the free stretch of each wall, and the island needs a 900 mm aisle.
  - Fix: when a layout fails the door / route check, the orchestrator now tries other equally good layouts (new solver seed) before removing rooms.
- **v0.3**: Village style based on a real village-house drawing: front verandah with steps, balcony above it, gable, stair + toilet core, kitchen back door, pooja room upstairs, 9 ft floors, 5" partitions. Also added opening tags with a schedule, grid dimension chains and four elevations.
- **v0.2**: Connected circulation (flow model), stair entered only at its floor-level end, clash-free door swings, fixtures placed clear of doors, doors kept off columns, shop godown, dash-dot centre lines.
- **v0.1**: First multi-agent pipeline: bylaws, Vastu, daylight, budget, plans and elevations.

## License

See [LICENSE](LICENSE).
