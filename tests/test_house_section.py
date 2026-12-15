import unittest
from pathlib import Path

import ezdxf

from nepali_house.agents.elevation import PLINTH
from nepali_house.house_section import draw_house_section
from nepali_house.orchestrator import Orchestrator, load_brief


class HouseSectionTests(unittest.TestCase):
    def test_stair_head_column_closes_at_roof(self):
        example = Path(__file__).resolve().parents[1] / "examples" / "south_facing_mixed.yaml"
        building = Orchestrator(load_brief(example)).run()
        doc = ezdxf.new("R2000")
        draw_house_section(building, doc, origin=(100, 0))
        modelspace = doc.modelspace()
        columns = [e for e in modelspace.query("LWPOLYLINE") if e.dxf.layer == "HS_CUT"]
        self.assertEqual(len(columns), 3)
        self.assertTrue(all(e.closed for e in columns))
        stair_head = list(columns[0].get_points("xy"))
        roof_bearing = PLINTH + building.brief.floors * building.rules["floor_height"]
        roof_bearing += building.rules.get("mumty_height", 2.7)
        roof_edge = [x for x, y in stair_head if abs(y - roof_bearing) < 1e-6]
        self.assertEqual(len(roof_edge), 2)
        self.assertTrue(any(
            e.dxf.layer == "HS_CUT"
            and abs(e.dxf.start.y - roof_bearing) < 1e-6
            and abs(e.dxf.end.y - roof_bearing) < 1e-6
            and min(e.dxf.start.x, e.dxf.end.x) <= min(roof_edge) + 1e-6
            and max(e.dxf.start.x, e.dxf.end.x) >= max(roof_edge) - 1e-6
            for e in modelspace.query("LINE")
        ))
        self.assertTrue(any(e.dxf.text == "Terrace exit" for e in modelspace.query("TEXT")))
