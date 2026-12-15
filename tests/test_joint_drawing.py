import unittest

from nepali_house.joint_drawing import (beam_slab_sides, column_joint_outline, opposite_beam,
                                       same_column_bars, through_bar_faces)


class JointDrawingTests(unittest.TestCase):
    def test_support_face_interrupts_at_connected_beam(self):
        segments=[]
        column_joint_outline(lambda a,b: segments.append((a,b)),0,1,0,5,2,3,left_arm=-2)
        self.assertIn(((0,0),(0,2)),segments)
        self.assertIn(((0,3),(0,5)),segments)
        self.assertIn(((0,3),(-2,3)),segments)
        self.assertNotIn(((0,0),(0,5)),segments)
        self.assertIn(((1,0),(1,5)),segments)

    def test_beam_flange_matches_adjacent_slab_cells(self):
        g={"start":(0,3,3),"end":(3,3,3)}
        x,y=[0,3],[0,3,6]
        self.assertEqual(beam_slab_sides(g,x,y,{(0,0),(0,1)}),(True,True))
        self.assertEqual(beam_slab_sides(g,x,y,{(0,1)}),(False,True))

    def test_beam_bar_continuity_requires_opposite_span_and_matching_face(self):
        node=(3,0,3)
        def beam(end, bottom=16, depth=450):
            return {"geometry":{"start":node,"end":end},"depth_mm":depth,
                    "bars":{"top":{"count":3,"diameter_mm":16},"bottom":{"count":3,"diameter_mm":bottom}}}
        left, right, perpendicular=beam((0,0,3)),beam((6,0,3),20),beam((3,3,3))
        self.assertIs(opposite_beam(left,node,(0,0,3),[left,right,perpendicular]),right)
        self.assertIsNone(opposite_beam(left,node,(0,0,3),[perpendicular]))
        self.assertEqual(through_bar_faces(left,right),{"top"})
        self.assertFalse(through_bar_faces(left,beam((6,0,3),depth=500)))

    def test_column_tie_spacing_does_not_interrupt_matching_vertical_bars(self):
        def column(dia,spacing):
            return {"width_mm":350,"depth_mm":350,
                    "bars":{"count":8,"diameter_mm":dia,"trial_links":{"spacing_mm":spacing}}}
        self.assertTrue(same_column_bars(column(16,75),column(16,100)))
        self.assertFalse(same_column_bars(column(16,75),column(20,75)))
