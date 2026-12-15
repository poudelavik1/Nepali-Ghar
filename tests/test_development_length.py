import unittest

from nepali_house.development_length import DevelopmentLengthAgent, development_length


class DevelopmentLengthTests(unittest.TestCase):
    def test_full_stress_targets(self):
        self.assertEqual(development_length(16),907)
        self.assertEqual(development_length(16,True),725)

    def test_exterior_joint_column_base_and_pad(self):
        column=dict(frame="C1",width_mm=350,depth_mm=350,bars={"diameter_mm":16},
                    geometry=dict(kind="column",story="Story1",start=(0,0,0),end=(0,0,3)))
        beam=dict(frame="B1",width_mm=230,depth_mm=375,
                  bars={"top":{"diameter_mm":16},"bottom":{"diameter_mm":12}},
                  geometry=dict(kind="beam",story="Story1",start=(0,0,3),end=(3,0,3)))
        pad=dict(tag="F1",x=0,y=0,bar_diameter_mm=12,size_m=2.2,column_m=.35,
                 trial_thickness_m=.45,cover_mm=75)
        report={"iterations":[{"members":[column,beam]}],"surface_foundation_checks":{"footings":[pad]}}
        DevelopmentLengthAgent().run(report)
        a=beam["anchorage"][0]
        self.assertEqual((a["target"],a["hook_mm"],a["available_mm"]),("Ldh",192,310))
        self.assertEqual(a["status"],"Geometry short")
        self.assertEqual(beam["anchorage"][1]["status"],"Detail pending")
        self.assertEqual(column["anchorage"][0]["available_mm"],375)
        self.assertEqual(pad["anchorage"]["available_mm"],850)
        self.assertEqual(pad["anchorage"]["status"],"Geometry fits")
