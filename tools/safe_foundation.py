"""Run a preliminary gravity foundation review in an open CSI SAFE 22 session."""
import argparse
import csv
import json
import math
from collections import Counter
from pathlib import Path


SAFE_OBJECT = "CSI.SAFE.API.ETABSObject"  # SAFE's registered API object name.
SERVICE = "SLS_Gravity"
STRENGTH = "IS456_Gravity"


def checked(result, operation):
    status = result[-1] if isinstance(result, (list, tuple)) else result
    if status != 0:
        raise RuntimeError(f"{operation} returned {status}")
    return result


def export_table(tables, key, folder):
    result = tables.GetTableForDisplayArray(key, [], "", 0, [], 0, [])
    checked(result, key)
    fields, count, data = result[-4:-1]
    rows = [dict(zip(fields, data[i * len(fields):(i + 1) * len(fields)])) for i in range(count)]
    if rows:
        with (folder / (key + ".csv")).open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
    return rows


def edit_table(tables, key, fields, rows):
    version, _, _, _, _ = checked(tables.GetTableForEditingArray(key, "", 0, [], 0, []), key)
    checked(tables.SetTableForEditingArray(key, version, fields, len(rows),
                                          [str(value) for row in rows for value in row]), key)
    applied = checked(tables.ApplyEditedTables(True, 0, 0, 0, 0, ""), key)
    if applied[0] or applied[1]:
        raise RuntimeError(applied[-2])


