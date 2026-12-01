"""R2 hybrid tactical card system (vertical slice).

Cards are an *additional* way to spend a hero's turn, not a replacement: the baseline abilities and Items are always
in the menu, so an unlucky draw can never produce a dead turn. Cards spend resources heroes already own
(Stamina, Mana, Rage, Lucidity, a little HP) and ride the existing damage-type / status machinery.

Tactical tags (what the rules engine understands):
    SETUP     primes a target (applies MARK or an elemental status)
    STRIKE    +50% damage against a MARKED target and consumes the mark
    DETONATE  consumes MARK / BURN / CHILL / SHOCK / SUPPRESSED on the target for +60% damage each
    WARD      hardens the hero (Warded / Guard) against the telegraphed hit
    SHIFT     manipulates tempo and targeting: re-rolls the foe's telegraph, sheds aggro, draws a card
    SILENCE   interrupts a dangerous telegraph (charge / curse / devastate / rally)

Fallen Angel cards interact with her restraints (they scale with, or are paid for by, being bound) and never remove
them. All randomness comes from the ``random.Random`` handed in, so decks, hands and drafts are seed-reproducible.

Pure logic: no pygame. The combat system owns the per-battle ``CardBattle`` objects; the persistent deck is a list of
strings on the hero (``"strike"``, upgraded cards carry a trailing ``+``) so it round-trips through the generic save code.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Final, Mapping, Optional, Sequence

from core.ability_tags import TAG_VOCABULARY
from core.elements import DamageType
from entities.base_entity import Status
from systems import card_data_v4

if TYPE_CHECKING:  # pragma: no cover
    from systems.combat_system import CombatSystem

HAND_SIZE: Final[int] = 5
OPENING_HAND: Final[int] = 4
TAGS: Final[tuple[str, ...]] = TAG_VOCABULARY      # single vocabulary shared with abilities (core/ability_tags.py)
STRIKE_BONUS: Final[float] = 1.5
DETONATE_PER_STATUS: Final[float] = 0.6
DETONATE_SET: Final[tuple[Status, ...]] = (Status.MARK, Status.BURN, Status.CHILL, Status.SHOCK, Status.SUPPRESSED)
MAX_DECK: Final[int] = 30
MIN_DECK: Final[int] = 6
DRAFT_SKIP_GOLD: Final[int] = 12
RARITIES: Final[tuple[str, ...]] = ("common", "rare", "epic", "signature")
CARD_TYPES: Final[frozenset[str]] = frozenset({"attack", "spell", "defence", "technique", "reaction", "summon", "setup", "payoff"})
CARD_TARGETS: Final[frozenset[str]] = frozenset({"enemy", "all", "self"})
COST_KINDS: Final[frozenset[str]] = frozenset({"stamina", "mana", "rage", "lucidity", "hp", "free", "spirit", "blood", "heat"})
MIN_CLASS_CARDS: Final[int] = 5          # V4 target floor: every class owns at least this many class cards
CLASS_KEYS: Final[tuple[str, ...]] = ("WARRIOR", "TANK", "ROGUE", "WITCH", "ANGEL", "KITSUNE", "VAMPIRE", "DRAGONKIN")
RARITY_WEIGHT: Final[dict[str, float]] = {"common": 6.0, "rare": 3.0, "epic": 1.2, "signature": 0.0}
CATCH_BREATH: Final[str] = "catch_breath"      # the free card injected if a hand would be dead
EVENT_LOG_MAX: Final[int] = 48


@dataclass(frozen=True)
class Card:
    key: str
    name: str
    ctype: str                    # attack / spell / defence / technique / reaction / summon / setup / payoff
    rarity: str
    cost_kind: str                # stamina / mana / rage / lucidity / hp / free
    cost: int
    target: str                   # enemy / all / self
    ops: tuple[dict[str, Any], ...]
    text: str
    tags: tuple[str, ...] = ()
    class_key: Optional[str] = None       # None = common (every class)
    exhaust: bool = False
    up_cost: Optional[int] = None         # cost when upgraded (default: ~20% cheaper)
    up_scale: float = 1.25                # damage / amount multiplier when upgraded
    face: str = "face_fate"               # Assets/Art/cards/<face>.png

    def __post_init__(self) -> None:
        for t in self.tags:
            if t not in TAGS:
                raise ValueError(f"card {self.key}: unknown tag {t}")
        if self.rarity not in RARITIES:
            raise ValueError(f"card {self.key}: unknown rarity {self.rarity}")


def _c(*a: Any, **k: Any) -> Card:
    return Card(*a, **k)


def dmg(mult: float, dtype: str = "PHYSICAL", **kw: Any) -> dict[str, Any]:
    return {"op": "damage", "mult": mult, "dtype": dtype, **kw}


_BASE_CARDS: Final[tuple[Card, ...]] = (
    # ---------------- common (every class) ----------------
    _c("strike", "Steady Strike", "attack", "common", "stamina", 15, "enemy", (dmg(1.3),),
       "Deal 1.3x damage. +50% and consumes the mark if the target is Marked.", ("STRIKE",), face="face_blood"),
    _c("brace", "Brace", "defence", "common", "stamina", 10, "self", ({"op": "ward", "turns": 1},),
       "Gain Warded (+50% defence) for a turn.", ("WARD",), face="face_resonance"),
    _c("catch_breath", "Catch Breath", "technique", "common", "free", 0, "self",
       ({"op": "gain", "res": "stamina", "n": 25},), "Recover 25 Stamina. Exhaust.", exhaust=True, face="face_fate"),
    _c("mark_prey", "Mark Prey", "setup", "common", "stamina", 10, "enemy",
       ({"op": "mark", "turns": 3}, {"op": "draw", "n": 1}), "Mark a foe for 3 turns and draw a card.", ("SETUP",), face="face_fate"),
    _c("break_mark", "Break the Mark", "payoff", "common", "stamina", 25, "enemy", ({"op": "detonate", "base": 0.8},),
       "Consume Mark/Burn/Chill/Shock/Suppression on the target: 0.8x +0.6x per status consumed.", ("DETONATE",), face="face_flame"),
    _c("disrupt", "Disrupt", "technique", "rare", "stamina", 20, "enemy", ({"op": "silence"},),
       "Cancel a charging, cursing or rallying foe's next action. Otherwise a weak hit that Suppresses.", ("SILENCE",), face="face_frost"),
    _c("feint", "Feint", "technique", "rare", "stamina", 15, "enemy", ({"op": "shift"},),
       "Re-roll the foe's telegraph, shed aggro and draw a card.", ("SHIFT",), face="face_fate"),
    _c("riposte", "Riposte Stance", "reaction", "rare", "stamina", 15, "self", ({"op": "guard", "turns": 1},),
       "Gain Guard (x3 defence) for a turn.", ("WARD",), face="face_resonance"),
    # ---------------- class cards ----------------
    _c("rending_cleave", "Rending Cleave", "attack", "common", "stamina", 20, "enemy",
       (dmg(1.8), {"op": "gain", "res": "rage", "n": 15}), "1.8x damage, +15 Rage.", ("STRIKE",), "WARRIOR", face="face_blood"),
    _c("rage_burst", "Rage Burst", "attack", "rare", "rage", 30, "all", (dmg(1.5),),
       "Spend 30 Rage: 1.5x damage to every foe.", (), "WARRIOR", face="face_flame"),
    _c("warcry", "Warcry", "technique", "rare", "stamina", 15, "self", ({"op": "status_self", "status": "EMPOWERED", "turns": 2},),
       "Gain Empowered (+25% attack) for 2 turns.", (), "WARRIOR", face="face_blood"),
    _c("radiant_bulwark", "Radiant Bulwark", "defence", "rare", "stamina", 20, "self",
       ({"op": "guard", "turns": 1}, {"op": "status_self", "status": "PROVOKE", "turns": 1}), "Guard and Provoke for a turn.",
       ("WARD", "SHIFT"), "TANK", face="face_resonance"),
    _c("hamstring", "Hamstring", "setup", "rare", "stamina", 15, "enemy", (dmg(0.9), {"op": "mark", "turns": 3}),
       "0.9x damage and Mark the target for 3 turns.", ("SETUP",), "ROGUE", face="face_blood"),
    _c("frost_lance", "Frost Lance", "spell", "common", "mana", 12, "enemy", (dmg(1.9, "FROST"),),
       "1.9x Frost damage (may Chill).", (), "WITCH", face="face_frost"),
    _c("ignite", "Ignite", "setup", "common", "mana", 10, "enemy", (dmg(1.2, "FIRE"), {"op": "status", "status": "BURN", "turns": 2, "burn": 4}),
       "1.2x Fire damage and set the foe Burning.", ("SETUP",), "WITCH", face="face_flame"),
    _c("storm_thread", "Storm Thread", "spell", "rare", "mana", 14, "enemy", (dmg(1.3, "STORM"), {"op": "status", "status": "SHOCK", "turns": 2}),
       "1.3x Storm damage and Shock: the next hit lands +25% harder.", ("SETUP",), "WITCH", face="face_resonance"),
    _c("arcane_reservoir", "Arcane Reservoir", "technique", "rare", "free", 0, "self", ({"op": "gain", "res": "mana", "n": 25},),
       "Recover 25 Mana. Exhaust.", (), "WITCH", exhaust=True, face="face_frost"),
    _c("penitent_strike", "Penitent Strike", "attack", "common", "stamina", 15, "enemy", (dmg(1.3, "SHADOW", scale_restraints=0.3),),
       "1.3x Shadow damage, +30% per active restraint (her chains lend weight; they still suppress her output).", ("STRIKE",), "ANGEL", face="face_blood"),
    _c("lucid_hymn", "Lucid Hymn", "technique", "rare", "hp", 8, "self", ({"op": "gain", "res": "lucidity", "n": 12},),
       "Pay 8 HP to regain 12 Lucidity. Exhaust.", (), "ANGEL", exhaust=True, face="face_fate"),
    _c("measured_defiance", "Measured Defiance", "technique", "rare", "lucidity", 10, "self", ({"op": "momentum", "n": 1}, {"op": "draw", "n": 1}),
       "Pay 10 Lucidity: +1 break momentum (the next break attempt is easier) and draw a card. Does not break a chain.", (), "ANGEL", face="face_resonance"),
    _c("chains_taut", "Chains Taut", "attack", "epic", "lucidity", 10, "all", (dmg(1.0, "HOLY", scale_restraints=0.2),),
       "Pay 10 Lucidity: 1.0x Holy damage to all, +20% per active restraint.", (), "ANGEL", face="face_flame"),
    _c("foxfire_familiar", "Foxfire Familiar", "summon", "rare", "spirit", 20, "all", ({"op": "summon", "hits": 3, "mult": 0.6, "dtype": "FIRE"},),
       "Spend 20 Spirit: three foxfire wisps strike random foes for 0.6x Fire each.", (), "KITSUNE", face="face_flame"),
    _c("crimson_tithe", "Crimson Tithe", "attack", "rare", "hp", 10, "enemy", (dmg(2.1, "SHADOW"), {"op": "heal", "n": 8}),
       "Pay 10 HP: 2.1x Shadow damage and heal 8.", (), "VAMPIRE", face="face_blood"),
    _c("ember_roar", "Ember Roar", "attack", "rare", "stamina", 20, "all", (dmg(1.2, "FIRE"),),
       "1.2x Fire damage to every foe.", (), "DRAGONKIN", face="face_flame"),
)

# CARD-02 (V4 Part 3): a Kitsune has no Mana pool, so her only class card could never be played. It now spends Spirit.

# starter deck recipes: common core + class cards
_CORE: Final[tuple[str, ...]] = ("strike", "strike", "strike", "brace", "brace", "mark_prey", "break_mark", CATCH_BREATH)
_CLASS_STARTERS: Final[dict[str, tuple[str, ...]]] = {
    "WARRIOR": ("rending_cleave", "rending_cleave", "rage_burst"),
    "TANK": ("radiant_bulwark", "riposte"),
    "ROGUE": ("hamstring", "feint"),
    "WITCH": ("frost_lance", "frost_lance", "ignite", "arcane_reservoir"),
    "ANGEL": ("penitent_strike", "penitent_strike", "lucid_hymn", "measured_defiance"),
    "KITSUNE": ("foxfire_familiar", "feint"),
    "VAMPIRE": ("crimson_tithe", "disrupt"),
    "DRAGONKIN": ("ember_roar", "riposte"),
}


def starter_deck(class_key: str) -> list[str]:
    return list(_CORE) + list(_CLASS_STARTERS.get(class_key.upper(), ()))


# ----------------------------------------------------------------------------- references / upgrades
def parse_ref(ref: str) -> tuple[Card, bool]:
    key, up = (ref[:-1], True) if ref.endswith("+") else (ref, False)
    return CARDS[key], up


def make_ref(key: str, upgraded: bool = False) -> str:
    return key + ("+" if upgraded else "")


def effective_cost(card: Card, upgraded: bool, relics: Sequence[str] = ()) -> int:
    base = card.cost
    if upgraded:
        base = card.up_cost if card.up_cost is not None else max(0, round(card.cost * 0.8))
    if "thin_blade" in relics and card.cost_kind == "stamina":
        base = max(0, base - 3)
    if "mana_lantern" in relics and card.cost_kind == "mana":
        base = max(0, base - 3)
    if "bloodstone_locket" in relics and card.cost_kind == "hp":
        base = max(0, base - 3)
    return base


def card_text(card: Card, upgraded: bool) -> str:
    return card.text + (" (Upgraded)" if upgraded else "")


def is_valid_ref(ref: str) -> bool:
    try:
        parse_ref(ref)
        return True
    except KeyError:
        return False


def sanitize_deck(refs: Any, class_key: str) -> list[str]:
    """Drop unknown / non-string entries (old saves, hand-edited files); fall back to the starter deck if too small."""
    out = [r for r in (refs if isinstance(refs, list) else []) if isinstance(r, str) and is_valid_ref(r)][:MAX_DECK]
    return out if len(out) >= MIN_DECK else starter_deck(class_key)


# ----------------------------------------------------------------------------- relics
@dataclass(frozen=True)
class Relic:
    key: str
    name: str
    text: str
    class_key: Optional[str] = None


_BASE_RELICS: Final[tuple[Relic, ...]] = (
    Relic("steady_hands", "Steady Hands", "Hand size +1."),
    Relic("opening_gambit", "Opening Gambit", "Draw 1 extra card at the start of every battle."),
    Relic("mulligan_charm", "Mulligan Charm", "One extra mulligan per battle."),
    Relic("ember_charm", "Ember Charm", "Fire cards deal +20% damage."),
    Relic("thin_blade", "Thin Blade", "Stamina cards cost 3 less."),
    Relic("hymnal_of_chains", "Hymnal of Chains", "Fallen Angel: every passed restraint trial draws a card.", "ANGEL"),
)

# Where each relic's effect is implemented. validate_relics() fails for a relic with no entry here, so a relic can never be
# added as a name with no behaviour. (A hook name is documentation plus a lint target, not a dispatch table.)
RELIC_HOOKS: Final[dict[str, str]] = {
    "steady_hands": "CardBattle.start",
    "opening_gambit": "CardBattle.start",
    "mulligan_charm": "CardBattle.start",
    "ember_charm": "resolve",
    "thin_blade": "effective_cost",
    "hymnal_of_chains": "CombatSystem._record_trial",
    "bloodstone_locket": "effective_cost",
    "mana_lantern": "effective_cost",
    "hunters_monocle": "resolve",
    "rimed_whetstone": "resolve",
    "cinder_ledger": "resolve",
    "ironbound_psalter": "resolve",
}


# ----------------------------------------------------------------------------- registration (data-driven)
CARDS: Final[dict[str, Card]] = {}
RELICS: Final[dict[str, Relic]] = {}
CARD_PACKS: Final[dict[str, str]] = {}      # card key -> content pack that registered it ("base", "v4_batch1", ...)
RELIC_PACKS: Final[dict[str, str]] = {}


def register_card(card: Card, pack: str = "base") -> Card:
    """Add one card to the registry. Duplicate keys are an error (the old dict-comprehension silently kept the last)."""
    if not isinstance(card, Card):
        raise TypeError(f"register_card expects a Card, got {type(card).__name__}")
    if card.key in CARDS:
        raise ValueError(f"duplicate card key {card.key!r} (already registered by pack {CARD_PACKS.get(card.key)!r})")
    CARDS[card.key] = card
    CARD_PACKS[card.key] = pack
    return card


def register_relic(relic: Relic, pack: str = "base") -> Relic:
    if not isinstance(relic, Relic):
        raise TypeError(f"register_relic expects a Relic, got {type(relic).__name__}")
    if relic.key in RELICS:
        raise ValueError(f"duplicate relic key {relic.key!r} (already registered by pack {RELIC_PACKS.get(relic.key)!r})")
    RELICS[relic.key] = relic
    RELIC_PACKS[relic.key] = pack
    return relic


def card_from_spec(spec: Mapping[str, Any]) -> Card:
    """Build a Card from a plain-data spec (see systems/card_data_v4.py). Unknown or missing fields raise ValueError."""
    data = dict(spec)
    try:
        ops = tuple(dict(o) for o in data.pop("ops"))
        tags = tuple(data.pop("tags", ()))
        return Card(ops=ops, tags=tags, **data)
    except (KeyError, TypeError) as exc:
        raise ValueError(f"bad card spec {spec.get('key', '?')!r}: {exc}") from exc


def relic_from_spec(spec: Mapping[str, Any]) -> Relic:
    try:
        return Relic(**dict(spec))
    except TypeError as exc:
        raise ValueError(f"bad relic spec {spec.get('key', '?')!r}: {exc}") from exc


for _card in _BASE_CARDS:
    register_card(_card, "base")
for _relic in _BASE_RELICS:
    register_relic(_relic, "base")
for _spec in card_data_v4.CARD_SPECS:
    register_card(card_from_spec(_spec), card_data_v4.PACK_NAME)
for _spec in card_data_v4.RELIC_SPECS:
    register_relic(relic_from_spec(_spec), card_data_v4.PACK_NAME)
del _card, _relic, _spec

# V3 cards that carry no tags (they have no Counterpoint role). Frozen: any card NOT in this set must have >= 1 tag.
UNTAGGED_LEGACY: Final[frozenset[str]] = frozenset({
    "rage_burst", "warcry", "frost_lance", "arcane_reservoir", "lucid_hymn", "measured_defiance", "chains_taut",
    "foxfire_familiar", "crimson_tithe", "ember_roar", CATCH_BREATH,
})


# ----------------------------------------------------------------------------- per-battle state
@dataclass
class CardBattle:
    """Draw / hand / discard / exhaust piles for one hero for one battle."""
    rng: random.Random
    deck: list[str]
    relics: tuple[str, ...] = ()
    hand_size: int = HAND_SIZE
    draw_pile: list[str] = field(default_factory=list)
    hand: list[str] = field(default_factory=list)
    discard: list[str] = field(default_factory=list)
    exhausted: list[str] = field(default_factory=list)
    mulligans: int = 1
    reshuffles: int = 0
    # V3: a small bounded log of what happened to the cards, so the UI can animate draws / plays without diffing piles.
    events: list[tuple[int, str, str, int]] = field(default_factory=list)   # (serial, kind, ref, hand index)
    event_serial: int = 0

    def _note(self, kind: str, ref: str = "", index: int = -1) -> None:
        self.event_serial += 1
        self.events.append((self.event_serial, kind, ref, index))
        if len(self.events) > EVENT_LOG_MAX:
            del self.events[:len(self.events) - EVENT_LOG_MAX]

    def events_since(self, serial: int) -> list[tuple[int, str, str, int]]:
        return [e for e in self.events if e[0] > serial]

    def pile_counts(self) -> dict[str, int]:
        return {"draw": len(self.draw_pile), "discard": len(self.discard), "exhaust": len(self.exhausted)}

    def pile_contents(self, which: str) -> list[str]:
        """Sorted (never in draw order, so the pile viewer cannot be used to read the next card)."""
        pile = {"draw": self.draw_pile, "discard": self.discard, "exhaust": self.exhausted}.get(which, [])
        return sorted(pile, key=lambda r: (parse_ref(r)[0].name, r))

    @classmethod
    def start(cls, rng: random.Random, deck: Sequence[str], relics: Sequence[str] = ()) -> "CardBattle":
        cb = cls(rng=rng, deck=list(deck), relics=tuple(relics))
        if "steady_hands" in relics:
            cb.hand_size += 1
        if "mulligan_charm" in relics:
            cb.mulligans += 1
        cb.draw_pile = list(deck)
        rng.shuffle(cb.draw_pile)
        cb.draw(OPENING_HAND + (1 if "opening_gambit" in relics else 0))
        return cb

    # -- piles
    def _reshuffle(self) -> None:
        if self.discard:
            self.draw_pile = self.discard
            self.discard = []
            self.rng.shuffle(self.draw_pile)
            self.reshuffles += 1
            self._note("shuffle")

    def draw(self, n: int = 1) -> list[str]:
        drawn: list[str] = []
        for _ in range(max(0, n)):
            if len(self.hand) >= self.hand_size:
                break
            if not self.draw_pile:
                self._reshuffle()
            if not self.draw_pile:
                break
            ref = self.draw_pile.pop()
            self.hand.append(ref)
            drawn.append(ref)
            self._note("draw", ref, len(self.hand) - 1)
        return drawn

    def total_cards(self) -> int:
        return len(self.draw_pile) + len(self.hand) + len(self.discard) + len(self.exhausted)

    def play(self, index: int) -> str:
        """Move the card at ``index`` out of the hand into discard (or exhaust). Returns its ref."""
        ref = self.hand.pop(index)
        card, _ = parse_ref(ref)
        (self.exhausted if card.exhaust else self.discard).append(ref)
        self._note("exhaust" if card.exhaust else "play", ref, index)
        return ref

    def mulligan(self) -> bool:
        if self.mulligans <= 0 or not self.hand:
            return False
        self.mulligans -= 1
        n = len(self.hand)
        self.discard.extend(self.hand)
        self.hand = []
        self._note("mulligan")
        self.draw(n)
        return True

    # -- dead-hand prevention
    def ensure_playable(self, can_play: Any) -> Optional[str]:
        """Guarantee at least one playable card: dig for one, else swap the worst card for a free Catch Breath."""
        if any(can_play(ref) for ref in self.hand):
            return None
        for _ in range(3):
            if self.hand_size > len(self.hand):
                self.draw(1)
            elif self.hand:
                self._note("discard", self.hand[0], 0)
                self.discard.append(self.hand.pop(0))
                self.draw(1)
            if any(can_play(ref) for ref in self.hand):
                return None
        if len(self.hand) >= self.hand_size and self.hand:
            self._note("discard", self.hand[-1], len(self.hand) - 1)
            self.discard.append(self.hand.pop())
        self.hand.append(CATCH_BREATH)
        self._note("draw", CATCH_BREATH, len(self.hand) - 1)
        return CATCH_BREATH


# ----------------------------------------------------------------------------- costs
# class resources a card can spend (CARD-02: a card must spend a pool its class actually has)
_CLASS_RESOURCE_ATTR: Final[dict[str, str]] = {"spirit": "spirit", "blood": "blood", "heat": "heat"}


def can_pay(hero: Any, card: Card, upgraded: bool, relics: Sequence[str] = ()) -> bool:
    cost = effective_cost(card, upgraded, relics)
    kind = card.cost_kind
    if kind == "free" or cost <= 0:
        return True
    if kind == "stamina":
        return hero.stamina >= cost
    if kind == "mana":
        return getattr(hero, "max_mana", 0) > 0 and hero.mana >= cost
    if kind == "rage":
        return hasattr(hero, "rage") and hero.rage >= cost
    if kind == "lucidity":
        return hasattr(hero, "lucidity") and hero.lucidity > cost
    if kind == "hp":
        return hero.hp > cost + 1
    if kind in _CLASS_RESOURCE_ATTR:
        attr = _CLASS_RESOURCE_ATTR[kind]
        return hasattr(hero, attr) and getattr(hero, attr) >= cost
    return False


def pay(hero: Any, card: Card, upgraded: bool, combat: "CombatSystem", relics: Sequence[str] = ()) -> None:
    cost = effective_cost(card, upgraded, relics)
    if card.cost_kind == "free" or cost <= 0:
        return
    if card.cost_kind == "stamina":
        hero.spend_stamina(cost)
    elif card.cost_kind == "mana":
        hero.mana = max(0, hero.mana - cost)
    elif card.cost_kind == "rage":
        hero.rage = max(0, hero.rage - cost)
    elif card.cost_kind == "lucidity":
        hero.lucidity = max(0.0, hero.lucidity - cost)
    elif card.cost_kind == "hp":
        combat.hurt_self(hero, cost)
    elif card.cost_kind in _CLASS_RESOURCE_ATTR:
        attr = _CLASS_RESOURCE_ATTR[card.cost_kind]
        setattr(hero, attr, max(type(getattr(hero, attr))(0), getattr(hero, attr) - cost))


def cost_label(card: Card, upgraded: bool, relics: Sequence[str] = ()) -> str:
    c = effective_cost(card, upgraded, relics)
    unit = {"stamina": "STA", "mana": "MP", "rage": "RAGE", "lucidity": "LUC", "hp": "HP",
            "spirit": "SPIRIT", "blood": "BLOOD", "heat": "HEAT"}.get(card.cost_kind, "")
    return "free" if card.cost_kind == "free" or c <= 0 else f"{c} {unit}"


# ----------------------------------------------------------------------------- effects
_DANGEROUS = ("CHARGE", "CURSE", "DEVASTATE", "RALLY")


def _consume(foe: Any, statuses: Sequence[Status]) -> int:
    n = 0
    for st in statuses:
        if st in foe.statuses:
            del foe.statuses[st]
            if st is Status.BURN:
                foe.burn_power = 0
            n += 1
    return n


def resolve(card: Card, upgraded: bool, hero: Any, target: Any, combat: "CombatSystem",
            battle: Optional[CardBattle] = None, relics: Sequence[str] = ()) -> list[str]:
    """Run a card's effects. Costs must already be paid. Returns short human-readable notes (also logged)."""
    notes: list[str] = []
    scale = card.up_scale if upgraded else 1.0
    foes = [target] if card.target == "enemy" and target is not None else (combat.enemies_alive() if card.target == "all" else [])

    def strike(foe: Any, mult: float, dtype: str) -> int:
        dt = DamageType[dtype]
        if dt is DamageType.FIRE and "ember_charm" in relics:
            mult *= 1.2
        if dt is DamageType.FROST and "rimed_whetstone" in relics:
            mult *= 1.2
        saved = combat._cur_dtype
        combat._cur_dtype = dt
        try:
            return combat.strike(hero, foe, mult)
        finally:
            combat._cur_dtype = saved

    for op in card.ops:
        kind = op["op"]
        if kind == "damage":
            for foe in list(foes):
                if not foe.alive:
                    continue
                mult = float(op["mult"]) * scale
                mult *= 1.0 + float(op.get("scale_restraints", 0.0)) * len(getattr(hero, "restraints", ()) or ())
                if "STRIKE" in card.tags and Status.MARK in foe.statuses:
                    mult *= STRIKE_BONUS + (0.25 if "hunters_monocle" in relics else 0.0)
                    del foe.statuses[Status.MARK]
                    notes.append(f"{foe.name}'s mark is cashed in!")
                strike(foe, mult, op.get("dtype", "PHYSICAL"))
        elif kind == "mark":
            for foe in foes:
                foe.add_status(Status.MARK, int(op["turns"]))
                notes.append(f"{foe.name} is Marked.")
        elif kind == "status":
            st = Status[op["status"]]
            for foe in foes:
                if not foe.alive:
                    continue
                foe.add_status(st, int(op["turns"]) + (1 if st is Status.BURN and "cinder_ledger" in relics else 0))
                if st is Status.BURN:
                    foe.burn_power = max(foe.burn_power, int(op.get("burn", 3)))
                notes.append(f"{foe.name} is {st.value}.")
        elif kind == "status_self":
            hero.add_status(Status[op["status"]], int(op["turns"]))
        elif kind == "status_party":
            for ally in combat.players_alive():
                ally.add_status(Status[op["status"]], int(op["turns"]) + (1 if op["status"] in ("WARDED", "GUARD") and "ironbound_psalter" in relics else 0))
        elif kind == "detonate":
            for foe in list(foes):
                n = _consume(foe, DETONATE_SET)
                mult = (float(op["base"]) + DETONATE_PER_STATUS * n) * scale
                notes.append(f"Detonation: {n} status(es) consumed." if n else "Nothing to detonate; only the base blow lands.")
                strike(foe, mult, op.get("dtype", "PHYSICAL"))
        elif kind == "silence":
            for foe in foes:
                if not foe.alive:
                    continue
                intent = getattr(foe, "intent", None)
                if intent is not None and intent.kind.name in _DANGEROUS:
                    combat.interrupt(foe)
                    notes.append(f"{foe.name}'s {intent.kind.name.lower()} is silenced!")
                else:
                    strike(foe, 0.4 * scale, "SHADOW")
                    foe.add_status(Status.SUPPRESSED, 1)
                    notes.append(f"{foe.name} has nothing to silence; it is Suppressed instead.")
        elif kind == "shift":
            for foe in foes:
                if foe.alive:
                    foe.intent = foe.choose_intent(combat.rng, combat.state.has_angel)
                    combat._refresh_intents(force=True)
                    notes.append(f"{foe.name}'s intent is thrown off.")
            hero.aggro = max(1.0, hero.aggro * 0.4)
            if battle is not None:
                battle.draw(1)
        elif kind == "ward":
            hero.add_status(Status.WARDED, int(op["turns"]) + (1 if "ironbound_psalter" in relics else 0))
        elif kind == "guard":
            hero.add_status(Status.GUARD, int(op["turns"]) + (1 if "ironbound_psalter" in relics else 0))
        elif kind == "heal":
            combat.heal(hero, int(float(op["n"]) * scale))
        elif kind == "gain":
            n = int(float(op["n"]) * scale)
            res = op["res"]
            if res == "stamina":
                hero.stamina = min(hero.max_stamina, hero.stamina + n)
            elif res == "mana":
                hero.mana = min(hero.max_mana, hero.mana + n)
            elif res == "rage" and hasattr(hero, "rage"):
                hero.rage = min(100, hero.rage + n)
            elif res == "lucidity" and hasattr(hero, "lucidity"):
                hero.lucidity = min(100.0, hero.lucidity + n)
            elif res == "spirit" and hasattr(hero, "gain_spirit"):
                hero.gain_spirit(n)
            elif res == "blood" and hasattr(hero, "gain_blood"):
                hero.gain_blood(n)
            elif res == "bastion" and hasattr(hero, "bastion"):
                hero.bastion = min(hero.BASTION_MAX, hero.bastion + n)
            elif res == "combo" and hasattr(hero, "combo"):
                hero.combo = min(getattr(hero, "max_combo", hero.combo + n), hero.combo + n)
        elif kind == "draw":
            if battle is not None:
                battle.draw(int(op["n"]))
        elif kind == "momentum":
            if hasattr(hero, "break_momentum"):
                hero.break_momentum = min(hero.MOMENTUM_MAX, hero.break_momentum + int(op["n"]))
                notes.append("The links wear thin: the next break attempt is easier.")
        elif kind == "summon":
            for _ in range(int(op["hits"])):
                alive = combat.enemies_alive()
                if not alive:
                    break
                strike(combat.rng.choice(alive), float(op["mult"]) * scale, op.get("dtype", "PHYSICAL"))
        else:  # pragma: no cover - guarded by validate_cards()
            raise ValueError(f"unknown card op {kind!r}")
    return notes


