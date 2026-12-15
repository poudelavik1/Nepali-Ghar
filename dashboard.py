"""Nepali House Drawing System - dashboard.

Start with start_dashboard.bat (or: python -m streamlit run dashboard.py).
Fill in the land and the house you want, press "Design my house", download the drawings.
"""
import io
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st
import yaml

from nepali_house.orchestrator import ROAD_TYPES, BriefError, Orchestrator, brief_from_dict
from nepali_house.report import write_report, render_snapshots
from nepali_house.output_paths import owner_output_dir, project_stem
from nepali_house.units import parse_local_area, m2_to_aana

ROOT = Path(__file__).parent
RULES = ROOT / "nepali_house" / "rules"
OUT = ROOT / "out"
SIDES = ["bottom", "right", "top", "left"]
FT = 0.3048

st.set_page_config(page_title="Nepali House Drawing System", layout="wide")

# ----------------------------------------------------------------------------- defaults / loading
DEFAULT = yaml.safe_load(open(ROOT / "MY_HOUSE.yaml", encoding="utf-8")) if (ROOT / "MY_HOUSE.yaml").exists() else {}


def municipalities():
    return sorted(p.stem for p in RULES.glob("*.yaml") if p.stem not in ("vastu", "costs", "premium"))


def letters(n):
    return [chr(65 + i) if i < 26 else f"P{i + 1}" for i in range(n)]


def load_into_state(d):
    """Put a house-file dict into the widgets' session state."""
    s = st.session_state
    for k in ("name", "owner", "plot_kitta", "ward", "plot_area_local"):
        s[k] = str(d.get(k, "") or "")
    s["units"] = d.get("units", "m")
    s["units_prev"] = s["units"]          # what the numbers in the form are in (see convert_units)
    s["north_deg"] = int(round(float(d.get("north_deg", 0)))) % 360
    pts = d.get("points") or d.get("plot_polygon")
    if pts:
        s["plot_type"] = "Irregular (corner points)"
        rows = []
        for i, p in enumerate(pts):
            if isinstance(p, dict):
                rows.append({"name": str(p.get("name", letters(len(pts))[i])), "x": float(p.get("x", p.get("E", 0))),
                             "y": float(p.get("y", p.get("N", 0)))})
            else:
                rows.append({"name": letters(len(pts))[i], "x": float(p[0]), "y": float(p[1])})
        s["points_df"] = pd.DataFrame(rows)
        edges = d.get("edges", [])
        s["edges_df"] = pd.DataFrame([{
            "kind": e.get("kind", "neighbour"), "type": e.get("type") or "main", "width": e.get("width"),
            "row": e.get("row"),
            "setback": e.get("setback"), "attached": bool(e.get("attached", False)), "note": e.get("note", "")}
            for e in edges])
    else:
        s["plot_type"] = "Rectangle"
        s["plot_width"] = float(d.get("plot_width", 10.0))
        s["plot_depth"] = float(d.get("plot_depth", 16.0))
        roads = {r["side"]: r for r in d.get("roads", [])}
        nbs = {n["side"]: n for n in d.get("neighbours", [])}
        s["sides_df"] = pd.DataFrame([{
            "side": sd, "kind": "road" if sd in roads else "neighbour",
            "road width": float(roads[sd]["width"]) if sd in roads else None,
            "road type": (roads.get(sd, {}).get("type") or "main"),
            "row": roads[sd].get("row") if sd in roads else None,
            "attached": bool(nbs.get(sd, {}).get("attached", False)),
            "note": nbs.get(sd, {}).get("note", "")} for sd in SIDES])
    for k, dv in (("use_type", "residential"), ("style", "urban"), ("municipality", "kathmandu"),
                  ("vastu_mode", "prefer"), ("daylight", "high"), ("kitchen_style", "open"),
                  ("ceiling", "gypsum"), ("finish", "standard"), ("design_level", "standard")):
        s[k] = d.get(k, dv)
    s["floors"] = int(d.get("floors", 2))
    s["bedrooms"] = int(d.get("bedrooms", 3))
    s["terrace_floor"] = bool(d.get("terrace_floor", True))
    s["parking"] = d.get("parking") or ("inside" if d.get("wants_parking") else "none")
    s["garden"] = bool(d.get("garden", False))
    s["daylight_strategy"] = d.get("daylight_strategy") or "double_height"
    s["footprint"] = d.get("footprint") or "auto"
    s["seismic_zone"] = float(d.get("seismic_zone") or 0.35)
    s["soil_type"] = str(d.get("soil_type") or "D").upper()
    s["importance"] = float(d.get("importance") or 1.0)
    for k, default in (("allowable_bearing_kpa", 0.0), ("foundation_depth_m", 1.5), ("soil_unit_weight_kn_m3", 18.0)):
        s[k] = float(d.get(k, default))
    s["allowable_bearing_kpa"] = s["allowable_bearing_kpa"] or 150.0
    s["bearing_verified"] = bool(d.get("bearing_verified", False))
    s["stair_waist_mm"] = int(d.get("stair_waist_mm", 200))
    s["budget_lakh"] = float(d.get("budget_npr", 0) or 0) / 1e5


if "loaded" not in st.session_state:
    load_into_state(DEFAULT or {"name": "My House"})
    st.session_state["loaded"] = True

# Streamlit forgets the value of a widget that is not shown in a run (e.g. plot width while the irregular
# plot table is shown). Re-assigning keeps every field's value alive when switching back and forth.
KEEP = ["name", "owner", "plot_kitta", "ward", "plot_area_local", "units", "north_deg", "plot_type", "plot_width",
        "plot_depth", "use_type", "style", "municipality", "floors", "bedrooms", "terrace_floor", "parking", "garden",
        "vastu_mode", "daylight", "kitchen_style", "ceiling", "finish", "budget_lakh", "design_level",
        "daylight_strategy", "footprint", "seismic_zone", "soil_type", "importance",
        "allowable_bearing_kpa", "foundation_depth_m", "soil_unit_weight_kn_m3", "bearing_verified", "stair_waist_mm"]
for _k in KEEP:
    if _k in st.session_state:
        st.session_state[_k] = st.session_state[_k]
st.session_state.setdefault("plot_width", float(DEFAULT.get("plot_width", 10.0)))
st.session_state.setdefault("plot_depth", float(DEFAULT.get("plot_depth", 16.0)))


# every length in the form: number fields and table columns (all in the chosen units)
LENGTH_FIELDS = ["plot_width", "plot_depth"]
LENGTH_COLUMNS = {"sides_df": ["road width", "row"], "points_df": ["x", "y"], "edges_df": ["width", "row", "setback"]}
EDITOR_KEYS = ["sides_editor", "points_editor", "edges_editor"]


def convert_units():
    """Units switch changed: convert every length already typed (m <-> ft) so the land stays the same size."""
    s = st.session_state
    new = s["units"]
    old = s.get("units_prev") or ("ft" if new == "m" else "m")
    s["units_prev"] = new
    if old == new:
        return
    f = FT if old == "ft" else 1 / FT
    nd = 6                             # keep precision so m -> ft -> m comes back exact; boxes show 2 decimals
    for k in LENGTH_FIELDS:
        if k in s and s[k] is not None:
            s[k] = round(float(s[k]) * f, nd)
    for key, cols in LENGTH_COLUMNS.items():
        df = s.get(key)
        if df is None:
            continue
        df = df.copy()
        for c in cols:
            if c in df.columns:
                df[c] = (pd.to_numeric(df[c], errors="coerce") * f).round(nd)
        s[key] = df
    for k in EDITOR_KEYS:              # drop the tables' pending edits: they are in the old units
        s.pop(k, None)
    st.toast(f"Lengths converted from {old} to {new}.")


