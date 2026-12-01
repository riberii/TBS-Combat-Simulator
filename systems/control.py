"""Angel control rules: the 3x3 trap grid, player-applied bindings and shock numbers (pure data, no pygame).

The Fallen Angel is the one hero the party has to *keep under control*. Three tools, all opened from the combat
menu's ``Command`` entry and all turn-free except Stand Down:

* **Grid** - a 3x3 board under her feet with coordinates ``A1``..``C3`` (column letter, row number).  She stands on
  one cell.  The party may lay up to ``MAX_TRAPS`` shock glyphs on empty cells.  Walking or lunging onto a glyph
  fires it (it is spent) and shocks her.  Aerial Dash lunges her to the front row (row 1) of the foe's column, so a
  careless Dash into a trapped cell is punished.  No RNG anywhere: positions and shocks are pure functions of input.
* **Bindings** - restraints the party chooses to put on her (cuffs, chain, cords, magic bind, wing bar, collar).
  Each one removes some of her power and calms her mind (+``CALM_PER_BINDING`` lucidity at the start of her turn,
  capped).  The Obedience Collar also shocks her when she defies an order and stops bloodlust frenzies.
* **Stand Down** - an order that spends her turn doing nothing harmful: she recovers and is never shocked.

Nothing here is saved: like Echoes, the grid and the bindings belong to one fight and start empty in the next.
"""
from __future__ import annotations

from enum import Enum
from typing import Final, Iterator, Optional

Cell = tuple[int, int]            # (column 0..2, row 0..2)

SIZE: Final[int] = 3
COLUMNS: Final[str] = "ABC"
MAX_TRAPS: Final[int] = 3
TRAP_MP: Final[int] = 8
SHOCK_HP: Final[int] = 8
SHOCK_LUC: Final[float] = 8.0
CALM_PER_BINDING: Final[float] = 3.0
CALM_CAP: Final[float] = 9.0
CORDS_BREAK_EXTRA_STA: Final[int] = 10
STAND_DOWN_STA: Final[int] = 15
STAND_DOWN_LUC: Final[float] = 10.0
HEEL_LUC: Final[float] = 15.0     # lucidity a collared Angel is dragged back to instead of a bloodlust frenzy
CENTER: Final[Cell] = (1, 1)
SPOTLIGHT_AGGRO: Final[float] = 3.0   # foes weigh a spotlit Angel this many times heavier when picking a target

# Choir's Hold: a lone Angel opens every fight seized by the Choir.  For round 1 only she wears Cuffs, Chain, Wing Bar
# and the Collar for free, cannot attack at all, and cannot be reduced below 1 HP.  Round 2 lifts the lock (the
# bindings stay until she breaks them).  Pure rule, no RNG.  ``state.opening_hold`` (default True) switches it off.
HOLD_ROUNDS: Final[int] = 1
HOLD_HP_FLOOR: Final[int] = 1
HOLD_KEYS: Final[frozenset[str]] = frozenset({"slash", "dash", "halo"})       # attacks locked while held
HOLD_BINDS: Final[tuple[str, ...]] = ("CUFFS", "CHAIN", "WING_BAR", "COLLAR")

# Orders the collar punishes (abilities that work against the party's control of her).
DEFIANT_KEYS: Final[frozenset[str]] = frozenset({"break", "writhe", "pierce"})