_VALID_OPS = {"damage", "mark", "status", "status_self", "status_party", "detonate", "silence", "shift", "ward", "guard",
              "heal", "gain", "draw", "momentum", "summon"}

# Which classes own the resource a card spends / gains (CARD-02). Classes not listed cannot use that resource at all.
COST_KIND_CLASSES: Final[dict[str, frozenset[str]]] = {
    "rage": frozenset({"WARRIOR"}), "lucidity": frozenset({"ANGEL"}), "mana": frozenset({"WITCH", "ANGEL"}),
    "spirit": frozenset({"KITSUNE"}), "blood": frozenset({"VAMPIRE"}), "heat": frozenset({"DRAGONKIN"}),
}
GAIN_RESOURCE_CLASSES: Final[dict[str, Optional[frozenset[str]]]] = {   # None = any class
    "stamina": None, "mana": frozenset({"WITCH", "ANGEL"}), "rage": frozenset({"WARRIOR"}), "lucidity": frozenset({"ANGEL"}),
    "spirit": frozenset({"KITSUNE"}), "blood": frozenset({"VAMPIRE"}), "bastion": frozenset({"TANK"}), "combo": frozenset({"ROGUE"}),
}
_ENEMY_OPS = frozenset({"damage", "mark", "status", "detonate", "silence", "shift"})
_ART_DIR = Path(__file__).resolve().parents[1] / "Assets" / "Art" / "cards"


