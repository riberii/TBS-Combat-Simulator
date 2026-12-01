"""Minimal JRPG combat menu + Angel Command (bind / trap / step / stand down / collar shock) in the real CombatSystem."""
from __future__ import annotations

import unittest

from tools.headless_bootstrap import install_import_stub_if_missing

install_import_stub_if_missing()

from core.config import PlayerClass  # noqa: E402
from entities.base_entity import Target  # noqa: E402
from entities.player import FallenAngel, Restraint  # noqa: E402
from systems import control as ctl  # noqa: E402
from systems.combat_system import Phase  # noqa: E402
from tests.test_restraint_integration import _fight, _to_menu  # noqa: E402


def _angel(seed=11):
    st, c = _fight([PlayerClass.ANGEL, PlayerClass.WARRIOR], 2, seed)
    angel = next(p for p in st.players if isinstance(p, FallenAngel))
    assert _to_menu(c, angel)
    angel.hp, angel.stamina, angel.mana, angel.lucidity = angel.max_hp, angel.max_stamina, angel.max_mana, 100.0
    c._open_menu()
    return st, c, angel


def _pick(c, label):
    entry = next(m for m in c.menu if m.label == label)
    c._activate(entry)


class MinimalMenuTests(unittest.TestCase):
    def test_root_menu_is_attack_skill_item_command_for_the_angel(self):
        _st, c, _angel_ = _angel()
        self.assertEqual([m.label for m in c.menu], ["Attack", "Skill", "Item", "Command"])

    def test_other_classes_get_no_command_entry_and_no_cards_row(self):
        st, c = _fight([PlayerClass.WARRIOR, PlayerClass.WITCH], 2, 5)
        hero = st.players[0]
        self.assertTrue(_to_menu(c, hero))
        labels = [m.label for m in c.menu]
        self.assertEqual(labels[:3], ["Attack", "Skill", "Item"])
        self.assertNotIn("Command", labels)
        self.assertFalse(any(l.startswith("Cards") for l in labels))

    def test_attack_row_is_a_single_target_enemy_ability(self):
        st, c = _fight([PlayerClass.ROGUE, PlayerClass.WITCH], 2, 5)
        self.assertTrue(_to_menu(c, st.players[0]))
        attack = c.menu[0]
        self.assertIsNotNone(attack.ability)
        self.assertIs(attack.ability.target, Target.ENEMY)

    def test_skill_submenu_has_the_rest_plus_cards_and_back_returns(self):
        _st, c, angel = _angel()
        _pick(c, "Skill")
        keys = [m.ability.key for m in c.menu if m.ability]
        self.assertNotIn("slash", keys)
        self.assertIn("break", keys)
        self.assertEqual(c.menu[-1].label, "Back")
        c.handle_key("escape")
        self.assertEqual([m.label for m in c.menu][:2], ["Attack", "Skill"])

    def test_numeric_shortcuts_still_work_on_the_root_menu(self):
        _st, c, _a = _angel()
        c.handle_key("2")
        self.assertEqual(c.menu_mode, "skill")


