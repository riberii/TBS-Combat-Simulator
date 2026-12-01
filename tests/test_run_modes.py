"""core/run_modes.py: pure run-mode rules.

Expected values below are hard-coded copies of what V3 ``main.py`` did (titles, endless set, Boss Rush hop,
daily seed format, Training gold), so these tests prove the extraction was behaviour-preserving instead of
just re-reading the module under test.
"""
from __future__ import annotations

import re
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.headless_bootstrap import install_import_stub_if_missing  # noqa: E402

install_import_stub_if_missing()

from core import run_modes as rm  # noqa: E402
from core.config import PlayerClass  # noqa: E402
from core.game_state import GameState, PlayerConfig  # noqa: E402
from systems import leaderboard as lb  # noqa: E402


def _fresh(mode: str) -> GameState:
    state = GameState(seed=777)
    state.new_run([PlayerConfig("Val", PlayerClass.WARRIOR)], "Normal", endless=rm.is_endless_mode(mode))
    rm.apply_start_rules(state, mode)
    return state


class ModeTableTests(unittest.TestCase):
    def test_exact_mode_set_and_order(self) -> None:
        self.assertEqual(rm.ALL_MODES, ("story", "endless", "boss_rush", "arena", "daily", "training"))
        self.assertEqual(rm.RANKED_MODES, ("story", "endless", "boss_rush", "arena", "daily"))
        self.assertEqual(rm.PRACTICE_MODES, ("training",))
        self.assertEqual(rm.NAMED_RANKED_MODES, ("boss_rush", "arena", "daily"))

    def test_endless_set_matches_v3(self) -> None:
        self.assertEqual({m for m in rm.ALL_MODES if rm.is_endless_mode(m)}, {"endless", "arena"})

    def test_titles_match_v3_strings(self) -> None:
        expected = {"story": "Story Campaign", "endless": "Endless Rift", "arena": "Colosseum Arena",
                    "boss_rush": "Boss Rush Gauntlet", "training": "Training Grounds", "daily": "Daily Challenge"}
        for mode, title in expected.items():
            self.assertEqual(rm.mode_title(mode), title)
        self.assertEqual(rm.mode_title("nonsense"), "Expedition")
        self.assertEqual(rm.mode_title(None), "Expedition")

    def test_leaderboard_labels_match_v3_strings(self) -> None:
        expected = {"all": "ALL MODES", "story": "STORY CAMPAIGN", "endless": "ENDLESS RIFT",
                    "boss_rush": "BOSS RUSH", "arena": "COLOSSEUM ARENA", "daily": "DAILY CHALLENGE"}
        for key, label in expected.items():
            self.assertEqual(rm.leaderboard_label(key), label)
        self.assertEqual(rm.leaderboard_label("training"), "ALL MODES", "practice has no leaderboard filter")
        self.assertEqual(rm.leaderboard_label("zzz"), "ALL MODES")

    def test_ranked_and_practice_predicates(self) -> None:
        for mode in rm.RANKED_MODES:
            self.assertTrue(rm.is_ranked_mode(mode))
            self.assertFalse(rm.is_practice_mode(mode))
        self.assertFalse(rm.is_ranked_mode("training"))
        for alias in ("training", "TRAINING", " sparring ", "Sparring"):
            self.assertTrue(rm.is_practice_mode(alias), alias)
        self.assertFalse(rm.is_ranked_mode(None))
        self.assertFalse(rm.is_known_mode(5))


class ResolveModeTests(unittest.TestCase):
    def test_known_modes_pass_through(self) -> None:
        for mode in rm.ALL_MODES:
            self.assertEqual(rm.resolve_mode(mode, True), mode)
            self.assertEqual(rm.resolve_mode(mode, False), mode)

    def test_unknown_or_empty_falls_back_to_the_endless_flag_like_v3(self) -> None:
        for bad in (None, "", "bogus", 7, ["story"]):
            self.assertEqual(rm.resolve_mode(bad, True), "endless")
            self.assertEqual(rm.resolve_mode(bad, False), "story")

    def test_v3_saved_modes_load_unchanged(self) -> None:
        self.assertEqual(rm.resolve_mode("story", False), "story")
        self.assertEqual(rm.resolve_mode("endless", True), "endless")