def _tag_roles(card: Card) -> dict[str, bool]:
    """Does the card's op list actually perform the job each tag claims? (a tag that does nothing is a lie to Resonance)."""
    kinds = {o.get("op") for o in card.ops}
    protective = any(o.get("op") in ("ward", "guard") or (o.get("op") in ("status_self", "status_party") and o.get("status") in ("WARDED", "GUARD"))
                     for o in card.ops)
    provoke = any(o.get("op") == "status_self" and o.get("status") == "PROVOKE" for o in card.ops)
    return {"SETUP": bool(kinds & {"mark", "status"}), "STRIKE": "damage" in kinds, "DETONATE": "detonate" in kinds,
            "SILENCE": "silence" in kinds, "WARD": protective, "SHIFT": "shift" in kinds or provoke}


def _op_problems(c: Card, op: dict[str, Any]) -> list[str]:
    out: list[str] = []
    kind = op.get("op")

    def num(field: str, minimum: float, strict: bool = False) -> None:
        v = op.get(field)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or (v <= minimum if strict else v < minimum):
            out.append(f"{c.key}: op {kind} needs {field} {'>' if strict else '>='} {minimum} (got {v!r})")

    if kind not in _VALID_OPS:
        return [f"{c.key}: unknown op {kind}"]
    if kind == "damage":
        num("mult", 0, strict=True)
    elif kind in ("mark", "ward", "guard"):
        num("turns", 1)
    elif kind in ("status", "status_self", "status_party"):
        num("turns", 1)
        if op.get("status") not in Status.__members__:
            out.append(f"{c.key}: unknown status {op.get('status')}")
    elif kind == "detonate":
        num("base", 0)
    elif kind in ("heal", "draw", "momentum"):
        num("n", 1)
    elif kind == "gain":
        num("n", 1)
        res = op.get("res")
        if res not in GAIN_RESOURCE_CLASSES:
            out.append(f"{c.key}: unknown resource {res!r} in gain")
        else:
            owners = GAIN_RESOURCE_CLASSES[res]
            if owners is not None and c.class_key not in owners:
                out.append(f"{c.key}: gains {res} but class {c.class_key} has no such pool")
    elif kind == "summon":
        num("hits", 1)
        num("mult", 0, strict=True)
    if kind == "momentum" and c.class_key != "ANGEL":
        out.append(f"{c.key}: momentum belongs to the Fallen Angel's break system")
    if op.get("dtype") and op["dtype"] not in DamageType.__members__:
        out.append(f"{c.key}: unknown damage type {op['dtype']}")
    return out


