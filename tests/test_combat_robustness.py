"""Seeded combat robustness checks (no rendering, no real time).

Random inputs are driven through the real CombatSystem for every class. The same seeds always give the
same run, so a failure is reproducible. These catch crashes, impossible values, endless fights, and
input that changes state while an action is animating.
"""
from __future__ import annotations

import logging
import random
import unittest

from tools.headless_bootstrap import install_import_stub_if_missing

install_import_stub_if_missing()

from core.config import PlayerClass  # noqa: E402
from core.game_state import GameState, PlayerConfig  # noqa: E402
from systems import resonance as R  # noqa: E402
from systems.combat_system import CombatSystem, EventKind, Phase  # noqa: E402

KEYS = ["up", "down", "left", "right", "return", "space", "escape", "a", "d", "w", "s",
        "1", "2", "3", "4", "5", "x", "tab"]
MAX_STEPS = 3000
_FINISHED = (Phase.VICTORY, Phase.DEFEAT)


def _snapshot(state: GameState, combat: CombatSystem):
    return (combat.phase,
            tuple((round(p.hp, 3), round(p.mana, 3), round(p.stamina, 3)) for p in state.players),
            tuple(round(e.hp, 3) for e in state.enemies),
            state.gold)


def _bounds_error(state: GameState):
    for p in state.players:
        for attr in ("hp", "mana", "stamina"):
            value, cap = getattr(p, attr, None), getattr(p, "max_" + attr, None)
            if value is not None and (value < 0 or (cap is not None and value > cap + 1e-6)):
                return f"{p.name} {attr}={value} (max {cap})"
    for e in state.enemies:
        if e.hp < 0 or e.hp > e.max_hp + 1e-6:
            return f"enemy {e.name} hp={e.hp}/{e.max_hp}"
    return None


def _new_fight(seed: int, resonance: bool = False):
    rng = random.Random(seed)
    classes = list(PlayerClass)
    party = rng.sample(classes, rng.choice((1, 2, 3)))
    state = GameState(seed=seed)
    state.new_run([PlayerConfig(f"H{i}", c) for i, c in enumerate(party)],
                  rng.choice(("Easy", "Normal", "Hard")), endless=False)
    state.stage = rng.choice((1, 4, 12))
    state.resonance.enabled = resonance      # set after every rng draw above, so seeds mean the same fight either way
    state.spawn_encounter()
    return rng, party, state, CombatSystem(state)


def _resonance_error(state: GameState, combat: CombatSystem):
    """Invariants of the Resonance state; None when they all hold."""
    res = state.resonance
    if not 0 <= res.meter <= R.METER_MAX:
        return f"meter {res.meter}"
    living = {e.uid for e in state.enemies if e.alive}
    per_site: dict[int, int] = {}
    for echo in res.echoes:
        per_site[echo.site] = per_site.get(echo.site, 0) + 1
        if echo.site != R.PARTY_SITE and echo.site not in living and combat.phase not in _FINISHED:
            return f"echo on a dead or unknown foe {echo.site}"
        if combat.round_no - echo.created_round > R.ECHO_LIFETIME_ROUNDS:
            return f"echo {echo} outlived its {R.ECHO_LIFETIME_ROUNDS} rounds at round {combat.round_no}"
    if any(n > R.MAX_ECHOES_PER_SITE for n in per_site.values()):
        return f"more than {R.MAX_ECHOES_PER_SITE} echoes on one site: {per_site}"
    return None


def _stable_resonance(state: GameState) -> dict:
    """Resonance state with entity uids (a process-wide counter) replaced by party/foe positions."""
    lab = {p.uid: f"H{i}" for i, p in enumerate(state.players)}
    lab.update({e.uid: f"F{i}" for i, e in enumerate(state.enemies)})
    data = state.resonance.to_dict()
    data["echoes"] = [dict(x, source=lab.get(x["source"], x["source"]), site=lab.get(x["site"], x["site"]))
                      for x in data["echoes"]]
    return data


def _drive(seed: int, resonance: bool, cast: bool):
    """One fuzzed fight; returns (state, combat, steps, error-or-None, casts). With ``cast`` the meter is forced full
    now and then and a Canticle is cast whenever the game allows it."""
    rng, party, state, combat = _new_fight(seed, resonance)
    steps = casts = 0
    while combat.phase not in _FINISHED and steps < MAX_STEPS:
        steps += 1
        if cast and combat.phase is Phase.MENU and rng.random() < 0.25:
            state.resonance.meter = R.METER_MAX
            if combat.cast_canticle() is not None:
                casts += 1
        if combat.phase in (Phase.RESOLVE, Phase.ENEMY):
            combat.update(rng.choice((0.05, 0.3, 1.0)))
        elif combat.phase is Phase.QTE:
            combat.update(31.0) if rng.random() < 0.5 else combat.handle_key(rng.choice(KEYS))
        else:
            combat.handle_key(rng.choice(KEYS))
        err = _bounds_error(state) or _resonance_error(state, combat)
        if err:
            return state, combat, steps, f"step {steps}, phase {combat.phase.name}: {err}", casts
    return state, combat, steps, None, casts


class CombatRobustnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        logging.disable(logging.CRITICAL)  # the QTE-stall failsafe logs on purpose

    @classmethod
    def tearDownClass(cls) -> None:
        logging.disable(logging.NOTSET)

    def test_random_fights_finish_with_values_in_range(self) -> None:
        for seed in range(1, 25):
            rng, party, state, combat = _new_fight(seed)
            with self.subTest(seed=seed, party=[c.name for c in party]):
                steps = 0
                while combat.phase not in _FINISHED and steps < MAX_STEPS:
                    steps += 1
                    if combat.phase in (Phase.RESOLVE, Phase.ENEMY):
                        combat.update(rng.choice((0.05, 0.3, 1.0)))
                    elif combat.phase is Phase.QTE:
                        combat.update(31.0) if rng.random() < 0.5 else combat.handle_key(rng.choice(KEYS))
                    else:
                        combat.handle_key(rng.choice(KEYS))
                    self.assertIsNone(_bounds_error(state), f"step {steps}, phase {combat.phase.name}")
                self.assertIn(combat.phase, _FINISHED, "fight never ended")

    def test_input_spam_during_resolution_and_after_the_fight_changes_nothing(self) -> None:
        for seed in range(100, 116):
            rng, party, state, combat = _new_fight(seed)
            with self.subTest(seed=seed, party=[c.name for c in party]):
                steps = 0
                while combat.phase not in _FINISHED and steps < MAX_STEPS:
                    steps += 1
                    if combat.phase in (Phase.RESOLVE, Phase.ENEMY):
                        before = _snapshot(state, combat)
                        for key in KEYS:
                            combat.handle_key(key)
                        self.assertEqual(before, _snapshot(state, combat),
                                         f"keys altered state during {combat.phase.name}")
                        combat.update(rng.choice((0.1, 0.5, 1.0)))
                    elif combat.phase is Phase.QTE:
                        combat.update(31.0)
                    else:
                        combat.handle_key(rng.choice(KEYS))
                self.assertIn(combat.phase, _FINISHED)
                final = _snapshot(state, combat)
                for key in KEYS:
                    combat.handle_key(key)
                combat.update(1.0)
                self.assertEqual(final, _snapshot(state, combat), "state changed after the fight ended")


class ResonanceRobustnessTests(unittest.TestCase):
    """Same fuzz with Resonance ON: no crash, no stuck fight, invariants hold, errors never reach the event log."""

    @classmethod
    def setUpClass(cls) -> None:
        logging.disable(logging.CRITICAL)

    @classmethod
    def tearDownClass(cls) -> None:
        logging.disable(logging.NOTSET)

    def _check(self, seeds, cast):
        total_cp = total_casts = 0
        for seed in seeds:
            state, combat, steps, err, casts = _drive(seed, True, cast)
            with self.subTest(seed=seed, cast=cast):
                self.assertIsNone(err)
                self.assertIn(combat.phase, _FINISHED, "fight never ended (stuck)")
                self.assertEqual([e.text for e in combat.events if e.kind is EventKind.ERROR and "failed;" in e.text], [],
                                 "a guarded hook raised (the QTE-stall failsafe is expected in this fuzz and is not counted)")
            total_cp += state.resonance.counterpoints_total
            total_casts += casts
        return total_cp, total_casts

    def test_random_fights_with_resonance_finish_and_keep_invariants(self) -> None:
        self._check(range(1, 25), cast=False)

    def test_random_fights_with_forced_full_meter_and_canticle_casts(self) -> None:
        _cp, casts = self._check(range(200, 224), cast=True)
        self.assertGreater(casts, 0, "the fuzz never managed to cast a Canticle, so it proves nothing")

    def test_a_fuzzed_fight_is_reproducible_with_resonance_on(self) -> None:
        for seed in (3, 7, 31):
            a = _drive(seed, True, True)
            b = _drive(seed, True, True)
            with self.subTest(seed=seed):
                self.assertEqual(a[2:], b[2:])
                self.assertEqual(_stable_resonance(a[0]), _stable_resonance(b[0]))
                self.assertEqual(_snapshot(a[0], a[1]), _snapshot(b[0], b[1]))

    def test_resonance_off_leaves_no_trace_in_the_fuzz(self) -> None:
        for seed in range(1, 9):
            state, combat, _steps, err, casts = _drive(seed, False, True)   # the fuzz forces a full meter and tries to cast
            with self.subTest(seed=seed):
                self.assertIsNone(err)
                self.assertEqual(casts, 0, "a disabled Resonance must refuse every cast")
                self.assertEqual((state.resonance.echoes, state.resonance.counterpoints_total, state.resonance.canticles_cast), ([], 0, 0))
                self.assertEqual([e for e in combat.events if e.kind in (EventKind.ECHO, EventKind.COUNTERPOINT, EventKind.CANTICLE)], [])

    def test_the_fuzz_does_produce_echoes_and_counterpoints(self) -> None:
        """Guard against a vacuous fuzz: across the seeds at least some Echoes and Counterpoints must actually happen."""
        cp = 0
        echoes = 0
        for seed in range(1, 25):
            state, combat, *_ = _drive(seed, True, False)
            cp += state.resonance.counterpoints_total
            echoes += sum(1 for e in combat.events if e.kind is EventKind.ECHO and e.data.get("action") == "add")
        self.assertGreater(echoes, 0)
        self.assertGreater(cp, 0)


if __name__ == "__main__":
    unittest.main()
