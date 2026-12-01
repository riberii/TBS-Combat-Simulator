"""Seeded campaign balance sim (logic only - no rendering, no real time, no real player).

A simple bot plays full runs through the real CombatSystem. Player skill is modelled as a probability of clearing
each QTE/trial (``--skill``); restraint trials are *finished* (not typed) so this measures balance, not QTE
correctness (the unit tests cover that). It is a regression tripwire, not a tuning authority.

Card policies (``--cards``):
    never  abilities only; the V3-comparable default that the balance tripwire (tests/fixtures/balance_baseline_v3.json) pins
    mixed  the bot also plays cards from the starter decks (no drafting)
    draft  V4: the bot plays cards AND drafts after every victory (card / relic / forge / thin choices through the real
           ``offer_draft``), so the V4 content is exercised. Reports which cards were drafted and played.

Usage: python tools/balance_sim.py [--runs N] [--skill 0.75] [--stages 12] [--cards never|mixed|draft] [--json out.json]
"""
from __future__ import annotations

import argparse
import json
import logging
import random
import statistics
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.headless_bootstrap import install_import_stub_if_missing  # noqa: E402

install_import_stub_if_missing()

from core.config import FINAL_STAGE, PlayerClass  # noqa: E402
from core.game_state import GameState, PlayerConfig  # noqa: E402
from systems.card_system import (CARDS, RARITY_WEIGHT, RELICS, TAGS, DraftOption, apply_draft, offer_draft, parse_ref,  # noqa: E402
                                 sanitize_deck, thin_card, transform_card, upgrade_card)
from systems.combat_system import CombatSystem, Phase  # noqa: E402

MAX_STEPS = 4000
RESONANCE_STATS: Counter = Counter()      # counterpoints / canticles over a --resonance sample (empty otherwise)
CARD_POLICIES = ("never", "mixed", "draft")


class CountingCombat(CombatSystem):
    """CombatSystem that tallies every card actually played (used by the draft policy only; behaviour is unchanged)."""
    plays: Counter = Counter()

    def _execute_card(self) -> None:
        entry = self._entry
        if entry is not None and entry.card:
            CountingCombat.plays[parse_ref(entry.card)[0].key] += 1
        super()._execute_card()


# --------------------------------------------------------------------------------------------- draft policy
_PAIR_PARTNERS = {"SETUP": ("STRIKE", "DETONATE"), "STRIKE": ("SETUP", "SILENCE"), "DETONATE": ("SETUP",),
                  "WARD": ("SHIFT",), "SHIFT": ("WARD",), "SILENCE": ("STRIKE",)}


def draft_score(option: DraftOption, deck: list[str], relics: list[str]) -> float:
    """Heuristic value of one draft option. A reference bot, not a tuning authority: it prefers class cards, rarer cards,
    cards whose tags complement the deck (the Counterpoint pairs), relics, and avoids a third copy of anything."""
    if option.kind == "relic":
        return 5.0 if option.key not in relics else 0.0
    if option.kind == "upgrade":
        return 3.5 if any(not r.endswith("+") for r in deck) else 0.0
    if option.kind == "purge":
        return 1.0
    if option.kind == "transform":
        return 0.5
    card = CARDS[option.key]
    score = {"common": 2.0, "rare": 3.0, "epic": 4.0}.get(card.rarity, 1.0)
    score += 1.5 if card.class_key else 0.0
    have = {t for r in deck for t in parse_ref(r)[0].tags}
    score += 0.75 * sum(1 for t in card.tags if any(p in have for p in _PAIR_PARTNERS.get(t, ())))
    score -= 2.0 * max(0, sum(1 for r in deck if r.rstrip("+") == card.key) - 1)
    return score


def run_draft(state: GameState, stage: int, seed: int, tally: Counter) -> None:
    """One post-victory draft for the hero whose turn it is in the rotation (same rule and RNG seeding as main.py)."""
    if not state.players:
        return
    idx = max(0, stage - 1) % len(state.players)
    hero = state.players[idx]
    hero.deck_cards = sanitize_deck(getattr(hero, "deck_cards", []), hero.pclass.name)
    rng = random.Random(f"{seed}|simdraft|{stage}|{idx}")
    options = offer_draft(rng, hero.pclass.name, stage, hero.deck_cards, state.relics)
    best = max(options, key=lambda o: draft_score(o, hero.deck_cards, state.relics), default=None)
    if best is None or draft_score(best, hero.deck_cards, state.relics) <= 0.0:
        return
    if best.kind in ("card", "relic"):
        apply_draft(best, hero.deck_cards, state.relics, rng)
        tally[best.key] += 1
    elif best.kind == "upgrade":
        i = max((j for j, r in enumerate(hero.deck_cards) if not r.endswith("+")),
                key=lambda j: (RARITY_WEIGHT.get(parse_ref(hero.deck_cards[j])[0].rarity, 0) == 0, -RARITY_WEIGHT.get(parse_ref(hero.deck_cards[j])[0].rarity, 0), parse_ref(hero.deck_cards[j])[0].cost))
        upgrade_card(hero.deck_cards, i)
    elif best.kind == "purge":
        i = next((j for j, r in enumerate(hero.deck_cards) if r.rstrip("+") == "brace"), 0)
        thin_card(hero.deck_cards, i)
    else:
        transform_card(hero.deck_cards, 0, hero.pclass.name, rng)