def validate_cards() -> list[str]:
    """Data-integrity problems in CARDS/starter decks (empty list = fine). Run by tools/validate_content.py and tests."""
    problems: list[str] = []
    names: dict[str, str] = {}
    for key, c in CARDS.items():
        if key != c.key:
            problems.append(f"{key}: registry key does not match card key {c.key}")
        if not c.name.strip() or not c.text.strip():
            problems.append(f"{c.key}: empty name or text")
        if c.name in names:
            problems.append(f"{c.key}: display name {c.name!r} already used by {names[c.name]}")
        names.setdefault(c.name, c.key)
        if c.ctype not in CARD_TYPES:
            problems.append(f"{c.key}: unknown card type {c.ctype}")
        if c.target not in CARD_TARGETS:
            problems.append(f"{c.key}: unknown target {c.target}")
        if c.cost_kind not in COST_KINDS:
            problems.append(f"{c.key}: unknown cost kind {c.cost_kind}")
        if isinstance(c.cost, bool) or not isinstance(c.cost, int) or c.cost < 0:
            problems.append(f"{c.key}: cost must be an int >= 0 (got {c.cost!r})")
        if c.up_cost is not None and (not isinstance(c.up_cost, int) or c.up_cost < 0):
            problems.append(f"{c.key}: up_cost must be an int >= 0 (got {c.up_cost!r})")
        if c.up_scale <= 0:
            problems.append(f"{c.key}: up_scale must be > 0")
        if c.class_key is not None and c.class_key not in CLASS_KEYS:
            problems.append(f"{c.key}: unknown class {c.class_key}")
        owners = COST_KIND_CLASSES.get(c.cost_kind)
        if owners is not None and c.class_key not in owners:
            problems.append(f"{c.key}: costs {c.cost_kind} but class {c.class_key} has no such pool (card could never be played)")
        if not (_ART_DIR / f"{c.face}.png").is_file():
            problems.append(f"{c.key}: card face {c.face!r} has no art file")
        if not c.ops:
            problems.append(f"{c.key}: no ops")
        for op in c.ops:
            problems.extend(_op_problems(c, op))
        if c.target == "enemy" and not any(o.get("op") in ("damage", "mark", "status", "detonate", "silence", "shift") for o in c.ops):
            problems.append(f"{c.key}: targets an enemy but has no enemy effect")
        if c.target == "all" and not any(o.get("op") in ("damage", "status", "detonate", "summon") for o in c.ops):
            problems.append(f"{c.key}: targets all foes but has no area effect")
        if c.target == "self" and any(o.get("op") in ("damage", "mark", "status", "detonate", "silence") for o in c.ops):
            problems.append(f"{c.key}: self-targeted card has an enemy-only op that would do nothing")
        if not c.tags and c.key not in UNTAGGED_LEGACY:
            problems.append(f"{c.key}: card has no tags (only the frozen V3 legacy set may be untagged)")
        roles = _tag_roles(c)
        for t in c.tags:
            if not roles.get(t, False):
                problems.append(f"{c.key}: tag {t} but no op performs that role")
        if len(set(c.tags)) != len(c.tags):
            problems.append(f"{c.key}: duplicate tag")
    for key in UNTAGGED_LEGACY:
        if key in CARDS and CARDS[key].tags:
            problems.append(f"{key}: listed in UNTAGGED_LEGACY but now has tags; remove it from the set")
    for cls in CLASS_KEYS:
        n = len(class_cards(cls))
        if n < MIN_CLASS_CARDS:
            problems.append(f"{cls}: only {n} class cards (V4 floor is {MIN_CLASS_CARDS})")
    for cls, extra in _CLASS_STARTERS.items():
        for key in list(_CORE) + list(extra):
            card = CARDS.get(key)
            if card is None:
                problems.append(f"starter {cls}: unknown card {key}")
            elif card.class_key not in (None, cls):
                problems.append(f"starter {cls}: {key} belongs to {card.class_key}")
    return problems


