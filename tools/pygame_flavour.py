"""Tell apart the four things that can answer ``import pygame``.

REAL       genuine pygame-ce (``pygame.IS_CE`` is True and the module comes from a file on disk)
EMULATION  the dev-only PIL emulation in ``tools/devpygame`` (sets ``IS_EMULATION``); NOT pygame-ce
STUB       the import-only stub from ``tools/headless_bootstrap.py``; cannot create surfaces
MISSING    nothing importable

Evidence labels in reports and the skip conditions of pygame-dependent tests use this one function so that a stub or
the emulation can never be mistaken for real pygame-ce.
"""
from __future__ import annotations

import importlib
import sys
from typing import Any

REAL, EMULATION, STUB, MISSING = "REAL", "EMULATION", "STUB", "MISSING"


def classify(module: Any) -> str:
    if module is None:
        return MISSING
    if getattr(module, "IS_EMULATION", False):
        return EMULATION
    if getattr(module, "IS_CE", False) is True and getattr(module, "__file__", None) \
            and hasattr(module, "display") and hasattr(module, "mixer"):
        return REAL
    return STUB


def detect() -> str:
    """Classify whatever ``import pygame`` currently yields (without installing any stub)."""
    module = sys.modules.get("pygame")
    if module is None:
        try:
            module = importlib.import_module("pygame")
        except ImportError:
            return MISSING
    return classify(module)


def is_real_pygame_ce() -> bool:
    return detect() == REAL


REAL_ONLY_REASON = ("needs real pygame-ce (not the import-only stub or the PIL emulation); "
                    "run it on a machine with pygame-ce installed - see QA/OWNER_FIRST_RUN_CHECKLIST.md")
