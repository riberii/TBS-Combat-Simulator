"""S2: the balance sim has a draft-aware card policy that exercises the V4 content, and the default policy is untouched."""
from __future__ import annotations

import logging
import unittest
from collections import Counter

from tools.headless_bootstrap import install_import_stub_if_missing

install_import_stub_if_missing()

from core.config import PlayerClass  # noqa: E402
from core.game_state import GameState, PlayerConfig  # noqa: E402
from systems import card_data_v4  # noqa: E402
from systems.card_system import DraftOption, starter_deck  # noqa: E402
from tools import balance_sim  # noqa: E402

V4 = {s["key"] for s in card_data_v4.CARD_SPECS}


class DraftScoreTests(unittest.TestCase):
    def test_relics_and_class_cards_beat_filler(self):
        deck = ["brace", "brace"]                      # holds no copy of the cards compared below
        relic = DraftOption("relic", "mana_lantern", "x")
        cls_card = DraftOption("card", "shield_slam", "x")
        common = DraftOption("card", "strike", "x")
        transform = DraftOption("transform", "", "x")
        s = lambda o, relics=(): balance_sim.draft_score(o, deck, list(relics))        # noqa: E731
        self.assertGreater(s(relic), s(cls_card))
        self.assertGreater(s(cls_card), s(common))
        self.assertGreater(s(common), s(transform))
        self.assertEqual(s(relic, ["mana_lantern"]), 0.0, "an owned relic is worthless")

    def test_a_third_copy_is_discouraged_and_complementary_tags_help(self):
        base = ["strike"] * 8
        three = balance_sim.draft_score(DraftOption("card", "strike", "x"), base, [])
        none = balance_sim.draft_score(DraftOption("card", "strike", "x"), ["brace"], [])
        self.assertLess(three, none)
        with_setup = balance_sim.draft_score(DraftOption("card", "exploit_weakness", "x"), ["mark_prey"], [])
        without = balance_sim.draft_score(DraftOption("card", "exploit_weakness", "x"), ["brace"], [])
        self.assertGreater(with_setup, without)


class DraftPolicyRunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        logging.disable(logging.CRITICAL)

    @classmethod
    def tearDownClass(cls):
        logging.disable(logging.NOTSET)

    def test_run_draft_changes_deck_or_relics_and_is_deterministic(self):
        def go():
            st = GameState(seed=3)
            st.new_run([PlayerConfig("T", PlayerClass.TANK), PlayerConfig("R", PlayerClass.ROGUE)], "Normal", endless=False)
            tally = Counter()
            for stage in range(1, 9):
                balance_sim.run_draft(st, stage, 3, tally)
            return [list(p.deck_cards) for p in st.players], list(st.relics), dict(tally)
        a, b = go(), go()
        self.assertEqual(a, b)
        self.assertTrue(a[2], "something was drafted")
        self.assertTrue(any(len(d) != len(starter_deck("TANK")) or d != starter_deck("TANK") for d in a[0]))

    def test_draft_runs_complete_without_errors_or_stuck_fights(self):
        drafted: Counter = Counter()
        balance_sim.CountingCombat.plays = Counter()
        for party in ([PlayerClass.TANK, PlayerClass.ROGUE, PlayerClass.KITSUNE], [PlayerClass.VAMPIRE], [PlayerClass.DRAGONKIN, PlayerClass.WITCH]):
            for seed in (1000, 1001):
                res = balance_sim.play_run(party, seed, 0.75, 12, cards="draft", drafted=drafted)
                self.assertFalse(res["stuck"], f"{party} seed {seed}")
        self.assertTrue(set(balance_sim.CountingCombat.plays), "cards were played")
        self.assertTrue(V4 & (set(drafted) | set(balance_sim.CountingCombat.plays)), "V4 content is exercised")

    def test_default_policy_never_drafts_or_counts(self):
        drafted: Counter = Counter()
        balance_sim.CountingCombat.plays = Counter()
        res = balance_sim.play_run([PlayerClass.TANK, PlayerClass.ROGUE, PlayerClass.KITSUNE], 1000, 0.75, 12, cards="never", drafted=drafted)
        self.assertFalse(drafted)
        self.assertFalse(balance_sim.CountingCombat.plays)
        self.assertFalse(res["stuck"])

    def test_cli_accepts_the_new_policy(self):
        self.assertIn("draft", balance_sim.CARD_POLICIES)
        self.assertEqual(balance_sim.CARD_POLICIES[0], "never", "the default stays the V3-comparable policy")


if __name__ == "__main__":
    unittest.main()