def validate_relics() -> list[str]:
    """Relic registry problems: unique names, valid owner class, and a declared place where the effect is implemented."""
    problems: list[str] = []
    names: dict[str, str] = {}
    for key, r in RELICS.items():
        if key != r.key:
            problems.append(f"{key}: registry key does not match relic key {r.key}")
        if not r.name.strip() or not r.text.strip():
            problems.append(f"{r.key}: empty name or text")
        if r.name in names:
            problems.append(f"{r.key}: display name {r.name!r} already used by {names[r.name]}")
        names.setdefault(r.name, r.key)
        if r.class_key is not None and r.class_key not in CLASS_KEYS:
            problems.append(f"{r.key}: unknown class {r.class_key}")
        if not RELIC_HOOKS.get(r.key):
            problems.append(f"{r.key}: no entry in RELIC_HOOKS (a relic must name where its effect is implemented)")
    for key in RELIC_HOOKS:
        if key not in RELICS:
            problems.append(f"RELIC_HOOKS names unknown relic {key}")
    return problems


def content_counts() -> dict[str, Any]:
    """Counts for reports (tools/validate_content.py, TEST_REPORT)."""
    per_class = {cls: len(class_cards(cls)) for cls in CLASS_KEYS}
    tags = {t: sum(1 for c in CARDS.values() if t in c.tags) for t in TAGS}
    rarities = {r: sum(1 for c in CARDS.values() if c.rarity == r) for r in RARITIES}
    return {"cards": len(CARDS), "shared": len(shared_cards()), "class_cards": per_class, "relics": len(RELICS),
            "class_relics": sum(1 for r in RELICS.values() if r.class_key), "tags": tags, "rarities": rarities,
            "packs": {pack: sum(1 for p in CARD_PACKS.values() if p == pack) for pack in sorted(set(CARD_PACKS.values()))}}