ETABS_LOC_FILE = OUT / "etabs_location.txt"


def etabs_panel():
    """Build the designed house in ETABS through the ETABS API (needs ETABS installed and licensed)."""
    from nepali_house.agents.etabs import ETABSError, ETABS_LOAD_STANDARDS, find_etabs_installs, resolve_etabs_exe
    st.subheader("ETABS model")
    st.session_state.setdefault("etabs_run", True)
    st.session_state.setdefault("etabs_design", True)
    found = find_etabs_installs()
    if "etabs_location" not in st.session_state:
        saved = ETABS_LOC_FILE.read_text(encoding="utf-8").strip() if ETABS_LOC_FILE.exists() else ""
        st.session_state["etabs_location"] = saved or (found[0] if found else "")
    st.text_input("ETABS location (ETABS.exe, or the ETABS folder with the API)", key="etabs_location",
                  help="The program is driven through the ETABS API (ETABSv1). Paste the path of ETABS.exe or its "
                       "folder, e.g. C:\\Program Files\\Computers and Structures\\ETABS 21. The API help file "
                       "(CSI API ETABS v1.chm) in that folder also works."
                       + (" Found on this computer: " + "; ".join(found) if found else " No ETABS found in "
                          "C:\\Program Files\\Computers and Structures."))
    st.selectbox("ETABS gravity-load standard", list(ETABS_LOAD_STANDARDS),
                 format_func=lambda key: ETABS_LOAD_STANDARDS[key], key="etabs_load_standard",
                 help="IS 875 mode applies residential imposed loads, including a 3.0 kN/m² stair UDL and separate "
                      "4.5 kN concentrated stair-load patches. Balcony edge loads are checked as an alternative "
                      "to balcony UDL. Other special concentrated actions are not generated. NBC 105 seismic loads and combinations remain "
                      "based on the project site settings.")
    st.caption("The Indian option applies IS 875 residential dwelling loads where the table covers the room; "
               "unlisted uses retain project load values. Other special concentrated loads need separate "
               "engineering review. Seismic coefficients and combinations remain NBC 105.")
    st.caption("Wall and parapet dead weights are assigned as distributed beam loads. With IS 875 selected, "
               "floor/stair live loads follow the residential tables; dwelling balcony rails and landings get "
               "0.35 kN/m, while roof parapets get 0.75 kN/m at coping level. Separate vertical alternative "
               "combinations are provided as required by Part 2. Balcony edge line load is modeled separately "
               "from its UDL.")
    st.caption("The stair landing edges meet the column grid directly. Mid-height support columns are split at "
               "the landing elevations so those stair shells share joints with the columns. Column and stair "
               "base joints are fixed. Stair self-weight, step concrete, finish, and live loads are assigned "
               "to the stair shells.")
    c1, c2, c3 = st.columns(3)
    c1.checkbox("Use the ETABS that is already open", key="etabs_attach",
                help="Builds the model in the ETABS window you have open (its current model is replaced).")
    c2.caption("Analysis runs automatically.")
    c3.checkbox("Show ETABS while building", key="etabs_visible")
    st.caption("Beam and column sizing, slab and footing screening, and seismic checks run with the analysis.")
    if st.button("Run structural analysis and sizing", help="Grids, storeys, M20 / HYSD500, sections with cracked stiffness, "
                                           "columns, beams, floor slabs, the dog-legged staircase, fixed base "
                                           "supports, stair loads, gravity loads, NBC 105 seismic loads, mass "
                                           "source, modal case, combinations and IS 456 design are saved as .EDB."):
        orch, b = st.session_state["designed"]
        with st.status("Building the model in ETABS (about 1 to 3 minutes)...", expanded=True) as status:
            try:
                attach = st.session_state.get("etabs_attach", False)
                exe = None if attach else resolve_etabs_exe(st.session_state["etabs_location"])
                if exe:
                    ETABS_LOC_FILE.write_text(exe, encoding="utf-8")
                    st.write(f"Starting {exe}")
                s = orch.build_etabs(b, OUT, exe=exe, attach=attach, run=st.session_state.get("etabs_run", False),
                                     visible=st.session_state.get("etabs_visible", False),
                                     load_standard=st.session_state.get("etabs_load_standard", "IS875"),
                                     design=True)
                st.session_state["etabs_result"] = s
                for key in list(st.session_state):
                    if key.startswith("fd_") or key == "foundation_applied":
                        del st.session_state[key]
                res = st.session_state.get("result") or {}
                revision = s.get("layout_revision") or {}
                if res.get("dxf") and revision.get("final_column_m", 0) > revision.get("initial_column_m", 0):
                    plans, elevations = render_snapshots(b, res["dxf"])
                    res["plans_png"], res["elev_png"] = str(plans), str(elevations)
                    st.session_state["result"] = res
                status.update(label="ETABS model built", state="complete")
            except ETABSError as ex:
                status.update(label="ETABS model not built", state="error")
                st.error(str(ex))
            except Exception as ex:
                status.update(label=f"ETABS error: {ex}", state="error")
                st.exception(ex)
    s = st.session_state.get("etabs_result")
    if s:
        sz = s.get("seismic") or {}
        stair = s.get("stair", {})
        summary = (f"Saved {s['path']}: {s['columns']} columns, {s['beams']} beams, {s['slabs']} floor slabs, "
                   f"{stair.get('flights', 0)} stair flights / {stair.get('landings', 0)} landings, "
                   f"{stair.get('column_joints', 0)} stair-column joints, "
                   f"{stair.get('shell_areas', 0)} stair shell areas, {s['base_fixed_supports']} fixed base joints. "
                   f"Gravity loads: {ETABS_LOAD_STANDARDS.get(s.get('load_standard'), s.get('load_standard'))}; "
                   f"stair {stair.get('udl_kn_m2', 0):.1f} kN/m² UDL")
        if stair.get("point_load_kn"):
            summary += f" + separate {stair['point_load_kn']:.1f} kN point-load patches"
        qvalues = "/".join(f"{q:.2f}" for q in s.get("parapet_live_load_values_kn_m", [])) or "0"
        summary += (f"; {s.get('wall_frame_loads', 0)} wall + {s.get('parapet_frame_loads', 0)} parapet/rail "
                    f"frame loads; IS 875 parapet horizontal {qvalues} kN/m, with vertical alternatives")
        if s.get("balcony_edge_live_load_kn_m"):
            summary += f"; alternative balcony edge load {s['balcony_edge_live_load_kn_m']:.1f} kN/m"
        if sz:
            summary += f"; seismic coefficient {sz['Cd_uls']:.3f} (ULS) / {sz['Cd_sls']:.3f} (SLS)"
        if s.get("T1_etabs"):
            summary += f"; first period from ETABS {s['T1_etabs']:.2f} s"
        st.success(summary)
        if s.get("rc_design"):
            rc = s["rc_design"]
            st.info(f"RC screening after {rc['iterations']} iteration(s): {rc['status']}. Report: {rc['report']}")
            from pathlib import Path
            st.download_button("Download reinforcement checks", Path(rc["report"]).read_bytes(),
                               file_name=Path(rc["report"]).name, mime="application/json")


