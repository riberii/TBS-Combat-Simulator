"""Choir Resonance core (V4 S3): Echoes, Counterpoints, the meter and Canticle availability. PURE LOGIC.

No pygame, no entity imports, no randomness: everything here is plain data keyed by entity uid, so it is
deterministic, serialisable and testable without a window. ``systems/resonance_effects.py`` turns the results into
combat effects through the existing damage/status APIs; this module only decides *what happened*.

Rules (V4_DESIGN_PROPOSAL.md section 5B, with the choices that proposal left open written down here):

* Every ability and card has tags (core/ability_tags.py, Card.tags). An action is described to Resonance as
  ``on_action(actor_uid, target_site, tags, round_no)``.
* ECHO. Primer tags leave an Echo: SETUP and SILENCE on the foe that was targeted, WARD and SHIFT on the party
  (``PARTY_SITE``). Payoff tags (STRIKE, DETONATE) trigger Counterpoints but never leave Echoes of their own, otherwise
  every strike would crowd the three slots. At most ``MAX_ECHOES_PER_SITE`` Echoes per site: a new one evicts the
  oldest. Repeating the same (tag, hero) on a site refreshes that Echo instead of stacking it.
* An Echo lives ``ECHO_LIFETIME_ROUNDS`` rounds: created in round r it is gone when round r+2 begins.
* COUNTERPOINT. When a DIFFERENT hero acts with a complementary tag on a site that holds an Echo, the oldest eligible
  Echo is consumed and the pairing fires. A hero never pairs with their own Echo. Each action tag fires at most once
  and each Echo is consumed at most once. Existing Echoes are checked BEFORE the action leaves its own, so an action
  cannot pair with itself.
* METER. Each Counterpoint adds ``METER_PER_COUNTERPOINT`` (0..``METER_MAX``). At the maximum a Canticle may be cast.
* Resonance is OFF unless ``enabled`` is set (default: ``core.config.RESONANCE_DEFAULT_ENABLED``, False until S4).
  A disabled state does nothing and stores nothing, so V3 behaviour and the V3 balance baseline are untouched.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Final, Iterable, Mapping, Optional

from core.ability_tags import ABILITY_TAGS, TAG_VOCABULARY

PARTY_SITE: Final[int] = 0                       # the "site" friendly tags (WARD / SHIFT) attach to; foes use their uid
MAX_ECHOES_PER_SITE: Final[int] = 3
ECHO_LIFETIME_ROUNDS: Final[int] = 2
METER_MAX: Final[int] = 100
METER_PER_COUNTERPOINT: Final[int] = 25          # first-pass number: four Counterpoints fill the meter (tuned in a later session)

FRIENDLY_TAGS: Final[frozenset[str]] = frozenset({"WARD", "SHIFT"})            # attach to PARTY_SITE
HOSTILE_TAGS: Final[frozenset[str]] = frozenset({"SETUP", "SILENCE", "STRIKE", "DETONATE"})   # attach to the targeted foe
ECHO_TAGS: Final[frozenset[str]] = frozenset({"SETUP", "SILENCE", "WARD", "SHIFT"})           # tags that LEAVE an Echo

# Counterpoint kinds
RESONANT_RUPTURE: Final[str] = "RESONANT_RUPTURE"
SANCTUARY_VEIL: Final[str] = "SANCTUARY_VEIL"
HARMONIC_BLAST: Final[str] = "HARMONIC_BLAST"
STAGGERING_CADENCE: Final[str] = "STAGGERING_CADENCE"

# (echo tag already on the site, tag of the action that arrives) -> Counterpoint kind
PAIRINGS: Final[Mapping[tuple[str, str], str]] = {
    ("SETUP", "STRIKE"): RESONANT_RUPTURE,
    ("WARD", "SHIFT"): SANCTUARY_VEIL,
    ("SHIFT", "WARD"): SANCTUARY_VEIL,
    ("SETUP", "DETONATE"): HARMONIC_BLAST,
    ("SILENCE", "STRIKE"): STAGGERING_CADENCE,
}
COUNTERPOINT_NAMES: Final[Mapping[str, str]] = {
    RESONANT_RUPTURE: "Resonant Rupture", SANCTUARY_VEIL: "Sanctuary Veil",
    HARMONIC_BLAST: "Harmonic Blast", STAGGERING_CADENCE: "Staggering Cadence",
}

# Canticles (fixed first-pass numbers; the effects live in systems/resonance_effects.py)
CANTICLE_RUIN: Final[str] = "RUIN"
CANTICLE_REFUGE: Final[str] = "REFUGE"
CANTICLE_UNBINDING: Final[str] = "UNBINDING"
CANTICLES: Final[tuple[str, ...]] = (CANTICLE_RUIN, CANTICLE_REFUGE, CANTICLE_UNBINDING)
CANTICLE_NAMES: Final[Mapping[str, str]] = {
    CANTICLE_RUIN: "Canticle of Ruin", CANTICLE_REFUGE: "Canticle of Refuge", CANTICLE_UNBINDING: "Canticle of Unbinding",
}
CANTICLE_TEXT: Final[Mapping[str, str]] = {
    CANTICLE_RUIN: "Every foe takes 2.5x the strongest living hero's attack as unmitigated damage.",
    CANTICLE_REFUGE: "Every living hero gains a 25-point barrier (Witch) and Warded for 2 turns, and is cleansed of harmful statuses.",
    CANTICLE_UNBINDING: "Every Fallen Angel's restraints are broken and every foe loses its Guard/Empowered/Warded/Provoke statuses.",
}
# Which tags push a party toward which Canticle (used by choose_canticle; ties go Ruin > Refuge > Unbinding)
_CANTICLE_TAGS: Final[Mapping[str, frozenset[str]]] = {
    CANTICLE_RUIN: frozenset({"STRIKE", "DETONATE"}),
    CANTICLE_REFUGE: frozenset({"WARD", "SHIFT"}),
    CANTICLE_UNBINDING: frozenset({"SILENCE", "SETUP"}),
}

_VOCAB: Final[frozenset[str]] = frozenset(TAG_VOCABULARY)


def choose_canticle(class_names: Iterable[str]) -> str:
    """The Canticle a party's tag mix points to (the run-start default; the player may override with ``select``)."""
    score = {c: 0 for c in CANTICLES}
    for cls in class_names:
        for tags in ABILITY_TAGS.get(str(cls).upper(), {}).values():
            for t in tags:
                for canticle, wanted in _CANTICLE_TAGS.items():
                    if t in wanted:
                        score[canticle] += 1
    return max(CANTICLES, key=lambda c: (score[c], -CANTICLES.index(c)))