# ----------------------------------------------------------------------------- drafting / deck editing
@dataclass(frozen=True)
class DraftOption:
    kind: str          # card / relic / upgrade / purge / transform
    key: str = ""      # card key or relic key (blank for upgrade/purge)
    label: str = ""
    text: str = ""


def class_cards(class_key: str) -> list[Card]:
    """Every card owned by one class (any rarity, in registration order)."""
    return [c for c in CARDS.values() if c.class_key == class_key.upper()]


def shared_cards() -> list[Card]:
    """Cards every class can draft."""
    return [c for c in CARDS.values() if c.class_key is None]


def cards_by_rarity(rarity: str) -> list[Card]:
    return [c for c in CARDS.values() if c.rarity == rarity]


def relic_pool(class_key: str, owned: Sequence[str] = ()) -> list[Relic]:
    """Relics a class may still be offered (shared plus its own), minus the ones already owned."""
    have = set(owned)
    return [r for r in RELICS.values() if r.key not in have and r.class_key in (None, class_key.upper())]


UnlockHook = Callable[[Card, Any], bool]


def is_unlocked(card: Card, profile: Any = None) -> bool:
    """The Mastery hook (roadmap S8). V4 Part 3 default: every card is open to everyone.

    ``card_pool`` / ``offer_draft`` / ``transform_card`` consult this function (or the ``unlocked=`` argument they are
    given) so locking a card later needs no change to the draft code."""
    return True


