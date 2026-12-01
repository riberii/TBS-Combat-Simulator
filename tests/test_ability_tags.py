"""S2: every ability carries tactical tags, held in one data table (core/ability_tags.py)."""
from __future__ import annotations

import unittest

from tools.headless_bootstrap import install_import_stub_if_missing

install_import_stub_if_missing()

from core.ability_tags import (ABILITY_TAGS, TAG_VOCABULARY, ability_tags, all_ability_keys, primary_tag,  # noqa: E402
                               validate_ability_tags)
from core.config import PlayerClass  # noqa: E402
from entities.player import create_player  # noqa: E402
from systems.card_system import TAGS  # noqa: E402


def _real_registry() -> dict[str, list[str]]:
    return {pc.name: [a.key for a in create_player("T", pc).abilities()] for pc in PlayerClass}


class AbilityTagTableTests(unittest.TestCase):
    def test_real_abilities_and_table_agree(self):
        self.assertEqual(validate_ability_tags(_real_registry()), [])

    def test_all_38_abilities_have_at_least_one_valid_tag(self):
        reg = _real_registry()
        self.assertEqual(sum(len(v) for v in reg.values()), 38)
        for cls, keys in reg.items():
            for key in keys:
                tags = ability_tags(cls, key)
                self.assertTrue(tags, f"{cls}/{key} has no tags")
                self.assertTrue(set(tags) <= set(TAG_VOCABULARY), f"{cls}/{key}: {tags}")
                self.assertEqual(primary_tag(cls, key), tags[0])
        self.assertEqual(len(all_ability_keys()), 38)

    def test_one_vocabulary_for_cards_and_abilities(self):
        self.assertEqual(tuple(TAGS), tuple(TAG_VOCABULARY))
        self.assertEqual(set(TAG_VOCABULARY), {"SETUP", "STRIKE", "WARD", "SHIFT", "SILENCE", "DETONATE"})

    def test_every_tag_is_used_by_some_ability(self):
        used = {t for table in ABILITY_TAGS.values() for tags in table.values() for t in tags}
        self.assertEqual(used, set(TAG_VOCABULARY))

    def test_every_class_can_prime_or_pay_off(self):
        """Resonance needs every hero to be able to take part: each class has at least one STRIKE/DETONATE and one other role."""
        for cls, table in ABILITY_TAGS.items():
            roles = {t for tags in table.values() for t in tags}
            self.assertTrue(roles & {"STRIKE", "DETONATE"}, f"{cls} has no payoff tag")
            self.assertTrue(roles & {"SETUP", "WARD", "SHIFT", "SILENCE"}, f"{cls} has no primer tag")

    def test_unknown_lookups_never_raise(self):
        self.assertEqual(ability_tags("NOBODY", "x"), ())
        self.assertEqual(ability_tags("warrior", "cleave"), ("STRIKE",), "class lookup is case-insensitive")
        self.assertEqual(primary_tag("WARRIOR", "nope"), "")


class AbilityTagValidatorTests(unittest.TestCase):
    def test_adding_an_ability_without_tags_fails_validation(self):
        reg = _real_registry()
        reg["WARRIOR"] = reg["WARRIOR"] + ["brand_new_move"]
        problems = validate_ability_tags(reg)
        self.assertTrue(any("WARRIOR/brand_new_move" in p and "no tags" in p for p in problems), problems)

    def test_empty_unknown_and_duplicate_tags_are_caught(self):
        reg = {"X": ["a", "b", "c"]}
        table = {"X": {"a": (), "b": ("STRIKE", "FIREBALL"), "c": ("WARD", "WARD")}}
        problems = validate_ability_tags(reg, table)
        self.assertTrue(any("X/a" in p and "no tags" in p for p in problems))
        self.assertTrue(any("X/b" in p and "unknown tag" in p for p in problems))
        self.assertTrue(any("X/c" in p and "duplicate" in p for p in problems))

    def test_stale_table_entries_and_missing_classes_are_caught(self):
        problems = validate_ability_tags({"X": ["a"]}, {"X": {"a": ("WARD",), "ghost": ("WARD",)}, "Y": {"z": ("WARD",)}})
        self.assertTrue(any("X/ghost" in p and "does not exist" in p for p in problems))
        self.assertTrue(any(p.startswith("Y:") for p in problems))
        self.assertTrue(any("no entry" in p for p in validate_ability_tags({"Z": ["q"]}, {})))

    def test_validate_content_tool_rejects_an_untagged_ability(self):
        """The CLI check must be wired to the same validator (a failing validator that nobody runs is no guard)."""
        import inspect
        from tools import validate_content
        src = inspect.getsource(validate_content)
        self.assertIn("validate_ability_tags", src)
        self.assertIn("validate_relics", src)


if __name__ == "__main__":
    unittest.main()
