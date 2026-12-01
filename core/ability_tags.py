"""Tactical tags for every hero ability (V4 Resonance vocabulary), kept as DATA in one place.

Cards already carry tags (``systems.card_system.Card.tags``). Abilities did not (audit ABIL-01). This module is the single
table that gives each of the 37 abilities its tags, so Resonance (systems/resonance.py) can treat an ability and a card
the same way. It is pure data: no pygame, no entity imports, so it can be validated without building any hero.

Vocabulary (what each tag means to the rules; the same words the card system uses):
    SETUP     primes a target (applies Mark / Exposed / Suppressed / an element status)
    STRIKE    a damaging blow that cashes a primed target in
    DETONATE  a burst that pays off statuses already on the target (area bursts included)
    WARD      hardens the actor or the party against incoming damage
    SHIFT     manipulates tempo or targeting (shed threat, redirect, evade, draw attention)
    SILENCE   interrupts or suppresses a foe's next action

Rules for editing this table:
  * every ability needs at least one tag and every tag must be in ``TAG_VOCABULARY`` (``validate_ability_tags``);
  * keep the tuple order meaningful: the FIRST tag is the ability's primary role;
  * the table is keyed by class NAME (``PlayerClass.<X>.name``) then ability key, never by display label;
  * adding an ability to a hero without adding it here fails ``tools/validate_content.py`` and the unit tests.
"""
from __future__ import annotations

from typing import Final, Iterable, Mapping

TAG_VOCABULARY: Final[tuple[str, ...]] = ("SETUP", "STRIKE", "WARD", "SHIFT", "SILENCE", "DETONATE")

# class name -> ability key -> tags (primary role first)
ABILITY_TAGS: Final[Mapping[str, Mapping[str, tuple[str, ...]]]] = {
    "WARRIOR": {
        "cleave": ("STRIKE",),                      # damage grows with Rage
        "rend": ("STRIKE", "SETUP"),                # 1.6x and leaves the foe Exposed
        "execute": ("STRIKE",),                     # 3.5x finisher
        "sweep": ("STRIKE",),                       # spends all Rage across every foe
    },
    "TANK": {
        "bash": ("STRIKE",),                        # Bastion-scaled hit (5 stacks Suppress, but only conditionally)
        "guard": ("WARD",),                         # DEF x3, intercepts
        "provoke": ("SHIFT",),                      # forces enemy targeting
        "aegis": ("WARD",),                         # party-wide ward
    },
    "ROGUE": {
        "quick": ("STRIKE",),
        "assassinate": ("STRIKE",),
        "vanish": ("SHIFT",),                       # off every enemy's radar
        "twin_fang": ("STRIKE",),
    },
    "WITCH": {
        "bolt": ("STRIKE",),
        "barrier": ("WARD",),
        "curse": ("SETUP", "SILENCE"),              # Exposes and Suppresses every foe
        "drain": ("STRIKE",),
    },
    "ANGEL": {
        "slash": ("STRIKE",),
        "dash": ("STRIKE",),
        "halo": ("DETONATE",),                      # area burst
        "writhe": ("SHIFT",),                       # self-cost tempo trade (resources, not damage)
        "pierce": ("SHIFT",),
        "pull": ("WARD",),                          # hauling the tails in steadies her against the weight
        "break": ("WARD",),                         # loosening a restraint hardens her against the chains
    },
    "KITSUNE": {
        "foxfire": ("SETUP", "STRIKE"),             # a clean hit burns and exposes
        "paper_moon": ("SHIFT",),                   # decoy
        "ninefold": ("WARD",),                      # prepared evade charge
        "masquerade": ("SILENCE", "SETUP"),         # suppresses every foe, briefly exposes
        "ascend": ("SHIFT",),                       # tempo / awakening
    },
    "VAMPIRE": {
        "crimson_mark": ("SETUP",),                 # exposes for 2 turns
        "sanguine_lunge": ("STRIKE",),
        "veil_night": ("WARD", "SHIFT"),            # threat down plus a one-turn ward
        "blood_pact": ("WARD",),                    # party-wide empower
        "eclipse_feast": ("DETONATE", "STRIKE"),    # finisher on wounded targets
    },
    "DRAGONKIN": {
        "scale_guard": ("WARD",),
        "ember_breath": ("DETONATE", "STRIKE"),     # area breath with a stronger Burn on clean timing
        "dragon_challenge": ("SETUP", "SHIFT"),     # exposes and draws the foe's attention
        "wingbeat": ("SILENCE",),                   # suppresses survivors
        "ancient_aspect": ("WARD",),
    },
}


def ability_tags(class_name: str, ability_key: str) -> tuple[str, ...]:
    """Tags of one ability; ``()`` for anything unknown (items, Resonance-free entries). Never raises."""
    return tuple(ABILITY_TAGS.get(str(class_name).upper(), {}).get(ability_key, ()))


def primary_tag(class_name: str, ability_key: str) -> str:
    """The ability's primary role, or ``""`` when it has no tags."""
    tags = ability_tags(class_name, ability_key)
    return tags[0] if tags else ""


def all_ability_keys() -> list[tuple[str, str]]:
    return [(cls, key) for cls, table in ABILITY_TAGS.items() for key in table]


def validate_ability_tags(registry: Mapping[str, Iterable[str]],
                          table: Mapping[str, Mapping[str, tuple[str, ...]]] = ABILITY_TAGS,
                          vocabulary: Iterable[str] = TAG_VOCABULARY) -> list[str]:
    """Problems between the tag table and the abilities that really exist (``[]`` = consistent).

    ``registry`` maps class name -> iterable of ability keys (built from the real heroes by the caller), so this
    module stays free of entity imports. Checked: every ability is in the table with at least one tag, every tag is in
    the vocabulary and appears once per ability, and the table names no ability (or class) that does not exist."""
    vocab = set(vocabulary)
    problems: list[str] = []
    for cls, keys in registry.items():
        known = list(keys)
        cls_table = table.get(cls)
        if cls_table is None:
            problems.append(f"{cls}: class has no entry in the ability tag table")
            continue
        for key in known:
            tags = cls_table.get(key)
            if not tags:
                problems.append(f"{cls}/{key}: ability has no tags")
                continue
            for t in tags:
                if t not in vocab:
                    problems.append(f"{cls}/{key}: unknown tag {t!r}")
            if len(set(tags)) != len(tags):
                problems.append(f"{cls}/{key}: duplicate tag in {tags!r}")
        for key in cls_table:
            if key not in known:
                problems.append(f"{cls}/{key}: tag table names an ability that does not exist")
    for cls in table:
        if cls not in registry:
            problems.append(f"{cls}: tag table names a class that does not exist")
    return problems
