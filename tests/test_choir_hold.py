"""Choir's Hold: a lone Angel opens a fight seized (round 1), cannot strike, cannot die, and is released in round 2."""
from __future__ import annotations

import unittest

from tools.headless_bootstrap import install_import_stub_if_missing

install_import_stub_if_missing()

from core.config import PlayerClass  # noqa: E402
from entities.player import FallenAngel, Restraint  # noqa: E402
from systems import control as ctl  # noqa: E402
from tests.test_restraint_integration import _fight, _to_menu  # noqa: E402


def _solo(seed=7):
    st, c = _fight([PlayerClass.ANGEL], 2, seed)
    return st, c, next(p for p in st.players if isinstance(p, FallenAngel))


class ChoirHoldTests(unittest.TestCase):
    def test_lone_angel_starts_held_and_bound(self):
        _st, c, angel = _solo()
        self.assertTrue(angel.held)
        for name in ctl.HOLD_BINDS:
            self.assertIn(ctl.Binding[name], angel.binds)
        self.assertIn(Restraint.MANACLES, angel.restraints)
        self.assertEqual(c.round_no, 1)

    def test_every_attack_is_locked_while_held(self):
        _st, _c, angel = _solo()
        enabled = {a.key: a.enabled for a in angel.abilities()}
        for key in ctl.HOLD_KEYS:
            self.assertFalse(enabled[key], key)

    def test_she_cannot_be_killed_while_held_but_can_be_hurt(self):
        _st, _c, angel = _solo()
        before = angel.hp
        angel.take_damage(10)
        self.assertEqual(angel.hp, before - 10)
        angel.take_damage(10_000)
        self.assertEqual(angel.hp, ctl.HOLD_HP_FLOOR)
        self.assertTrue(angel.alive)

    def test_round_two_releases_the_lock_but_not_the_bindings(self):
        st, c, angel = _solo()
        c._begin_round()
        self.assertEqual(c.round_no, 2)
        self.assertFalse(angel.held)
        self.assertIn(ctl.Binding.COLLAR, angel.binds)
        angel.hp = 50
        angel.take_damage(10_000)
        self.assertEqual(angel.hp, 0)

    def test_party_with_other_heroes_is_not_held(self):
        st, c = _fight([PlayerClass.ANGEL, PlayerClass.WARRIOR], 2, 7)
        angel = next(p for p in st.players if isinstance(p, FallenAngel))
        self.assertFalse(angel.held)
        self.assertEqual(angel.binds, set())

    def test_reset_frees_her_and_unlocks_attacks(self):
        st, c, angel = _solo()
        angel.reset_control()
        self.assertFalse(angel.held)
        self.assertTrue(next(a for a in angel.abilities() if a.key == "slash").enabled)

    def test_a_new_fight_starts_clean(self):
        _st, _c, angel = _solo()
        angel.reset_control()
        self.assertFalse(angel.held)
        self.assertEqual(angel.binds, set())


if __name__ == "__main__":
    unittest.main()
