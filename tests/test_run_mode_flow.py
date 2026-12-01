"""BUG-01 / BUG-03 regression tests: every run mode must survive start -> autosave -> restart -> Continue -> finish.

Evidence label: EMULATION. The GameApp flow is driven by ``tools/run_mode_flow_check.py`` in a subprocess under
the DEV-ONLY PIL pygame emulation (tools/devpygame). That is *not* real pygame-ce. The pure-logic checks at the
bottom (state serialisation and leaderboard) need no pygame at all and run in-process.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.headless_bootstrap import install_import_stub_if_missing  # noqa: E402

install_import_stub_if_missing()

from core.config import PlayerClass  # noqa: E402
from core.game_state import GameState, PlayerConfig  # noqa: E402
from systems.leaderboard import LeaderboardError, LocalLeaderboard  # noqa: E402

ALL_MODES = ("story", "endless", "boss_rush", "arena", "daily", "training")
RANKED_MODES = tuple(m for m in ALL_MODES if m != "training")


def _flow_report() -> dict:
    proc = subprocess.run([sys.executable, "-B", str(ROOT / "tools" / "run_mode_flow_check.py")], cwd=ROOT,
                          capture_output=True, text=True, timeout=300)
    lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("{")]
    if proc.returncode != 0 or not lines:
        raise AssertionError(f"run_mode_flow_check failed (rc={proc.returncode}):\n{proc.stderr[-2000:]}")
    return json.loads(lines[-1])


def _state(mode: str, *, won_stage: int = 3) -> GameState:
    state = GameState(seed=4242)
    state.new_run([PlayerConfig("Val", PlayerClass.WARRIOR)], "Normal", endless=mode in ("endless", "arena"))
    state.run_mode = mode
    state.stage = won_stage
    state.best_stage = won_stage
    return state


class RunModeFlowUnderEmulation(unittest.TestCase):
    """GameApp-level flow (EMULATION, not real pygame-ce)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.report = _flow_report()
        cls.by_mode = {s["mode"]: s for s in cls.report["scenarios"]}

    def test_report_is_labelled_emulation(self) -> None:
        self.assertEqual(self.report["engine"], "EMULATION")

    def test_run_start_stores_the_mode_in_the_state(self) -> None:
        for mode in ALL_MODES:
            with self.subTest(mode=mode):
                self.assertEqual(self.by_mode[mode]["start_state_mode"], mode)

    def test_autosave_payload_keeps_the_mode(self) -> None:
        for mode in ALL_MODES:
            with self.subTest(mode=mode):
                self.assertTrue(self.by_mode[mode]["autosave_ok"])
                self.assertEqual(self.by_mode[mode]["saved_payload_mode"], mode)

    def test_continue_restores_the_same_mode_everywhere(self) -> None:
        for mode in ALL_MODES:
            with self.subTest(mode=mode):
                s = self.by_mode[mode]
                self.assertTrue(s["continue_ok"])
                self.assertEqual(s["continued_state_mode"], mode)
                self.assertEqual(s["continued_app_mode"], mode)

    def test_endless_flag_is_unchanged_by_the_fix(self) -> None:
        for mode in ALL_MODES:
            with self.subTest(mode=mode):
                s = self.by_mode[mode]
                self.assertEqual(s["start_state_endless"], mode in ("endless", "arena"))
                self.assertEqual(s["continued_state_endless"], mode in ("endless", "arena"))

    def test_direct_finish_records_the_real_mode(self) -> None:
        for mode in RANKED_MODES:
            with self.subTest(mode=mode):
                self.assertEqual(self.by_mode[mode]["records_direct_finish"], [mode])

    def test_finish_after_continue_records_the_real_mode(self) -> None:
        for mode in RANKED_MODES:
            with self.subTest(mode=mode):
                self.assertEqual(self.by_mode[mode]["records_after_continue_finish"], [mode])

    def test_training_never_reaches_the_leaderboard_even_after_continue(self) -> None:
        training = self.by_mode["training"]
        self.assertEqual(training["records_direct_finish"], [])
        self.assertEqual(training["records_after_continue_finish"], [])

    def test_tutorial_sparring_fight_is_training_and_stays_unranked(self) -> None:
        fight = self.by_mode["tutorial_fight"]
        self.assertEqual(fight["start_state_mode"], "training")
        self.assertEqual(fight["continued_state_mode"], "training")
        self.assertEqual(fight["continued_app_mode"], "training")
        self.assertEqual(fight["records_after_continue_finish"], [])


class StateSerialisationKeepsMode(unittest.TestCase):
    """Pure logic, no pygame needed."""

    def test_run_mode_survives_to_dict_from_dict_for_all_modes(self) -> None:
        for mode in ALL_MODES:
            with self.subTest(mode=mode):
                state = _state(mode)
                data = json.loads(json.dumps(state.to_dict()))
                self.assertEqual(data["run_mode"], mode)
                self.assertEqual(GameState.from_dict(data).run_mode, mode)


class LeaderboardAcceptsEveryRankedMode(unittest.TestCase):
    """BUG-03: add_result wrote boss_rush/arena/daily rows that _read() then rejected, locking the file."""

    def test_every_ranked_mode_round_trips_and_filters(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            board = LocalLeaderboard(Path(directory) / "records.json")
            for mode in RANKED_MODES:
                state = _state(mode)
                record, inserted = board.add_result(state, True, f"run-{mode}")
                self.assertTrue(inserted, mode)
                self.assertEqual(record["mode"], mode)
            self.assertEqual(sorted(r["mode"] for r in board.records("all")), sorted(RANKED_MODES))
            for mode in RANKED_MODES:
                self.assertEqual([r["mode"] for r in board.records(mode)], [mode])

    def test_board_stays_writable_after_a_boss_rush_arena_or_daily_result(self) -> None:
        for mode in ("boss_rush", "arena", "daily"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as directory:
                board = LocalLeaderboard(Path(directory) / "records.json")
                board.add_result(_state(mode), False, f"first-{mode}")
                try:
                    _, inserted = board.add_result(_state("story"), True, "second-story")
                except LeaderboardError as exc:  # pragma: no cover - this is the BUG-03 failure
                    self.fail(f"leaderboard locked after a {mode} result: {exc}")
                self.assertTrue(inserted)

    def test_training_is_never_stored_even_when_marked_training_in_the_state(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            board = LocalLeaderboard(Path(directory) / "records.json")
            _, inserted = board.add_result(_state("training"), True, "run-training")
            self.assertFalse(inserted)
            self.assertEqual(board.records("all"), [])

    def test_unknown_mode_in_a_stored_record_is_still_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "records.json"
            board = LocalLeaderboard(path)
            board.add_result(_state("story"), True, "ok")
            data = json.loads(path.read_text(encoding="utf-8"))
            data["records"][0]["mode"] = "training"  # practice rows must never be valid stored records
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(LeaderboardError):
                board.records("all")


if __name__ == "__main__":
    unittest.main()
