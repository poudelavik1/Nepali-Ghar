import unittest

from nepali_house.joint_drawing import beam_slab_sides, column_joint_outline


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
