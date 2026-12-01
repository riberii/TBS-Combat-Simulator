"""Fallen Angel devices: the Disruptor Core and the Halo-Tails (pure rules, no pygame, no RNG).

Both are *challenges*, not decoration, and both belong to a single fight (never saved).

DISRUPTOR CORE - a Choir-forged arcane governor seated under her ribs.  It is a machine, not a wound: it drinks her
power and bleeds it back as noise.  ``charge`` runs 0..100.
  * Gains: +8 each of her turns, +2 per curse restraint worn, +1 per 8 tail mass; Halo Detonation +25; any shock +15;
    a failed tail pull +10.  Breaking a restraint vents -10.
  * Stages: DORMANT <40 | HUMMING 40-69 (no mana regen) | SEIZING 70-99 (every action costs +3 STA) |
    DISCHARGE at 100: -12 HP (never lethal), -15 LUC, mana to 0, -10 STA, charge falls back to 30.
  * The party's tools (Command menu): **Vent Core** (6 MP, free, once per turn, -35 charge) and **Throttle** (toggle:
    charge gain is halved, but she recovers 3 less STA per turn).

HALO-TAILS - angelic tails that sprout from her back and double in mass every turn she has not pulled them.
  * Mass 1..32.  Doubles at the start of each of her turns unless a Pull succeeded since the last one.
  * Weight: every action costs +mass//4 STA, and her STA recovery drops by the same amount.
  * Mass >= 16: Aerial Dash is too heavy.  Mass 32 (PINNED): only Pull Tails and Break Restraint remain.
  * **Pull Tails** (6 STA, timing challenge; heavier tails = narrower window).  Success halves the mass and counts as
    pulled for the turn (leaving them at mass 2 or less buys one more turn without growth).  Failure doubles the mass at once, costs 5 LUC and feeds the Core.
Nothing here can kill her: every HP cost goes through ``hurt_self`` which never lethal-strikes.
"""
from __future__ import annotations

from typing import Final

# ---- Core ------------------------------------------------------------------------------------------------
CORE_MAX: Final[int] = 100
CORE_PER_TURN: Final[int] = 8
CORE_PER_RESTRAINT: Final[int] = 2
CORE_PER_TAIL_DIV: Final[int] = 8
CORE_HALO: Final[int] = 25
CORE_SHOCK: Final[int] = 15
CORE_PULL_FAIL: Final[int] = 10
CORE_BREAK_OK: Final[int] = -10
CORE_HUM: Final[int] = 40
CORE_SEIZE: Final[int] = 70
CORE_SEIZE_STA: Final[int] = 3
CORE_DISCHARGE_HP: Final[int] = 12
CORE_DISCHARGE_LUC: Final[float] = 15.0
CORE_DISCHARGE_STA: Final[int] = 10
CORE_AFTER: Final[int] = 30
CORE_VENT: Final[int] = 35
VENT_MP: Final[int] = 6
THROTTLE_REGEN: Final[int] = -3

# ---- Tails -----------------------------------------------------------------------------------------------
TAIL_START: Final[int] = 1
TAIL_MAX: Final[int] = 32
TAIL_DRAG_DIV: Final[int] = 4
TAIL_DASH_LOCK: Final[int] = 16
PULL_STA: Final[int] = 6
PULL_FAIL_LUC: Final[float] = 5.0
SLACK_MASS: Final[int] = 2


def core_stage(charge: int) -> str:
    if charge >= CORE_SEIZE:
        return "SEIZING"
    if charge >= CORE_HUM:
        return "HUMMING"
    return "DORMANT"


def grow_tails(mass: int) -> int:
    return min(TAIL_MAX, max(TAIL_START, int(mass)) * 2)


def halve_tails(mass: int) -> int:
    return max(TAIL_START, int(mass) // 2)


def tail_drag(mass: int) -> int:
    """Extra STA every action costs (and STA recovery lost per turn)."""
    return max(0, int(mass)) // TAIL_DRAG_DIV


def pull_tier(mass: int) -> int:
    """Timing-challenge tier for a pull: heavier tails, narrower window."""
    return 1 + max(0, int(mass)) // TAIL_DRAG_DIV


def tail_label(mass: int) -> str:
    if mass >= TAIL_MAX:
        return "PINNED"
    if mass >= TAIL_DASH_LOCK:
        return "CRUSHING"
    if mass >= 8:
        return "HEAVY"
    if mass >= 4:
        return "WEIGHTED"
    return "LIGHT"


class DeviceState:
    """Per-fight state of both devices. Mutation helpers only; the Angel and CombatSystem decide when to call them."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.charge = 0
        self.throttled = False
        self.vented = False            # one Vent per turn
        self.tail_mass = TAIL_START
        self.pulled = False            # a Pull succeeded since her last turn started
        self.slack = 0                 # extra turns without growth after a pull that left the tails light (mass <= 2)
        self.turns = 0                 # her turns begun this fight (tails never grow on the first)

    def new_turn(self) -> None:
        self.vented = False

    @property
    def stage(self) -> str:
        return core_stage(self.charge)

    @property
    def pinned(self) -> bool:
        return self.tail_mass >= TAIL_MAX

    @property
    def drag(self) -> int:
        return tail_drag(self.tail_mass) + (CORE_SEIZE_STA if self.charge >= CORE_SEIZE else 0)

    def turn_gain(self, restraints: int) -> int:
        gain = CORE_PER_TURN + CORE_PER_RESTRAINT * max(0, restraints) + self.tail_mass // CORE_PER_TAIL_DIV
        return gain // 2 if self.throttled else gain

    def view(self) -> dict:
        """Plain dict for the renderer."""
        return {"charge": self.charge, "stage": self.stage, "throttled": self.throttled,
                "tail_mass": self.tail_mass, "tail_label": tail_label(self.tail_mass),
                "pulled": self.pulled, "pinned": self.pinned, "drag": self.drag}
