"""Generate the V4 save fixtures (``tests/fixtures/saves_v4``) with the code that INTRODUCED the ``resonance`` block.

  python3 tools/make_save_fixtures_v4.py --out tests/fixtures/saves_v4 --parent-commit ad6f97d

Policy (SAVE_FORMAT.md): a fixture is generated once, by the code that introduced the format it records, and is then
frozen. ``tests/test_save_fixtures_v4.py`` checks the sha256 of every file against ``MANIFEST.json`` so an accidental
regeneration with newer code is caught. Do NOT regenerate these when the block changes later: add ``saves_v5`` instead.

The Resonance state in each file is produced by really playing cards in the real ``CombatSystem`` (stub pygame, no
window), so the Counterpoints, meter and Canticle choice are what the game itself writes. Evidence label: STUB.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.headless_bootstrap import install_import_stub_if_missing  # noqa: E402

install_import_stub_if_missing()

from core.config import PlayerClass  # noqa: E402
from core.game_state import GameState, PlayerConfig  # noqa: E402
from systems import resonance as R  # noqa: E402
from systems.combat_system import CombatSystem, Phase  # noqa: E402
from systems.save_system import SaveManager  # noqa: E402


class _Player:
    """Plays chosen cards through the real menu so the Resonance hooks fire exactly as in a game."""

    def __init__(self, state: GameState) -> None:
        state.stage = 1
        state.spawn_encounter()
        for p in state.players:
            p.max_hp = p.hp = 10 ** 5
        for f in state.enemies:
            f.max_hp = f.hp = 10 ** 6
        self.state = state
        self.combat = CombatSystem(state)
        self.combat.rng.random = lambda: 0.99          # no critical hits: the fixture content must not depend on luck

    def play(self, hero, card_ref: str, min_round: int = 0) -> None:
        c = self.combat
        for _ in range(4000):
            if c.phase is Phase.MENU and c.active is hero and c.round_no >= min_round:
                break
            if c.phase is Phase.MENU:
                c._finish_turn()
            elif c.phase is Phase.QTE:
                c.update(60.0)
            else:
                c.update(0.5)
        else:
            raise RuntimeError("never reached the hero's turn")
        hero.stamina, hero.mana = hero.max_stamina, hero.max_mana
        c._battle_for(hero).hand = [card_ref]
        c._open_cards()
        entry = next(m for m in c.menu if m.kind == "card" and m.card == card_ref)
        c._activate(entry)
        if c.phase is Phase.TARGET:
            c.target_idx = 0
            c.handle_key("return")


def _party(seed: int, classes, difficulty: str = "Normal") -> GameState:
    st = GameState(seed=seed)
    st.new_run([PlayerConfig(f"H{i}", cls) for i, cls in enumerate(classes)], difficulty, endless=False)
    return st


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--parent-commit", required=True, help="commit the working tree was based on (recorded in the manifest)")
    args = ap.parse_args(argv)
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    logging.disable(logging.CRITICAL)

    manifest: dict = {
        "generated_by": "tools/make_save_fixtures_v4.py",
        "introduced_in": "roadmap S3 (resonance block, payload version 2)",
        "parent_commit": args.parent_commit,
        "note": ("Written by the code that introduced the optional `resonance` block. Frozen: never regenerate with newer "
                 "code (add saves_v5 for a later format). `expect` is what the loader must give back."),
        "saves": {},
    }

    def make(name: str, state: GameState, *, note: str) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            SaveManager(tmp).save(1, state)
            shutil.copyfile(Path(tmp) / "slot1.json", out / f"{name}.json")
        game = state.to_dict()
        manifest["saves"][name] = {
            "note": note,
            "expect": {
                "payload_version": game["version"], "stage": game["stage"], "seed": game["seed"], "gold": game["gold"],
                "in_encounter": game["in_encounter"], "classes": [p["class"] for p in game["players"]],
                "has_resonance_block": "resonance" in game, "resonance": game.get("resonance"),
            },
            "sha256": hashlib.sha256((out / f"{name}.json").read_bytes()).hexdigest(),
        }

    # 1. Resonance never used and left OFF: the block must be absent (a V3-shaped payload at version 2).
    st = _party(4001, (PlayerClass.WARRIOR, PlayerClass.WITCH))
    st.stage = 3
    make("resonance_off_no_block", st, note="default run: Resonance OFF and idle, so no `resonance` block is written")

    # 2. ON but idle: only the switch is remembered.
    st = _party(4002, (PlayerClass.TANK, PlayerClass.ROGUE))
    st.resonance.enabled = True
    st.stage = 2
    make("resonance_on_idle", st, note="Resonance enabled, nothing played yet: block with meter 0")

    # 3. Real play: Resonant Rupture then Staggering Cadence, between fights (meter 50, Refuge chosen).
    st = _party(4003, (PlayerClass.WARRIOR, PlayerClass.VAMPIRE))
    st.resonance.enabled = True
    drive = _Player(st)
    a, b = st.players
    drive.play(a, "mark_prey")
    drive.play(b, "strike", min_round=1)         # SETUP then STRIKE -> Resonant Rupture
    drive.play(a, "disrupt", min_round=2)
    drive.play(b, "strike", min_round=3)         # SILENCE then STRIKE -> Staggering Cadence
    st.resonance.select(R.CANTICLE_REFUGE)
    st.enemies.clear()                            # the fight is over; the run saves at a fight boundary
    st.stage = 1
    make("resonance_meter_half_refuge", st, note="two real Counterpoints played, meter 50, Canticle of Refuge selected; saved between fights")

    # 4. Full meter, Ruin chosen, three-hero party, mid-run state.
    st = _party(4004, (PlayerClass.WARRIOR, PlayerClass.VAMPIRE, PlayerClass.TANK), "Hard")
    st.resonance.enabled = True
    st.stage = 6
    st.gold = 410
    st.resonance.meter = R.METER_MAX
    st.resonance.counterpoints_total = 4
    st.resonance.canticles_cast = 1
    st.resonance.select(R.CANTICLE_RUIN)
    make("resonance_full_meter_ruin_trio", st, note="full meter, Canticle of Ruin selected, one Canticle already cast, 3 heroes")

    # 5. Saved while an encounter is live with Echoes on the board: Echoes are per-fight and must not be written.
    st = _party(4005, (PlayerClass.WARRIOR, PlayerClass.VAMPIRE))
    st.resonance.enabled = True
    drive = _Player(st)
    a, b = st.players
    drive.play(a, "mark_prey")
    assert st.resonance.echoes, "the fixture needs a live Echo"
    make("resonance_saved_mid_fight_with_echoes", st, note="saved mid-encounter with a live Echo; the file must hold no Echoes")

    (out / "MANIFEST.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {len(manifest['saves'])} fixtures to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
