from types import SimpleNamespace
import unittest

from nepali_house.rc_package import check_footing_locations
from nepali_house.structural_screening import combined_footing_screen


class FoundationLayoutTest(unittest.TestCase):
    def screen(self, positions):
        building = SimpleNamespace(plot_poly=[], grid=SimpleNamespace(xs=[0], ys=[0]),
                                   brief=SimpleNamespace(plot_width=20, plot_depth=20))
        pads = [{"tag": tag, "x": x, "y": y, "size_m": size} for tag, x, y, size in positions]
        data = {"footings": pads}
        check_footing_locations(building, {"surface_foundation_checks": data})
        return pads, data["foundation_layout"]["arrangements"]

    def test_close_pads_and_property_line_have_separate_arrangements(self):
        pads, arrangements = self.screen([
            ("F1", 5, 5, 2), ("F2", 7.05, 5, 2), ("F3", 9.35, 5, 2),
            ("F4", .8, 12, 2), ("F5", 4, 12, 2), ("F6", 2.8, 14, None),
        ])
        combined, strap = arrangements
        self.assertEqual(combined["pads"], ["F1", "F2"])
        self.assertIn("0.050 m clear", combined["reason"])
        self.assertEqual(strap["pads"], ["F4", "F5"])
        self.assertEqual(strap["type"], "Strap footing")
        self.assertEqual(pads[2]["foundation_arrangement"], "Isolated trial")
        self.assertEqual(pads[-1]["foundation_arrangement"], "Sizing pending")

    def test_boundary_and_overlapping_chain_are_reviewed_together(self):
        _, arrangements = self.screen([
            ("F1", .8, 4, 2), ("F2", 2.65, 4, 2), ("F3", 4.8, 4, 2), ("F4", 19.1, 16, 2),
        ])
        combined, unpaired = arrangements
        self.assertEqual(combined["type"], "Boundary-constrained combined footing")
        self.assertEqual(combined["pads"], ["F1", "F2", "F3"])
        self.assertEqual(unpaired["pads"], ["F4"])
        self.assertFalse(unpaired["links"])

    def test_strap_candidate_needs_inward_lever_arm(self):
        _, arrangements = self.screen([("F1", 1.2, 4, 2), ("F2", 1.6, 8, 2)])
        self.assertEqual(arrangements[0]["pads"], ["F1"])
        self.assertFalse(arrangements[0]["links"])

    def test_diagonal_inward_candidate_leaves_strap_pending(self):
        _, arrangements = self.screen([("F1", 1.2, 4, 2), ("F2", 5, 6, 2)])
        self.assertEqual(arrangements[0]["type"], "Strap footing review")
        self.assertFalse(arrangements[0]["links"])

    def test_blocked_edge_row_includes_adjacent_pad_as_alternative(self):
        building = SimpleNamespace(plot_poly=[], grid=SimpleNamespace(xs=[0], ys=[0]),
                                   brief=SimpleNamespace(plot_width=20, plot_depth=20))
        pads = [{"tag": tag, "x": x, "y": y, "size_m": size} for tag, x, y, size in (
            ("F1", 5, 1.15, 2), ("F5", 8, 1.15, 2), ("F9", 11, 1.15, 1.5),
            ("F2", 5, 4.5, 2.8), ("F6", 8, 4.5, 2.8),
        )]
        data = {"footings": pads}
        check_footing_locations(building, {"surface_foundation_checks": data})
        layout = data["foundation_layout"]
        self.assertEqual([alt["pads"] for alt in layout["edge_alternatives"]],
                         [["F1", "F5"], ["F1", "F5", "F9"]])
        self.assertTrue(layout["arrangements"][1]["isolated_review"])
        self.assertEqual(pads[2]["foundation_arrangement"], "Isolated trial")

    def test_rectangular_footing_bearing_and_gravity_punching(self):
        load = {"case": "SLS: Gravity", "p": 100, "mx": 0, "my": 0, "fx": 0, "fy": 0}
        pads = [{"tag": tag, "x": x, "y": 1, "column_m": .35, "trial_thickness_m": .5,
                 "reactions": [load]} for tag, x in (("F1", 1), ("F2", 3))]
        inputs = {"depth_m": 1.5, "soil_weight": 18, "bearing_kpa": 150}
        result = combined_footing_screen(pads, (0, 0, 4, 2), inputs)
        self.assertAlmostEqual(result["qmax_kpa"], 55.5)
        self.assertAlmostEqual(result["qmin_kpa"], 55.5)
        self.assertEqual(len(result["gravity_punching"]), 2)
        pads[1]["reactions"] = [dict(load, case="different")]
        self.assertNotIn("qmax_kpa", combined_footing_screen(pads, (0, 0, 4, 2), inputs))
