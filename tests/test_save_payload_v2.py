"""Save payload version 2 scaffold: v1 (all V3 saves) upgrades by a no-op migration; v2 is what new saves write.

No new content lives in v2 yet. These tests pin the contract so later V4 sessions can add optional blocks safely.
"""
from __future__ import annotations

import copy
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.headless_bootstrap import install_import_stub_if_missing  # noqa: E402

install_import_stub_if_missing()

from core import game_state as gs  # noqa: E402
from core.config import PlayerClass  # noqa: E402
from core.game_state import GameState, PlayerConfig, SaveDataError, UnsupportedSaveVersionError  # noqa: E402
from systems.save_system import ENVELOPE_VERSION, SaveManager, SaveVersionError, SlotStatus  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures" / "saves_v3"


def _state() -> GameState:
    state = GameState(seed=31337)
    state.new_run([PlayerConfig("Val", PlayerClass.WARRIOR), PlayerConfig("Ione", PlayerClass.WITCH)], "Normal",
                  endless=False)
    state.stage, state.best_stage, state.gold = 4, 4, 222
    return state


class VersionConstantsTests(unittest.TestCase):
    def test_constants(self) -> None:
        self.assertEqual(gs.SAVE_VERSION, 2)
        self.assertEqual(gs._SUPPORTED_SAVE_VERSIONS, frozenset({1, 2}))
        self.assertEqual(set(gs._PAYLOAD_MIGRATIONS), {1})

    def test_new_payloads_are_written_as_v2(self) -> None:
        self.assertEqual(_state().to_dict()["version"], 2)

    def test_envelope_schema_is_unchanged(self) -> None:
        self.assertEqual(ENVELOPE_VERSION, 1)
        with tempfile.TemporaryDirectory() as tmp:
            SaveManager(tmp).save(1, _state())
            envelope = json.loads((Path(tmp) / "slot1.json").read_text(encoding="utf-8"))
        self.assertEqual(envelope["schema"], 1)
        self.assertEqual(envelope["game"]["version"], 2)


class MigrationTests(unittest.TestCase):
    def test_v1_to_v2_is_a_pure_no_op_apart_from_the_version(self) -> None:
        v1 = copy.deepcopy(_state().to_dict())
        v1["version"] = 1
        snapshot = copy.deepcopy(v1)
        migrated = gs._migrate_save(v1)
        self.assertEqual(v1, snapshot, "migration must not mutate its input")
        self.assertEqual(migrated["version"], 2)
        expected = dict(snapshot)
        expected["version"] = 2
        self.assertEqual(migrated, expected)

    def test_v2_payload_passes_through_untouched(self) -> None:
        v2 = _state().to_dict()
        self.assertIs(gs._migrate_save(v2), v2)

    def test_loading_v1_and_v2_forms_of_the_same_state_gives_identical_states(self) -> None:
        v2 = _state().to_dict()
        v1 = copy.deepcopy(v2)
        v1["version"] = 1
        self.assertEqual(GameState.from_dict(v1).to_dict(), GameState.from_dict(v2).to_dict())

    def test_round_trip_v2(self) -> None:
        data = _state().to_dict()
        self.assertEqual(GameState.from_dict(json.loads(json.dumps(data))).to_dict(), data)

    def test_unknown_optional_blocks_are_ignored_not_fatal(self) -> None:
        """Forward compatibility inside v2: a later V4 build may add blocks; this build must still load the rest."""
        data = _state().to_dict()
        data["expedition"] = {"map": [1, 2, 3]}
        data["resonance"] = {"bar": 4}
        restored = GameState.from_dict(data)
        self.assertEqual(restored.gold, 222)
        self.assertNotIn("expedition", restored.to_dict())

    def test_future_or_invalid_versions_are_rejected(self) -> None:
        for bad in (0, 3, 99, -1):
            data = _state().to_dict()
            data["version"] = bad
            with self.assertRaises(UnsupportedSaveVersionError, msg=str(bad)):
                GameState.from_dict(data)
        for bad in (True, "2", 2.0, None):
            data = _state().to_dict()
            data["version"] = bad
            with self.assertRaises(SaveDataError, msg=repr(bad)):
                GameState.from_dict(data)
        data = _state().to_dict()
        del data["version"]
        with self.assertRaises(SaveDataError):
            GameState.from_dict(data)

    def test_missing_migration_step_is_a_clear_error(self) -> None:
        v1 = _state().to_dict()
        v1["version"] = 1
        with mock.patch.dict(gs._PAYLOAD_MIGRATIONS, {}, clear=True):
            with self.assertRaises(UnsupportedSaveVersionError):
                GameState.from_dict(v1)

    def test_a_broken_migration_cannot_silently_corrupt(self) -> None:
        v1 = _state().to_dict()
        v1["version"] = 1
        with mock.patch.dict(gs._PAYLOAD_MIGRATIONS, {1: lambda d: dict(d)}):  # forgets to bump the version
            with self.assertRaises(SaveDataError):
                GameState.from_dict(v1)

    def test_chain_runs_every_step_in_order(self) -> None:
        calls: list[int] = []

        def step(n):
            def run(d):
                calls.append(n)
                out = dict(d)
                out["version"] = n + 1
                return out
            return run

        v1 = _state().to_dict()
        v1["version"] = 1
        with mock.patch.object(gs, "SAVE_VERSION", 3), \
                mock.patch.object(gs, "_SUPPORTED_SAVE_VERSIONS", frozenset({1, 2, 3})), \
                mock.patch.dict(gs._PAYLOAD_MIGRATIONS, {1: step(1), 2: step(2)}, clear=True):
            self.assertEqual(gs._migrate_save(v1)["version"], 3)
        self.assertEqual(calls, [1, 2])


class SaveManagerV2Tests(unittest.TestCase):
    def test_every_v3_fixture_loads_and_resaves_as_v2(self) -> None:
        manifest = json.loads((FIXTURES / "MANIFEST.json").read_text(encoding="utf-8"))
        for name in manifest["saves"]:
            with self.subTest(fixture=name), tempfile.TemporaryDirectory() as tmp:
                shutil.copyfile(FIXTURES / f"{name}.json", Path(tmp) / "slot1.json")
                manager = SaveManager(tmp)
                state = manager.load(1)
                self.assertEqual(state.to_dict()["version"], 2)
                manager.save(2, state)
                resaved = json.loads((Path(tmp) / "slot2.json").read_text(encoding="utf-8"))
                self.assertEqual(resaved["game"]["version"], 2)
                self.assertEqual(manager.load(2).to_dict(), state.to_dict())

    def test_v3_fixture_files_themselves_stay_v1_on_disk(self) -> None:
        envelope = json.loads((FIXTURES / "story_midrun_trio_cards_relics.json").read_text(encoding="utf-8"))
        self.assertEqual(envelope["game"]["version"], 1, "fixtures are historical files; never regenerate with new code")

    def test_a_newer_payload_is_reported_as_unsupported_not_corrupt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            manager = SaveManager(tmp)
            manager.save(1, _state())
            path = Path(tmp) / "slot1.json"
            envelope = json.loads(path.read_text(encoding="utf-8"))
            envelope["game"]["version"] = 3
            import hashlib
            canonical = json.dumps(envelope["game"], sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                                   allow_nan=False)
            envelope["sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            path.write_text(json.dumps(envelope), encoding="utf-8")
            info = manager.inspect(1)
            self.assertEqual(info.status, SlotStatus.UNSUPPORTED, info.error)
            with self.assertRaises(SaveVersionError):
                manager.load(1)


if __name__ == "__main__":
    unittest.main()
