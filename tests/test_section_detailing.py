import unittest

from nepali_house.rc_checks import (
    beam_bars, beam_grid_line, beam_line_reinforcement, beam_links, beam_side_face, beam_stirrup_schedule,
    column_bars, column_links,
)
from nepali_house.structural_drawing import bar_groups, hoop_path, link_segments
from nepali_house.frame_elevation import stirrup_positions


class SectionDetailTests(unittest.TestCase):
    def test_wider_middle_links_only_when_trial_permits(self):
        row = dict(width_mm=300, depth_mm=450, top_required_mm2=200,
                   bottom_required_mm2=200, torsion_required_mm2=0,
                   shear_mm2_per_m=280, torsion_transverse_mm2_per_m=0)
        row["bars"] = beam_line_reinforcement(300,450,[row])
        schedule = beam_stirrup_schedule([row])
        self.assertGreater(schedule["middle_spacing_mm"], schedule["end_spacing_mm"])
        positions = stirrup_positions(3500,schedule)
        self.assertEqual((positions[0],positions[-1]),(50,3450))
        self.assertTrue(all(b-a<=schedule["middle_spacing_mm"]+1e-6
                            for a,b in zip(positions,positions[1:])))
        row["torsion_transverse_mm2_per_m"] = 35
        schedule = beam_stirrup_schedule([row])
        self.assertEqual(schedule["middle_spacing_mm"],schedule["end_spacing_mm"])

    def test_grid_line_uses_all_beam_demands(self):
        self.assertEqual(beam_grid_line((0, 3), (4, 3)), beam_grid_line((7, 3), (4, 3)))
        self.assertNotEqual(beam_grid_line((0, 3), (4, 3)), beam_grid_line((3, 0), (3, 4)))
        self.assertIsNone(beam_grid_line((0, 0), (3, 4)))
        demands = [
            dict(top_required_mm2=900, bottom_required_mm2=200, torsion_required_mm2=0,
                 shear_mm2_per_m=300, torsion_transverse_mm2_per_m=0),
            dict(top_required_mm2=250, bottom_required_mm2=800, torsion_required_mm2=50,
                 shear_mm2_per_m=1600, torsion_transverse_mm2_per_m=200),
        ]
        bars = beam_line_reinforcement(450, 600, demands)
        self.assertGreaterEqual(bars["top"]["area_mm2"], 900)
        self.assertGreaterEqual(bars["bottom"]["area_mm2"], 850)
        link = bars["trial_links"]
        from nepali_house.rc_checks import bar_area
        self.assertGreaterEqual(link["legs"]*bar_area(link["diameter_mm"])*1000/link["spacing_mm"], 1800)

    def test_column_crossties_follow_hoop_size(self):
        small=column_bars(350,350,0)
        large=column_bars(400,400,0)
        a=column_links(500,350,350,small)
        b=column_links(500,400,400,large)
        self.assertEqual((a["legs_vertical"],a["legs_horizontal"]),(2,2))
        self.assertGreater(b["legs_vertical"],2)
        self.assertGreater(b["legs_horizontal"],2)
        large["trial_links"]=b
        self.assertGreater(len(link_segments("column",400,400,large)),2)

    def test_four_leg_beam_and_side_face(self):
        face=beam_bars(450,700,1200,link=12,min_count=4)
        links=beam_links(5000,face["effective_depth_mm"],face["diameter_mm"],4)
        links["crosstie_bar_indices"]=[1,face["count"]-2]
        bars={"top":face,"bottom":dict(face),"trial_links":links}
        self.assertEqual(links["legs"],4)
        self.assertGreater(len(link_segments("beam",450,700,bars)),2)
        hoop = hoop_path("beam",450,700,bars)
        cover = 40+links["diameter_mm"]/2
        self.assertAlmostEqual(min(x for x,y in hoop), cover)
        self.assertAlmostEqual(max(x for x,y in hoop), 450-cover)
        self.assertGreater(len({round(x,2) for x,y in hoop}), 12)
        self.assertIsNone(beam_side_face(300,750,8))
        self.assertIsNotNone(beam_side_face(300,800,8))
        self.assertTrue(bar_groups("beam",450,700,bars))


if __name__=="__main__":
    unittest.main()
