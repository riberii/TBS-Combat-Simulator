"""V4 save fixtures: files written by the code that introduced the optional ``resonance`` block (roadmap S3).

``tests/fixtures/saves_v4`` is frozen (see tools/make_save_fixtures_v4.py). These tests prove: the files are unmodified, they
load as recorded, the block round-trips, an old build's file (no block) loads idle, the .bak / corruption recovery of
SAVE_FORMAT.md also holds for a file that carries the block, and a damaged block is reported, never half-applied.
Evidence label: STUB-level logic tests (no pygame window involved).
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.headless_bootstrap import install_import_stub_if_missing  # noqa: E402

install_import_stub_if_missing()

from core.game_state import GameState  # noqa: E402
from systems import resonance as R  # noqa: E402
from systems.combat_system import CombatSystem  # noqa: E402
from systems.save_system import SaveCorruptError, SaveManager, SlotStatus, _checksum  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures" / "saves_v4"
MANIFEST = json.loads((FIXTURES / "MANIFEST.json").read_text(encoding="utf-8"))
NAMES = sorted(MANIFEST["saves"])
WITH_BLOCK = [n for n in NAMES if MANIFEST["saves"][n]["expect"]["has_resonance_block"]]


def _slot(name: str) -> tempfile.TemporaryDirectory:
    tmp = tempfile.TemporaryDirectory()
    shutil.copyfile(FIXTURES / f"{name}.json", Path(tmp.name) / "slot1.json")
    return tmp


def _rewrite_valid(path: Path, mutate) -> None:
    """Edit the game payload of an envelope and recompute the checksum, i.e. a well-formed file with bad CONTENT."""
    env = json.loads(path.read_text(encoding="utf-8"))
    mutate(env["game"])
    env["sha256"] = _checksum(env["game"])
    path.write_text(json.dumps(env), encoding="utf-8")


class ProvenanceTests(unittest.TestCase):
    def test_manifest_names_the_generator_and_parent(self) -> None:
        self.assertEqual(MANIFEST["generated_by"], "tools/make_save_fixtures_v4.py")
        self.assertRegex(MANIFEST["parent_commit"], r"^[0-9a-f]{7,40}$")

    def test_fixture_files_are_unmodified(self) -> None:
        for name, entry in MANIFEST["saves"].items():
            digest = hashlib.sha256((FIXTURES / f"{name}.json").read_bytes()).hexdigest()
            self.assertEqual(digest, entry["sha256"], f"{name}.json no longer matches the generated file")

    def test_the_fixture_set_covers_the_cases_that_matter(self) -> None:
        for required in ("resonance_off_no_block", "resonance_on_idle", "resonance_meter_half_refuge",
                         "resonance_full_meter_ruin_trio", "resonance_saved_mid_fight_with_echoes"):
            self.assertIn(required, NAMES)

    def test_no_fixture_carries_echoes(self) -> None:
        for name in WITH_BLOCK:
            self.assertEqual(MANIFEST["saves"][name]["expect"]["resonance"]["echoes"], [], name)

    def test_v3_fixtures_were_not_touched_by_this_change(self) -> None:
        v3 = ROOT / "tests" / "fixtures" / "saves_v3"
        manifest = json.loads((v3 / "MANIFEST.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["source_commit"], "846aefb")
        for name, entry in manifest["saves"].items():
            self.assertEqual(hashlib.sha256((v3 / f"{name}.json").read_bytes()).hexdigest(), entry["sha256"], name)


class LoadTests(unittest.TestCase):
    def test_every_fixture_is_valid_and_loads_as_recorded(self) -> None:
        for name in NAMES:
            expect = MANIFEST["saves"][name]["expect"]
            with self.subTest(fixture=name), _slot(name) as tmp:
                manager = SaveManager(tmp)
                self.assertEqual(manager.inspect(1).status, SlotStatus.VALID)
                state = manager.load(1)
                self.assertEqual(state.stage, expect["stage"])
                self.assertEqual(state.seed, expect["seed"])
                self.assertEqual(state.gold, expect["gold"])
                self.assertEqual([p.pclass.name for p in state.players], expect["classes"])
                raw = json.loads((Path(tmp) / "slot1.json").read_text(encoding="utf-8"))["game"]
                self.assertEqual(raw["version"], expect["payload_version"])
                self.assertEqual("resonance" in raw, expect["has_resonance_block"])
                self.assertEqual(raw["in_encounter"], expect["in_encounter"])
                self.assertEqual(state.enemies, [], "V3 contract: an in-progress encounter is respawned, not restored")
                res = expect["resonance"]
                if res is None:
                    self.assertEqual((state.resonance.enabled, state.resonance.meter, state.resonance.canticle), (False, 0, ""))
                else:
                    self.assertEqual(state.resonance.to_dict(), res)
                    self.assertEqual(state.resonance.echoes, [])

    def test_loading_and_resaving_keeps_the_block_byte_for_byte_in_content(self) -> None:
        for name in NAMES:
            with self.subTest(fixture=name), _slot(name) as tmp:
                manager = SaveManager(tmp)
                before = json.loads((Path(tmp) / "slot1.json").read_text(encoding="utf-8"))["game"].get("resonance")
                state = manager.load(1)
                after = state.to_dict().get("resonance")
                self.assertEqual(after, before)

    def test_a_loaded_run_can_fight_with_the_restored_meter(self) -> None:
        with _slot("resonance_full_meter_ruin_trio") as tmp:
            state = SaveManager(tmp).load(1)
            state.stage = 2
            state.spawn_encounter()
            combat = CombatSystem(state)
            self.assertEqual(state.resonance.meter, R.METER_MAX)
            self.assertEqual(state.resonance.effective_canticle([p.pclass.name for p in state.players]), R.CANTICLE_RUIN)
            self.assertEqual(state.resonance.echoes, [], "a fresh fight starts with an empty board")
            self.assertTrue(combat.round_no >= 0)

    def test_the_off_fixture_stays_off_and_never_grows_a_block(self) -> None:
        with _slot("resonance_off_no_block") as tmp:
            state = SaveManager(tmp).load(1)
            self.assertFalse(state.resonance.enabled)
            self.assertNotIn("resonance", state.to_dict())


class RecoveryTests(unittest.TestCase):
    """The .bak / corruption rules of SAVE_FORMAT.md, applied to a file that carries the block."""

    NAME = "resonance_meter_half_refuge"

    def test_overwriting_a_slot_rotates_the_fixture_into_bak(self) -> None:
        with _slot(self.NAME) as tmp:
            manager = SaveManager(tmp)
            original = (Path(tmp) / "slot1.json").read_bytes()
            state = manager.load(1)
            state.resonance.meter = 75
            manager.save(1, state)
            self.assertEqual((Path(tmp) / "slot1.json.bak").read_bytes(), original)
            self.assertEqual(manager.load(1).resonance.meter, 75)
            self.assertEqual(manager.load(1, allow_backup=True).resonance.meter, 75)

    def test_a_truncated_primary_is_corrupt_and_the_backup_restores_the_block(self) -> None:
        with _slot(self.NAME) as tmp:
            manager = SaveManager(tmp)
            state = manager.load(1)
            state.resonance.meter = 75
            manager.save(1, state)                                # the fixture is now the .bak
            primary = Path(tmp) / "slot1.json"
            primary.write_bytes(primary.read_bytes()[:-40])       # simulate a torn write
            with self.assertRaises(SaveCorruptError) as ctx:
                manager.load(1)
            self.assertIn("allow_backup", str(ctx.exception))
            recovered = manager.load(1, allow_backup=True)
            self.assertEqual((recovered.resonance.meter, recovered.resonance.canticle), (50, R.CANTICLE_REFUGE))
            self.assertEqual(manager.inspect(1).status, SlotStatus.CORRUPT)

    def test_a_flipped_value_inside_the_block_fails_the_checksum(self) -> None:
        with _slot(self.NAME) as tmp:
            path = Path(tmp) / "slot1.json"
            text = path.read_text(encoding="utf-8")
            self.assertIn('"meter": 50', text.replace('"meter":50', '"meter": 50'))
            path.write_text(text.replace('"meter": 50', '"meter": 99').replace('"meter":50', '"meter":99'), encoding="utf-8")
            with self.assertRaises(SaveCorruptError) as ctx:
                SaveManager(tmp).load(1)
            self.assertIn("checksum", str(ctx.exception))

    def test_saving_over_a_corrupt_primary_keeps_the_good_backup_and_quarantines_the_bad_file(self) -> None:
        with _slot(self.NAME) as tmp:
            manager = SaveManager(tmp)
            state = manager.load(1)
            manager.save(1, state)                                # make a .bak
            primary = Path(tmp) / "slot1.json"
            primary.write_text("{ not json", encoding="utf-8")
            manager.save(1, state)                                # a new good primary
            self.assertEqual(len(list(Path(tmp).glob("slot1.json.corrupt-*"))), 1)
            self.assertEqual(manager.load(1).resonance.meter, 50)
            bak = json.loads((Path(tmp) / "slot1.json.bak").read_text(encoding="utf-8"))["game"]
            self.assertEqual(bak["resonance"]["meter"], 50)

    def test_a_well_formed_file_with_a_bad_block_is_reported_corrupt_not_half_loaded(self) -> None:
        cases = {
            "meter out of range": lambda g: g["resonance"].update(meter=1000),
            "unknown canticle": lambda g: g["resonance"].update(canticle="NOPE"),
            "block is not an object": lambda g: g.update(resonance=[1, 2]),
            "enabled is not a bool": lambda g: g["resonance"].update(enabled="yes"),
        }
        for label, mutate in cases.items():
            with self.subTest(case=label), _slot(self.NAME) as tmp:
                _rewrite_valid(Path(tmp) / "slot1.json", mutate)
                manager = SaveManager(tmp)
                with self.assertRaises(SaveCorruptError) as ctx:
                    manager.load(1)
                self.assertIn("resonance", str(ctx.exception))

    def test_unknown_extra_keys_in_the_block_do_not_break_loading(self) -> None:
        with _slot(self.NAME) as tmp:
            _rewrite_valid(Path(tmp) / "slot1.json", lambda g: g["resonance"].update(future_field=[1, 2, 3]))
            state = SaveManager(tmp).load(1)
            self.assertEqual(state.resonance.meter, 50)
            self.assertNotIn("future_field", state.to_dict()["resonance"], "dropped on re-save, as SAVE_FORMAT.md says")

    def test_a_v3_style_payload_without_the_block_loads_idle_from_any_version(self) -> None:
        for version in (1, 2):
            with self.subTest(version=version), _slot("resonance_off_no_block") as tmp:
                _rewrite_valid(Path(tmp) / "slot1.json", lambda g, v=version: g.update(version=v))
                state = SaveManager(tmp).load(1)
                self.assertEqual((state.resonance.enabled, state.resonance.meter, state.resonance.echoes), (False, 0, []))


if __name__ == "__main__":
    unittest.main()
