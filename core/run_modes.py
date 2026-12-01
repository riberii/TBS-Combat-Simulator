"""Run-mode rules as pure data and pure functions (no pygame, no I/O, no hidden clock).

V4 session S1: behaviour-preserving extraction of rules that used to be scattered through ``main.py``
(mode titles, which modes are endless, the Boss Rush stage hop, the Daily seed, Training's gold and the
"never ranked" rule) and ``systems/leaderboard.py`` (which modes may be stored).  Having one table means the
leaderboard writer, the leaderboard reader and the game flow can no longer disagree about what a mode is
(BUG-03 was exactly such a disagreement).

Modes
-----
``story``      12 authored halls.                     ranked, not endless
``endless``    Endless Rift.                          ranked, endless
``boss_rush``  Boss gauntlet; first fight is stage 4.   ranked, not endless
``arena``      Colosseum Arena.                       ranked, endless
``daily``      Seeded by today's date.                ranked, not endless
``training``   Practice / tutorial sparring.          NEVER ranked, not endless
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any, Optional

STORY = "story"
ENDLESS = "endless"
BOSS_RUSH = "boss_rush"
ARENA = "arena"
DAILY = "daily"
TRAINING = "training"


@dataclass(frozen=True)
class ModeSpec:
    key: str
    title: str                    # shown in the run-start log line
    leaderboard_label: str        # shown on the leaderboard filter heading
    endless: bool                 # value passed to GameState.new_run(endless=...)
    ranked: bool                  # may be stored on the leaderboard
    start_stage: Optional[int] = None   # stage the state is set to right after new_run (first fight = +1)
    start_gold: Optional[int] = None    # gold override right after new_run


MODE_SPECS: dict[str, ModeSpec] = {
    STORY: ModeSpec(STORY, "Story Campaign", "STORY CAMPAIGN", endless=False, ranked=True),
    ENDLESS: ModeSpec(ENDLESS, "Endless Rift", "ENDLESS RIFT", endless=True, ranked=True),
    BOSS_RUSH: ModeSpec(BOSS_RUSH, "Boss Rush Gauntlet", "BOSS RUSH", endless=False, ranked=True, start_stage=3),
    ARENA: ModeSpec(ARENA, "Colosseum Arena", "COLOSSEUM ARENA", endless=True, ranked=True),
    DAILY: ModeSpec(DAILY, "Daily Challenge", "DAILY CHALLENGE", endless=False, ranked=True),
    TRAINING: ModeSpec(TRAINING, "Training Grounds", "TRAINING GROUNDS", endless=False, ranked=False, start_gold=999),
}

#: Every mode key, in menu order, practice last.
ALL_MODES: tuple[str, ...] = tuple(MODE_SPECS)
#: Modes that may be stored on the local leaderboard (order = leaderboard filter order).
RANKED_MODES: tuple[str, ...] = tuple(k for k, s in MODE_SPECS.items() if s.ranked)
#: Modes that are never stored.
PRACTICE_MODES: tuple[str, ...] = tuple(k for k, s in MODE_SPECS.items() if not s.ranked)
#: Ranked modes whose leaderboard record is derived from ``state.endless`` (V3 behaviour, unchanged).
FLAG_DERIVED_MODES: tuple[str, ...] = (STORY, ENDLESS)
#: Ranked modes that name themselves on the leaderboard record.
NAMED_RANKED_MODES: tuple[str, ...] = tuple(m for m in RANKED_MODES if m not in FLAG_DERIVED_MODES)
#: ``sparring`` is accepted by the leaderboard as a practice alias for old callers.
_PRACTICE_ALIASES: frozenset[str] = frozenset(PRACTICE_MODES) | {"sparring"}

#: Boss Rush skips three stages after every victory until the final hall is reached.
BOSS_RUSH_HOP = 3
BOSS_RUSH_LAST_HOP_STAGE = 11
STORY_LENGTH = 12


def is_known_mode(mode: Any) -> bool:
    return isinstance(mode, str) and mode in MODE_SPECS


def is_endless_mode(mode: Any) -> bool:
    """True for the modes that run on the endless generator (``endless``, ``arena``)."""
    spec = MODE_SPECS.get(mode) if isinstance(mode, str) else None
    return bool(spec and spec.endless)


def is_ranked_mode(mode: Any) -> bool:
    spec = MODE_SPECS.get(mode) if isinstance(mode, str) else None
    return bool(spec and spec.ranked)


def is_practice_mode(mode: Any) -> bool:
    """True for modes whose results must never reach the leaderboard (case/space tolerant, like V3)."""
    return isinstance(mode, str) and mode.lower().strip() in _PRACTICE_ALIASES


def resolve_mode(value: Any, endless: bool) -> str:
    """Return a valid mode key; unknown/empty values fall back to ``endless``/``story`` from the endless flag.

    This is the V3 rule used when restoring a loaded state (a V3 save written before BUG-01 only ever holds
    ``story``/``endless``, which this returns unchanged).
    """
    if isinstance(value, str) and value in MODE_SPECS:
        return value
    return ENDLESS if endless else STORY


def mode_title(mode: Any) -> str:
    """Log-line title; unknown modes read as a generic expedition (V3 behaviour)."""
    spec = MODE_SPECS.get(mode) if isinstance(mode, str) else None
    return spec.title if spec else "Expedition"


def leaderboard_label(filter_key: Any) -> str:
    """Heading for a leaderboard filter key (``all`` or a ranked mode)."""
    if filter_key == "all":
        return "ALL MODES"
    spec = MODE_SPECS.get(filter_key) if isinstance(filter_key, str) else None
    return spec.leaderboard_label if spec and spec.ranked else "ALL MODES"


def daily_seed(today: Optional[date] = None) -> int:
    """Seed of the Daily Challenge: today's local date as ``YYYYMMDD``. Inject ``today`` for tests."""
    d = today or date.today()
    return d.year * 10000 + d.month * 100 + d.day


def apply_start_rules(state: Any, mode: Any) -> None:
    """Apply a mode's start-of-run rules to a freshly created ``GameState`` (call right after ``new_run``).

    * stores the real mode in ``state.run_mode`` (BUG-01 - otherwise autosave/Continue demotes it);
    * Boss Rush starts at stage 3 so the first encounter is stage 4;
    * Training starts with its gold override.
    """
    state.run_mode = resolve_mode(mode, bool(getattr(state, "endless", False)))
    spec = MODE_SPECS.get(state.run_mode)
    if spec is None:  # pragma: no cover - resolve_mode only returns known keys
        return
    if spec.start_stage is not None:
        state.stage = spec.start_stage
    if spec.start_gold is not None:
        state.gold = spec.start_gold


def stage_after_victory(mode: Any, stage: int) -> int:
    """Stage to continue from after a victory (Boss Rush hops three stages, capped at 11)."""
    if mode == BOSS_RUSH and stage < STORY_LENGTH:
        return min(BOSS_RUSH_LAST_HOP_STAGE, stage + BOSS_RUSH_HOP)
    return stage