def _kind(e) -> str:
    """Entry kind; the pre-R2 MenuEntry has no ``kind`` so fall back to its label (lets the sim run on both versions)."""
    k = getattr(e, "kind", None)
    if k is not None:
        return k
    return "items" if str(getattr(e, "label", "")).lower().startswith("items") else ""


def _pick(combat: CombatSystem, rng: random.Random, cards: str = "never") -> None:
    hero = combat.active
    if getattr(combat, "menu_mode", "") == "root" and callable(getattr(combat, "legacy_menu", None)):
        combat.menu = combat.legacy_menu()      # the bot plays the V3 flat list: the tripwire baseline predates the JRPG menu
    if getattr(combat, "_sim_in_items", False):
        combat._sim_in_items = False
        opts = [i for i, e in enumerate(combat.menu) if e.enabled and _kind(e) != "back"]
        if opts:
            combat.menu_idx = opts[0]
            combat.handle_key("return")
            return
    low = hero is not None and getattr(hero, "max_hp", 0) and hero.hp / hero.max_hp < 0.45
    if low and rng.random() < 0.6:
        for i, e in enumerate(combat.menu):
            if e.enabled and _kind(e) == "items":
                combat._sim_in_items = True
                combat.menu_idx = i
                combat.handle_key("return")
                return
    skip = ("back", "items", "mulligan") + (("cards",) if cards == "never" else ())
    entries = [(i, e) for i, e in enumerate(combat.menu) if e.enabled and _kind(e) not in skip]
    if not entries:
        entries = [(i, e) for i, e in enumerate(combat.menu) if e.enabled and _kind(e) != "back"]
    if not entries:
        combat.handle_key("escape")
        return
    card_opts = [x for x in entries if _kind(x[1]) == "card"]
    if cards in ("mixed", "draft") and not card_opts and rng.random() < 0.4:
        opener = [x for x in entries if _kind(x[1]) == "cards"]
        if opener:
            combat.menu_idx = opener[0][0]
            combat.handle_key("return")
            return
    dmg = [x for x in entries if _kind(x[1]) == "" and any(w in (x[1].hint or "").lower() for w in ("damage", "deal", "strike", "hit"))]
    if card_opts:
        cdmg = [x for x in card_opts if any(w in (x[1].hint or "").lower() for w in ("damage", "deal"))]
        pool = cdmg or card_opts           # in the card submenu: attack if any attack card is playable
    else:
        pool = dmg or entries
    combat.menu_idx = rng.choice(pool)[0]
    combat.handle_key("return")


def play_fight(state: GameState, rng: random.Random, skill: float, cards: str = "never") -> tuple[bool, int]:
    state.opening_hold = False                  # the V3 tripwire predates Choir's Hold (systems/control.py)
    combat = (CountingCombat if cards == "draft" else CombatSystem)(state)
    steps = 0
    while combat.phase not in (Phase.VICTORY, Phase.DEFEAT) and steps < MAX_STEPS:
        steps += 1
        if state.resonance.enabled and combat.phase is Phase.MENU and combat.can_cast_canticle():
            key = combat.cast_canticle()        # the reference bot casts as soon as the meter is full (turn-free)
            if key:
                RESONANCE_STATS["canticles_" + key] += 1
        if combat.phase is Phase.MENU:
            _pick(combat, rng, cards)
        elif combat.phase is Phase.TARGET:
            combat.handle_key("return")
        elif combat.phase is Phase.QTE:
            q = combat.qte
            if q is not None and not q.done:
                q.finish(rng.random() < skill)
            combat.update(0.0)
        else:
            combat.update(1.0)
    if state.resonance.enabled:
        RESONANCE_STATS["fights"] += 1
    return combat.phase is Phase.VICTORY, steps


