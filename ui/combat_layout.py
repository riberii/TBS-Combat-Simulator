"""Pure geometry for the combat screen (no pygame import: testable without a display).

One place names every fixed zone of the 1280x720 combat layout so the renderer, the preview tool and the tests all
agree, and so a test can prove that no two zones overlap. The renderer only *reads* these numbers.
"""
from __future__ import annotations

from typing import Final, NamedTuple, Sequence

W: Final[int] = 1280
H: Final[int] = 720


class Box(NamedTuple):
    x: int
    y: int
    w: int
    h: int

    @property
    def right(self) -> int:
        return self.x + self.w

    @property
    def bottom(self) -> int:
        return self.y + self.h

    def overlaps(self, other: "Box") -> bool:
        return not (self.right <= other.x or other.right <= self.x or self.bottom <= other.y or other.bottom <= self.y)

    def contains_point(self, px: float, py: float) -> bool:
        return self.x <= px < self.right and self.y <= py < self.bottom


# --- fixed zones --------------------------------------------------------------------------------------
TOP_BAR: Final[Box] = Box(12, 8, 1256, 36)
SIDEBAR_X: Final[int] = 12
SIDEBAR_Y: Final[int] = 52
SIDEBAR_W: Final[int] = 204
SIDEBAR_MAX_H: Final[int] = 480          # hard ceiling: the sidebar can never reach the pile counters
PILES: Final[Box] = Box(12, 548, 104, 60)
HAND_TRAY: Final[Box] = Box(124, 404, 666, 205)   # card strip; the peeking row is clipped at y = 609
PARTY_Y: Final[int] = 612
PARTY_W: Final[int] = 250
PARTY_H: Final[int] = 98
PARTY_STEP: Final[int] = 258
COMMAND: Final[Box] = Box(800, 534, 468, 178)     # enemy sprites stand on y = 530, so the panel starts below it


def party_box(i: int) -> Box:
    return Box(12 + i * PARTY_STEP, PARTY_Y, PARTY_W, PARTY_H)


def sidebar_box(height: int) -> Box:
    return Box(SIDEBAR_X, SIDEBAR_Y, SIDEBAR_W, max(40, min(int(height), SIDEBAR_MAX_H)))


def fixed_zones(party_size: int = 3, sidebar_height: int = SIDEBAR_MAX_H) -> dict[str, Box]:
    zones = {"sidebar": sidebar_box(sidebar_height), "piles": PILES, "command": COMMAND, "top_bar": TOP_BAR}
    for i in range(max(1, min(3, party_size))):
        zones[f"party{i}"] = party_box(i)
    return zones


def overlapping_pairs(zones: dict[str, Box]) -> list[tuple[str, str]]:
    names = sorted(zones)
    return [(a, b) for i, a in enumerate(names) for b in names[i + 1:] if zones[a].overlaps(zones[b])]


# --- command panel interior ---------------------------------------------------------------------------
LIST_X: Final[int] = 12              # offsets inside COMMAND
LIST_Y: Final[int] = 30
LIST_W: Final[int] = 196
ROW_H: Final[int] = 18
MAX_ROWS: Final[int] = 8
DETAIL_X: Final[int] = 224
DETAIL_W: Final[int] = COMMAND.w - DETAIL_X - 12


def row_box(slot: int) -> Box:
    """Screen box of visible list row ``slot`` (0-based) in the command panel."""
    return Box(COMMAND.x + LIST_X - 4, COMMAND.y + LIST_Y + slot * ROW_H, LIST_W + 8, ROW_H)


def menu_window(count: int, index: int, rows: int = MAX_ROWS) -> tuple[int, int]:
    """(first, last_exclusive) of the slice of ``count`` entries to show so ``index`` stays visible."""
    count = max(0, int(count))
    rows = max(1, int(rows))
    if count <= rows:
        return 0, count
    index = max(0, min(int(index), count - 1))
    first = max(0, min(index - rows // 2, count - rows))
    return first, first + rows


def row_at(point: tuple[float, float], count: int, index: int) -> int | None:
    """Menu index under ``point`` (screen coords), or None. Uses the same window the renderer draws."""
    first, last = menu_window(count, index)
    for slot in range(last - first):
        if row_box(slot).contains_point(*point):
            return first + slot
    return None


def wrap_lines(measure, text: str, width: int, max_lines: int) -> list[str]:
    """Greedy word wrap using ``measure(str) -> px``; the last line gets an ellipsis if text was cut."""
    words = str(text).split()
    lines: list[str] = []
    line = ""
    for word in words:
        trial = word if not line else f"{line} {word}"
        if measure(trial) <= width or not line:
            line = trial
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        while last and measure(last + "...") > width:
            last = last[:-1]
        lines[-1] = last.rstrip() + "..."
    return lines


def short_cost(cost: str, limit: int = 14) -> str:
    """Compact cost chip text: the first resource group only, never longer than ``limit``."""
    text = " ".join(str(cost or "").split())
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "."


def zone_report(sizes: Sequence[int] = (1, 2, 3)) -> dict[int, list[tuple[str, str]]]:
    return {n: overlapping_pairs(fixed_zones(n)) for n in sizes}


# --- Angel control grid (3x3, drawn inside the command panel's detail column while a Command menu is open) -----
GRID_CELL: Final[int] = 24
GRID_W: Final[int] = 3 * GRID_CELL + 14           # grid plus the row-number gutter
GRID_X: Final[int] = COMMAND.x + COMMAND.w - 12 - 3 * GRID_CELL
GRID_Y: Final[int] = COMMAND.y + 40


def grid_cell_box(col: int, row: int) -> Box:
    return Box(GRID_X + col * GRID_CELL, GRID_Y + row * GRID_CELL, GRID_CELL, GRID_CELL)


def grid_cell_at(point: tuple[float, float]) -> tuple[int, int] | None:
    """(col, row) of the grid cell under ``point`` (screen coords), or None."""
    for row in range(3):
        for col in range(3):
            if grid_cell_box(col, row).contains_point(*point):
                return col, row
    return None