@dataclass(frozen=True)
class Echo:
    tag: str
    source_uid: int            # the hero who left it
    site: int                  # foe uid, or PARTY_SITE
    created_round: int

    def expires_round(self) -> int:
        return self.created_round + ECHO_LIFETIME_ROUNDS


@dataclass(frozen=True)
class Counterpoint:
    kind: str
    actor_uid: int             # the hero who completed it
    source_uid: int            # the hero whose Echo was consumed
    site: int
    echo_tag: str
    action_tag: str
    round_no: int
    meter_gain: int = METER_PER_COUNTERPOINT

    @property
    def name(self) -> str:
        return COUNTERPOINT_NAMES[self.kind]


@dataclass(frozen=True)
class EchoChange:
    """One change to the Echo list, for the combat layer to announce: action is add / refresh / evict / consume / expire / drop."""
    action: str
    echo: Echo


@dataclass
class ResonanceState:
    enabled: bool = False
    echoes: list[Echo] = field(default_factory=list)
    meter: int = 0
    canticle: str = ""                 # manual choice; "" = use choose_canticle(party) (the run-start default)
    counterpoints_total: int = 0
    canticles_cast: int = 0
    _changes: list[EchoChange] = field(default_factory=list, repr=False, compare=False)

    # ----------------------------------------------------------------------------- queries
    def echoes_at(self, site: int) -> list[Echo]:
        return [e for e in self.echoes if e.site == site]

    def is_idle(self) -> bool:
        """Nothing worth saving beyond the on/off flag (no Echoes, no meter, no history, no manual Canticle)."""
        return not self.echoes and self.meter == 0 and self.counterpoints_total == 0 and self.canticles_cast == 0 and not self.canticle

    def canticle_available(self) -> bool:
        return self.enabled and self.meter >= METER_MAX

    def effective_canticle(self, class_names: Iterable[str]) -> str:
        return self.canticle if self.canticle in CANTICLES else choose_canticle(class_names)

    def drain_changes(self) -> list[EchoChange]:
        out, self._changes = self._changes, []
        return out

    # ----------------------------------------------------------------------------- the core rule
    def on_action(self, actor_uid: int, target_site: int, tags: Iterable[str], round_no: int) -> list[Counterpoint]:
        """Register one action. ``target_site`` is the foe's uid (``PARTY_SITE`` when the action is not aimed at a foe).

        Returns the Counterpoints it completed, in the order they fired. A disabled state returns ``[]`` and changes nothing."""
        if not self.enabled:
            return []
        action_tags = [t for t in dict.fromkeys(tags) if t in _VOCAB]          # de-duplicated, vocabulary only, order kept
        fired: list[Counterpoint] = []
        consumed: set[int] = set()
        for tag in action_tags:
            site = PARTY_SITE if tag in FRIENDLY_TAGS else target_site
            if site == PARTY_SITE and tag in HOSTILE_TAGS:
                continue                                                        # a hostile tag needs a foe to land on
            for i, echo in enumerate(self.echoes):                              # oldest first
                if i in consumed or echo.site != site or echo.source_uid == actor_uid:
                    continue
                kind = PAIRINGS.get((echo.tag, tag))
                if kind is None:
                    continue
                consumed.add(i)
                fired.append(Counterpoint(kind, actor_uid, echo.source_uid, site, echo.tag, tag, round_no))
                break
        if consumed:
            for i in sorted(consumed):
                self._changes.append(EchoChange("consume", self.echoes[i]))
            self.echoes = [e for i, e in enumerate(self.echoes) if i not in consumed]
        for cp in fired:
            self.meter = min(METER_MAX, self.meter + cp.meter_gain)
            self.counterpoints_total += 1
        for tag in action_tags:                                                 # now leave this action's own Echoes
            if tag not in ECHO_TAGS:
                continue
            site = PARTY_SITE if tag in FRIENDLY_TAGS else target_site
            if site == PARTY_SITE and tag in HOSTILE_TAGS:
                continue
            self._add_echo(Echo(tag, actor_uid, site, round_no))
        return fired

    def _add_echo(self, echo: Echo) -> None:
        for i, old in enumerate(self.echoes):
            if (old.tag, old.source_uid, old.site) == (echo.tag, echo.source_uid, echo.site):
                del self.echoes[i]
                self.echoes.append(echo)
                self._changes.append(EchoChange("refresh", echo))
                return
        here = [i for i, e in enumerate(self.echoes) if e.site == echo.site]
        if len(here) >= MAX_ECHOES_PER_SITE:                                    # evict the oldest on this site
            oldest = min(here, key=lambda i: (self.echoes[i].created_round, i))
            self._changes.append(EchoChange("evict", self.echoes[oldest]))
            del self.echoes[oldest]
        self.echoes.append(echo)
        self._changes.append(EchoChange("add", echo))

    # ----------------------------------------------------------------------------- upkeep
    def tick(self, round_no: int) -> list[Echo]:
        """Start of a round: drop Echoes that have lived their ``ECHO_LIFETIME_ROUNDS``. Returns what expired."""
        if not self.enabled:
            return []
        gone = [e for e in self.echoes if round_no >= e.expires_round()]
        if gone:
            self.echoes = [e for e in self.echoes if round_no < e.expires_round()]
            self._changes.extend(EchoChange("expire", e) for e in gone)
        return gone

    def prune(self, living_foe_uids: Iterable[int]) -> list[Echo]:
        """Drop Echoes sitting on foes that are no longer alive (the party site is never pruned)."""
        if not self.enabled:
            return []
        alive = set(living_foe_uids)
        gone = [e for e in self.echoes if e.site != PARTY_SITE and e.site not in alive]
        if gone:
            self.echoes = [e for e in self.echoes if e.site == PARTY_SITE or e.site in alive]
            self._changes.extend(EchoChange("drop", e) for e in gone)
        return gone

    def reset_encounter(self) -> list[Echo]:
        """A new fight starts: Echoes never carry over (foe uids change); the meter and counters do."""
        gone, self.echoes = self.echoes, []
        self._changes.clear()
        return gone

    # ----------------------------------------------------------------------------- Canticle
    def spend_canticle(self, class_names: Iterable[str]) -> Optional[str]:
        """Empty the meter and return the Canticle to cast, or ``None`` when it is not available."""
        if not self.canticle_available():
            return None
        key = self.effective_canticle(class_names)
        self.meter = 0
        self.canticles_cast += 1
        return key

    def select(self, canticle: str) -> None:
        if canticle != "" and canticle not in CANTICLES:
            raise ValueError(f"unknown Canticle {canticle!r}")
        self.canticle = canticle

    # ----------------------------------------------------------------------------- persistence
    def to_dict(self, include_echoes: bool = True) -> dict[str, Any]:
        """``include_echoes=False`` is what a run save uses: Echoes belong to one fight and name process-local uids."""
        return {
            "enabled": bool(self.enabled),
            "meter": int(self.meter),
            "canticle": self.canticle,
            "counterpoints": int(self.counterpoints_total),
            "canticles_cast": int(self.canticles_cast),
            "echoes": [{"tag": e.tag, "source": e.source_uid, "site": e.site, "round": e.created_round}
                       for e in (self.echoes if include_echoes else [])],
        }

    @classmethod
    def from_dict(cls, data: Any) -> "ResonanceState":
        """Strict loader: raises ``ValueError`` (never a partial state) for anything malformed."""
        if not isinstance(data, dict):
            raise ValueError("resonance block must be an object")

        def integer(key: str, low: int, high: int, default: Optional[int] = None) -> int:
            value = data.get(key, default)
            if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
                raise ValueError(f"resonance.{key} must be an integer {low}..{high} (got {value!r})")
            return value

        enabled = data.get("enabled", False)
        if not isinstance(enabled, bool):
            raise ValueError("resonance.enabled must be a boolean")
        canticle = data.get("canticle", "")
        if not isinstance(canticle, str) or (canticle != "" and canticle not in CANTICLES):
            raise ValueError(f"resonance.canticle must be '' or one of {CANTICLES}")
        raw = data.get("echoes", [])
        if not isinstance(raw, list) or len(raw) > 64:
            raise ValueError("resonance.echoes must be a list of at most 64 entries")
        echoes: list[Echo] = []
        for i, item in enumerate(raw):
            if not isinstance(item, dict):
                raise ValueError(f"resonance.echoes[{i}] must be an object")
            tag = item.get("tag")
            if tag not in ECHO_TAGS:
                raise ValueError(f"resonance.echoes[{i}].tag {tag!r} cannot be an Echo")
            fields = []
            for key, low, high in (("source", 1, 10**9), ("site", 0, 10**9), ("round", 0, 10**6)):
                v = item.get(key)
                if isinstance(v, bool) or not isinstance(v, int) or not low <= v <= high:
                    raise ValueError(f"resonance.echoes[{i}].{key} invalid ({v!r})")
                fields.append(v)
            echo = Echo(tag, fields[0], fields[1], fields[2])
            if (echo.site == PARTY_SITE) != (tag in FRIENDLY_TAGS):
                raise ValueError(f"resonance.echoes[{i}]: {tag} is on the wrong kind of site")
            echoes.append(echo)
        per_site: dict[int, int] = {}
        for e in echoes:
            per_site[e.site] = per_site.get(e.site, 0) + 1
        if any(n > MAX_ECHOES_PER_SITE for n in per_site.values()):
            raise ValueError(f"resonance.echoes: more than {MAX_ECHOES_PER_SITE} on one site")
        return cls(enabled=enabled, echoes=echoes, meter=integer("meter", 0, METER_MAX, 0), canticle=canticle,
                   counterpoints_total=integer("counterpoints", 0, 10**9, 0), canticles_cast=integer("canticles_cast", 0, 10**9, 0))