def form_to_dict():
    """Widgets -> house-file dict (same format as MY_HOUSE.yaml / MY_IRREGULAR_PLOT.yaml)."""
    s = st.session_state
    d = {"name": s["name"] or "My House", "owner": s["owner"], "plot_kitta": s["plot_kitta"], "ward": s["ward"],
         "units": s["units"], "north_deg": float(s["north_deg"])}
    if s["plot_area_local"]:
        d["plot_area_local"] = s["plot_area_local"]
    if s["plot_type"] == "Rectangle":
        d["plot_width"] = float(s["plot_width"])
        d["plot_depth"] = float(s["plot_depth"])
        sd = s["sides_df"]
        # an empty cell is NaN: pass it on as missing, brief_from_dict asks the user to fill it in
        d["roads"] = [{"side": r.side, "width": float(r["road width"]) if pd.notna(r["road width"])
                       and r["road width"] != "" else None, "type": r.get("road type") or "main",
                       **({"row": float(r["row"])} if pd.notna(r.get("row")) and r.get("row") != "" else {})}
                      for _, r in sd.iterrows() if r.kind == "road"]
        d["neighbours"] = [{"side": r.side, **({"attached": True} if r.attached else {}),
                            **({"note": r.note} if r.note else {})} for _, r in sd.iterrows() if r.kind != "road"]
    else:
        pts = s["points_df"].dropna(subset=["x", "y"])
        d["points"] = [{"name": str(r["name"]), "x": float(r.x), "y": float(r.y)} for _, r in pts.iterrows()]
        edges = []
        for _, r in sync_edges(len(d["points"])).iterrows():
            e = {"kind": r.kind}
            if r.kind == "road":
                e["type"] = r.get("type") or "main"
            for k in ("width", "row", "setback"):
                if pd.notna(r[k]) and r[k] != "":
                    e[k] = float(r[k])
            if r.attached:
                e["attached"] = True
            if isinstance(r.note, str) and r.note:
                e["note"] = r.note
            edges.append(e)
        d["edges"] = edges
    for k in ("use_type", "style", "municipality", "floors", "terrace_floor", "bedrooms", "parking", "garden",
              "vastu_mode", "daylight", "kitchen_style", "ceiling", "finish", "design_level",
              "daylight_strategy", "footprint", "seismic_zone", "soil_type", "importance"):
        d[k] = s[k]
    for k, default in (("allowable_bearing_kpa", 0.0), ("foundation_depth_m", 1.5), ("soil_unit_weight_kn_m3", 18.0)):
        d[k] = s.get(k, default)
    d["bearing_verified"] = s.get("bearing_verified", False)
    d["stair_waist_mm"] = s.get("stair_waist_mm", 200)
    d["budget_npr"] = int(round(float(s["budget_lakh"]) * 1e5))
    return d


def land_area_m2(d):
    """Area calculated from the typed plot dimensions or ordered survey points."""
    scale = FT if d["units"] == "ft" else 1.0
    if "points" not in d:
        return float(d["plot_width"]) * float(d["plot_depth"]) * scale ** 2
    points = [(float(p["x"]) * scale, float(p["y"]) * scale) for p in d["points"]]
    if len(points) < 3:
        return 0.0
    return abs(sum(points[i][0] * points[(i + 1) % len(points)][1]
                   - points[(i + 1) % len(points)][0] * points[i][1]
                   for i in range(len(points)))) / 2


def validate_land():
    errors = []
    try:
        d = form_to_dict()
        area = land_area_m2(d)
        if not math.isfinite(area) or area <= 0:
            errors.append("The plot area is zero. Check the width and depth, or enter at least three different corner points.")
        if "points" in d:
            pts = d.get("points", [])
            if len(pts) < 3:
                errors.append("Enter at least three valid corner points in boundary order.")
            elif any(not math.isfinite(float(p[axis])) for p in pts for axis in ("x", "y")):
                errors.append("Every plot corner needs finite numeric x and y coordinates.")
            elif len({(round(p["x"], 6), round(p["y"], 6)) for p in pts}) != len(pts):
                errors.append("Two or more plot corners are at the same coordinates. Correct or remove duplicate points.")
            else:
                from shapely.geometry import Polygon
                polygon = Polygon([(p["x"], p["y"]) for p in pts])
                if not polygon.is_valid:
                    errors.append("The plot boundary crosses itself or has an invalid corner order. List each corner once, around the boundary.")
        roads = d.get("roads", []) if "points" not in d else [e for e in d.get("edges", []) if e["kind"] == "road"]
        if not roads:
            errors.append("Mark at least one plot edge as a road before continuing.")
        local_text = str(d.get("plot_area_local", "")).strip()
        if local_text:
            try:
                local = parse_local_area(local_text)
                if local is None or local <= 0:
                    errors.append("The land-record area must be greater than zero. Enter ropani-aana-paisa-daam or bigha-kattha-dhur.")
                elif area > 0 and abs(area - local) / local > 0.05:
                    errors.append(f"The measured plot area ({area:.1f} m²) differs from the land-record area "
                                  f"({local:.1f} m²) by more than 5%.")
            except ValueError as ex:
                errors.append(str(ex))
    except (KeyError, TypeError, ValueError) as ex:
        errors.append(f"Complete the land inputs first: {ex}")
    return errors


def validate_house():
    try:
        brief_from_dict(form_to_dict())
    except (BriefError, KeyError, TypeError, ValueError) as ex:
        return [f"Check the house inputs: {ex}"]
    return []


def validate_layout_result():
    res = st.session_state.get("result") or {}
    if not res.get("ok") or any(i[0] == "error" for i in res.get("issues", [])):
        return ["Generate a layout and resolve its errors before starting structural analysis."]
    return []


def validate_analysis_result():
    result = st.session_state.get("etabs_result") or {}
    if not result.get("rc_design") or not result.get("seismic_checks"):
        return ["Run the ETABS analysis and sizing first. Check the ETABS installation if it fails."]
    return []


def validate_foundation_result():
    errors = validate_analysis_result()
    if errors:
        return errors
    s = st.session_state["etabs_result"]
    if not (s.get("surface_foundation_checks") or {}).get("footings"):
        return ["Foundation reactions are unavailable. Run ETABS analysis first."]
    applied = st.session_state.get("foundation_applied")
    current = tuple(st.session_state.get(k) for k in ("fd_bearing", "fd_depth", "fd_weight", "fd_verified"))
    if applied is not None and current != applied:
        return ["Apply the changed foundation inputs before continuing."]
    return []


def clear_bearing_confirmation():
    st.session_state["bearing_verified"] = False


def clear_foundation_confirmation():
    st.session_state["fd_verified"] = False


