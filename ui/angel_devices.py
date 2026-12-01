"""Visual strip for the Fallen Angel's Disruptor Core ring and Halo-Tails fan (read-only; the rules live in systems/devices.py).

Drawn as a DEVICES block in the combat sidebar.  Core: a ring that fills with charge, pulsing and shifting cyan -> amber -> red
as it hums and seizes.  Tails: a fan of curved strands, one more strand for every doubling of mass, thicker and redder as
they get heavier.  Pure pygame.draw calls, so it also works under the dev emulation.
"""
from __future__ import annotations

import math
from typing import Any, Callable, Optional

import pygame

CYAN = (96, 214, 230)
AMBER = (240, 168, 70)
RED = (226, 70, 84)
DIM = (74, 66, 98)
BONE = (232, 222, 206)


def _core_colour(charge: int) -> tuple[int, int, int]:
    return RED if charge >= 70 else AMBER if charge >= 40 else CYAN


def draw_core_ring(surf: Any, centre: tuple[int, int], radius: int, charge: int, t: float, throttled: bool = False) -> None:
    pulse = 0.0 if charge < 40 else (1.0 + math.sin(t * (7.0 if charge >= 70 else 3.5))) * (1.6 if charge >= 70 else 0.8)
    r = int(radius + pulse)
    col = _core_colour(charge)
    pygame.draw.circle(surf, (20, 16, 32), centre, r)
    pygame.draw.circle(surf, DIM, centre, r, 2)
    frac = max(0.0, min(1.0, charge / 100.0))
    if frac > 0:
        box = pygame.Rect(centre[0] - r, centre[1] - r, r * 2, r * 2)
        pygame.draw.arc(surf, col, box, -math.pi / 2, -math.pi / 2 + frac * math.tau, 3)
    pygame.draw.circle(surf, col, centre, max(2, r // 3))
    if throttled:                                   # a clamp across the ring
        pygame.draw.line(surf, BONE, (centre[0] - r, centre[1]), (centre[0] + r, centre[1]), 1)


def draw_tail_fan(surf: Any, base: tuple[int, int], mass: int, t: float) -> None:
    mass = max(1, int(mass))
    strands = 1 + int(math.log2(mass))                       # 1 (mass 1) .. 6 (mass 32)
    heavy = min(1.0, math.log2(mass) / 5.0)
    col = (int(220 + 6 * heavy), int(190 - 120 * heavy), int(120 - 36 * heavy))
    width = 1 + int(heavy * 3)
    length = 16 + 4 * strands
    for i in range(strands):
        spread = (i - (strands - 1) / 2.0) * 0.34
        sway = math.sin(t * (1.2 + 0.2 * i) + i) * (0.10 if mass < 16 else 0.03)     # heavy tails barely move
        pts = []
        for k in range(7):
            f = k / 6.0
            ang = -math.pi / 2 + spread * (0.4 + f) + sway * f
            pts.append((int(base[0] + math.cos(ang) * length * f + f * f * 6), int(base[1] + math.sin(ang) * length * f * 0.7 + f * f * 4)))
        for a, b in zip(pts, pts[1:]):
            pygame.draw.line(surf, col, a, b, width)


def draw_device_panel(surf: Any, rect: Any, view: Optional[dict], font: Any, t: float,
                      text_fn: Callable[..., Any]) -> None:
    """``view`` is ``FallenAngel.dev.view()``; ``text_fn(surf, font, text, pos, colour, anchor)`` draws a label.
    Left half: the Core ring with its stage; right half: the tail fan with its mass and weight word."""
    if not view:
        return
    charge, mass = int(view.get("charge", 0)), int(view.get("tail_mass", 1))
    try:
        # row 1: the Core ring and its stage
        draw_core_ring(surf, (rect.x + 18, rect.y + 16), 11, charge, t, bool(view.get("throttled")))
        text_fn(surf, font, f"CORE {charge}% {view.get('stage', '')}", (rect.x + 38, rect.y + 2), _core_colour(charge), "topleft")
        if view.get("throttled"):
            text_fn(surf, font, "throttled (gain halved)", (rect.x + 38, rect.y + 16), BONE, "topleft")
        # row 2: the tail fan and its weight
        col = RED if mass >= 16 else AMBER
        draw_tail_fan(surf, (rect.x + 22, rect.bottom - 2), mass, t)
        text_fn(surf, font, f"TAILS x{mass} {view.get('tail_label', '')}", (rect.x + 70, rect.y + 36), col, "topleft")
        if view.get("drag"):
            text_fn(surf, font, f"-{view['drag']} STA every action", (rect.x + 70, rect.y + 50), BONE, "topleft")
    except Exception:  # noqa: BLE001 - decoration must never break a frame
        pass