def analyze(model, report, folder, modulus):
    surface = report["surface_foundation_checks"]
    layout = surface["foundation_layout"]
    pads = {row["tag"]: row for row in surface["footings"]}
    selected = [item for item in layout["arrangements"] if "rectangle_m" in item
                and not item["crosses_property_line"] and not item["footprint_conflicts"]]
    alternatives = [item for item in layout.get("edge_alternatives", [])
                    if item["design"]["status"] == "Trial passes bearing envelope"]
    if alternatives:
        selected.append(min(alternatives, key=lambda item: (len(item["pads"]), item["mark"])))
    if not selected:
        raise ValueError("The report has no eligible rectangular trial footing.")
    if max(Counter(tag for item in selected for tag in item["pads"]).values()) > 1:
        raise ValueError("Selected footing trials share a support. Use separate SAFE models.")
    loads = {}
    for item in selected:
        for tag in item["pads"]:
            rows = [row for row in pads[tag]["reactions"] if row["case"] == "SLS: Gravity"]
            if len(rows) != 1 or any(not math.isfinite(rows[0][key]) for key in ("p", "mx", "my")):
                raise ValueError(f"{tag} requires one finite, concurrent ETABS gravity reaction.")
            loads[tag] = rows[0]

    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "Foundation_gravity_review.fdb"
    if (path.exists() or model.GetModelFilename() not in (None, "", "(Untitled)")
            or model.AreaObj.Count() or model.PointObj.Count() or model.FrameObj.Count()):
        raise ValueError("Start with a blank SAFE session and use a new output folder.")
    checked(model.InitializeNewModel(6), "kN-m initialization")
    checked(model.File.NewBlank(), "new blank model")
    checked(model.DesignConcrete.SetCode("IS 456:2000"), "IS 456 design code")
    checked(model.PropMaterial.SetMaterial("M20", 2), "M20 concrete")
    checked(model.PropMaterial.SetMPIsotropic("M20", 22_360_680.0, 0.2, 1e-5), "M20 elasticity")
    checked(model.PropMaterial.SetOConcrete("M20", 20_000.0, False, 1, 2, 4, .002, .0035), "M20 strength")
    checked(model.PropAreaSpring.SetAreaSpringProp("Soil_Trial", 0, 0, modulus, 0), "soil springs")
    checked(model.LoadPatterns.Add("ETABS_Gravity", 8, 0, True), "ETABS gravity pattern")
    inputs = surface["foundation_inputs"]
    points, depths, applied_vertical = {}, {}, 0.0
    for item in selected:
        mark = item["mark"]
        x0, y0, x1, y1 = item["rectangle_m"]
        thickness = item["design"]["trial_thickness_m"]
        area = (x1-x0)*(y1-y0)
        checked(model.PropArea.SetSlab(mark, 6, 2, "M20", thickness), "footing section " + mark)
        name = checked(model.AreaObj.AddByCoord(4, [x0,x1,x1,x0], [y0,y0,y1,y1], [0]*4,
                                                "", mark, mark), "footing geometry " + mark)[-2]
        checked(model.AreaObj.SetSpringAssignment(name, "Soil_Trial"), "soil support " + mark)
        overburden = 25*thickness + inputs["soil_weight"]*(inputs["depth_m"]-thickness)
        checked(model.AreaObj.SetLoadUniform(name, "ETABS_Gravity", overburden, 10, True, "Global"),
                "footing weight and overburden " + mark)
        applied_vertical += area*overburden
        _, corners, _ = checked(model.AreaObj.GetPoints(name, 0, []), "footing corner points")
        checked(model.PointObj.SetRestraint(corners[0], [True, True, False, False, False, False]), "plan stabilization")
        checked(model.PointObj.SetRestraint(corners[1], [False, True, False, False, False, False]), "plan stabilization")
        for tag in item["pads"]:
            pad, reaction = pads[tag], loads[tag]
            point, _ = checked(model.PointObj.AddCartesian(pad["x"], pad["y"], 0, "", tag), "column " + tag)
            points[point] = tag
            depths[point] = thickness-.075-1.5*.025
            applied_vertical += reaction["p"]
            checked(model.PointObj.SetLoadForce(point, "ETABS_Gravity",
                    [0., 0., -reaction["p"], -reaction["mx"], -reaction["my"], 0.], True), "gravity at " + tag)

    tables = model.DatabaseTables
    set_soil_modulus(tables, modulus)
    edit_table(tables, "Analysis Options - Automatic Mesh Settings for Floors",
               ["MeshOpt", "Localized", "MergeJoints", "MaxMeshSize"], [("General", "", "", "0.20")])
    force_table = "Joint Loads Assignments - Force"
    _, fields, count, values, _ = checked(tables.GetTableForEditingArray(force_table, "", 0, [], 0, []), force_table)
    if count != len(points):
        raise RuntimeError("SAFE did not retain all transferred column loads.")
    forces = []
    for i in range(count):
        row = dict(zip(fields, values[i*len(fields):(i+1)*len(fields)]))
        size = pads[points[row["UniqueName"]]]["column_m"]
        row.update(XDim=size, YDim=size)
        forces.append(list(row.values()))
    edit_table(tables, force_table, fields, forces)
    set_punching_depths(tables, depths)
    preferences = "Concrete Design Preferences - IS 456-2000"
    _, fields, count, values, _ = checked(tables.GetTableForEditingArray(preferences, "", 0, [], 0, []), preferences)
    if count != 1:
        raise RuntimeError("SAFE returned unexpected IS 456 preferences.")
    settings = dict(zip(fields, values))
    settings.update(CoverTop="0.075", CoverBot="0.075")
    edit_table(tables, preferences, list(settings), [list(settings.values())])
    for name, factor in ((SERVICE, 1.0), (STRENGTH, 1.5)):
        checked(model.RespCombo.Add(name, 0), "combination " + name)
        checked(model.RespCombo.SetCaseList(name, 0, "ETABS_Gravity", factor), "combination factor " + name)
    edit_table(tables, "Concrete Slab Design Load Combination Data", ["ComboType", "ComboName"], [("Strength", STRENGTH)])
    checked(model.Analyze.SetRunCaseFlag("", False, True), "reset analysis cases")
    checked(model.Analyze.SetRunCaseFlag("ETABS_Gravity", True), "enable gravity case")
    checked(model.File.Save(str(path)), "save SAFE trial")
    checked(model.Analyze.RunAnalysis(), "run SAFE analysis")
    checked(tables.SetLoadCombinationsSelectedForDisplay([SERVICE, STRENGTH]), "select result combinations")
    checked(tables.SetLoadCasesSelectedForDisplay([]), "filter result cases")
    results = {"model": path.name, "stiffness_kn_m3": modulus, "applied_vertical_kn": applied_vertical,
               "footings": [item["mark"] for item in selected], "point_to_footing": points,
               "etabs_gravity": loads, "bearing_inputs": inputs}
    results["soil_pressures"] = export_table(tables, "Soil Pressures", folder)
    results["base_reactions"] = export_table(tables, "Base Reactions", folder)
    checked(model.DesignConcreteSlab.StartSlabDesign(), "IS 456 slab design")
    results["punching"] = export_table(tables, "Concrete Slab Design - Punching Shear Data", folder)
    if not results["soil_pressures"] or not results["punching"]:
        raise RuntimeError("SAFE did not return soil pressures and punching results.")
    if ({row["Point"] for row in results["punching"]} != set(depths)
            or any(abs(float(row["Depth"])-depths[row["Point"]]) > .001 for row in results["punching"])):
        raise RuntimeError("SAFE punching results do not match the loaded supports and trial depths.")
    service_reaction = next(row for row in results["base_reactions"] if row["OutputCase"] == SERVICE)
    if not math.isclose(float(service_reaction["FZ"]), applied_vertical, abs_tol=.01):
        raise RuntimeError("SAFE gravity reaction does not balance the applied loads.")
    (folder / "SAFE_gravity_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")


