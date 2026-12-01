"""S3: Resonance inside the real CombatSystem (no UI): hooks, effects, events, determinism, Canticles, saves.

Evidence label: STUB (import-only pygame stub, real combat code). Cards are the main driver because they have no QTE."""
from __future__ import annotations

import json
import logging
import unittest

from tools.headless_bootstrap import install_import_stub_if_missing

install_import_stub_if_missing()

from core.config import PlayerClass  # noqa: E402
from core.game_state import GameState, PlayerConfig, SaveDataError  # noqa: E402
from entities.base_entity import Status  # noqa: E402
from entities.enemy import Intent, IntentKind  # noqa: E402
from entities.player import Restraint  # noqa: E402
from systems import resonance as R  # noqa: E402
from systems.combat_system import CombatSystem, EventKind, Phase  # noqa: E402
from systems.resonance_effects import BLAST_SPLASH, REFUGE_BARRIER, RUIN_ATTACK_MULT, RUPTURE_BONUS, VEIL_BARRIER  # noqa: E402

BIG = 10 ** 6


class Harness:
    """A fight with huge HP pools so nothing dies, and helpers to make a chosen hero act on a chosen turn."""

    def __init__(self, classes, *, enabled=True, seed=9, foes=1, patch_rng=True):
        st = GameState(seed=seed)
        st.new_run([PlayerConfig(f"H{i}", cls) for i, cls in enumerate(classes)], "Normal", endless=False)
        st.resonance.enabled = enabled
        stage = 2
        while True:
            st.stage = stage - 1
            st.spawn_encounter()
            if len(st.enemies) >= foes or stage > 14:
                break
            stage += 1
        self.st = st
        self.c = CombatSystem(st)
        if patch_rng:
            self.c.rng.random = lambda: 0.99
        for p in st.players:
            p.max_hp = p.hp = BIG
        for f in st.enemies:
            f.max_hp = f.hp = BIG
        self.heroes = st.players
        self.res = st.resonance

    @property
    def foes(self):
        return self.c.enemies_alive()

    def goto(self, hero, min_round=0, limit=4000):
        c = self.c
        for _ in range(limit):
            if c.phase is Phase.MENU and c.active is hero and c.round_no >= min_round:
                return
            assert c.phase not in (Phase.VICTORY, Phase.DEFEAT), "fight ended"
            if c.phase is Phase.MENU:
                c._finish_turn()                       # pass: a hero we are not interested in does nothing
            elif c.phase is Phase.QTE:
                c.update(60.0)
            else:
                c.update(0.5)
        raise AssertionError("never reached the hero's turn")

    def fill(self, hero):
        hero.stamina, hero.mana = hero.max_stamina, hero.max_mana
        for attr in ("rage", "lucidity", "spirit", "blood", "heat"):
            if hasattr(hero, attr):
                setattr(hero, attr, 80)

    def card(self, hero, ref, target_idx=0, min_round=0):
        self.goto(hero, min_round)
        self.fill(hero)
        cb = self.c._battle_for(hero)
        cb.hand = [ref]
        self.c._open_cards()
        entry = next(m for m in self.c.menu if m.kind == "card" and m.card == ref)
        self.c._activate(entry)
        if self.c.phase is Phase.TARGET:
            self.c.target_idx = target_idx
            self.c.handle_key("return")

    def ability(self, hero, key, target_idx=0, min_round=0):
        self.goto(hero, min_round)
        self.fill(hero)
        self.c._open_menu()                              # ability availability is computed when the menu is built
        entry = next((m for m in self.c.menu if m.ability is not None and m.ability.key == key), None)
        if entry is None:                                   # the JRPG menu keeps class skills under Skill
            self.c._open_skills()
            entry = next(m for m in self.c.menu if m.ability is not None and m.ability.key == key)
        assert entry.enabled and entry.ability.qte is None, key
        self.c._activate(entry)
        if self.c.phase is Phase.TARGET:
            self.c.target_idx = target_idx
            self.c.handle_key("return")

    def labels(self):
        """uid -> stable label. Entity uids come from a process-wide counter, so two identical fights differ in raw uids."""
        out = {p.uid: f"H{i}" for i, p in enumerate(self.heroes)}
        out.update({f.uid: f"F{i}" for i, f in enumerate(self.st.enemies)})
        return out

    def signature(self):
        lab = self.labels()
        norm = lambda v: lab.get(v, v) if isinstance(v, int) and not isinstance(v, bool) and v in lab else v
        events = [(e.kind.value, norm(e.uid), e.amount, e.text, norm(e.source_uid),
                   tuple(sorted((k, str(norm(v))) for k, v in e.data.items()))) for e in self.c.events]
        res = self.res.to_dict()
        res["echoes"] = [dict(x, source=norm(x.get("source")), site=norm(x.get("site"))) for x in res.get("echoes", [])]
        return events, [round(f.hp, 3) for f in self.st.enemies], res

    def events(self, kind, since=0):
        return [e for e in self.c.events[since:] if e.kind is kind]