def step_navigation(step, next_label, validator=None):
    previous, forward = st.columns([1, 5])
    if step > 1 and previous.button("← Back", key=f"wizard_back_{step}"):
        st.session_state["wizard_step"] = step - 1
        st.rerun()
    if next_label and forward.button(next_label, type="primary", key=f"wizard_next_{step}"):
        errors = validator() if validator else []
        if errors:
            st.error("Fix these items before continuing:")
            for error in errors:
                st.markdown(f"- {error}")
            if step <= 2:
                st.info("To resolve an area mismatch, confirm the record uses ropani/aana/paisa/daam (Hill system) "
                    "or bigha/kattha/dhur (Terai system); 1 ropani is about 508.74 m² and 1 bigha about "
                    "6,772.63 m². Check the m/ft selector, remeasure each boundary edge, and enter irregular "
                    "corners in order. For a non-rectangular plot, use corner points instead of width × depth. "
                        "Change the recorded area only after checking the lalpurja or survey.")
        else:
            if step <= 2:
                for key in ("result", "designed", "etabs_result", "foundation_applied",
                            "fd_bearing", "fd_depth", "fd_weight", "fd_verified"):
                    st.session_state.pop(key, None)
            st.session_state["wizard_step"] = step + 1
            st.rerun()


def sync_edges(n):
    """keep one edge row per point (AB, BC, ...)."""
    e = st.session_state.get("edges_df", pd.DataFrame())
    cols = ["kind", "type", "width", "row", "setback", "attached", "note"]
    e = e.reindex(columns=cols)
    if len(e) < n:
        extra = pd.DataFrame([{"kind": "neighbour", "type": "main", "width": None, "row": None, "setback": None,
                               "attached": False,
                               "note": ""} for _ in range(n - len(e))])
        e = pd.concat([e, extra], ignore_index=True)
    e = e.iloc[:n].reset_index(drop=True)
    e["attached"] = e["attached"].fillna(False).astype(bool)
    e["note"] = e["note"].fillna("")
    e["type"] = e["type"].fillna("main")
    st.session_state["edges_df"] = e
    return e


# ----------------------------------------------------------------------------- map preview
def plot_preview(d):
    k = FT if d["units"] == "ft" else 1.0
    un = d["units"]
    fig, ax = plt.subplots(figsize=(6, 6))
    if "points" in d:
        pts = [(p["x"], p["y"]) for p in d["points"]]
        names = [p["name"] for p in d["points"]]
        edges = d["edges"]
    else:
        W, D = d["plot_width"], d["plot_depth"]
        pts = [(0, 0), (W, 0), (W, D), (0, D)]
        names = ["A", "B", "C", "D"]
        kinds = {r["side"]: r for r in d["roads"]}
        nbs = {n["side"]: n for n in d["neighbours"]}
        order = ["bottom", "right", "top", "left"]
        edges = [({"kind": "road", "width": kinds[sd]["width"]} if sd in kinds else
                  {"kind": "neighbour", **nbs.get(sd, {})}) for sd in order]
    if len(pts) < 3:
        ax.text(0.5, 0.5, "Enter at least 3 points", ha="center", va="center", transform=ax.transAxes)
        ax.axis("off")
        return fig, None
    n = len(pts)
    area2 = sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n))
    sign = 1 if area2 > 0 else -1
    xs, ys = zip(*(pts + [pts[0]]))
    ax.fill(xs, ys, color="#f2f2f2")
    ax.plot(xs, ys, color="black", lw=1.5)
    for i, e in enumerate(edges[:n]):
        a, b = pts[i], pts[(i + 1) % n]
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        if L == 0:
            continue
        nx, ny = sign * (b[1] - a[1]) / L, -sign * (b[0] - a[0]) / L
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        if e.get("kind") == "road":
            w = float(e.get("width") or 0)
            quad = [a, b, (b[0] + nx * w, b[1] + ny * w), (a[0] + nx * w, a[1] + ny * w), a]
            qx, qy = zip(*quad)
            ax.fill(qx, qy, color="#d9d9d9")
            ax.text(mx + nx * w / 2, my + ny * w / 2, f"ROAD {w:g} {un}", ha="center", va="center", fontsize=8)
            lbl = f"{L:.2f}"
        else:
            lbl = f"{L:.2f}" + (" (close)" if e.get("attached") else "")
        ax.text(mx - nx * 0.06 * max(L, 1), my - ny * 0.06 * max(L, 1), lbl, ha="center", va="center", fontsize=8)
    for (x, y), nm in zip(pts, names):
        ax.plot(x, y, "ko", ms=4)
        ax.annotate(f"{nm} ({x:g}, {y:g})", (x, y), textcoords="offset points", xytext=(4, 4), fontsize=8)
    # north arrow in the top-left corner of the map (axes coordinates, never over the plot labels)
    t = math.radians(d.get("north_deg", 0))
    cx, cy, r = 0.07, 0.9, 0.06
    ax.annotate("", xy=(cx + r * math.sin(t), cy + r * math.cos(t)), xytext=(cx, cy), xycoords="axes fraction",
                arrowprops=dict(arrowstyle="-|>", color="black", lw=1.5))
    ax.text(cx + 1.6 * r * math.sin(t), cy + 1.6 * r * math.cos(t), "N", transform=ax.transAxes,
            ha="center", va="center", fontsize=10, fontweight="bold")
    ax.set_aspect("equal")
    ax.set_xlabel(f"x ({un})")
    ax.set_ylabel(f"y ({un})")
    ax.grid(True, lw=0.3)
    area = abs(area2) / 2 * k * k
    return fig, area


# ----------------------------------------------------------------------------- sidebar
with st.sidebar:
    st.header("House file")
    files = sorted([p for p in ROOT.glob("MY_*.yaml")] + list((ROOT / "examples").glob("*.yaml")))
    pick = st.selectbox("Start from", files, format_func=lambda p: p.name)
    if st.button("Load selected"):
        load_into_state(yaml.safe_load(open(pick, encoding="utf-8")))
        st.session_state["wizard_step"] = 1
        st.rerun()
    up = st.file_uploader("...or open your own house file (.yaml)", type=["yaml", "yml"])
    if up is not None and st.button("Load uploaded file"):
        load_into_state(yaml.safe_load(up.getvalue().decode("utf-8")))
        st.session_state["wizard_step"] = 1
        st.rerun()
    st.divider()
    try:
        cur = form_to_dict()
        st.download_button("Save these inputs (.yaml)", yaml.safe_dump(cur, sort_keys=False, allow_unicode=True),
                            file_name=f"{cur['name'].replace(' ', '_')}.yaml", mime="text/yaml")
    except Exception as ex:   # incomplete form
        st.caption(f"Fill in the form to save it ({ex}).")
    st.divider()
    st.caption("Concept design only. A registered (NEC) engineer must check the drawings before naksa pass.")

st.title("Nepali House Drawing System")
wizard_step = int(st.session_state.setdefault("wizard_step", 1))
st.caption(f"Step {wizard_step} of 7: Land → House → Layout → Analysis → Reinforcement → Foundations → Drawings")
st.progress((wizard_step - 1) / 6)