def play_run(party: list[PlayerClass], seed: int, skill: float, stages: int, difficulty: str = "Normal", cards: str = "never",
             drafted: "Counter | None" = None, resonance: bool = False) -> dict:
    rng = random.Random(seed * 7919 + 13)
    state = GameState(seed=seed)
    state.new_run([PlayerConfig(f"H{i}", c) for i, c in enumerate(party)], difficulty, endless=False)
    state.resonance.enabled = resonance
    reached, rounds = 0, 0
    for stage in range(1, stages + 1):
        state.spawn_encounter()
        won, steps = play_fight(state, rng, skill, cards)
        rounds += steps
        if not won or not state.party_alive:
            return {"won": False, "stage": stage, "steps": rounds, "stuck": steps >= MAX_STEPS}
        state.claim_victory()
        state.rest_party()
        if cards == "draft":
            run_draft(state, stage, seed, drafted if drafted is not None else Counter())
        reached = stage
    return {"won": True, "stage": reached, "steps": rounds, "stuck": False}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=6)
    ap.add_argument("--skill", type=float, default=0.75)
    ap.add_argument("--stages", type=int, default=FINAL_STAGE)
    ap.add_argument("--cards", choices=CARD_POLICIES, default="never",
                    help="'never' = abilities only (comparable with the pre-R2 game; the tripwire policy); 'mixed' = the bot also "
                         "plays cards; 'draft' = plays cards and drafts after every victory (exercises the V4 content)")
    ap.add_argument("--resonance", action="store_true",
                    help="enable the Resonance system (OFF by default until S4) and cast a Canticle whenever the meter is full")
    ap.add_argument("--json", default="")
    a = ap.parse_args(argv)
    logging.disable(logging.CRITICAL)
    classes = list(PlayerClass)
    configs = [("solo " + c.name, [c]) for c in classes] + [
        ("trio WARRIOR+WITCH+ANGEL", [PlayerClass.WARRIOR, PlayerClass.WITCH, PlayerClass.ANGEL]),
        ("trio TANK+ROGUE+KITSUNE", [PlayerClass.TANK, PlayerClass.ROGUE, PlayerClass.KITSUNE]),
        ("trio VAMPIRE+DRAGONKIN+ANGEL", [PlayerClass.VAMPIRE, PlayerClass.DRAGONKIN, PlayerClass.ANGEL]),
    ]
    rows, stuck, errors = [], 0, 0
    drafted: Counter = Counter()
    CountingCombat.plays = Counter()
    RESONANCE_STATS.clear()
    print(f"balance_sim: skill={a.skill} runs/config={a.runs} stages={a.stages} cards={a.cards} resonance={'on' if a.resonance else 'off'}")
    print(f"{'party':32s} {'clear%':>7s} {'avg stage':>9s} {'median':>7s}")
    for label, party in configs:
        res = []
        for s in range(a.runs):
            try:
                res.append(play_run(party, 1000 + s, a.skill, a.stages, cards=a.cards, drafted=drafted, resonance=a.resonance))
            except Exception as exc:  # noqa: BLE001 - a crash is a finding, report it
                errors += 1
                print(f"  ERROR {label} seed {1000 + s}: {type(exc).__name__}: {exc}")
        stuck += sum(r["stuck"] for r in res)
        if res:
            clear = 100.0 * sum(r["won"] for r in res) / len(res)
            st = [r["stage"] for r in res]
            rows.append({"party": label, "clear_pct": clear, "avg_stage": statistics.mean(st), "median_stage": statistics.median(st), "runs": len(res)})
            print(f"{label:32s} {clear:6.0f}% {statistics.mean(st):9.1f} {statistics.median(st):7.1f}")
    print(f"errors={errors} stuck_fights={stuck}")
    out = {"skill": a.skill, "rows": rows, "errors": errors, "stuck": stuck}
    if a.resonance:
        print("resonance: " + ", ".join(f"{k}={v}" for k, v in sorted(RESONANCE_STATS.items())))
        out["resonance"] = dict(sorted(RESONANCE_STATS.items()))
    if a.cards == "draft":
        from systems import card_data_v4
        new_cards = {s["key"] for s in card_data_v4.CARD_SPECS}
        new_relics = {s["key"] for s in card_data_v4.RELIC_SPECS}
        picked_cards = {k for k in drafted if k in CARDS}
        picked_relics = {k for k in drafted if k in RELICS}
        played = set(CountingCombat.plays)
        print(f"draft policy: V4 cards drafted {len(picked_cards & new_cards)}/{len(new_cards)}, "
              f"V4 cards played {len(played & new_cards)}/{len(new_cards)}, V4 relics taken {len(picked_relics & new_relics)}/{len(new_relics)}")
        never = sorted(new_cards - played)
        if never:
            print("  V4 cards never played in this sample: " + ", ".join(never))
        out["draft"] = {"v4_cards_drafted": sorted(picked_cards & new_cards), "v4_cards_played": sorted(played & new_cards),
                        "v4_relics_taken": sorted(picked_relics & new_relics),
                        "plays": dict(sorted(CountingCombat.plays.items())), "picks": dict(sorted(drafted.items()))}
    if a.json:
        Path(a.json).write_text(json.dumps(out, indent=1))
    return 1 if (errors or stuck) else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