def two(a=PlayerClass.WARRIOR, b=PlayerClass.VAMPIRE, **kw):
    h = Harness((a, b), **kw)
    return h, h.heroes[0], h.heroes[1]


class QuietBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        logging.disable(logging.CRITICAL)

    @classmethod
    def tearDownClass(cls):
        logging.disable(logging.NOTSET)


class OffByDefaultTests(QuietBase):
    def test_default_state_is_off_and_a_whole_fight_emits_no_resonance_events(self):
        st = GameState(seed=4)
        self.assertFalse(st.resonance.enabled)
        h, a, b = two(enabled=False)
        h.card(a, "mark_prey")
        h.card(b, "strike", min_round=1)
        h.card(a, "disrupt", min_round=2)
        self.assertEqual([e for e in h.c.events if e.kind in (EventKind.ECHO, EventKind.COUNTERPOINT, EventKind.CANTICLE)], [])
        self.assertEqual((h.res.echoes, h.res.meter, h.res.counterpoints_total), ([], 0, 0))
        self.assertFalse(h.c.can_cast_canticle())

    def test_a_disabled_fight_is_event_for_event_the_same_as_before_the_feature(self):
        """With the switch off the Resonance hooks must be invisible: compare against a run where the driver is stubbed out."""
        def run(stub):
            h, a, b = two(enabled=False, patch_rng=False, seed=21)
            if stub:
                for name in ("begin_encounter", "begin_round", "start_action", "note_damage", "finish_action"):
                    setattr(h.c.resonance, name, lambda *args, **kw: [])
            h.card(a, "mark_prey")
            h.card(b, "strike", min_round=1)
            return h.signature()
        self.assertEqual(run(False), run(True))

    def test_the_switch_can_be_turned_on_per_state(self):
        h, a, b = two(enabled=True)
        self.assertTrue(h.res.enabled)


