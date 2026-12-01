"""Starts a run through GameApp._start_run with a broken and a healthy profile, under the DEV-ONLY pygame
emulation (NOT real Pygame-ce). Reports whether the player is told about a failing profile (BUG-02).
Prints one JSON document on the last stdout line.
"""
from __future__ import annotations

import json
import logging
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "devpygame"))
sys.path.insert(1, str(ROOT))
os.environ.setdefault("COAC_PREVIEW", "1")
_SAFE_HOME = tempfile.mkdtemp(prefix="coac_pb_home_")
for _k in ("HOME", "XDG_DATA_HOME", "APPDATA", "LOCALAPPDATA"):
    os.environ[_k] = _SAFE_HOME

import pygame  # noqa: E402

assert getattr(pygame, "IS_EMULATION", False), "this check must run under tools/devpygame"
pygame.mixer.available = False
import main as game  # noqa: E402
import systems.save_system as _save_system  # noqa: E402
from core.meta_progression import PlayerProfile  # noqa: E402


class _Capture(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.WARNING)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


class _BrokenProfile(PlayerProfile):
    def get_unlocked_bonuses(self, class_key: str):  # type: ignore[override]
        raise RuntimeError("corrupt profile data")


def _run(profile) -> dict:
    with tempfile.TemporaryDirectory(prefix="coac_pb_") as home:
        _save_system.DEFAULT_SAVE_DIR = Path(home) / "saves"
        app = game.GameApp()
        toasts: list[str] = []
        original_notify = app.notify
        app.notify = lambda text, *a, **k: (toasts.append(str(text)), original_notify(text, *a, **k))[1]  # type: ignore[method-assign]
        app.profile = profile
        names = [c.name for c in app.classes]
        app.setup.size = 2
        for i, cls in enumerate(("WARRIOR", "WITCH")):
            app.setup.class_idx[i] = names.index(cls)
            app.setup.names[i] = ""
        app.run_mode = "story"
        capture = _Capture()
        game._LOG.addHandler(capture)
        try:
            app._start_run("Easy")
        finally:
            game._LOG.removeHandler(capture)
        started = app.state is not None
        return {
            "run_started": started,
            "toasts": [t for t in toasts if "skill-tree" in t],
            "log": [e.text for e in app.state.log] if started else [],
            "warning_records": len(capture.records),
        }


def main() -> int:
    result = {"engine": "EMULATION", "broken": _run(_BrokenProfile()), "healthy": _run(PlayerProfile())}
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