def card_pool(class_key: str, profile: Any = None, unlocked: Optional[UnlockHook] = None) -> list[Card]:
    check = unlocked if unlocked is not None else is_unlocked
    return [c for c in CARDS.values()
            if c.class_key in (None, class_key.upper()) and c.rarity != "signature" and check(c, profile)]


def draft_weight(card: Card, stage: int, deck: Sequence[str]) -> float:
    """Draft weight of one card: rarity weight, richer with depth, class cards favoured, copies already owned discouraged."""
    w = RARITY_WEIGHT[card.rarity] * (1.0 + 0.15 * min(stage, 12) * (card.rarity != "common"))
    w *= 1.5 if card.class_key else 1.0                  # class cards are the point of a class deck
    w *= 0.5 if sum(1 for r in deck if r.rstrip("+") == card.key) >= 3 else 1.0
    return w


def offer_draft(rng: random.Random, class_key: str, stage: int, deck: Sequence[str], relics: Sequence[str],
                profile: Any = None, unlocked: Optional[UnlockHook] = None) -> list[DraftOption]:
    """Three *different* options: weighted cards with a chance of a relic / forge / purge. Seed-reproducible.

    ``profile`` / ``unlocked`` feed the Mastery hook (see ``is_unlocked``); the defaults leave every card open."""
    pool = card_pool(class_key, profile, unlocked)
    opts: list[DraftOption] = []
    for _ in range(5):                                       # bounded retries; the final attempt is always returned
        weights = [draft_weight(c, stage, deck) for c in pool]
        opts = []
        seen: set[tuple[str, str]] = set()
        avail_relics = relic_pool(class_key, relics)
        attempts = 0
        while len(opts) < 3 and attempts < 60:
            attempts += 1
            roll = rng.random()
            if roll < 0.18 and avail_relics:
                r = rng.choice(avail_relics)
                o = DraftOption("relic", r.key, r.name, r.text)
            elif roll < 0.26 and any(not x.endswith("+") for x in deck):
                o = DraftOption("upgrade", "", "Forge", "Upgrade a card in your deck.")
            elif roll < 0.32 and len(deck) > MIN_DECK:
                o = DraftOption("purge", "", "Thin the Deck", "Remove a card from your deck.")
            elif roll < 0.38:
                o = DraftOption("transform", "", "Transmute", "Turn a card in your deck into a different one.")
            else:
                if not pool:                                  # every card locked: offer only the non-card options
                    continue
                c = rng.choices(pool, weights=weights, k=1)[0]
                o = DraftOption("card", c.key, c.name, c.text)
            ident = (o.kind, o.key)
            if ident in seen:
                continue
            seen.add(ident)
            opts.append(o)
        if len(opts) == 3:
            return opts
    return opts