class CounterpointEffectTests(QuietBase):
    def _rupture(self, enabled):
        h, a, b = two(enabled=enabled)
        h.card(a, "mark_prey")
        foe = h.foes[0]
        before = foe.hp
        mark = len(h.c.events)
        h.card(b, "strike")
        return h, a, b, foe, before - foe.hp, mark

    def test_resonant_rupture_adds_a_quarter_and_exposes(self):
        _h, _a, _b, _f, base, _m = self._rupture(False)
        h, a, b, foe, total, mark = self._rupture(True)
        self.assertGreater(base, 0)
        self.assertEqual(total, base + int(base * RUPTURE_BONUS), "same RNG stream, so the base hit is identical")
        self.assertIn(Status.EXPOSED, foe.statuses)
        cps = h.events(EventKind.COUNTERPOINT, mark)
        self.assertEqual(len(cps), 1)
        self.assertEqual((cps[0].data["kind"], cps[0].text, cps[0].source_uid, cps[0].uid), (R.RESONANT_RUPTURE, "Resonant Rupture", b.uid, foe.uid))
        self.assertEqual((cps[0].data["echo_tag"], cps[0].data["action_tag"], cps[0].data["echo_source"]), ("SETUP", "STRIKE", a.uid))
        bonus = [e for e in h.events(EventKind.DAMAGE, mark) if e.data.get("resonance")]
        self.assertEqual([e.amount for e in bonus], [int(base * RUPTURE_BONUS)])
        self.assertEqual(h.res.meter, R.METER_PER_COUNTERPOINT)
        self.assertEqual(h.res.echoes_at(foe.uid), [], "the Echo was consumed")

    def test_the_same_hero_cannot_trigger_their_own_echo(self):
        h, a, b = two()
        h.card(a, "mark_prey")
        before = h.foes[0].hp
        h.card(a, "strike", min_round=2)
        self.assertEqual(h.res.counterpoints_total, 0)
        self.assertEqual(h.events(EventKind.COUNTERPOINT), [])

    def test_solo_heroes_get_no_cross_hero_counterpoints(self):
        h = Harness((PlayerClass.WARRIOR,))
        a = h.heroes[0]
        for rnd, ref in enumerate(("mark_prey", "strike", "disrupt", "strike", "brace", "feint"), 1):
            h.card(a, ref, min_round=rnd)
        self.assertEqual(h.res.counterpoints_total, 0)
        self.assertGreaterEqual(len(h.res.echoes), 1, "solo heroes still leave Echoes (WARD/SHIFT on themselves)")

    def test_expiry_second_round_still_fires_third_does_not(self):
        h, a, b = two()
        h.card(a, "mark_prey")
        r = h.c.round_no
        h.card(b, "strike", min_round=r + 1)
        self.assertEqual(h.res.counterpoints_total, 1, "round r+1: still alive")
        h, a, b = two()
        h.card(a, "mark_prey")
        r = h.c.round_no
        h.card(b, "strike", min_round=r + 2)
        self.assertEqual(h.res.counterpoints_total, 0, "round r+2: expired")
        self.assertTrue(any(e.data["action"] == "expire" for e in h.events(EventKind.ECHO)))

    def test_sanctuary_veil_wards_both_heroes_sheds_threat_and_feeds_a_barrier(self):
        def run(enabled):
            h, a, b = two(PlayerClass.WITCH, PlayerClass.WARRIOR, enabled=enabled)
            h.card(a, "brace")
            a.aggro = b.aggro = 100.0
            h.card(b, "feint", min_round=1)
            return h, a, b
        h0, a0, b0 = run(False)
        h, a, b = run(True)
        self.assertIn(Status.WARDED, b.statuses)
        self.assertNotIn(Status.WARDED, b0.statuses, "feint alone does not ward")
        self.assertLess(b.aggro, b0.aggro)
        self.assertEqual(a.barrier, VEIL_BARRIER, "the Witch's barrier pool gets the points")
        self.assertEqual(a0.barrier, 0)
        cp = h.events(EventKind.COUNTERPOINT)
        self.assertEqual([e.data["kind"] for e in cp], [R.SANCTUARY_VEIL])
        self.assertEqual(cp[0].uid, R.PARTY_SITE)

    def test_veil_also_works_in_the_other_order(self):
        h, a, b = two(PlayerClass.WARRIOR, PlayerClass.TANK)
        h.card(a, "feint")                          # SHIFT first
        h.card(b, "brace", min_round=1)             # then WARD
        self.assertEqual([e.data["kind"] for e in h.events(EventKind.COUNTERPOINT)], [R.SANCTUARY_VEIL])

    def test_harmonic_blast_splashes_to_adjacent_foes_only(self):
        def run(enabled):
            h, a, b = two(enabled=enabled, foes=3)
            self.assertGreaterEqual(len(h.foes), 3, "needs a three-foe encounter")
            h.card(a, "mark_prey", target_idx=1)
            f0, f1, f2 = h.foes[:3]
            before = [f.hp for f in (f0, f1, f2)]
            h.card(b, "break_mark", target_idx=1, min_round=1)
            return [bf - f.hp for bf, f in zip(before, (f0, f1, f2))], h
        base, _ = run(False)
        loss, h = run(True)
        self.assertEqual(base[0], 0)
        self.assertGreater(base[1], 0)
        self.assertEqual(loss[1], base[1])
        self.assertEqual(loss[0], int(base[1] * BLAST_SPLASH))
        self.assertEqual(loss[2], int(base[1] * BLAST_SPLASH))
        self.assertEqual([e.data["kind"] for e in h.events(EventKind.COUNTERPOINT)], [R.HARMONIC_BLAST])

    def test_staggering_cadence_cancels_a_charge(self):
        h, a, b = two()
        h.card(a, "disrupt")
        foe = h.foes[0]
        foe.intent = Intent(IntentKind.CHARGE)         # the foe starts charging after the silence
        h.card(b, "strike", min_round=1)
        self.assertEqual([e.data["kind"] for e in h.events(EventKind.COUNTERPOINT)], [R.STAGGERING_CADENCE])
        self.assertEqual(h.c.intent_preview(foe).label, "Staggered")

    def test_staggering_cadence_suppresses_when_there_is_nothing_to_cancel(self):
        h, a, b = two()
        h.card(a, "disrupt")
        foe = h.foes[0]
        foe.statuses.pop(Status.SUPPRESSED, None)
        foe.intent = Intent(IntentKind.ATTACK)
        h.c._staggered.discard(foe.uid)
        h.card(b, "strike", min_round=1)
        self.assertEqual(h.res.counterpoints_total, 1)
        self.assertIn(Status.SUPPRESSED, foe.statuses)

    def test_abilities_count_too(self):
        h, a, b = two(PlayerClass.VAMPIRE, PlayerClass.WARRIOR)
        h.ability(a, "crimson_mark")                     # SETUP on the foe (ability tag table)
        self.assertEqual([(e.tag, e.site) for e in h.res.echoes], [("SETUP", h.foes[0].uid)])
        before = h.foes[0].hp
        h.ability(b, "cleave", min_round=1)              # STRIKE
        self.assertEqual([e.data["kind"] for e in h.events(EventKind.COUNTERPOINT)], [R.RESONANT_RUPTURE])
        self.assertGreater(before - h.foes[0].hp, 0)

    def test_area_abilities_can_pair_on_several_foes(self):
        h, a, b = two(PlayerClass.VAMPIRE, PlayerClass.WARRIOR, foes=2)
        self.assertGreaterEqual(len(h.foes), 2)
        h.card(a, "mark_prey", target_idx=0)
        h.card(a, "mark_prey", target_idx=1, min_round=1)
        h.ability(b, "sweep", min_round=1)                # STRIKE on every foe
        self.assertGreaterEqual(len(h.events(EventKind.COUNTERPOINT)), 1)
        self.assertEqual(h.res.counterpoints_total, len(h.events(EventKind.COUNTERPOINT)))

    def test_items_never_create_echoes(self):
        h, a, b = two()
        h.goto(a)
        entry = next(m for m in h.c.menu if m.kind == "items")
        h.c._activate(entry)
        item = next((m for m in h.c.menu if m.item is not None and m.enabled), None)
        if item is not None:
            h.c._activate(item)
            if h.c.phase is Phase.TARGET:
                h.c.handle_key("return")
        self.assertEqual(h.res.echoes, [])

    def test_a_dead_foe_drops_its_echoes(self):
        h, a, b = two()
        h.card(a, "mark_prey")
        foe = h.foes[0]
        self.assertTrue(h.res.echoes_at(foe.uid))
        foe.hp = 1
        h.card(b, "strike", min_round=1)               # kills it (the foe had 1 HP)
        self.assertEqual(h.res.echoes_at(foe.uid), [])