# ----------------------------------------------------------------------------- 1. land
if wizard_step == 1:
    c1, c2, c3, c4 = st.columns(4)
    c1.text_input("Project name", key="name")
    c2.text_input("Owner", key="owner")
    c3.text_input("Kitta no.", key="plot_kitta")
    c4.text_input("Ward", key="ward")
    c1, c2, c3 = st.columns([1, 1, 2])
    c1.radio("Units", ["m", "ft"], key="units", horizontal=True, on_change=convert_units,
             help="All lengths you type (sizes, points, road widths) are in these units. Switching converts "
                  "the lengths already typed.")
    c2.text_input("Area on lalpurja (optional)", key="plot_area_local", placeholder="0-5-0-0 ropani",
                  help="Use the land record's local system: ropani-aana-paisa-daam (Hill) or bigha-kattha-dhur "
                       "(Terai), for example '0-5-0-0 ropani' or '0-1-5 bigha'. The dashboard checks it against "
                       "the dimensions or surveyed corner points.")
    c3.slider("Direction of north (degrees, clockwise from up)", 0, 359, key="north_deg")
    st.radio("Plot shape", ["Rectangle", "Irregular (corner points)"], key="plot_type", horizontal=True)

    left, right = st.columns([3, 2])
    with left:
        if st.session_state["plot_type"] == "Rectangle":
            a, b = st.columns(2)
            a.number_input(f"Plot width, left-right ({st.session_state['units']})", min_value=1.0, step=0.5,
                           key="plot_width")
            b.number_input(f"Plot depth, up-down ({st.session_state['units']})", min_value=1.0, step=0.5,
                           key="plot_depth")
            st.markdown("**Sides of the plot** (as drawn: bottom, right, top, left)")
            if "sides_df" not in st.session_state:
                load_into_state({**DEFAULT})
            st.session_state["sides_df"] = st.data_editor(
                st.session_state["sides_df"], key="sides_editor", hide_index=True, width="stretch",
                column_config={
                    "side": st.column_config.TextColumn("Side", disabled=True),
                    "kind": st.column_config.SelectboxColumn("Road or neighbour", options=["road", "neighbour"],
                                                             required=True),
                    "road width": st.column_config.NumberColumn("Road width", min_value=0.0, step=0.5),
                    "road type": st.column_config.SelectboxColumn("Road type", options=list(ROAD_TYPES), help="dead_end = lane up to 50 m (RoW 3 m, setback 1 m), inner = inner road over 50 m (RoW 4 m, 1.5 m), main = main road (RoW 6 m, 1.5 m), highway = enter its RoW. Values in the rule file."),
                    "row": st.column_config.NumberColumn("RoW (optional)", min_value=0.0, step=0.5,
                                                         help="Right-of-way (total width). Needed for a highway; "
                                                              "otherwise the road type's value is used."),
                    "attached": st.column_config.CheckboxColumn("Built close (blank wall)"),
                    "note": st.column_config.TextColumn("Neighbour name / note"),
                })
        else:
            if "points_df" not in st.session_state:
                st.session_state["points_df"] = pd.DataFrame(
                    [{"name": "A", "x": 0.0, "y": 0.0}, {"name": "B", "x": 14.0, "y": 0.0},
                     {"name": "C", "x": 15.0, "y": 16.0}, {"name": "D", "x": 0.0, "y": 17.0}])
            st.markdown("**Corner points** - go around the plot in order. Add a row for every corner.")
            st.session_state["points_df"] = st.data_editor(
                st.session_state["points_df"], key="points_editor", num_rows="dynamic", width="stretch",
                hide_index=True, column_config={
                    "name": st.column_config.TextColumn("Name"),
                    "x": st.column_config.NumberColumn(f"x ({st.session_state['units']})", step=0.1, format="%.2f"),
                    "y": st.column_config.NumberColumn(f"y ({st.session_state['units']})", step=0.1, format="%.2f"),
                })
            pts = st.session_state["points_df"].dropna(subset=["x", "y"])
            names = [str(x) for x in pts["name"].fillna("")]
            n = len(pts)
            edges = sync_edges(n).copy()
            edges.insert(0, "edge", [f"{names[i]}{names[(i + 1) % n]}" for i in range(n)])
            st.markdown("**Edges** - one per line, in the same order (first point to second, ...)")
            ed = st.data_editor(
                edges, key="edges_editor", hide_index=True, width="stretch", column_config={
                    "edge": st.column_config.TextColumn("Edge", disabled=True),
                    "kind": st.column_config.SelectboxColumn("Road or neighbour", options=["road", "neighbour"],
                                                             required=True),
                    "type": st.column_config.SelectboxColumn("Road type", options=list(ROAD_TYPES), help="dead_end = lane up to 50 m (RoW 3 m, setback 1 m), inner = inner road over 50 m (RoW 4 m, 1.5 m), main = main road (RoW 6 m, 1.5 m), highway = enter its RoW. Values in the rule file."),
                    "width": st.column_config.NumberColumn("Road width", min_value=0.0, step=0.5),
                    "row": st.column_config.NumberColumn("Road RoW (optional)", min_value=0.0, step=0.5,
                                                         help="Right-of-way (total width). Needed for a highway; "
                                                              "otherwise the road type's value is used. Half the "
                                                              "shortfall is kept free for road widening."),
                    "setback": st.column_config.NumberColumn("Fixed setback (optional)", min_value=0.0, step=0.1),
                    "attached": st.column_config.CheckboxColumn("Built close (blank wall)"),
                    "note": st.column_config.TextColumn("Neighbour name / note"),
                })
            st.session_state["edges_df"] = ed.drop(columns=["edge"])
    with right:
        st.markdown("**Map preview**")
        try:
            fig, area = plot_preview(form_to_dict())
            st.pyplot(fig)
            if area:
                msg = f"Plot area: **{area:.1f} m²** = **{m2_to_aana(area):.2f} aana**"
                local_text = st.session_state["plot_area_local"].strip()
                if local_text:
                    try:
                        loc = parse_local_area(local_text)
                        if not loc or loc <= 0:
                            st.error("Enter a land-record area greater than zero.")
                        else:
                            diff = (area - loc) / loc * 100
                            msg += f"  \nLand record: {loc:.1f} m² ({diff:+.1f}%)"
                            st.markdown(msg)
                            if abs(diff) > 5:
                                st.error("Area mismatch exceeds 5%; Next is blocked until you check the units and plot measurements.")
                            else:
                                st.success("Plot and land-record areas agree within the 5% check tolerance.")
                    except ValueError:
                        st.error("Could not read the land-record area. Use formats like '0-5-0-0 ropani' "
                                 "or '0-1-5 bigha'. Check whether your record uses the Hill or Terai area system.")
                else:
                    st.markdown(msg)
                roads = [e for e in form_to_dict().get("edges", []) if e.get("kind") == "road"] or \
                    form_to_dict().get("roads", [])
                if not roads:
                    st.warning("No road edge yet - mark at least one side as a road.")
        except Exception as ex:
            st.info(f"Preview appears when the land is filled in ({ex}).")
    step_navigation(1, "Next: House details →", validate_land)

