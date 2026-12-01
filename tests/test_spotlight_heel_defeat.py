"""Spotlight Bind (foes focus her), Heel (haul back to B2) and the slow Angel defeat beats."""
from __future__ import annotations

import unittest

from tools.headless_bootstrap import install_import_stub_if_missing

install_import_stub_if_missing()

from core import story  # noqa: E402
from core.config import PlayerClass  # noqa: E402
from entities.player import FallenAngel  # noqa: E402
from systems import control as ctl  # noqa: E402
from tests.test_restraint_integration import _fight  # noqa: E402


class SpotlightHeelDefeatTests(unittest.TestCase):
    def _angel_in_party(self, seed=11):
        st, c = _fight([PlayerClass.WARRIOR, PlayerClass.ANGEL], 2, seed)
        return st, c, next(p for p in st.players if isinstance(p, FallenAngel))

    def test_spotlight_is_a_normal_binding(self):
        _st, _c, angel = self._angel_in_party()
        angel.mana = 50
        self.assertTrue(angel.apply_bind(ctl.Binding.SPOTLIGHT))
        self.assertIn(ctl.Binding.SPOTLIGHT, angel.active_binds())
        self.assertNotIn("SPOTLIGHT", ctl.HOLD_BINDS)

    def test_spotlight_pulls_foes_onto_her(self):
        st, c, angel = self._angel_in_party()
        angel.mana = 50
        base = sum(1 for _ in range(400) if c._pick_target() is angel)
        angel.apply_bind(ctl.Binding.SPOTLIGHT)
        lit = sum(1 for _ in range(400) if c._pick_target() is angel)
        self.assertGreater(lit, base)

    def test_heel_cell_and_defeat_beats(self):
        _st, _c, angel = self._angel_in_party()
        angel.grid.step((1, 0))
        angel.grid.moved = False
        self.assertTrue(angel.grid.lunge(ctl.CENTER) is False)
        self.assertEqual(angel.grid.pos, ctl.CENTER)
        self.assertGreaterEqual(len(story.ANGEL_DEFEAT_BEATS), 6)
        self.assertGreater(story.ANGEL_DEFEAT_BEAT_SECONDS, 1.0)


if __name__ == "__main__":
    unittest.main()
