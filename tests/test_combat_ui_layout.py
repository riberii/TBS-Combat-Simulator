"""Combat UI layout, restraint-to-body mapping and action-list geometry (pure logic; no display needed)."""
from __future__ import annotations

import unittest

from tools.headless_bootstrap import install_import_stub_if_missing

install_import_stub_if_missing()

from entities.player import Restraint  # noqa: E402
from ui import art_sprite, combat_layout as L  # noqa: E402
from ui.restraint_map import GAME_TO_VISUAL, visual_value  # noqa: E402


class ZoneTests(unittest.TestCase):
    def test_no_fixed_zone_overlaps_for_any_party_size(self):
        for n in (1, 2, 3):
            self.assertEqual(L.overlapping_pairs(L.fixed_zones(n)), [], f"party size {n}")

    def test_sidebar_never_reaches_pile_counters_even_when_huge(self):
        box = L.sidebar_box(10_000)
        self.assertLessEqual(box.bottom, L.PILES.y)

    def test_command_panel_below_enemy_feet_and_on_screen(self):
        self.assertGreater(L.COMMAND.y, 530)
        self.assertLessEqual(L.COMMAND.bottom, L.H)

    def test_all_rows_fit_inside_command_panel(self):
        self.assertLessEqual(L.row_box(L.MAX_ROWS - 1).bottom, L.COMMAND.bottom)


class MenuWindowTests(unittest.TestCase):
    def test_short_list_shows_everything(self):
        self.assertEqual(L.menu_window(5, 3), (0, 5))

    def test_selection_always_visible_and_window_size_constant(self):
        for count in (9, 12, 20):
            for idx in range(count):
                a, b = L.menu_window(count, idx)
                self.assertTrue(a <= idx < b)
                self.assertEqual(b - a, L.MAX_ROWS)
                self.assertTrue(0 <= a and b <= count)

    def test_row_at_matches_window(self):
        count, idx = 8, 0
        for slot in range(count):
            b = L.row_box(slot)
            self.assertEqual(L.row_at((b.x + 5, b.y + 5), count, idx), slot)
        self.assertIsNone(L.row_at((5, 5), count, idx))

    def test_wrap_lines_ellipsis_and_limit(self):
        m = lambda s: len(s) * 6
        lines = L.wrap_lines(m, "word " * 60, 120, 3)
        self.assertEqual(len(lines), 3)
        self.assertTrue(lines[-1].endswith("..."))
        self.assertTrue(all(m(x) <= 120 for x in lines))


class RestraintMapTests(unittest.TestCase):
    def test_every_gameplay_restraint_has_a_visual(self):
        for r in Restraint:
            self.assertIsNotNone(visual_value(r.name), r.name)

    def test_visuals_are_unique_and_real_kinds(self):
        from ui.renderer import RestraintKind
        vals = list(GAME_TO_VISUAL.values())
        self.assertEqual(len(vals), len(set(vals)))
        for v in vals:
            RestraintKind(v)

    def test_iron_gag_has_its_own_silhouette(self):
        self.assertEqual(visual_value("IRON_GAG"), "iron_gag")


class HitBoxTests(unittest.TestCase):
    def test_gag_box_sits_on_the_mouth_not_the_wrists(self):
        hf = art_sprite.hit_fractions("fallen_angel")
        mx, my = art_sprite.ANCHORS["fallen_angel"]["mouth"]
        (x0, y0, x1, y1), = hf["iron_gag"]
        self.assertTrue(x0 <= mx <= x1 and y0 <= my <= y1)
        for (cx0, cy0, cx1, cy1) in hf["sacred_rune_bindings"]:
            self.assertFalse(x0 < cx1 and cx0 < x1 and y0 < cy1 and cy0 < y1, "gag overlaps a wrist cuff")

    def test_blindfold_on_eyes_and_gag_not_inside_it(self):
        hf = art_sprite.hit_fractions("fallen_angel")
        (bx0, by0, bx1, by1), = hf["blindfold"]
        for ex, ey in art_sprite.ANCHORS["fallen_angel"]["eyes"]:
            self.assertTrue(bx0 <= ex <= bx1 and by0 <= ey <= by1)
        mx, my = art_sprite.ANCHORS["fallen_angel"]["mouth"]
        self.assertFalse(bx0 <= mx <= bx1 and by0 <= my <= by1)

    def test_every_kind_has_a_box_inside_the_figure(self):
        for key in ("fallen_angel", "witch"):
            for kv, rects in art_sprite.hit_fractions(key).items():
                self.assertTrue(rects, kv)
                for x0, y0, x1, y1 in rects:
                    self.assertTrue(0.0 <= x0 < x1 <= 1.0 and 0.0 <= y0 < y1 <= 1.0, (key, kv, (x0, y0, x1, y1)))


if __name__ == "__main__":
    unittest.main()