class Binding(Enum):
    """A player-applied restraint: (label, MP to apply, what it does, which curse restraint it also sets or '')."""

    CUFFS = ("Cuffs", 6, "Cuffed: attacks need a typing QTE.", "MANACLES")
    CHAIN = ("Chain", 6, "Chained: -4 STA regen, no Aerial Dash.", "ANCHOR")
    CORDS = ("Cords", 6, "Tied: no Aerial Dash, Break costs +10 STA.", "")
    MAGIC_BIND = ("Magic Bind", 10, "Sealed: no Halo Detonation.", "")
    WING_BAR = ("Wing Bar", 8, "Wings barred: no Dash, no wing bleed.", "")
    COLLAR = ("Obedience Collar", 12,
              "Shocks defiance (-8 HP, -8 LUC). No frenzy.", "")
    SPOTLIGHT = ("Spotlight Bind", 8,
                 "Pinned in the Choir's light: foes focus her, no cover.", "")

    def __init__(self, label: str, mp: int, desc: str, restraint: str) -> None:
        self.label = label
        self.mp = mp
        self.desc = desc
        self.restraint = restraint          # name of the entities.player.Restraint it also applies


def cell_label(cell: Cell) -> str:
    return f"{COLUMNS[cell[0]]}{cell[1] + 1}"


def parse_cell(text: str) -> Optional[Cell]:
    """'B2' -> (1, 1); anything invalid -> None."""
    text = str(text).strip().upper()
    if len(text) != 2 or text[0] not in COLUMNS or text[1] not in "123":
        return None
    return COLUMNS.index(text[0]), int(text[1]) - 1


def in_bounds(cell: Cell) -> bool:
    return 0 <= cell[0] < SIZE and 0 <= cell[1] < SIZE


def all_cells() -> Iterator[Cell]:
    for row in range(SIZE):
        for col in range(SIZE):
            yield (col, row)


def lunge_cell(foe_index: int) -> Cell:
    """Where an Aerial Dash against the ``foe_index``-th living foe lands her: front row of that foe's column."""
    return (max(0, int(foe_index)) % SIZE, 0)


class ControlGrid:
    """Her position and the shock glyphs laid on the board. Pure state, deterministic."""

    def __init__(self) -> None:
        self.pos: Cell = CENTER
        self.traps: set[Cell] = set()
        self.moved: bool = False        # one free step per turn

    def reset(self) -> None:
        self.pos, self.traps, self.moved = CENTER, set(), False

    def new_turn(self) -> None:
        self.moved = False

    # ---- queries -------------------------------------------------------------------------------
    def neighbours(self, cell: Optional[Cell] = None) -> list[Cell]:
        cx, cy = cell if cell is not None else self.pos
        return [c for c in ((cx, cy - 1), (cx - 1, cy), (cx + 1, cy), (cx, cy + 1)) if in_bounds(c)]

    def can_step(self, cell: Cell) -> bool:
        return not self.moved and cell in self.neighbours()

    def can_set_trap(self, cell: Cell) -> bool:
        return in_bounds(cell) and cell != self.pos and cell not in self.traps and len(self.traps) < MAX_TRAPS

    # ---- actions: each returns True when a glyph fired --------------------------------------------
    def step(self, cell: Cell) -> bool:
        if not self.can_step(cell):
            return False
        self.moved = True
        return self._arrive(cell)

    def lunge(self, cell: Cell) -> bool:
        """Forced relocation (Aerial Dash): not limited by the once-per-turn step."""
        if not in_bounds(cell):
            return False
        return self._arrive(cell)

    def set_trap(self, cell: Cell) -> bool:
        if not self.can_set_trap(cell):
            return False
        self.traps.add(cell)
        return True

    def _arrive(self, cell: Cell) -> bool:
        self.pos = cell
        if cell in self.traps:
            self.traps.discard(cell)
            return True
        return False

    # ---- view ------------------------------------------------------------------------------------
    def view(self) -> dict:
        """Everything the renderer needs; a plain dict so the UI never touches the rules."""
        return {"pos": self.pos, "traps": sorted(self.traps), "moved": self.moved,
                "max_traps": MAX_TRAPS, "label": cell_label(self.pos)}


def calm_bonus(binding_count: int) -> float:
    """Lucidity regained at the start of her turn for ``binding_count`` bindings worn."""
    return min(CALM_CAP, CALM_PER_BINDING * max(0, int(binding_count)))