# ----------------------------------------------------------------------------- 2. house
elif wizard_step == 2:
    c1, c2, c3 = st.columns(3)
    c1.selectbox("Use of the building", ["residential", "mixed", "rental_flats"], key="use_type",
                 format_func={"residential": "Family house", "mixed": "Shops on ground floor + family above",
                              "rental_flats": "Flat on each upper floor"}.get)
    c2.selectbox("Style", ["urban", "village"], key="style",
                 format_func={"urban": "City house",
                              "village": "Village house (verandah, balcony, back kitchen door)"}.get)
    c3.selectbox("Rules (municipality)", municipalities(), key="municipality")
    st.caption("Initial column size: 350 x 350 mm (400 x 400 mm for five-storey houses in both plans and ETABS). "
               "NBC 105:2025 sets a 300 mm minimum dimension for covered seismic columns plus a 20 x beam-bar "
               "diameter joint check. These are starting sizes; the final sections need structural analysis.")
    st.session_state.setdefault("seismic_zone", 0.35)
    st.session_state.setdefault("soil_type", "D")
    st.session_state.setdefault("importance", 1.0)
    c1, c2, c3 = st.columns(3)
    c1.number_input("Seismic zone factor Z (NBC 105 Table 4-5)", min_value=0.1, max_value=0.6, step=0.05,
                    key="seismic_zone", help="Kathmandu 0.35, Pokhara 0.3, Bharatpur / Hetauda 0.4 ... see NBC 105 "
                                             "Table 4-5 or Figure 4-4 for your site.")
    c2.selectbox("Soil type (NBC 105 cl. 4.1.3)", ["A", "B", "C", "D"], key="soil_type",
                 help="A stiff / rock, B medium, C soft, D very soft. Kathmandu valley municipalities are D "
                      "(Table 4-4).")
    c3.selectbox("Importance factor I (NBC 105 Table 4-6)", [1.0, 1.25, 1.5], key="importance",
                 help="1.0 ordinary houses; 1.25 / 1.5 for schools, hospitals and similar.")
    st.subheader("Foundation inputs")
    c1, c2, c3 = st.columns(3)
    c1.number_input("Gross allowable soil bearing (kPa)", min_value=0.0, value=150.0, step=10.0,
                    key="allowable_bearing_kpa", on_change=clear_bearing_confirmation,
                    help="150 kPa is an illustrative default. Enter the site geotechnical value.")
    c2.number_input("Trial foundation depth (m)", min_value=0.5, value=1.5, step=0.1, key="foundation_depth_m")
    c3.number_input("Backfill unit weight (kN/m³)", min_value=1.0, value=18.0, step=1.0, key="soil_unit_weight_kn_m3")
    st.checkbox("Bearing value confirmed by a geotechnical report", key="bearing_verified")
    st.caption("Unconfirmed values are used for preliminary drawings only. Verify bearing, groundwater and settlement on site.")
    st.number_input("Trial stair waist and landing thickness (mm)", min_value=100, max_value=500,
                    value=200, step=25, key="stair_waist_mm",
                    help="If stair flexure checks fail, review the model and revise this trial thickness before reanalysis.")
    c1, c2, c3, c4 = st.columns(4)
    c1.number_input("Floors", 1, 5, key="floors")
    c2.number_input("Bedrooms", 1, 8, key="bedrooms")
    c3.checkbox("Terrace with stair cover (mumty)", key="terrace_floor")
    c4.selectbox("Parking", ["none", "inside", "open_sky"], key="parking",
                 format_func={"none": "No parking", "inside": "Inside the house (ground floor)",
                              "open_sky": "Open sky (beside the house)"}.get,
                 help="Inside: a ground-floor bay on the road side (if the floor is full, open sky is used). "
                      "Open sky: a 2.5 x 5.0 m bay on open land touching the road; the house is made a little "
                      "smaller on one side if there is no room.")
    c4.checkbox("Mini garden next to the parking", key="garden",
                help="A planting bed (at least 3 m2, 1 m wide, up to 20 m2) touching the parking or its "
                     "driveway, never on the driveway or the entrance path. Rules: site.garden in the rule file.")
    st.radio("House shape", ["auto", "rectangle"], key="footprint", horizontal=True,
             format_func={"auto": "Follow the plot / fit the rooms (L, stepped)", "rectangle": "Always a rectangle"}.get,
             help="Auto: on an irregular plot the house can fill the land inside the setbacks in an L / stepped shape; "
                  "when the rooms need fewer bays, spare back corners are left open as yard or garden. A rectangle "
                  "is the most earthquake-regular shape (NBC 105); L shapes get a re-entrant corner check.")
    st.radio("Design level", ["standard", "premium"], key="design_level", horizontal=True,
             format_func={"standard": "Standard", "premium": "Premium"}.get,
             help="Premium: en-suite toilet for every bedroom, walk-in closet off the master bedroom, "
                  "utility / laundry room, ~10 ft ceilings (3.15 m floors), wider 1.0 m stair flights, "
                  "25% window area and a 4'-0\" main door. Rules in nepali_house/rules/premium.yaml.")
    c1, c2, c3 = st.columns(3)
    c1.selectbox("Vastu", ["strict", "prefer", "ignore"], key="vastu_mode",
                 help="Bylaws, daylight and structure always come first.")
    c2.selectbox("Daylight", ["high", "normal"], key="daylight")
    c2.selectbox("Light for inner bays", ["double_height", "light_well"], key="daylight_strategy",
                 format_func={"double_height": "Double-height living room, tall windows",
                              "light_well": "Light well (open to sky)"}.get,
                 help="For bays with no outside wall: a double-height living room with tall windows lights the "
                      "bays next to it through glazed openings (2+ floors, family house), or a light well. Every "
                      "room also gets windows on all its free outside walls.")
    c3.selectbox("Kitchen", ["open", "closed"], key="kitchen_style",
                 format_func={"open": "Modern open (modular)", "closed": "Closed"}.get)
    c1, c2, c3 = st.columns(3)
    c1.selectbox("False ceiling", ["none", "pvc", "gypsum", "wooden"], key="ceiling")
    c2.selectbox("Finish", ["basic", "standard", "premium"], key="finish")
    c3.number_input("Budget (lakh NPR, 0 = no limit)", min_value=0.0, step=5.0, key="budget_lakh",
                    help="1 crore = 100 lakh")
    step_navigation(2, "Next: Review and design →", validate_house)