def apply_draft(option: DraftOption, deck: list[str], relics: list[str], rng: random.Random) -> str:
    """Apply an option that needs no further choice (card / relic). Returns a log line."""
    if option.kind == "card":
        if len(deck) >= MAX_DECK:
            return "The deck is full; the card crumbles."
        deck.append(option.key)
        return f"{CARDS[option.key].name} joins the deck."
    if option.kind == "relic":
        if option.key not in relics:
            relics.append(option.key)
        return f"{RELICS[option.key].name} acquired."
    return ""


def upgrade_card(deck: list[str], index: int) -> str:
    ref = deck[index]
    if ref.endswith("+"):
        return "Already upgraded."
    deck[index] = ref + "+"
    return f"{CARDS[ref].name} upgraded."


def thin_card(deck: list[str], index: int) -> str:
    if len(deck) <= MIN_DECK:
        return "The deck is already as thin as it can safely get."
    ref = deck.pop(index)
    return f"{parse_ref(ref)[0].name} removed from the deck."


def transform_card(deck: list[str], index: int, class_key: str, rng: random.Random,
                   profile: Any = None, unlocked: Optional[UnlockHook] = None) -> str:
    """Replace a card with a random different card of the same class pool (keeps upgrade state)."""
    old, up = parse_ref(deck[index])
    choices = [c for c in card_pool(class_key, profile, unlocked) if c.key != old.key]
    if not choices:
        return f"{old.name} has nothing to transform into."
    new = rng.choice(choices)
    deck[index] = make_ref(new.key, up)
    return f"{old.name} transforms into {new.name}."
