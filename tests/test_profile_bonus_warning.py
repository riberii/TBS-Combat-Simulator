"""BUG-02: a failing skill-tree profile must be logged and shown to the player, never swallowed silently.

Two layers:
* ``ProfileBonusHelperTests`` call ``GameApp._apply_profile_bonuses_to_party`` on a window-less GameApp
  (works under the import-only stub; no rendering involved).
* ``ProfileBonusRunStartUnderEmulation`` drives the real ``_start_run`` under the DEV-ONLY PIL emulation
  (EMULATION evidence, not real pygame-ce) through ``tools/profile_bonus_flow_check.py``.
"""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.headless_bootstrap import install_import_stub_if_missing  # noqa: E402

install_import_stub_if_missing()

import main  # noqa: E402
from core.config import PlayerClass  # noqa: E402
from core.game_state import GameState, PlayerConfig  # noqa: E402
from core.meta_progression import PlayerProfile  # noqa: E402


class _ExplodingProfile:
    """A profile whose bonus lookup always fails, as a corrupted profile.json might."""

    def get_unlocked_bonuses(self, class_key: str):
        raise RuntimeError(f"corrupt profile data for {class_key}")


def _party_state() -> GameState:
    state = GameState(seed=99)
    state.new_run([PlayerConfig("Val", PlayerClass.WARRIOR), PlayerConfig("Mira", PlayerClass.WITCH)], "Normal",
                  endless=False)
    return state


def _bare_app() -> "main.GameApp":
    app = main.GameApp.__new__(main.GameApp)  # real class, no window
    app.popups = []
    return app


class ProfileBonusHelperTests(unittest.TestCase):
    def test_failure_is_logged_with_traceback_and_reported(self) -> None:
        app, state = _bare_app(), _party_state()
        with self.assertLogs(main._LOG, level="WARNING") as captured:
            failed = app._apply_profile_bonuses_to_party(state, _ExplodingProfile())
        self.assertEqual(failed, ["Val", "Mira"])
        self.assertEqual(len(captured.records), 2)
        self.assertTrue(all(r.exc_info for r in captured.records), "traceback must be attached to the log record")
        self.assertIn("Val", captured.output[0])

    def test_failure_never_blocks_the_run(self) -> None:
        app, state = _bare_app(), _party_state()
        hp_before = [p.max_hp for p in state.players]
        with self.assertLogs(main._LOG, level="WARNING"):
            app._apply_profile_bonuses_to_party(state, _ExplodingProfile())
        self.assertEqual([p.max_hp for p in state.players], hp_before, "stats must be untouched on failure")

    def test_healthy_profile_applies_bonuses_without_warning(self) -> None:
        app, state = _bare_app(), _party_state()
        profile = PlayerProfile()
        warrior = state.players[0]
        before = warrior.max_hp
        profile.get_unlocked_bonuses = lambda class_key: {"max_hp": 10} if class_key == "WARRIOR" else {}  # type: ignore[method-assign]
        with self.assertNoLogs(main._LOG, level="WARNING"):
            failed = app._apply_profile_bonuses_to_party(state, profile)
        self.assertEqual(failed, [])
        self.assertEqual(warrior.max_hp, before + 10)

    def test_no_profile_is_a_quiet_no_op(self) -> None:
        app, state = _bare_app(), _party_state()
        with self.assertNoLogs(main._LOG, level="WARNING"):
            self.assertEqual(app._apply_profile_bonuses_to_party(state, None), [])

    def test_one_bad_hero_does_not_stop_the_others(self) -> None:
        app, state = _bare_app(), _party_state()
        profile = PlayerProfile()

        def selective(class_key: str):
            if class_key == "WARRIOR":
                raise ValueError("bad warrior node")
            return {"max_hp": 7}

        profile.get_unlocked_bonuses = selective  # type: ignore[method-assign]
        witch_before = state.players[1].max_hp
        with self.assertLogs(main._LOG, level="WARNING"):
            failed = app._apply_profile_bonuses_to_party(state, profile)
        self.assertEqual(failed, ["Val"])
        self.assertEqual(state.players[1].max_hp, witch_before + 7)


class ProfileBonusRunStartUnderEmulation(unittest.TestCase):
    """EMULATION evidence: the real _start_run path surfaces the warning to the player."""

    @classmethod
    def setUpClass(cls) -> None:
        proc = subprocess.run([sys.executable, "-B", str(ROOT / "tools" / "profile_bonus_flow_check.py")], cwd=ROOT,
                              capture_output=True, text=True, timeout=180)
        lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("{")]
        if proc.returncode != 0 or not lines:
            raise AssertionError(f"profile_bonus_flow_check failed (rc={proc.returncode}):\n{proc.stderr[-2000:]}")
        cls.report = json.loads(lines[-1])

    def test_report_is_labelled_emulation(self) -> None:
        self.assertEqual(self.report["engine"], "EMULATION")

    def test_run_still_starts_with_a_broken_profile(self) -> None:
        self.assertTrue(self.report["broken"]["run_started"])

    def test_player_sees_a_toast_and_a_log_line(self) -> None:
        broken = self.report["broken"]
        self.assertTrue(any("skill-tree bonuses could not be applied" in t for t in broken["toasts"]), broken["toasts"])
        self.assertTrue(any("skill-tree bonuses could not be applied" in t for t in broken["log"]), broken["log"])

    def test_the_failure_is_in_the_python_log(self) -> None:
        self.assertGreaterEqual(self.report["broken"]["warning_records"], 1)

    def test_healthy_profile_shows_no_warning(self) -> None:
        healthy = self.report["healthy"]
        self.assertTrue(healthy["run_started"])
        self.assertEqual(healthy["toasts"], [])
        self.assertEqual(healthy["warning_records"], 0)


if __name__ == "__main__":
    unittest.main()