# ----------------------------------------------------------------------------- 3. layout
elif wizard_step == 3:
    step_navigation(3, "Next: Structural analysis →", validate_layout_result)
    if st.button("Design my house", type="primary"):
        land_errors = validate_land()
        house_errors = validate_house()
        if land_errors or house_errors:
            for error in land_errors + house_errors:
                st.error(error)
            st.info("Go back to the relevant step and correct these inputs before designing.")
            st.stop()
        d = form_to_dict()
        OUT.mkdir(exist_ok=True)
        with st.status("The agents are designing your house (1 to 5 minutes)...", expanded=True) as status:
            try:
                brief = brief_from_dict(d)
                orch = Orchestrator(brief)
                b = orch.run()
                output_dir = owner_output_dir(b.brief, OUT)
                st.write("Layout done. Drawing...")
                ok = bool(b.rooms) and all(r.rect is not None for r in b.rooms) and b.buildable is not None
                res = {"ok": ok, "log": [l for h in orch.history for l in h] + b.log[-1:], "issues":
                       [(i.severity, i.agent, i.message) for i in b.issues], "cost": b.cost,
                       "options": getattr(b, "cost_options", []), "budget": b.brief.budget_npr,
                       "chosen": (b.brief.finish, b.brief.ceiling), "name": b.brief.name, "folder": str(output_dir),
                       "changes": list(orch.changes), "advice": orch.advice(b)}
                (output_dir / f"{project_stem(brief)}.yaml").write_text(
                    yaml.safe_dump(d, sort_keys=False, allow_unicode=True), encoding="utf-8")
                res["report"] = str(write_report(b, orch, output_dir))
                st.session_state["designed"] = (orch, b) if ok else None
                st.session_state.pop("etabs_result", None)
                if ok:
                    dxf = orch.draw(b, output_dir)
                    res["dxf"] = str(dxf)
                    plans, elevations = render_snapshots(b, dxf)
                    res["plans_png"], res["elev_png"] = str(plans), str(elevations)
                st.session_state["result"] = res
                status.update(label="Finished" if ok else "Finished - no valid layout (see issues)",
                              state="complete" if ok else "error")
            except BriefError as ex:          # an empty / impossible input: tell the user which one
                status.update(label="Some inputs are missing", state="error")
                st.error(str(ex))
            except Exception as ex:
                status.update(label=f"Error: {ex}", state="error")
                st.exception(ex)

    res = st.session_state.get("result")
    if res:
        if res.get("etabs_error"):
            st.warning(f"ETABS model was not created. {res['etabs_error']}")
        errs = [i for i in res["issues"] if i[0] == "error"]
        if res["ok"] and not errs:
            st.success(f"{res['name']}: design accepted.")
        else:
            st.warning(("Drawn, but some rules are not met." if res["ok"] else "No valid layout fits yet.")
                       + " Change one of these in tab 1 or 2 and press **Design my house** again:")
            for tip in res.get("advice", []):
                st.markdown(f"- {tip}")
        if res.get("changes"):
            with st.expander(f"Changes made to fit your plot ({len(res['changes'])})", expanded=res["ok"]):
                for m in res["changes"]:
                    st.markdown(f"- {m}")
        if res.get("plans_png"):
            st.image(res["plans_png"], caption="Site plan and floor plans", width="stretch")
            st.image(res["elev_png"], caption="Elevations", width="stretch")
        cols = st.columns(5)
        if res.get("dxf"):
            cols[0].download_button("Download drawing (.dxf)", open(res["dxf"], "rb").read(),
                                    file_name=Path(res["dxf"]).name)
            cols[1].download_button("Download picture (.png)", open(res["plans_png"], "rb").read(),
                                    file_name=Path(res["plans_png"]).name)
        cols[3].download_button("Download report (.md)", open(res["report"], "rb").read(),
                                file_name=Path(res["report"]).name)
        cols[4].caption(f"Saved in {res.get('folder', OUT)}")
        if res.get("dxf") and st.session_state.get("designed"):
            _, building = st.session_state["designed"]
            package = getattr(building, "rc_package", None)
            if package:
                st.subheader("Concrete calculations")
                for label, key in (("Download calculation PDF", "pdf"), ("Download LaTeX source", "tex")):
                    file = Path(package[key])
                    st.download_button(label, file.read_bytes(), file_name=file.name)
                if not package["latex_compiled"]:
                    st.caption("The PDF uses the fallback renderer because LaTeX compilation was unavailable.")
        if res["cost"]:
            c = res["cost"]
            st.subheader("Cost")
            st.markdown(f"**NPR {c['total'] / 1e5:,.1f} lakh** for {c['built_up_sqft']:,.0f} sq ft "
                        f"({c['finish']} finish, {c['ceiling']} false ceiling, incl. contingency)"
                        + (f" - budget {res['budget'] / 1e5:,.1f} lakh" if res["budget"] else ""))
            if res["options"]:
                tbl = pd.DataFrame([[o["total"] / 1e5 for o in res["options"] if o["finish"] == f]
                                    for f in ("basic", "standard", "premium")],
                                   index=["basic", "standard", "premium"], columns=["none", "pvc", "gypsum", "wooden"])
                st.caption("Same plan with other finishes / ceilings (lakh NPR)")
                st.dataframe(tbl.style.format("{:.1f}"), width="stretch")
        if res["issues"]:
            st.subheader("Issues and warnings")
            for sev, agent, msg in res["issues"]:
                (st.error if sev == "error" else st.warning if sev == "warning" else st.info)(f"{agent}: {msg}")
        with st.expander("What the agents did (log)"):
            st.code("\n".join(res["log"]), language=None)

# ----------------------------------------------------------------------------- 4. analysis
elif wizard_step == 4:
    step_navigation(4, "Next: Reinforcement calculations →", validate_analysis_result)
    if not st.session_state.get("designed"):
        st.info("Return to Layout and generate a valid plan first.")
    else:
        st.subheader("Structural analysis")
        st.caption("ETABS runs the equivalent-static model and checks modal participation, periods and story drift. "
                   "Beam and column section changes are reanalysed during sizing.")
        etabs_panel()
        s = st.session_state.get("etabs_result") or {}
        if s:
            check = s.get("seismic_checks", {})
            st.subheader("Seismic results")
            st.write(check.get("status", "Unavailable"))
            st.write("Mass participation", check.get("mass_status", "Unavailable"))
            if check.get("modes"):
                st.dataframe(pd.DataFrame(check["modes"]), use_container_width=True)
            if check.get("drifts"):
                st.dataframe(pd.DataFrame(check["drifts"]), use_container_width=True)
            for issue in check.get("issues", []):
                st.warning(issue)
            st.caption("NBC 105:2025 5.1, 5.5 and 7.3. Modal results are diagnostic for this static model. "
                       "Confirm the Rayleigh period and applicability of the static method.")

# ----------------------------------------------------------------------------- 5. reinforcement
elif wizard_step == 5:
    step_navigation(5, "Next: Foundation design →", validate_analysis_result)
    import json
    s = st.session_state.get("etabs_result") or {}
    if not s.get("rc_design"):
        st.info("Return to Structural analysis and run ETABS first.")
    else:
        report = json.loads(Path(s["rc_design"]["report"]).read_text(encoding="utf-8"))
        st.subheader("Beam and column reinforcement")
        st.write(report["status"])
        for it in report["iterations"]:
            st.write(f"Iteration {it['iteration']}: groups requiring review: "
                     + (", ".join(it.get("failed_groups", [])) or "none recorded"))
        st.subheader("Floor and staircase slabs")
        checks = report.get("surface_foundation_checks", {})
        rows = []
        for slab in checks.get("slabs", []):
            t = slab.get("trial") or {}
            rows.append({"Story": slab["story"], "Element": slab["kind"],
                         "Thickness (mm)": slab["thickness_mm"], "Moment (kNm/m)": slab["moment_knm_per_m"],
                         "Trial bar (mm)": t.get("diameter_mm"), "Spacing (mm)": t.get("spacing_mm"),
                         "Status": slab["status"]})
        if rows:
            st.dataframe(pd.DataFrame(rows), use_container_width=True)
        else:
            st.warning("Shell results are unavailable. Slab reinforcement remains pending.")
        if any(not slab.get("trial") and slab["kind"] != "floor slab" for slab in checks.get("slabs", [])):
            st.warning("Some stair sections need redesign. Review supports and force peaks, then revise the stair "
                       "thickness in House details and rerun analysis.")
        st.subheader("Trial footing checks")
        footings = [{k: f.get(k) for k in ("tag", "x", "y", "size_m", "qmax_kpa", "status",
                                           "foundation_arrangement", "location_notes")}
                    for f in checks.get("footings", [])]
        if footings:
            st.dataframe(pd.DataFrame(footings), use_container_width=True)
        for issue in checks.get("issues", []):
            st.warning(issue)
        st.warning("Trial reinforcement and footing sizes need an engineer's review. "
                   "The default bearing value is illustrative. Enter the site value in House details.")
        package = s.get("rc_package", {})
        for label, key in (("Calculation PDF", "pdf"), ("Editable LaTeX", "tex")):
            if package.get(key):
                file = Path(package[key])
                st.download_button(label, file.read_bytes(), file_name=file.name)