class CommandTests(unittest.TestCase):
    def test_bind_spends_mana_adds_the_bind_and_lowers_options(self):
        _st, c, angel = _angel()
        _pick(c, "Command")
        _pick(c, "Bind")
        mana = angel.mana
        _pick(c, "Magic Bind")
        self.assertIn(ctl.Binding.MAGIC_BIND, angel.binds)
        self.assertEqual(angel.mana, mana - ctl.Binding.MAGIC_BIND.mp)
        self.assertFalse(next(a for a in angel.abilities() if a.key == "halo").enabled, "Halo is sealed")
        self.assertEqual(c.phase, Phase.MENU, "binding is turn-free")

    def test_cords_and_wing_bar_lock_the_dash_and_cords_make_break_dearer(self):
        _st, c, angel = _angel()
        angel.restraints.add(Restraint.MANACLES)
        dash = lambda: next(a for a in angel.abilities() if a.key == "dash").enabled   # noqa: E731
        self.assertTrue(dash())
        base = next(a for a in angel.abilities() if a.key == "break").cost
        angel.apply_bind(ctl.Binding.CORDS)
        self.assertFalse(dash())
        self.assertNotEqual(next(a for a in angel.abilities() if a.key == "break").cost, base)
        angel.binds.clear()
        angel.apply_bind(ctl.Binding.WING_BAR)
        self.assertFalse(dash())

    def test_cuffs_and_chain_set_the_curse_and_vanish_when_it_breaks(self):
        _st, _c, angel = _angel()
        self.assertTrue(angel.apply_bind(ctl.Binding.CUFFS))
        self.assertIn(Restraint.MANACLES, angel.restraints)
        angel.restraints.discard(Restraint.MANACLES)
        angel.sync_binds()
        self.assertNotIn(ctl.Binding.CUFFS, angel.binds)

    def test_cannot_bind_twice_or_without_mana(self):
        _st, _c, angel = _angel()
        self.assertTrue(angel.apply_bind(ctl.Binding.COLLAR))
        self.assertFalse(angel.apply_bind(ctl.Binding.COLLAR))
        angel.mana = 0
        self.assertFalse(angel.apply_bind(ctl.Binding.CORDS))

    def test_release_all_lifts_bindings_and_their_curses(self):
        _st, c, angel = _angel()
        angel.apply_bind(ctl.Binding.CHAIN)
        angel.apply_bind(ctl.Binding.CORDS)
        _pick(c, "Command")
        _pick(c, "Bind")
        _pick(c, "Release All")
        self.assertFalse(angel.binds)
        self.assertNotIn(Restraint.ANCHOR, angel.restraints)

    def test_trap_and_step_through_the_menu_and_a_glyph_shocks(self):
        _st, c, angel = _angel()
        _pick(c, "Command")
        _pick(c, "Set Trap")
        mana = angel.mana
        self.assertTrue(c.pick_cell("B1"))
        self.assertIn((1, 0), angel.grid.traps)
        self.assertEqual(angel.mana, mana - ctl.TRAP_MP)
        self.assertEqual(c.menu_mode, "command")
        view = c.control_view()
        self.assertEqual(view["traps"], [(1, 0)])
        _pick(c, "Step")
        hp, luc = angel.hp, angel.lucidity
        self.assertTrue(c.pick_cell("B1"))
        self.assertEqual(angel.hp, hp - ctl.SHOCK_HP)
        self.assertEqual(angel.lucidity, luc - ctl.SHOCK_LUC)
        self.assertEqual(angel.grid.pos, (1, 0))
        self.assertFalse(angel.grid.traps, "the glyph is spent")

    def test_dash_onto_a_trapped_cell_shocks_her_and_is_deterministic(self):
        outcomes = []
        for _ in range(2):
            st, c, angel = _angel(seed=21)
            angel.grid.set_trap(ctl.lunge_cell(0))
            hp = angel.hp
            c.control_lunge(angel, st.enemies[0])
            outcomes.append((angel.hp, angel.lucidity, angel.grid.pos, hp))
        self.assertEqual(outcomes[0][:3], outcomes[1][:3])
        self.assertEqual(outcomes[0][0], outcomes[0][3] - ctl.SHOCK_HP)

    def test_shock_is_never_lethal(self):
        _st, c, angel = _angel()
        angel.hp = 3
        c.shock(angel, "defiance")
        self.assertGreaterEqual(angel.hp, 1)
        self.assertTrue(angel.alive)

    def test_collar_shocks_defiance_but_not_obedience(self):
        _st, c, angel = _angel()
        angel.apply_bind(ctl.Binding.COLLAR)
        angel.restraints.add(Restraint.MANACLES)
        hp = angel.hp
        angel.use("pierce", None, True, c)
        self.assertLess(angel.hp, hp - 12 + 1, "collar shock on top of the self-harm cost")
        c.drain()
        hp = angel.hp
        angel.use("slash", c.enemies_alive()[0], True, c)       # obeying: no shock event
        events = [e for e in c.drain() if e.text == "SHOCK!"]
        self.assertFalse(events)
        self.assertEqual(angel.hp, hp)

    def test_collar_turns_a_frenzy_into_a_shock_and_heel(self):
        _st, c, angel = _angel()
        angel.apply_bind(ctl.Binding.COLLAR)
        angel.lucidity = 0.0
        angel.restraints = set(Restraint)           # nothing left for the cascade; drift is negative, so lucidity stays at 0
        hp = angel.hp
        angel.on_turn_start(c)
        self.assertEqual(angel.bloodlust_turns, 0, "no frenzy while collared")
        self.assertEqual(angel.lucidity, max(0.0, ctl.HEEL_LUC - ctl.SHOCK_LUC))
        self.assertLess(angel.hp, hp, "the collar shocked her")

    def test_without_a_collar_zero_lucidity_still_means_bloodlust(self):
        _st, c, angel = _angel()
        angel.lucidity = 0.0
        angel.restraints = set(Restraint)
        angel.on_turn_start(c)
        self.assertEqual(angel.bloodlust_turns, 2)

    def test_stand_down_recovers_ends_the_turn_and_never_shocks(self):
        _st, c, angel = _angel()
        angel.apply_bind(ctl.Binding.COLLAR)
        angel.stamina, angel.lucidity, hp = 20, 50.0, angel.hp
        _pick(c, "Command")
        _pick(c, "Stand Down")
        self.assertEqual(c.phase, Phase.RESOLVE)
        self.assertEqual(angel.stamina, 20 + ctl.STAND_DOWN_STA)
        self.assertEqual(angel.lucidity, 50.0 + ctl.STAND_DOWN_LUC)
        self.assertEqual(angel.hp, hp)

    def test_calm_bonus_raises_lucidity_at_turn_start(self):
        _st, c, angel = _angel()

        def turn(binds):
            angel.binds = set(binds)
            angel.restraints = set(Restraint)       # nothing missing -> no random cascade; identical drift both times
            angel.tightness, angel._bound_turns, angel.lucidity = 0, 0, 60.0
            angel.on_turn_start(c)
            return angel.lucidity

        plain = turn(())
        calmed = turn((ctl.Binding.CORDS,))
        self.assertAlmostEqual(calmed - plain, ctl.CALM_PER_BINDING)

    def test_new_fight_starts_with_a_clean_grid_and_no_bindings(self):
        st, c, angel = _angel()
        angel.apply_bind(ctl.Binding.CUFFS)
        angel.grid.set_trap((0, 0))
        from systems.combat_system import CombatSystem
        CombatSystem(st)
        self.assertFalse(angel.binds)
        self.assertFalse(angel.grid.traps)
        self.assertNotIn(Restraint.MANACLES, angel.restraints)

    def test_control_view_is_none_outside_the_command_menus(self):
        _st, c, _a = _angel()
        self.assertIsNone(c.control_view())
        _pick(c, "Command")
        self.assertIsNotNone(c.control_view())
        c.handle_key("escape")
        self.assertIsNone(c.control_view())

    def test_escape_walks_back_one_level_at_a_time(self):
        _st, c, _a = _angel()
        _pick(c, "Command")
        _pick(c, "Bind")
        self.assertEqual(c.menu_mode, "bind")
        c.handle_key("escape")
        self.assertEqual(c.menu_mode, "command")
        c.handle_key("escape")
        self.assertEqual(c.menu_mode, "root")


class FuzzTests(unittest.TestCase):
    def test_random_menu_mashing_never_wedges_the_fight(self):
        import random
        for seed in range(6):
            st, c = _fight([PlayerClass.ANGEL, PlayerClass.WARRIOR, PlayerClass.WITCH], 2, seed)
            rnd = random.Random(seed)
            keys = ["up", "down", "return", "escape", "1", "2", "3", "4", "space", "tab"]
            for _ in range(1500):
                if c.phase in (Phase.VICTORY, Phase.DEFEAT):
                    break
                if c.phase is Phase.QTE:
                    c.update(60.0)
                elif c.phase in (Phase.MENU, Phase.TARGET):
                    c.handle_key(rnd.choice(keys))
                else:
                    c.update(0.5)
                for p in st.players:
                    if isinstance(p, FallenAngel):
                        self.assertTrue(ctl.in_bounds(p.grid.pos))
                        self.assertLessEqual(len(p.grid.traps), ctl.MAX_TRAPS)
                        self.assertGreaterEqual(p.hp, 0)


if __name__ == "__main__":
    unittest.main()
