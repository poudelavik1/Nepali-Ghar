"""Additional calculation-book sections for structural screening."""


def screening_tex(report, escape):
    lines = []
    seismic = report.get("seismic_checks")
    if seismic:
        lines += [r"\section*{Seismic checks}", escape(seismic["method"]) + r"\par",
                  escape(seismic.get("method_applicability", "Review analysis method")) + r"\par",
                  "Mass participation: " + escape(seismic.get("mass_status", "Unavailable")) + r"\par",
                  f"Amplified empirical period {seismic.get('empirical_period_s', 0):.3f} s. "
                  "Mode 1 may be torsional. Confirm the translational Rayleigh period under NBC 105:2025 5.1." + r"\par"]
        for m in seismic["modes"]:
            lines.append(f"Mode {m['mode']:.0f}, T = {m['period_s']:.3f} s, cumulative X "
                         f"{100*m['sum_ux']:.1f}\\%, Y {100*m['sum_uy']:.1f}\\%." + r"\par")
        for d in seismic["drifts"]:
            lines.append(escape(d["story"] + " " + d["case"] + " " + d["direction"]) +
                         f" {d['design_ratio']:.5f} / {d['limit']:.5f} " + escape(d["status"]) + r"\par")
        lines += [escape(v) + r"\par" for v in seismic["issues"]]
    data = report.get("surface_foundation_checks")
    if data:
        lines += [r"\section*{Isolated footing bearing screen}",
                  r"Gross allowable bearing is supplied by the user. Square pads use concurrent service reactions, "
                  r"full contact, a trial thickness and backfill weight. Verify settlement, sliding, overturning, "
                  r"one-way and punching shear, reinforcement and foundation ties under NBC 105:2025 2.2.5."]
        for f in data["footings"]:
            lines.append(escape(f"{f['tag']} at ({f['x']:.2f}, {f['y']:.2f}) m. {f['status']}.") + r"\par")
            if f.get("size_m"):
                lines.append(r"\begin{tikzpicture}[scale=0.65]\draw[thick] (0,0) rectangle (2,2); "
                             r"\draw[thick] (0.8,0.8) rectangle (1.2,1.2); "
                             r"\node[below] at (1,0) {Plan schematic};\end{tikzpicture}\par")
                lines.append(f"Trial width {f['size_m']:.2f} m, trial thickness {f['trial_thickness_m']:.2f} m, "
                             f"maximum pressure {f['qmax_kpa']:.1f} kPa, minimum {f['qmin_kpa']:.1f} kPa. " +
                             escape(", ".join(f.get("location_notes", []))) + r"\par")
            if f.get("reactions"):
                lines.append(f"Maximum service P {f['max_service_p_kn']:.1f} kN. "
                             f"Maximum absolute moments {f['max_abs_mx_knm']:.1f}, {f['max_abs_my_knm']:.1f} kNm." + r"\par")
        lines += [r"\section*{Floor and stair slab flexure screen}",
                  r"Shell moments are enveloped as $|M_{11}|+|M_{12}|$ and $|M_{22}|+|M_{12}|$. "
                  r"Trial bars are applied to both faces and directions for screening. Local axes, membrane forces, "
                  r"shear, punching, deflection, cover and anchorage require separate verification."]
        for s in data["slabs"]:
            lines.append(escape(s["story"] + " " + s["kind"]) +
                         f", {s['thickness_mm']} mm thick, M = {s['moment_knm_per_m']:.2f} kNm/m, "
                         f"V = {s['shear_kn_per_m']:.2f} kN/m. ")
            t = s.get("trial")
            if t:
                lines.append(r"\begin{tikzpicture}[scale=0.65]\draw[thick] (0,0) rectangle (4,0.9); "
                             r"\draw[red] (0.2,0.18)--(3.8,0.18) (0.2,0.72)--(3.8,0.72); "
                             r"\foreach \x in {0.4,0.8,...,3.6} {\fill[red] (\x,0.27) circle (0.05) "
                             r"(\x,0.63) circle (0.05);} \node[below] at (2,0) {Section schematic};"
                             r"\end{tikzpicture}\par")
            lines.append((f"Trial {t['diameter_mm']} mm at {t['spacing_mm']} mm, "
                          f"$A_s={t['area_mm2_per_m']:.1f}$ mm$^2$/m." if t else "Reinforcement review required.") + r"\par")
        lines += [escape(v) + r"\par" for v in data["issues"]]
    return lines
