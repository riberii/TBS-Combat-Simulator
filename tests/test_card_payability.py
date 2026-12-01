"""CARD-02 regression: every card a class can draft or start with must be payable by that class at some point.

Found in V4 Part 3: the Kitsune's only class card (Foxfire Familiar) cost Mana, but a Kitsune has no Mana pool
(max_mana == 0), so the card was never playable. This test asks the real heroes, with every resource topped up."""
from __future__ import annotations

import unittest

from tools.headless_bootstrap import install_import_stub_if_missing

install_import_stub_if_missing()

from core.config import PlayerClass  # noqa: E402
from entities.player import create_player  # noqa: E402
from systems.card_system import CARDS, can_pay, card_pool, starter_deck, parse_ref  # noqa: E402


def _topped_up(pclass: PlayerClass):
    hero = create_player("T", pclass)
    for attr in ("stamina", "mana", "rage", "lucidity", "spirit", "blood", "heat"):
        if hasattr(hero, attr):
            cap = getattr(hero, "max_" + attr, None)
            setattr(hero, attr, cap if isinstance(cap, (int, float)) and cap else 100)
    hero.hp = hero.max_hp
    return hero


class CardPayabilityTests(unittest.TestCase):
    def test_every_starter_card_can_be_paid_by_its_class(self):
        for pc in PlayerClass:
            hero = _topped_up(pc)
            for ref in set(starter_deck(pc.name)):
                card, up = parse_ref(ref)
                self.assertTrue(can_pay(hero, card, up), f"{pc.name}: starter card {ref} ({card.cost_kind} {card.cost}) can never be paid")

    def test_every_draftable_card_can_be_paid_by_its_class(self):
        for pc in PlayerClass:
            hero = _topped_up(pc)
            for card in card_pool(pc.name):
                self.assertTrue(can_pay(hero, card, False), f"{pc.name}: draftable card {card.key} ({card.cost_kind} {card.cost}) can never be paid")
                self.assertTrue(can_pay(hero, card, True), f"{pc.name}: upgraded {card.key} can never be paid")


if __name__ == "__main__":
    unittest.main()