def set_punching_depths(tables, depths):
    """Use the trial cover and two orthogonal bar layers in the punching check."""
    if any(depth <= 0 for depth in depths.values()):
        raise ValueError("Trial footing thickness cannot provide the required effective depth.")
    fields = ["UniqueName", "CheckPunchingShear", "LocationType", "Perimeter", "UserXDim", "UserYDim",
              "UserAngle", "EffDepthType", "EffDepth", "OpeningDef", "RebarType"]
    rows = [(point, "Program Determined", "Auto", "Auto", "", "", "", "Specified", depth, "Auto", "None")
            for point, depth in depths.items()]
    edit_table(tables, "Concrete Slab Design Overwrites - Punching Shear - General", fields, rows)


def set_soil_modulus(tables, modulus):
    """Set and verify SAFE's foundation-specific subgrade stiffness table."""
    key = "Spring Property Definitions - Area Springs"
    _, fields, count, values, _ = checked(tables.GetTableForEditingArray(key, "", 0, [], 0, []), key)
    rows = [dict(zip(fields, values[i*len(fields):(i+1)*len(fields)])) for i in range(count)]
    spring = next(row for row in rows if row["Name"] == "Soil_Trial")
    spring["SubModulus"] = modulus
    edit_table(tables, key, fields, [list(row.values()) for row in rows])
    _, fields, count, values, _ = checked(tables.GetTableForEditingArray(key, "", 0, [], 0, []), key)
    rows = [dict(zip(fields, values[i*len(fields):(i+1)*len(fields)])) for i in range(count)]
    spring = next(row for row in rows if row["Name"] == "Soil_Trial")
    if not math.isclose(float(spring["SubModulus"]), modulus):
        raise RuntimeError("SAFE did not retain the selected subgrade modulus.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--subgrade", type=float, required=True, help="Trial soil modulus in kN/m³")
    args = parser.parse_args()
    if not math.isfinite(args.subgrade) or args.subgrade <= 0:
        parser.error("Subgrade modulus must be positive.")
    import comtypes.client
    helper = comtypes.client.CreateObject("SAFEv1.Helper")
    app = helper.GetObject(SAFE_OBJECT)
    if app is None:
        raise RuntimeError("Open SAFE 22 in the same Windows desktop session as this command.")
    analyze(app.SapModel, json.loads(args.report.read_text(encoding="utf-8")), args.output.resolve(), args.subgrade)


if __name__ == "__main__":
    main()