# ----------------------------------------------------------------------------- 6. foundation design
elif wizard_step == 6:
    import json
    from nepali_house.structural_screening import refresh_foundations
    from nepali_house.rc_package import check_footing_locations, write_package
    step_navigation(6, "Next: Revision and drawings →", validate_foundation_result)
    designed = st.session_state.get("designed")
    s = st.session_state.get("etabs_result") or {}
    st.subheader("Foundation design")
    if not designed or not s.get("rc_design"):
        st.info("Run structural analysis first.")
    else:
        _, b = designed
        st.session_state.setdefault("fd_bearing", b.brief.allowable_bearing_kpa or 150.0)
        st.session_state.setdefault("fd_depth", b.brief.foundation_depth_m)
        st.session_state.setdefault("fd_weight", b.brief.soil_unit_weight_kn_m3)
        st.session_state.setdefault("fd_verified", b.brief.bearing_verified)
        keys = ("fd_bearing", "fd_depth", "fd_weight", "fd_verified")
        st.session_state.setdefault("foundation_applied", tuple(st.session_state[k] for k in keys))
        st.number_input("Gross allowable bearing (kPa)", min_value=1.0, step=10.0, key="fd_bearing",
                        on_change=clear_foundation_confirmation)
        st.number_input("Founding depth (m)", min_value=0.5, step=0.1, key="fd_depth")
        st.number_input("Backfill unit weight (kN/m³)", min_value=1.0, step=1.0, key="fd_weight")
        st.checkbox("Confirmed by geotechnical report", key="fd_verified")
        st.warning("The 150 kPa default is illustrative. Confirm site bearing, groundwater, settlement and "
                   "foundation depth with a geotechnical professional.")
        if st.button("Update foundation design and drawings"):
            try:
                path = Path(s["rc_design"]["report"])
                report = json.loads(path.read_text(encoding="utf-8"))
                b.brief.allowable_bearing_kpa = st.session_state["fd_bearing"]
                b.brief.foundation_depth_m = st.session_state["fd_depth"]
                b.brief.soil_unit_weight_kn_m3 = st.session_state["fd_weight"]
                b.brief.bearing_verified = st.session_state["fd_verified"]
                refresh_foundations(report, b.brief)
                check_footing_locations(b, report)
                package = write_package(b, st.session_state["result"]["dxf"], report)
                report["development_length"] = package["development_length"]
                path.write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
                res = st.session_state["result"]
                input_file = Path(res["folder"]) / (project_stem(b.brief) + ".yaml")
                if input_file.exists():
                    saved = yaml.safe_load(input_file.read_text(encoding="utf-8")) or {}
                    saved.update(allowable_bearing_kpa=b.brief.allowable_bearing_kpa,
                                 foundation_depth_m=b.brief.foundation_depth_m,
                                 soil_unit_weight_kn_m3=b.brief.soil_unit_weight_kn_m3,
                                 bearing_verified=b.brief.bearing_verified)
                    input_file.write_text(yaml.safe_dump(saved, sort_keys=False, allow_unicode=True), encoding="utf-8")
                s["surface_foundation_checks"] = report["surface_foundation_checks"]
                s["rc_package"] = package
                b.rc_package = package
                st.session_state["etabs_result"] = s
                st.session_state["foundation_applied"] = tuple(st.session_state[k] for k in keys)
                st.success("Foundation calculations and drawings updated.")
            except (ValueError, OSError) as ex:
                st.error(str(ex))
        checks = s.get("surface_foundation_checks") or {}
        layout = checks.get("foundation_layout", {})
        if layout:
            st.subheader("Foundation arrangement review")
            st.caption(f"Planning triggers are less than {layout['pad_gap_screen_m']*1000:.0f} mm between trial pads "
                       f"or less than {layout['boundary_screen_m']*1000:.0f} mm to the property line, including crossings.")
            for item in layout["arrangements"]:
                st.warning(f"{item['mark']} · {item['type']} · {', '.join(item['pads'])}. "
                           f"{item['reason']}. Design pending.")
                if design := item.get("design"):
                    st.caption(f"Rectangular trial {design['length_x_m']:.2f} × {design['length_y_m']:.2f} m. "
                               f"{design['status']}.")
                    if "qmax_kpa" in design:
                        st.caption(f"Service pressure {design['qmin_kpa']:.1f} to {design['qmax_kpa']:.1f} kPa. "
                                   f"Bearing input {design['bearing_kpa']:.0f} kPa ({design['bearing_source']}).")
                if item.get("isolated_review"):
                    st.caption("Retaining the isolated pad requires surveyed clearance, excavation access and verified soil data.")
            if alternatives := layout.get("edge_alternatives"):
                st.subheader("Rectangular edge-row alternatives")
                st.dataframe(pd.DataFrame([{"Mark": item["mark"], "Supports": ", ".join(item["pads"]),
                    "X (m)": round(item["design"]["length_x_m"], 2), "Y (m)": round(item["design"]["length_y_m"], 2),
                    "Min (kPa)": round(item["design"]["qmin_kpa"], 2) if "qmin_kpa" in item["design"] else None,
                    "Max (kPa)": round(item["design"]["qmax_kpa"], 2) if "qmax_kpa" in item["design"] else None,
                    "Screen": item["design"]["status"]} for item in alternatives]), use_container_width=True)
        feet = checks.get("footings", [])
        if feet:
            st.dataframe(pd.DataFrame([{k: f.get(k) for k in ("tag", "size_m", "trial_thickness_m",
                "bar_diameter_mm", "bar_spacing_mm", "bearing_source", "status", "foundation_arrangement",
                "location_notes")} for f in feet]),
                use_container_width=True)
        st.caption("Trial checks require engineering review of settlement, sliding, punching with moment transfer, "
                   "anchorage, foundation ties and boundary conditions.")

# ----------------------------------------------------------------------------- 7. revision and drawings
elif wizard_step == 7:
    step_navigation(7, None)
    st.subheader("Column revision and structural drawings")
    s = st.session_state.get("etabs_result") or {}
    revision = s.get("layout_revision") or {}
    if revision:
        st.write(f"Column size: {revision['initial_column_m']*1000:.0f} → "
                 f"{revision['final_column_m']*1000:.0f} mm")
        st.info(revision["note"])
        if revision.get("room_review"):
            st.warning("Review clear widths in: " + ", ".join(revision["room_review"]))
    seismic = s.get("seismic_checks") or {}
    if seismic.get("status") != "screen within limits":
        st.warning("Seismic review remains open. Revise the layout or model and rerun analysis before construction.")
    res = st.session_state.get("result") or {}
    if res.get("plans_png") and Path(res["plans_png"]).exists():
        st.image(res["plans_png"], caption="Saved plan snapshot", use_container_width=True)
    for label, key in (("Structural and architectural DXF", "dxf"), ("Plan snapshot", "plans_png"),
                       ("Elevation snapshot", "elev_png")):
        if res.get(key) and Path(res[key]).exists():
            file = Path(res[key])
            st.download_button(label, file.read_bytes(), file_name=file.name)
    if s.get("path") and Path(s["path"]).exists():
        file = Path(s["path"])
        st.caption(f"Owner output folder: {file.parent}")
        st.download_button("ETABS model", file.read_bytes(), file_name=file.name)
    details = (s.get("rc_package") or {}).get("details_dxf")
    if details and Path(details).exists():
        file = Path(details)
        st.download_button("Foundation and staircase drawings", file.read_bytes(), file_name=file.name)
    st.warning("Preliminary outputs require review and approval by a qualified structural engineer.")
