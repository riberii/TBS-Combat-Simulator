"""Disruptor Core, Halo-Tails growth/pull/weight, Vent/Throttle commands and the arrow input gate."""
from __future__ import annotations

import random
import unittest

from tools.headless_bootstrap import install_import_stub_if_missing

install_import_stub_if_missing()

from core.config import PlayerClass  # noqa: E402
from entities.player import FallenAngel  # noqa: E402
from systems import devices as dev  # noqa: E402
from systems.combat_system import Phase  # noqa: E402
from systems.qte_system import MemoryQTE  # noqa: E402
from systems.restraint_trials import RuneSequenceTrial  # noqa: E402
from tests.test_restraint_integration import _fight, _to_menu  # noqa: E402


def _angel(seed=21):
    st, c = _fight([PlayerClass.WARRIOR, PlayerClass.ANGEL], 2, seed)
    a = next(p for p in st.players if isinstance(p, FallenAngel))
    assert _to_menu(c, a)
    a.dev.reset()
    a.hp, a.stamina, a.mana = a.max_hp, a.max_stamina, a.max_mana
    return st, c, a


class RulesTests(unittest.TestCase):
    def test_tail_growth_is_exponential_and_capped(self):
        m, seen = 1, []
        for _ in range(8):
            m = dev.grow_tails(m)
            seen.append(m)
        self.assertEqual(seen[:5], [2, 4, 8, 16, 32])
        self.assertEqual(seen[-1], dev.TAIL_MAX)
        self.assertEqual(dev.halve_tails(1), 1)
        self.assertEqual(dev.halve_tails(32), 16)

    def test_drag_and_stage_tables(self):
        self.assertEqual([dev.tail_drag(m) for m in (1, 3, 4, 16, 32)], [0, 0, 1, 4, 8])
        self.assertEqual([dev.core_stage(c) for c in (0, 39, 40, 69, 70, 100)],
                         ["DORMANT", "DORMANT", "HUMMING", "HUMMING", "SEIZING", "SEIZING"])
        self.assertGreater(dev.pull_tier(32), dev.pull_tier(2))


class AngelDeviceTests(unittest.TestCase):
    def test_unpulled_tails_double_each_turn_but_not_the_first(self):
        _st, c, a = _angel()
        a.dev.turns = 0
        a.on_turn_start(c)
        self.assertEqual(a.dev.tail_mass, 1)          # first turn of a fight: no growth
        a.on_turn_start(c)
        self.assertEqual(a.dev.tail_mass, 2)
        a.on_turn_start(c)
        self.assertEqual(a.dev.tail_mass, 4)

    def test_pull_success_halves_failure_doubles(self):
        _st, c, a = _angel()
        a.dev.tail_mass = 8
        a.use("pull", None, True, c)
        self.assertEqual(a.dev.tail_mass, 4)
        self.assertTrue(a.dev.pulled)
        before_luc = a.lucidity
        a.use("pull", None, False, c)
        self.assertEqual(a.dev.tail_mass, 8)
        self.assertLess(a.lucidity, before_luc)

    def test_pulled_turn_skips_growth(self):
        _st, c, a = _angel()
        a.dev.turns = 3
        a.dev.tail_mass = 8
        a.use("pull", None, True, c)
        a.on_turn_start(c)
        self.assertEqual(a.dev.tail_mass, 4)

    def test_weight_costs_stamina_and_locks_dash_then_pins(self):
        _st, c, a = _angel()
        a.dev.tail_mass = 16
        self.assertFalse(next(x for x in a.abilities() if x.key == "dash").enabled)
        a.dev.tail_mass = 32
        enabled = {x.key for x in a.abilities() if x.enabled}
        self.assertTrue(enabled <= {"pull", "break"}, enabled)
        self.assertIn("pull", enabled)
        a.dev.tail_mass = 8
        a.stamina = 50
        a.use("pierce", None, True, c)
        self.assertEqual(a.stamina, 50 - dev.tail_drag(8))

    def test_core_discharge_is_painful_but_never_lethal(self):
        _st, c, a = _angel()
        a.hp, a.mana = 5, 30
        a.core_add(c, 100)
        self.assertGreaterEqual(a.hp, 1)
        self.assertTrue(a.alive)
        self.assertEqual(a.mana, 0)
        self.assertEqual(a.dev.charge, dev.CORE_AFTER)

    def test_vent_and_throttle(self):
        _st, c, a = _angel()
        a.dev.charge = 60
        self.assertTrue(a.vent_core())
        self.assertEqual(a.dev.charge, 60 - dev.CORE_VENT)
        self.assertFalse(a.vent_core())               # once per turn
        a.dev.new_turn()
        self.assertTrue(a.can_vent())
        self.assertEqual(dev.DeviceState().turn_gain(0), dev.CORE_PER_TURN)
        d = dev.DeviceState()
        d.throttled = True
        self.assertEqual(d.turn_gain(0), dev.CORE_PER_TURN // 2)

    def test_command_menu_lists_core_orders(self):
        _st, c, a = _angel()
        c._open_command()
        kinds = {m.kind for m in c.menu}
        self.assertTrue({"ventcore", "throttle", "heel"} <= kinds)

    def test_hold_starts_weighted_and_humming(self):
        _st, c = _fight([PlayerClass.ANGEL], 2, 7)
        a = next(p for p in c.state.players if isinstance(p, FallenAngel))
        self.assertGreaterEqual(a.dev.tail_mass, 2)
        self.assertGreaterEqual(a.dev.charge, 25)


class ArrowGateTests(unittest.TestCase):
    def test_rune_trial_ignores_press_in_grace_and_bursts(self):
        t = RuneSequenceTrial(["left", "up", "right", "down"], "direct", 1, max_slips=0)
        t.update(t.show_time + 0.05)
        t.handle_key("left", "")                      # lingering press right as input opens
        self.assertEqual(t.index, 0)
        self.assertFalse(t.done)
        t.update(0.4)
        t.handle_key("left", "")
        t.handle_key("up", "")                        # burst: same instant, ignored
        self.assertEqual(t.index, 1)
        t.update(0.3)
        t.handle_key("up", "")
        self.assertEqual(t.index, 2)

    def test_one_push_never_wins_memory(self):
        q = MemoryQTE(["left", "up", "right"], show_time=0.5, limit=5.0)
        q.update(0.6)
        q.handle_key("left", "")
        self.assertFalse(q.done)
        for _ in range(5):
            q.handle_key("left", "")
        self.assertFalse(q.done and q.success)


if __name__ == "__main__":
    unittest.main()