class EventAndHookTests(QuietBase):
    def test_new_event_kinds_exist(self):
        self.assertEqual({EventKind.ECHO.value, EventKind.COUNTERPOINT.value, EventKind.CANTICLE.value}, {"echo", "counterpoint", "canticle"})

    def test_echo_events_describe_additions_with_expiry(self):
        h, a, b = two()
        h.card(a, "mark_prey")
        ev = h.events(EventKind.ECHO)
        self.assertEqual(len(ev), 1)
        self.assertEqual((ev[0].data["action"], ev[0].data["tag"], ev[0].uid, ev[0].source_uid), ("add", "SETUP", h.foes[0].uid, a.uid))
        self.assertEqual(ev[0].data["expires_round"], ev[0].data["created_round"] + R.ECHO_LIFETIME_ROUNDS)
        self.assertEqual(ev[0].amount, 1)

    def test_three_heroes_fill_a_foe_to_three_echoes(self):
        h = Harness((PlayerClass.WARRIOR, PlayerClass.VAMPIRE, PlayerClass.TANK))
        a, b, c = h.heroes
        h.card(a, "mark_prey")
        h.card(b, "disrupt", min_round=1)
        h.card(c, "mark_prey", min_round=1)
        self.assertEqual(len(h.res.echoes_at(h.foes[0].uid)), 3)

    def test_a_new_fight_never_inherits_echoes(self):
        h, a, b = two()
        h.card(a, "mark_prey")
        h.res.meter = 50
        self.assertTrue(h.res.echoes)
        fresh = CombatSystem(h.st)
        self.assertEqual(h.res.echoes, [])
        self.assertEqual(h.res.meter, 50, "the meter carries over between fights")

    def test_a_crashing_resonance_hook_never_wedges_combat(self):
        h, a, b = two()
        def boom(*args, **kw):
            raise RuntimeError("boom")
        h.c.resonance.finish_action = boom
        h.card(a, "mark_prey")
        self.assertTrue(any(e.kind is EventKind.ERROR for e in h.c.events))
        self.assertIn(h.c.phase, (Phase.RESOLVE, Phase.MENU, Phase.ENEMY))
        h.card(b, "strike", min_round=1)                    # combat keeps going


