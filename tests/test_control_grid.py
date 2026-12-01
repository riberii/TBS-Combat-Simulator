"""Angel control: pure grid/binding rules (systems/control.py) - no combat, no pygame."""
from __future__ import annotations

import unittest

from systems import control as ctl


class GridRulesTests(unittest.TestCase):
    def test_coordinates_round_trip(self):
        for cell in ctl.all_cells():
            self.assertEqual(ctl.parse_cell(ctl.cell_label(cell)), cell)
        self.assertEqual(ctl.cell_label((0, 0)), "A1")
        self.assertEqual(ctl.cell_label((2, 2)), "C3")
        for bad in ("", "D1", "A4", "A0", "AA", "11", None):
            self.assertIsNone(ctl.parse_cell(bad))

    def test_nine_distinct_cells(self):
        self.assertEqual(len(set(ctl.all_cells())), 9)

    def test_step_is_orthogonal_and_once_per_turn(self):
        g = ctl.ControlGrid()
        self.assertEqual(g.pos, (1, 1))
        self.assertFalse(g.can_step((0, 0)), "diagonals are not allowed")
        self.assertFalse(g.can_step((1, 1)), "cannot step onto yourself")
        self.assertTrue(g.can_step((1, 0)))
        self.assertFalse(g.step((1, 0)))
        self.assertEqual(g.pos, (1, 0))
        self.assertFalse(g.can_step((0, 0)), "one free step per turn")
        g.new_turn()
        self.assertTrue(g.can_step((0, 0)))

    def test_corner_has_two_neighbours_centre_has_four(self):
        g = ctl.ControlGrid()
        self.assertEqual(len(g.neighbours((0, 0))), 2)
        self.assertEqual(len(g.neighbours((1, 1))), 4)

    def test_trap_rules(self):
        g = ctl.ControlGrid()
        self.assertFalse(g.set_trap(g.pos), "cannot lay a glyph under her own feet")
        self.assertTrue(g.set_trap((0, 0)))
        self.assertFalse(g.set_trap((0, 0)), "no stacking")
        self.assertTrue(g.set_trap((2, 2)))
        self.assertTrue(g.set_trap((2, 0)))
        self.assertFalse(g.set_trap((0, 2)), f"at most {ctl.MAX_TRAPS} glyphs")
        self.assertFalse(g.set_trap((5, 5)), "out of bounds")

    def test_stepping_on_a_glyph_fires_and_spends_it(self):
        g = ctl.ControlGrid()
        g.set_trap((1, 0))
        self.assertTrue(g.step((1, 0)))
        self.assertNotIn((1, 0), g.traps)

    def test_lunge_ignores_the_step_limit_and_fires_glyphs(self):
        g = ctl.ControlGrid()
        g.moved = True
        g.set_trap((2, 0))
        self.assertTrue(g.lunge(ctl.lunge_cell(2)))
        self.assertEqual(g.pos, (2, 0))
        self.assertFalse(g.lunge((9, 9)))

    def test_lunge_cell_is_front_row_of_the_foe_column(self):
        self.assertEqual([ctl.lunge_cell(i) for i in range(5)], [(0, 0), (1, 0), (2, 0), (0, 0), (1, 0)])

    def test_reset_and_view(self):
        g = ctl.ControlGrid()
        g.set_trap((0, 0))
        g.step((1, 2))
        v = g.view()
        self.assertEqual(v["label"], "B3")
        self.assertEqual(v["traps"], [(0, 0)])
        g.reset()
        self.assertEqual((g.pos, g.traps, g.moved), (ctl.CENTER, set(), False))

    def test_calm_bonus_is_capped(self):
        self.assertEqual(ctl.calm_bonus(0), 0.0)
        self.assertEqual(ctl.calm_bonus(1), ctl.CALM_PER_BINDING)
        self.assertEqual(ctl.calm_bonus(99), ctl.CALM_CAP)

    def test_every_binding_has_label_cost_and_text(self):
        names = {b.label for b in ctl.Binding}
        self.assertEqual(len(names), len(ctl.Binding))
        for b in ctl.Binding:
            self.assertTrue(b.label and b.desc and b.mp > 0)
        self.assertTrue({"Cuffs", "Chain", "Cords", "Magic Bind", "Wing Bar", "Obedience Collar"} <= names)


if __name__ == "__main__":
    unittest.main()
