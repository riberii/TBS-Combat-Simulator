"""What the Resonance HUD shows, as a pure function of ResonanceState (no pygame; testable without a display).

The renderer draws these view objects and never decides anything itself. Rule text is copied from RESONANCE_RULES.md /
systems/resonance.py; the numbers live there, not here.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Final, Iterable, Sequence

from systems.resonance import (CANTICLE_NAMES, CANTICLE_TEXT, COUNTERPOINT_NAMES, HARMONIC_BLAST, METER_MAX, PARTY_SITE,
                               RESONANT_RUPTURE, SANCTUARY_VEIL, STAGGERING_CADENCE, Echo, ResonanceState)

Color = tuple[int, int, int]

TAG_LABEL: Final[dict[str, str]] = {"SETUP": "Setup", "SILENCE": "Silence", "WARD": "Ward", "SHIFT": "Shift"}
TAG_COLOR: Final[dict[str, Color]] = {"SETUP": (236, 170, 90), "SILENCE": (150, 150, 230), "WARD": (110, 210, 170), "SHIFT": (120, 190, 240)}
COUNTERPOINT_TEXT: Final[dict[str, str]] = {
    RESONANT_RUPTURE: "Setup then Strike: +25% of the damage dealt as bonus damage, and the foe is Exposed.",
    SANCTUARY_VEIL: "Ward and Shift together: both heroes Warded 1 turn, threat x0.4, +15 barrier (Witch only).",
    HARMONIC_BLAST: "Setup then Detonate: 50% of the damage splashes onto each adjacent foe.",
    STAGGERING_CADENCE: "Silence then Strike: cancels a Charge/Heavy/Devastate intent; otherwise Suppresses the foe.",
}
HIDDEN_KEYS: Final[frozenset[str]] = frozenset()


@dataclass(frozen=True)
class PipView:
    tag: str
    label: str
    color: Color
    rounds_left: int
    source_slot: int          # index of the hero who left it (for the hero colour), -1 if unknown


@dataclass(frozen=True)
class HudView:
    visible: bool
    meter: int
    meter_max: int
    fraction: float
    ready: bool
    canticle_name: str
    canticle_text: str
    counterpoints: int


def pips_at(res: ResonanceState, site: int, round_no: int, hero_uids: Sequence[int] = ()) -> list[PipView]:
    out: list[PipView] = []
    for e in res.echoes_at(site):
        slot = list(hero_uids).index(e.source_uid) if e.source_uid in list(hero_uids) else -1
        out.append(PipView(e.tag, TAG_LABEL.get(e.tag, e.tag.title()), TAG_COLOR.get(e.tag, (200, 200, 200)),
                           max(0, e.expires_round() - int(round_no)), slot))
    return out


def party_pips(res: ResonanceState, round_no: int, hero_uids: Sequence[int] = ()) -> list[PipView]:
    return pips_at(res, PARTY_SITE, round_no, hero_uids)


def hud_view(res: ResonanceState, class_names: Iterable[str], can_cast: bool) -> HudView:
    if not res.enabled:
        return HudView(False, 0, METER_MAX, 0.0, False, "", "", 0)
    key = res.effective_canticle(class_names)
    meter = max(0, min(METER_MAX, int(res.meter)))
    return HudView(True, meter, METER_MAX, meter / METER_MAX, bool(can_cast), CANTICLE_NAMES.get(key, key),
                   CANTICLE_TEXT.get(key, ""), int(res.counterpoints_total))


def counterpoint_tooltip(kind: str) -> str:
    return f"{COUNTERPOINT_NAMES.get(kind, kind)}: {COUNTERPOINT_TEXT.get(kind, '')}".strip()
