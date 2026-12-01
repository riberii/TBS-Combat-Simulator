"""DOC-01 guard: documentation must not drift back to statements the code contradicts.

Pure file/data checks (no pygame needed). Every assertion encodes a fact that was once wrong in the docs.
"""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.headless_bootstrap import install_import_stub_if_missing  # noqa: E402

install_import_stub_if_missing()

from core import meta_progression, run_modes  # noqa: E402
from core import version  # noqa: E402
from core.config import TITLE  # noqa: E402


def _read(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


class VersionStringTests(unittest.TestCase):
    def test_version_module_is_consistent(self) -> None:
        self.assertEqual(version.VERSION_LABEL, "V" + version.VERSION)
        self.assertEqual(version.WINDOW_TITLE, f"{version.GAME_NAME} | {version.VERSION_LABEL}")
        self.assertEqual(TITLE, version.WINDOW_TITLE)

    def test_no_v4_claim_before_v4_features_exist(self) -> None:
        self.assertFalse(version.VERSION.startswith("4."), "bump to 4.0.0 only when the V4 pillars are playable")

    def test_stale_v2_label_is_gone_from_code_and_primary_docs(self) -> None:
        for name in ("main.py", "core/config.py", "README.md", "GAME_DESIGN.md"):
            text = _read(name)
            if name == "README.md":  # the README may quote the old label once, to say it was wrong
                self.assertLessEqual(text.count("V2.0"), 1, name)
            else:
                self.assertNotIn("V2.0", text, name)

    def test_readme_states_the_current_version(self) -> None:
        self.assertIn(version.VERSION_LABEL, _read("README.md"))
        self.assertIn(version.VERSION_LABEL, _read("GAME_DESIGN.md"))


class ModeDocsTests(unittest.TestCase):
    def test_game_design_no_longer_claims_only_two_modes(self) -> None:
        text = _read("GAME_DESIGN.md")
        self.assertNotIn("Only Story Campaign and Endless Rift appear", text)
        for mode in run_modes.ALL_MODES:
            self.assertIn(f"(`{mode}`)", text, f"GAME_DESIGN.md mode table must list {mode}")

    def test_readme_does_not_repeat_the_false_mode_claims(self) -> None:
        text = _read("README.md")
        for false_claim in ("increased combat rewards", "with preset party and daily modifiers",
                            "practice drills against training sentinels"):
            self.assertNotIn(false_claim, text)

    def test_readme_names_every_menu_mode(self) -> None:
        text = _read("README.md")
        for title in ("Story Campaign", "Endless Rift", "Boss Rush", "Colosseum Arena", "Daily Challenge"):
            self.assertIn(title, text)


class SkillTreeDocsTests(unittest.TestCase):
    def test_skill_tree_has_48_nodes_and_docs_say_so(self) -> None:
        self.assertEqual(len(meta_progression.SKILL_TREE), 48)
        readme = _read("README.md")
        self.assertIn("48 in total", readme)
        self.assertNotIn("24 class passives", readme)
        self.assertNotIn("all 24 skill tree nodes", _read("ENGINE_DECISION.md"))


class AspirationalAndAssetDocsTests(unittest.TestCase):
    def test_combat_bible_is_marked_aspirational(self) -> None:
        self.assertIn("ASPIRATIONAL", _read("COMBAT_DESIGN_BIBLE.md")[:600])

    def test_release_checklist_carries_the_not_evidence_warning(self) -> None:
        head = (ROOT / "RELEASE_ACCEPTANCE_CHECKLIST.md").read_bytes()[:900].decode("utf-8")
        self.assertIn("NOT EVIDENCE", head)

    def test_release_readiness_carries_the_not_evidence_warning(self) -> None:
        self.assertIn("NOT EVIDENCE", _read("QA/RELEASE_READINESS.md")[:900])

    def test_owner_checklist_exists_and_uses_real_menu_names(self) -> None:
        text = _read("QA/OWNER_FIRST_RUN_CHECKLIST.md")
        main_source = _read("main.py")
        for label in ("Local Records", "Continue Run"):
            self.assertIn(label, text)
            self.assertIn(f'"{label}"', main_source, f"{label!r} is not a real menu entry any more")
        self.assertIn(version.WINDOW_TITLE, text)
        self.assertIn("REAL", text)

    def test_asset_credits_does_not_claim_no_image_files(self) -> None:
        for name in ("ASSET_CREDITS.md", "CREDITS.md"):
            text = _read(name)
            self.assertNotIn("no external image files are bundled", text)
            self.assertNotIn("No third-party media attribution is required", text)
            self.assertIn("UNKNOWN", text, name)

    def test_asset_file_count_in_credits_matches_the_archive(self) -> None:
        actual = sum(1 for p in (ROOT / "Assets").rglob("*") if p.is_file())
        marker = re.search(r"<!--\s*asset-files:\s*(\d+)\s*-->", _read("ASSET_CREDITS.md"))
        self.assertIsNotNone(marker)
        self.assertEqual(int(marker.group(1)), actual)

    def test_provenance_report_is_current(self) -> None:
        from tools import asset_provenance_audit as audit
        self.assertEqual(audit.check(), [])

    def test_no_invented_licence_for_assets(self) -> None:
        report = _read("QA/ASSET_PROVENANCE_AUDIT.md")
        self.assertNotRegex(report, r"\| (CC0|CC-BY|MIT|Apache|Public Domain|CC BY)[^|]* \|")


if __name__ == "__main__":
    unittest.main()
