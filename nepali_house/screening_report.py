"""Additional calculation-book sections for structural screening."""
from .report_figures import footing_figure, stair_figure, stair_plan_figure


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
                  r"Unverified bearing values are illustrative assumptions. Square pads use concurrent service reactions, "
                  r"full contact, trial thickness and backfill weight. Structural screening uses an upper-bound "
                  r"ultimate net pressure for flexure and shear. Verify settlement, sliding, overturning, "
                  r"one-way and punching shear, reinforcement and foundation ties under NBC 105:2025 2.2.5.",
                  r"For a square pad of width $B$, the corner pressures are screened using "
                  r"$M_*=|M_x|+|M_y|+D_f(|F_x|+|F_y|)$ and "
                  r"$q=P/B^2+25h+\gamma(D_f-h)\pm6M_*/B^3$. "
                  r"The ultimate pressure bound is used for the column-face moment $M=q a^2/2$, "
                  r"where $a=(B-c)/2$. Check the resulting shear and reinforcement against the complete design."]
        for f in data["footings"]:
            lines.append(escape(f"{f['tag']} at ({f['x']:.2f}, {f['y']:.2f}) m. {f['status']}.") + r"\par")
            if f.get("size_m"):
                lines.append(footing_figure(f))
                lines.append(f"Trial width {f['size_m']:.2f} m, trial thickness {f['trial_thickness_m']:.2f} m, "
                             f"maximum pressure {f['qmax_kpa']:.1f} kPa, minimum {f['qmin_kpa']:.1f} kPa. " +
                             escape(", ".join(f.get("location_notes", []))) + r"\par")
                lines.append(escape(f"Bearing {f.get('bearing_kpa', 0):.0f} kPa, "
                                    f"{f.get('bearing_source', 'unverified')}.") + r"\par")
                if f.get("bar_diameter_mm"):
                    lines.append(f"Trial bottom steel {f['bar_diameter_mm']} mm at {f['bar_spacing_mm']} mm "
                                 f"each way. Moment {f['moment_knm_per_m']:.2f} kNm/m, "
                                 f"one-way shear {f['one_way_mpa']:.3f} N/mm$^2$, "
                                 f"punching {f['punching_mpa']:.3f} N/mm$^2$." + r"\par")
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
                         f"V = {s['shear_kn_per_m']:.2f} kN/m.")
            t = s.get("trial")
            if s["kind"].startswith("flight") or s["kind"] in ("mid landing", "floor landing"):
                lines.append(stair_figure(s))
                if s["kind"].startswith("flight") and t:
                    lines.append(stair_plan_figure(t))
            lines.append((f"Trial {t['diameter_mm']} mm at {t['spacing_mm']} mm, "
                          f"$A_s={t['area_mm2_per_m']:.1f}$ mm$^2$/m." if t else "Reinforcement review required.") + r"\par")
        lines += [escape(v) + r"\par" for v in data["issues"]]
    return lines