class StartRuleTests(unittest.TestCase):
    def test_every_mode_is_stored_in_the_state(self) -> None:
        for mode in rm.ALL_MODES:
            self.assertEqual(_fresh(mode).run_mode, mode)

    def test_boss_rush_starts_at_stage_three_so_the_first_fight_is_stage_four(self) -> None:
        state = _fresh("boss_rush")
        self.assertEqual(state.stage, 3)
        state.spawn_encounter()
        self.assertEqual(state.stage, 4)
        self.assertTrue(state.enemies[0].boss)

    def test_training_starts_with_999_gold_others_keep_the_default(self) -> None:
        self.assertEqual(_fresh("training").gold, 999)
        for mode in ("story", "endless", "boss_rush", "arena", "daily"):
            self.assertEqual(_fresh(mode).gold, 120, mode)

    def test_other_modes_start_at_stage_zero(self) -> None:
        for mode in ("story", "endless", "arena", "daily", "training"):
            self.assertEqual(_fresh(mode).stage, 0, mode)

    def test_endless_flag_follows_the_mode(self) -> None:
        for mode in rm.ALL_MODES:
            self.assertEqual(_fresh(mode).endless, mode in ("endless", "arena"), mode)

    def test_apply_start_rules_with_an_unknown_mode_degrades_to_story_or_endless(self) -> None:
        state = GameState(seed=1)
        state.new_run([PlayerConfig("Val", PlayerClass.WARRIOR)], "Normal", endless=True)
        rm.apply_start_rules(state, "bogus")
        self.assertEqual(state.run_mode, "endless")
        self.assertEqual(state.gold, 120)


class BossRushHopTests(unittest.TestCase):
    def test_hop_matches_v3_formula(self) -> None:
        for stage in range(0, 12):
            self.assertEqual(rm.stage_after_victory("boss_rush", stage), min(11, stage + 3), stage)

    def test_no_hop_at_or_after_the_final_hall(self) -> None:
        for stage in (12, 13, 40):
            self.assertEqual(rm.stage_after_victory("boss_rush", stage), stage)

    def test_other_modes_never_hop(self) -> None:
        for mode in ("story", "endless", "arena", "daily", "training", "bogus", None):
            for stage in (0, 4, 11, 12, 30):
                self.assertEqual(rm.stage_after_victory(mode, stage), stage)


class DailySeedTests(unittest.TestCase):
    def test_seed_is_the_yyyymmdd_integer(self) -> None:
        self.assertEqual(rm.daily_seed(date(2026, 11, 15)), 20261115)
        self.assertEqual(rm.daily_seed(date(2026, 1, 2)), 20260102)
        self.assertEqual(rm.daily_seed(date(2030, 12, 31)), 20301231)

    def test_matches_the_v3_strftime_formula(self) -> None:
        for d in (date(2026, 1, 2), date(2026, 11, 15), date(2027, 2, 28)):
            self.assertEqual(rm.daily_seed(d), int(d.strftime("%Y%m%d")))

    def test_default_is_todays_local_date(self) -> None:
        self.assertEqual(rm.daily_seed(), rm.daily_seed(date.today()))


class LeaderboardAgreesWithRunModes(unittest.TestCase):
    def test_leaderboard_uses_the_shared_tables(self) -> None:
        self.assertEqual(lb.RANKED_MODES, rm.RANKED_MODES)
        self.assertEqual(lb.SPECIAL_RANKED_MODES, rm.NAMED_RANKED_MODES)

    def test_mode_menu_in_main_offers_exactly_the_ranked_modes_in_order(self) -> None:
        source = (ROOT / "main.py").read_text(encoding="utf-8")
        menus = [m for m in re.findall(r"self\.mode_menu = MenuList\(\[(.*?)\]\)", source, re.S) if "MenuItem" in m]
        self.assertEqual(len(menus), 1, "expected exactly one populated mode menu in main.py")
        self.assertEqual(re.findall(r'MenuItem\("(\w+)"', menus[0]), list(rm.RANKED_MODES))


if __name__ == "__main__":
    unittest.main()
