"""Illustrated character "standees" for the combat/title renderer (R2 art pass).

The eight classes are drawn from cut-out anime key art (``Assets/Art/models/<class>.png``, produced by
``tools/extract_art.py``). This module turns one of those images plus the live Restraint list into a ready-to-blit
surface, and reports the click/hover rectangles for each restraint so the existing "hover a restraint and press E to
struggle" interaction keeps working exactly as it did with the procedural sprites.

If a model image is missing, ``paint_art_sprite`` returns ``None`` and the caller falls back to the procedural painter.
No pygame state is touched at import time.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Any, Optional, Sequence

import pygame

Color = tuple[int, int, int]

# display height (px at ch.scale == 0.52, the three-hero formation) and float height per class
ART_PROFILE: dict[str, tuple[float, float]] = {
    "warrior": (300.0, 0.0), "tank": (300.0, 0.0), "rogue": (300.0, 0.0), "witch": (306.0, 0.0),
    "vampire": (300.0, 0.0), "dragonkin": (300.0, 0.0),
    "fallen_angel": (330.0, 10.0),   # floats slightly: chained, but not grounded
    "kitsune": (246.0, 44.0),        # bust-up art: hovers on foxfire instead of standing
}
AURA: dict[str, Color] = {
    "warrior": (255, 150, 104), "tank": (124, 172, 255), "rogue": (118, 230, 168), "witch": (184, 124, 255),
    "fallen_angel": (214, 96, 255), "kitsune": (255, 172, 92), "vampire": (255, 72, 118), "dragonkin": (255, 124, 56),
}
THORN: Color = (22, 12, 30)
THORN_EDGE: Color = (130, 56, 170)
THORN_TIP: Color = (230, 92, 168)
RUNE: Color = (196, 128, 255)
RUNE_HI: Color = (240, 214, 255)
IRON_HI: Color = (206, 204, 228)

# (x0, y0, x1, y1) fractions of the standee box, per restraint kind (several rects allowed)
HIT_FRACTIONS: dict[str, list[tuple[float, float, float, float]]] = {
    "gothic_chains": [(0.12, 0.40, 0.88, 0.70)],
    "crown_of_thorns": [(0.22, 0.00, 0.78, 0.17)],
    "sacred_rune_bindings": [(0.00, 0.55, 0.30, 0.74), (0.70, 0.55, 1.00, 0.74), (0.05, 0.93, 0.95, 1.00)],
    "shadow_thorn_vines": [(0.18, 0.70, 0.82, 0.97)],
}


# Body anchors as fractions of the standee box (x, y), measured on the shipped key art. Only the Fallen Angel is ever
# restrained in play, so only she has a measured table; every other class falls back to GENERIC (head/torso estimates).
ANCHORS: dict[str, dict[str, Any]] = {
    "fallen_angel": {"mouth": (0.550, 0.201), "eyes": ((0.515, 0.152), (0.603, 0.176)),
                     "wrist_l": (0.215, 0.350), "wrist_r": (0.705, 0.405),
                     "feet": ((0.40, 0.885), (0.58, 0.895)),
                     "shoulder_l": (0.30, 0.275), "shoulder_r": (0.70, 0.285)},
}
GENERIC_ANCHORS: dict[str, Any] = {"mouth": (0.50, 0.215), "eyes": ((0.46, 0.18), (0.54, 0.18)),
                                   "wrist_l": (0.14, 0.45), "wrist_r": (0.86, 0.45),
                                   "feet": ((0.40, 0.94), (0.60, 0.94)),
                                   "shoulder_l": (0.30, 0.28), "shoulder_r": (0.70, 0.28)}


def anchors_for(key: str) -> dict[str, Any]:
    return ANCHORS.get(key, GENERIC_ANCHORS)


def hit_fractions(key: str) -> dict[str, list[tuple[float, float, float, float]]]:
    """Hover rectangles (x0, y0, x1, y1 as fractions of the standee box) for every restraint kind, per class."""
    a = anchors_for(key)
    mx, my = a["mouth"]
    (e1x, e1y), (e2x, e2y) = a["eyes"]
    wl, wr = a["wrist_l"], a["wrist_r"]
    f1, f2 = a["feet"]
    hf: dict[str, list[tuple[float, float, float, float]]] = {
        "gothic_chains": [(0.20, 0.52, 0.64, 0.96)],                     # the chain hanging to the floor
        "crown_of_thorns": [(0.22, 0.00, 0.78, 0.17)],
        "sacred_rune_bindings": [(wl[0] - 0.075, wl[1] - 0.045, wl[0] + 0.075, wl[1] + 0.045),
                                 (wr[0] - 0.075, wr[1] - 0.045, wr[0] + 0.075, wr[1] + 0.045)],
        "shadow_thorn_vines": [(0.06, 0.08, 0.34, 0.30), (0.66, 0.08, 0.94, 0.30)],
        "iron_gag": [(mx - 0.075, my - 0.022, mx + 0.075, my + 0.030)],
        "blindfold": [(min(e1x, e2x) - 0.05, min(e1y, e2y) - 0.030, max(e1x, e2x) + 0.05, max(e1y, e2y) + 0.025)],
        "spiked_sabatons": [(min(f1[0], f2[0]) - 0.09, min(f1[1], f2[1]) - 0.05, max(f1[0], f2[0]) + 0.09, min(1.0, max(f1[1], f2[1]) + 0.065))],
    }
    return hf


@dataclass
class ArtSprite:
    surf: Any
    hits: list[tuple[str, tuple[float, float, float, float]]]
    ox: float                 # feet-centre x inside ``surf``
    oy: float                 # feet y inside ``surf``
    lights: list[tuple[float, float, float, Color, int]] = field(default_factory=list)


def class_key(kind: Any) -> str:
    return str(getattr(kind, "value", kind)).lower()


def display_height(key: str, scale: float) -> float:
    base, _lift = ART_PROFILE.get(key, (300.0, 0.0))
    return max(60.0, base * (0.52 + (scale - 0.52) * 0.66) / 0.52)


def _scaled(assets: Any, rel_fx: str, size: tuple[int, int]) -> Optional[Any]:
    return assets.fx(rel_fx, (max(2, size[0]), max(2, size[1])))


_FADED: dict[tuple[int, tuple[int, int]], Any] = {}


def _faded_bottom(fig: Any, frac: float = 0.10) -> Any:
    """Copy of ``fig`` whose lowest ``frac`` dissolves to transparent, so a cut-out never ends in a hard line."""
    key = (id(fig), fig.get_size())
    hit = _FADED.get(key)
    if hit is not None:
        return hit
    w, h = fig.get_size()
    out = fig.copy()
    mask = pygame.Surface((w, h), pygame.SRCALPHA)
    mask.fill((255, 255, 255, 255))
    start = int(h * (1.0 - frac))
    for y in range(start, h):
        a = int(255 * (1.0 - (y - start) / max(1, h - start)) ** 1.3)
        pygame.draw.line(mask, (255, 255, 255, a), (0, y), (w, y))
    out.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    if len(_FADED) > 40:
        _FADED.clear()
    _FADED[key] = out
    return out


def _aura(layer: Any, cx: float, cy: float, rx: float, ry: float, col: Color, alpha: int) -> None:
    """Soft layered ellipse glow (alpha-blended so it also works on a transparent layer)."""
    for i in range(7):
        f = 1.0 - i / 7.0
        a = int(alpha * (0.10 + 0.55 * (1 - f)) / 3.2)
        r = pygame.Rect(0, 0, int(rx * 2 * (0.55 + 0.45 * f)), int(ry * 2 * (0.55 + 0.45 * f)))
        r.center = (int(cx), int(cy))
        tmp = pygame.Surface(r.size, pygame.SRCALPHA)
        pygame.draw.ellipse(tmp, (*col, max(0, min(255, a))), tmp.get_rect())
        layer.blit(tmp, r.topleft)


def _thorn_crown(layer: Any, box_w: float, ox: float, top: float, ratio: float, shake: float, t: float) -> None:
    cx, cy = ox + math.sin(t * 40) * shake * 2.0, top + box_w * 0.05
    rx, ry = box_w * 0.27, box_w * 0.07
    pts = []
    for i in range(40):
        a = i / 40 * math.tau
        pts.append((cx + math.cos(a) * rx, cy + math.sin(a) * ry))
    pygame.draw.lines(layer, THORN, True, pts, 5)
    pygame.draw.lines(layer, THORN_EDGE, True, pts, 2)
    spikes = 14 if ratio > 0.35 else 8
    for i in range(spikes):
        a = i / spikes * math.tau + 0.2
        px, py = cx + math.cos(a) * rx, cy + math.sin(a) * ry
        ln = (7 + 4 * math.sin(i * 2.3)) * (0.6 + 0.4 * ratio)
        tip = (px + math.cos(a) * ln, py + math.sin(a) * ln * 1.15 - 4)
        pygame.draw.polygon(layer, THORN_TIP, [(px - 2, py), (px + 2, py), tip])
    # a few crimson beads where the briars bite
    for i in range(3):
        a = 2.4 + i * 1.7
        pygame.draw.circle(layer, (255, 96, 120), (int(cx + math.cos(a) * rx), int(cy + math.sin(a) * ry)), 2)


def _rune_cuff(layer: Any, x: float, y: float, r: float, ratio: float, t: float, phase: float) -> None:
    glow = pygame.Surface((int(r * 5), int(r * 5)), pygame.SRCALPHA)
    for i in range(5):
        pygame.draw.circle(glow, (*RUNE, 16 + i * 6), glow.get_rect().center, int(r * (2.4 - i * 0.35)))
    layer.blit(glow, (int(x - glow.get_width() / 2), int(y - glow.get_height() / 2)))
    pygame.draw.circle(layer, (40, 20, 70), (int(x), int(y)), int(r))
    pygame.draw.circle(layer, RUNE, (int(x), int(y)), int(r), 2)
    pygame.draw.circle(layer, RUNE_HI, (int(x), int(y)), int(r * 0.62), 1)
    n = 6 if ratio > 0.4 else 4
    for i in range(n):
        a = phase + t * 0.9 + i / n * math.tau
        pygame.draw.line(layer, RUNE_HI, (x + math.cos(a) * r * 0.7, y + math.sin(a) * r * 0.7),
                         (x + math.cos(a) * r * 1.25, y + math.sin(a) * r * 1.25), 1)


def _floor_seal(layer: Any, cx: float, cy: float, rx: float, ratio: float, t: float) -> None:
    ry = rx * 0.17
    for k, w in ((1.0, 2), (0.78, 1)):
        r = pygame.Rect(0, 0, int(rx * 2 * k), int(ry * 2 * k))
        r.center = (int(cx), int(cy))
        pygame.draw.ellipse(layer, (*RUNE, 190), r, w)
    n = 8
    for i in range(n):
        a = t * 0.5 + i / n * math.tau
        x, y = cx + math.cos(a) * rx * 0.89, cy + math.sin(a) * ry * 0.89
        pygame.draw.circle(layer, RUNE_HI, (int(x), int(y)), 2 if ratio > 0.4 else 1)


def _vines(layer: Any, W: float, H: float, top: float, ox: float, ratio: float, shake: float, t: float) -> None:
    rng = random.Random(7)
    for v in range(2):
        side = -1 if v == 0 else 1
        phase = rng.random() * 6.0 + v
        pts = []
        steps = 26
        for i in range(steps + 1):
            f = i / steps
            y = top + H * (0.97 - 0.27 * f)
            x = ox + side * W * (0.16 - 0.05 * f) + math.sin(f * 11.0 + phase + t * 1.4) * W * 0.07 + math.sin(t * 45) * shake * 2.0
            pts.append((x, y))
        pygame.draw.lines(layer, THORN, False, pts, 7)
        pygame.draw.lines(layer, THORN_EDGE, False, pts, 2)
        for i in range(1, len(pts), 2):
            x, y = pts[i]
            d = -1 if i % 4 == 1 else 1
            pygame.draw.polygon(layer, THORN_TIP, [(x, y), (x + d * 9, y - 5), (x + d * 3, y + 2)])


def _chains(assets: Any, layer: Any, W: float, H: float, top: float, ox: float, ratio: float, shake: float, t: float) -> None:
    j = math.sin(t * 38) * shake * 3.0
    specs = [("chain_ring_red_b", 1.05, 0.40, 0.58), ("chain_silver_diagonal", 0.78, 0.42, 0.56), ("chain_silver_tangle", 0.62, 0.20, 0.80)]
    n = 3 if ratio > 0.6 else 2 if ratio > 0.3 else 1
    for name, wf, hf, yc in specs[:n]:
        size = (int(W * wf), int(H * hf))
        im = _scaled(assets, name, size)
        if im is None:
            # procedural fallback: a taut iron band
            r = pygame.Rect(0, 0, int(W * wf), int(H * 0.1))
            r.center = (int(ox), int(top + H * yc))
            pygame.draw.ellipse(layer, IRON_HI, r, 3)
            continue
        layer.blit(im, (int(ox - im.get_width() / 2 + j), int(top + H * yc - im.get_height() / 2)))


def _pt(ox: float, top: float, W: float, H: float, f: tuple[float, float]) -> tuple[float, float]:
    return ox + (f[0] - 0.5) * W, top + f[1] * H


def _gag(layer: Any, ox: float, top: float, W: float, H: float, a: dict[str, Any], ratio: float, shake: float, t: float) -> None:
    """Iron bit strapped across the mouth: dark leather band, riveted iron plate, straps running back to the ears."""
    mx, my = _pt(ox, top, W, H, a["mouth"])
    mx += math.sin(t * 38) * shake * 1.5
    half = W * 0.075
    _aura(layer, mx, my, W * 0.12, H * 0.04, IRON_HI, 80)
    for sgn in (-1, 1):
        a0, a1 = (mx + sgn * half, my), (mx + sgn * (half + W * 0.09), my - H * 0.014)
        pygame.draw.line(layer, THORN, a0, a1, 5)
        pygame.draw.line(layer, IRON_HI, a0, a1, 1)
    band = pygame.Rect(int(mx - half), int(my - H * 0.012), int(half * 2), max(6, int(H * 0.024)))
    pygame.draw.rect(layer, (24, 18, 34), band, border_radius=3)
    pygame.draw.rect(layer, IRON_HI, band, 1, border_radius=3)
    plate = pygame.Rect(0, 0, max(8, int(W * 0.052)), max(8, int(H * 0.030)))
    plate.center = (int(mx), int(my))
    pygame.draw.rect(layer, (150, 150, 178), plate, border_radius=2)
    pygame.draw.rect(layer, (236, 236, 250), plate, 1, border_radius=2)
    for dx in (-0.016, 0.016):
        pygame.draw.circle(layer, (60, 56, 80), (int(mx + dx * W), int(my)), max(1, int(W * 0.005)))
    if ratio < 0.35:   # a cracked plate when it is about to give
        pygame.draw.line(layer, (30, 20, 40), (plate.left + 2, plate.top + 1), (plate.right - 3, plate.bottom - 2), 1)


def _blindfold(layer: Any, ox: float, top: float, W: float, H: float, a: dict[str, Any], ratio: float, shake: float, t: float) -> None:
    """A band of woven shadow across both eyes, following the tilt of the head."""
    (x1, y1), (x2, y2) = (_pt(ox, top, W, H, e) for e in a["eyes"])
    dx, dy = x2 - x1, y2 - y1
    n = math.hypot(dx, dy) or 1.0
    ux, uy = dx / n, dy / n
    ext = W * 0.05
    px, py = -uy, ux
    th = H * 0.013
    jit = math.sin(t * 40) * shake * 1.5
    A = (x1 - ux * ext + jit, y1 - uy * ext)
    B = (x2 + ux * ext + jit, y2 + uy * ext)
    poly = [(A[0] + px * th, A[1] + py * th), (B[0] + px * th, B[1] + py * th),
            (B[0] - px * th, B[1] - py * th), (A[0] - px * th, A[1] - py * th)]
    _aura(layer, (A[0] + B[0]) / 2, (A[1] + B[1]) / 2, W * 0.16, H * 0.05, (150, 110, 214), 90)
    pygame.draw.polygon(layer, (20, 12, 32), poly)
    pygame.draw.polygon(layer, (150, 110, 214), poly, 2)
    mid = ((A[0] + B[0]) / 2, (A[1] + B[1]) / 2)
    flick = 0.6 + 0.4 * math.sin(t * 3.0)
    pygame.draw.line(layer, (int(150 + 90 * flick), int(110 + 80 * flick), 255), (mid[0] - ux * W * 0.05, mid[1] - uy * W * 0.05),
                     (mid[0] + ux * W * 0.05, mid[1] + uy * W * 0.05), 2)
    tie = (B[0] + ux * W * 0.02, B[1] + uy * W * 0.02)
    for sgn in (0.0, 1.0):
        pygame.draw.line(layer, (20, 12, 32), tie, (tie[0] + W * (0.035 + 0.02 * sgn), tie[1] + H * (0.05 + 0.03 * sgn) + math.sin(t * 2 + sgn) * 2), 3)


def _sabatons(layer: Any, ox: float, top: float, W: float, H: float, a: dict[str, Any], ratio: float, shake: float, t: float) -> None:
    """Solid steel ankle bands with short red-tipped barbs along the outer edge."""
    for fx, fy in a["feet"]:
        x, y = _pt(ox, top, W, H, (fx, fy))
        x += math.sin(t * 36) * shake * 1.5
        _aura(layer, x, y, W * 0.12, H * 0.04, (214, 120, 96), 70)
        band = pygame.Rect(0, 0, max(16, int(W * 0.14)), max(9, int(H * 0.036)))
        band.center = (int(x), int(y))
        pygame.draw.ellipse(layer, (86, 78, 108), band)
        pygame.draw.ellipse(layer, (22, 16, 30), band, 3)
        pygame.draw.ellipse(layer, IRON_HI, band.inflate(-6, -4), 1)
        spikes = 5 if ratio > 0.4 else 3
        for i in range(spikes):
            f = (i + 0.5) / spikes
            sx = band.left + band.width * f
            sy = band.centery - band.height * 0.5 * math.sin(f * math.pi) + 1
            tip = (sx + (f - 0.5) * 8, sy - H * 0.020)
            pygame.draw.polygon(layer, (230, 110, 96), [(sx - 2, sy + 1), (sx + 2, sy + 1), tip])


def _wing_thorns(layer: Any, ox: float, top: float, W: float, H: float, a: dict[str, Any], ratio: float, shake: float, t: float) -> None:
    """Barbed vines sprouting from the shoulder blades where wings would be."""
    for side, key in ((-1, "shoulder_l"), (1, "shoulder_r")):
        sx, sy = _pt(ox, top, W, H, a[key])
        for v in range(2):
            pts = []
            steps = 22
            for i in range(steps + 1):
                f = i / steps
                x = sx + side * W * (0.03 + 0.30 * f) + math.sin(f * 9.0 + v * 2.0 + t * 1.4) * W * 0.012 + math.sin(t * 45) * shake * 2.0
                y = sy + v * H * 0.05 - H * 0.20 * math.sin(f * math.pi * 0.62) + math.sin(f * 7.0 + t * 1.1 + side) * H * 0.010
                pts.append((x, y))
            pygame.draw.lines(layer, THORN, False, pts, 6)
            pygame.draw.lines(layer, THORN_EDGE, False, pts, 2)
            for i in range(2, len(pts), 3):
                x, y = pts[i]
                d = -1 if (i // 3) % 2 else 1
                pygame.draw.polygon(layer, THORN_TIP, [(x, y), (x + side * 8, y + d * 7), (x + side * 2, y + d * 1)])


def paint_art_sprite(assets: Any, kind: Any, scale: float, restraints: Sequence[Any], t: float,
                     phase: float = 0.0, blood: int = 0, heat: int = 0) -> Optional[ArtSprite]:
    """Compose the standee. ``restraints`` are renderer ``Restraint`` objects (kind.value, ratio, shake, broken)."""
    key = class_key(kind)
    model = assets.model(key) if assets is not None else None
    if model is None:
        return None
    base_h, lift = ART_PROFILE.get(key, (300.0, 0.0))
    H = display_height(key, scale)
    mw, mh = model.get_size()
    W = H * mw / mh
    fig = assets.image(f"Art/models/{key}.png", (max(8, int(W)), max(8, int(H))))
    if fig is None:
        return None
    pad_x, pad_top, pad_bot = int(W * 0.30), 26, 16
    LWp, LHp = int(W + pad_x * 2), int(H + pad_top + pad_bot)
    layer = pygame.Surface((LWp, LHp), pygame.SRCALPHA)
    ox = LWp / 2.0
    feet_y = pad_top + H          # figure box bottom
    lift_px = lift * (H / base_h)
    aura = AURA.get(key, (200, 160, 255))
    live = [r for r in restraints if not getattr(r, "broken", False)]
    anc = anchors_for(key)
    # glow behind the figure (stronger when the heroine is strained)
    strain = 0.0 if not live else 1.0 - min(r.ratio for r in live)
    acol = (255, 70, 110) if strain > 0.55 else aura
    _aura(layer, ox, feet_y - H * 0.50, W * 0.62, H * 0.52, acol, 120 + int(70 * strain))
    _aura(layer, ox, feet_y - 4, W * 0.55, W * 0.10, aura, 150)       # floor pool
    layer.blit(_faded_bottom(fig, 0.16 if key == 'kitsune' else 0.07), (int(ox - W / 2), int(feet_y - H)))
    # --- restraints ---------------------------------------------------------------------------------------
    for r in live:
        kv = getattr(r.kind, "value", str(r.kind))
        ratio = float(getattr(r, "ratio", 1.0))
        shake = float(getattr(r, "shake", 0.0))
        if kv == "gothic_chains":
            _chains(assets, layer, W, H, feet_y - H, ox, ratio, shake, t)
        elif kv == "crown_of_thorns":
            _thorn_crown(layer, W, ox, feet_y - H, ratio, shake, t)
        elif kv == "sacred_rune_bindings":
            wx, wy = _pt(ox, feet_y - H, W, H, anc["wrist_l"])
            _rune_cuff(layer, wx, wy, W * 0.055, ratio, t, 0.0)
            wx, wy = _pt(ox, feet_y - H, W, H, anc["wrist_r"])
            _rune_cuff(layer, wx, wy, W * 0.055, ratio, t, 1.7)
            _floor_seal(layer, ox, feet_y - 3, W * 0.5, ratio, t)
        elif kv == "shadow_thorn_vines":
            _wing_thorns(layer, ox, feet_y - H, W, H, anc, ratio, shake, t)
        elif kv == "iron_gag":
            _gag(layer, ox, feet_y - H, W, H, anc, ratio, shake, t)
        elif kv == "blindfold":
            _blindfold(layer, ox, feet_y - H, W, H, anc, ratio, shake, t)
        elif kv == "spiked_sabatons":
            _sabatons(layer, ox, feet_y - H, W, H, anc, ratio, shake, t)
    # hits: offsets from the feet point, in px (caller divides by ch.scale)
    hits: list[tuple[str, tuple[float, float, float, float]]] = []
    for kv, rects in hit_fractions(key).items():
        for (x0, y0, x1, y1) in rects:
            hits.append((kv, ((x0 - 0.5) * W, y0 * H - H - lift_px, (x1 - x0) * W, (y1 - y0) * H)))
    lights = [(0.0, -H * 0.55 - lift_px, H * 0.55, aura, 2)]
    sp = ArtSprite(layer, hits, ox, feet_y, lights)
    sp.lift = lift_px  # type: ignore[attr-defined]
    return sp
