"""The single source of truth for the game's version string.

Why ``3.0.1-dev``: the code base is the V3 archive plus the V4 Part-2 foundation fixes (bug fixes, tests,
refactors, documentation). **No V4 feature has shipped**, so the build must not call itself V4. Bump to
``4.0.0`` only when the V4 pillars (Abyssal Expedition, Choir Resonance, Class Mastery) are actually playable.
Before this module existed the title bar, title screen and QA documents said "V2.0" while the archive was V3.

Documentation that quotes the version is checked against this module by ``tests/test_docs_truthfulness.py``.
"""
from __future__ import annotations

VERSION = "3.0.1-dev"
VERSION_LABEL = f"V{VERSION}"          # shown to players, e.g. "V3.0.1-dev"
GAME_NAME = "Chains of the Abyssal Choir"
WINDOW_TITLE = f"{GAME_NAME} | {VERSION_LABEL}"