class DeterminismTests(QuietBase):
    def _fight(self, seed):
        h = Harness((PlayerClass.WARRIOR, PlayerClass.VAMPIRE, PlayerClass.TANK), seed=seed, patch_rng=False)
        a, b, c = h.heroes
        script = [(a, "mark_prey"), (b, "strike"), (c, "brace"), (a, "feint"), (b, "disrupt"), (c, "strike"), (a, "break_mark"), (b, "mark_prey")]
        for rnd, (hero, ref) in enumerate(script):
            h.card(hero, ref, min_round=rnd // 3)
        return h.signature()

    def test_same_seed_same_events_state_and_resonance(self):
        for seed in (1, 5, 12):
            self.assertEqual(self._fight(seed), self._fight(seed), f"seed {seed}")

    def test_enabling_resonance_does_not_move_the_rng_stream(self):
        """Resonance draws no randomness: the RNG ends in the same state with it on or off."""
        def end_state(enabled):
            h = Harness((PlayerClass.WARRIOR, PlayerClass.VAMPIRE), enabled=enabled, seed=8, patch_rng=False)
            a, b = h.heroes
            h.card(a, "mark_prey"); h.card(b, "strike", min_round=1); h.card(a, "disrupt", min_round=2); h.card(b, "strike", min_round=3)
            return h.st.rng.getstate()
        self.assertEqual(end_state(True), end_state(False))


class CanticleTests(QuietBase):
    def _ready(self, classes, canticle, *, foes=1, **kw):
        h = Harness(classes, foes=foes, **kw)
        h.res.select(canticle)
        h.res.meter = R.METER_MAX
        hero = h.heroes[0]
        h.goto(hero)
        return h, hero

    def test_not_available_without_a_full_meter_or_off_turn(self):
        h = Harness((PlayerClass.WARRIOR, PlayerClass.WITCH))
        h.goto(h.heroes[0])
        self.assertFalse(h.c.can_cast_canticle())
        self.assertIsNone(h.c.cast_canticle())
        h.res.meter = R.METER_MAX
        self.assertTrue(h.c.can_cast_canticle())
        h.c._open_cards()                                  # still the hero's turn, in a sub-menu: allowed? no, only MENU phase
        h.c.phase = Phase.ENEMY
        self.assertFalse(h.c.can_cast_canticle(), "never during the enemy phase")
        self.assertIsNone(h.c.cast_canticle())
        self.assertEqual(h.res.meter, R.METER_MAX, "a refused cast spends nothing")

    def test_disabled_resonance_never_casts(self):
        h = Harness((PlayerClass.WARRIOR,), enabled=False)
        h.res.meter = R.METER_MAX
        h.goto(h.heroes[0])
        self.assertFalse(h.c.can_cast_canticle())
        self.assertIsNone(h.c.cast_canticle())

    def test_ruin_hits_every_foe_without_using_the_turn(self):
        h, hero = self._ready((PlayerClass.WARRIOR, PlayerClass.WITCH), R.CANTICLE_RUIN, foes=2)
        foes = h.foes
        self.assertGreaterEqual(len(foes), 2)
        before = [f.hp for f in foes]
        strongest = max(p.attack_power for p in h.heroes)
        turns, active, phase = h.c._turns_this_round, h.c.active, h.c.phase
        mark = len(h.c.events)
        self.assertEqual(h.c.cast_canticle(), R.CANTICLE_RUIN)
        for f, b in zip(foes, before):
            self.assertEqual(b - f.hp, int(strongest * RUIN_ATTACK_MULT))
        self.assertEqual((h.c._turns_this_round, h.c.active, h.c.phase), (turns, active, phase), "turn-free")
        self.assertEqual((h.res.meter, h.res.canticles_cast), (0, 1))
        ev = h.events(EventKind.CANTICLE, mark)
        self.assertEqual([(e.data["canticle"], e.text, e.uid) for e in ev], [("RUIN", "Canticle of Ruin", hero.uid)])
        self.assertIsNone(h.c.cast_canticle(), "the meter is spent")
        h.card(hero, "strike")                              # the hero can still act normally afterwards

    def test_ruin_can_win_the_fight(self):
        h, hero = self._ready((PlayerClass.WARRIOR,), R.CANTICLE_RUIN)
        for f in h.foes:
            f.hp = 5
        h.c.cast_canticle()
        self.assertIs(h.c.phase, Phase.VICTORY)
        self.assertEqual(h.foes, [])

    def test_refuge_cleanses_wards_and_gives_barrier(self):
        h, hero = self._ready((PlayerClass.WITCH, PlayerClass.WARRIOR), R.CANTICLE_REFUGE)
        witch, warrior = h.heroes
        for hero_ in h.heroes:
            for st in (Status.BURN, Status.EXPOSED, Status.SUPPRESSED, Status.CHILL, Status.SHOCK, Status.EMPOWERED):
                hero_.add_status(st, 3)
        self.assertEqual(h.c.cast_canticle(), R.CANTICLE_REFUGE)
        for hero_ in h.heroes:
            self.assertEqual({s for s in hero_.statuses} & {Status.BURN, Status.EXPOSED, Status.SUPPRESSED, Status.CHILL, Status.SHOCK}, set())
            self.assertIn(Status.EMPOWERED, hero_.statuses, "buffs are kept")
            self.assertGreaterEqual(hero_.statuses[Status.WARDED], 2)
        self.assertEqual(witch.barrier, REFUGE_BARRIER)

    def test_unbinding_frees_angels_and_strips_foe_buffs(self):
        h, hero = self._ready((PlayerClass.ANGEL, PlayerClass.WARRIOR), R.CANTICLE_UNBINDING)
        angel = h.heroes[0]
        angel.restraints.update({Restraint.ANCHOR, Restraint.MANACLES})
        h.c._sync_restraints()                              # the combat's snapshot now knows both chains
        foe = h.foes[0]
        for st in (Status.GUARD, Status.EMPOWERED, Status.WARDED, Status.PROVOKE, Status.BURN):
            foe.add_status(st, 3)
        worn = len(angel.restraints)
        self.assertGreaterEqual(worn, 2)
        mark = len(h.c.events)
        self.assertEqual(h.c.cast_canticle(), R.CANTICLE_UNBINDING)
        self.assertEqual(angel.restraints, set())
        self.assertEqual(set(foe.statuses), {Status.BURN}, "only buffs are stripped, debuffs on the foe stay")
        self.assertEqual(len(h.events(EventKind.RESTRAINT_BROKEN, mark)), worn)

    def test_default_canticle_follows_the_party_when_none_was_chosen(self):
        h = Harness((PlayerClass.TANK,))
        h.res.meter = R.METER_MAX
        h.goto(h.heroes[0])
        self.assertEqual(h.c.cast_canticle(), R.CANTICLE_REFUGE)


class PersistenceTests(QuietBase):
    def _played(self):
        h, a, b = two()
        h.card(a, "mark_prey")
        h.card(b, "strike", min_round=1)
        h.res.select(R.CANTICLE_REFUGE)
        return h

    def test_a_save_at_a_fight_boundary_round_trips_meter_switch_and_canticle(self):
        h = self._played()
        data = json.loads(json.dumps(h.st.to_dict()))
        self.assertIn("resonance", data)
        self.assertEqual(data["resonance"]["echoes"], [], "Echoes are per-fight and never saved")
        back = GameState.from_dict(data)
        self.assertEqual((back.resonance.enabled, back.resonance.meter, back.resonance.canticle, back.resonance.counterpoints_total),
                         (True, R.METER_PER_COUNTERPOINT, R.CANTICLE_REFUGE, 1))
        self.assertEqual(back.to_dict()["resonance"], data["resonance"])
        fresh = CombatSystem(back)                           # a new fight on the loaded run starts clean
        self.assertEqual(back.resonance.echoes, [])
        self.assertEqual(back.resonance.meter, R.METER_PER_COUNTERPOINT)

    def test_echoes_in_a_hand_edited_save_are_discarded_not_trusted(self):
        data = self._played().st.to_dict()
        data["resonance"]["echoes"] = [{"tag": "SETUP", "source": 1, "site": 7, "round": 1}]
        self.assertEqual(GameState.from_dict(data).resonance.echoes, [])

    def test_a_run_that_never_used_resonance_saves_without_the_block(self):
        st = GameState(seed=3)
        st.new_run([PlayerConfig("A", PlayerClass.WARRIOR)], "Normal", endless=False)
        self.assertNotIn("resonance", st.to_dict())
        self.assertEqual(st.to_dict()["version"], 2)

    def test_enabled_but_idle_still_remembers_the_switch(self):
        st = GameState(seed=3)
        st.new_run([PlayerConfig("A", PlayerClass.WARRIOR)], "Normal", endless=False)
        st.resonance.enabled = True
        back = GameState.from_dict(st.to_dict())
        self.assertTrue(back.resonance.enabled)

    def test_v1_and_block_free_payloads_load_idle(self):
        st = GameState(seed=3)
        st.new_run([PlayerConfig("A", PlayerClass.WARRIOR)], "Normal", endless=False)
        data = st.to_dict()
        data["version"] = 1
        back = GameState.from_dict(data)
        self.assertEqual((back.resonance.enabled, back.resonance.meter, back.resonance.echoes), (False, 0, []))

    def test_a_bad_block_is_a_save_error_not_a_crash(self):
        data = self._played().st.to_dict()
        for bad in ({"meter": 999}, "x", {"canticle": "NOPE"}, {"enabled": 1}):
            data2 = dict(data, resonance=bad)
            with self.subTest(bad=bad), self.assertRaises(SaveDataError):
                GameState.from_dict(data2)

    def test_new_run_keeps_the_switch_but_resets_the_meter(self):
        h = self._played()
        h.st.new_run([PlayerConfig("A", PlayerClass.WARRIOR)], "Normal", endless=False)
        self.assertTrue(h.st.resonance.enabled)
        self.assertEqual((h.st.resonance.meter, h.st.resonance.counterpoints_total), (0, 0))


if __name__ == "__main__":
    unittest.main()


class BalanceSimResonanceTests(QuietBase):
    """tools/balance_sim.py --resonance: the switch reaches the sim, the default stays off, and solo parties cannot pair."""

    def test_the_flag_is_opt_in_and_changes_only_parties_that_can_pair(self):
        from tools import balance_sim as sim
        trio = [PlayerClass.TANK, PlayerClass.ROGUE, PlayerClass.KITSUNE]
        sim.RESONANCE_STATS.clear()
        off = [sim.play_run(trio, 1000 + s, 0.75, 4) for s in range(3)]
        self.assertEqual(dict(sim.RESONANCE_STATS), {}, "default runs record nothing")
        solo_off = sim.play_run([PlayerClass.WARRIOR], 1000, 0.75, 4)
        solo_on = sim.play_run([PlayerClass.WARRIOR], 1000, 0.75, 4, resonance=True)
        self.assertEqual(solo_off, solo_on, "a solo hero can never pair with themselves, so nothing may change")
        on = [sim.play_run(trio, 1000 + s, 0.75, 4, resonance=True) for s in range(3)]
        self.assertGreater(sim.RESONANCE_STATS["fights"], 0)
        self.assertEqual([r["stuck"] for r in on], [False] * 3)
        self.assertEqual(len(off), len(on))
        sim.RESONANCE_STATS.clear()
