"""Drives GameApp through run-mode flows under the DEV-ONLY pygame emulation (NOT real Pygame-ce).

For each run mode it records what the *state* and the *app* believe the mode is at four moments:
  1. right after the run starts,
  2. after an autosave followed by a simulated application restart and "Continue",
  3. which leaderboard record (if any) a straight finish produces,
  4. which leaderboard record (if any) a finish after Continue produces.

It only *observes*; tests/test_run_mode_flow.py holds the expectations. Prints one JSON document on the
last stdout line. Exit code 0 means the script itself ran; it does not mean the modes are correct.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "devpygame"))
sys.path.insert(1, str(ROOT))
os.environ.setdefault("COAC_PREVIEW", "1")
# Never touch a real user profile: redirect every per-user location *before* the game modules are imported.
_SAFE_HOME = tempfile.mkdtemp(prefix="coac_rm_home_")
for _k in ("HOME", "XDG_DATA_HOME", "APPDATA", "LOCALAPPDATA"):
    os.environ[_k] = _SAFE_HOME

import pygame  # noqa: E402

assert getattr(pygame, "IS_EMULATION", False), "this check must run under tools/devpygame, never claim it is real pygame-ce"
pygame.mixer.available = False
import main as game  # noqa: E402
import systems.save_system as _save_system  # noqa: E402

MODES = ("story", "endless", "boss_rush", "arena", "daily", "training")


def _new_app(home: str) -> "game.GameApp":
    # DEFAULT_SAVE_DIR is computed at import time, so point it at this scenario's private directory.
    _save_system.DEFAULT_SAVE_DIR = Path(home) / "saves"
    return game.GameApp()


def _begin(app: "game.GameApp", mode: str) -> None:
    names = [c.name for c in app.classes]
    app.setup.size = 2
    for i, cls in enumerate(("WARRIOR", "WITCH")):
        app.setup.class_idx[i] = names.index(cls)
        app.setup.names[i] = ""
    app.run_mode = mode
    app._start_run("Easy")


def _records(app: "game.GameApp") -> object:
    """Modes of every stored record, or an "ERROR: ..." string when the leaderboard cannot be read."""
    try:
        return [r["mode"] for r in app.leaderboard.records("all", 100)]
    except Exception as exc:  # noqa: BLE001 - this is an observer; report instead of crashing
        return f"ERROR: {type(exc).__name__}: {exc}"


def scenario(mode: str) -> dict:
    out: dict = {"mode": mode}

    # --- straight run: start -> finish ------------------------------------------------------------
    with tempfile.TemporaryDirectory(prefix="coac_rm_a_") as home:
        app = _new_app(home)
        _begin(app, mode)
        out["start_state_mode"] = getattr(app.state, "run_mode", None)
        out["start_state_endless"] = bool(app.state.endless)
        app._finish(True)
        out["records_direct_finish"] = _records(app)

    # --- autosave -> restart -> Continue -> finish ------------------------------------------------
    with tempfile.TemporaryDirectory(prefix="coac_rm_b_") as home:
        app = _new_app(home)
        _begin(app, mode)
        ok = app._save_slot(game.AUTOSAVE_SLOT, "Autosaved")
        out["autosave_ok"] = bool(ok)
        out["saved_payload_mode"] = app.state.to_dict().get("run_mode")
        app2 = _new_app(home)  # simulated application restart: fresh GameApp, same save directory
        out["continue_ok"] = bool(app2._continue_latest())
        out["continued_state_mode"] = getattr(app2.state, "run_mode", None)
        out["continued_app_mode"] = app2.run_mode
        out["continued_state_endless"] = bool(app2.state.endless)
        app2._finish(True)
        out["records_after_continue_finish"] = _records(app2)
    return out


def tutorial_scenario() -> dict:
    with tempfile.TemporaryDirectory(prefix="coac_rm_t_") as home:
        app = _new_app(home)
        app._start_tutorial_fight(app.classes[0])
        out = {"mode": "tutorial_fight", "start_state_mode": getattr(app.state, "run_mode", None),
               "start_app_mode": app.run_mode}
        ok = app._save_slot(game.AUTOSAVE_SLOT, "Autosaved")
        out["autosave_ok"] = bool(ok)
        app2 = _new_app(home)
        out["continue_ok"] = bool(app2._continue_latest())
        out["continued_state_mode"] = getattr(app2.state, "run_mode", None)
        out["continued_app_mode"] = app2.run_mode
        app2._finish(True)
        out["records_after_continue_finish"] = _records(app2)
        return out


def main() -> int:
    result = {"engine": "EMULATION", "scenarios": [scenario(m) for m in MODES]}
    result["scenarios"].append(tutorial_scenario())
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
