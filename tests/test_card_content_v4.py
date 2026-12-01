"""S2 content layer: registry, validators, per-class pools, unlock hook, the 24 new cards and 6 new relics (real combat)."""
from __future__ import annotations

import logging
import random
import unittest
from unittest import mock

from tools.headless_bootstrap import install_import_stub_if_missing

install_import_stub_if_missing()

from core.config import PlayerClass  # noqa: E402
from core.game_state import GameState, PlayerConfig  # noqa: E402
from entities.base_entity import Status  # noqa: E402
from entities.enemy import Intent, IntentKind  # noqa: E402
from entities.player import Restraint  # noqa: E402
from systems import card_data_v4  # noqa: E402
from systems import card_system as cs  # noqa: E402
from systems.card_system import (CARDS, MIN_CLASS_CARDS, RELIC_HOOKS, RELICS, TAGS, Card, Relic, card_from_spec,  # noqa: E402
                                 card_pool, class_cards, draft_weight, effective_cost, offer_draft, parse_ref, register_card,
                                 register_relic, relic_pool, sanitize_deck, shared_cards, starter_deck, transform_card,
                                 validate_cards, validate_relics)
from systems.combat_system import CombatSystem, EventKind, Phase  # noqa: E402

V4_CARDS = [card_from_spec(s).key for s in card_data_v4.CARD_SPECS]
V4_RELICS = [s["key"] for s in card_data_v4.RELIC_SPECS]
CLASSES = [pc.name for pc in PlayerClass]


# ----------------------------------------------------------------------------- helpers (same shape as tests/test_cards.py)
def _fight(classes=(PlayerClass.WARRIOR,), seed=9, stage=2, relics=(), min_foes=1):
    st = GameState(seed=seed)
    st.new_run([PlayerConfig(f"H{i}", c) for i, c in enumerate(classes)], "Normal", endless=False)
    st.relics = list(relics)
    while True:
        st.stage = stage - 1
        st.spawn_encounter()
        if len(st.enemies) >= min_foes or stage > 14:
            break
        stage += 1
    c = CombatSystem(st)
    c.rng.random = lambda: 0.99                        # no crits: damage comparisons are exact
    return st, c


def _ready(c, hero, limit=3000):
    for _ in range(limit):
        if c.phase is Phase.MENU and c.active is hero:
            return True
        if c.phase in (Phase.VICTORY, Phase.DEFEAT):
            return False
        if c.phase in (Phase.MENU, Phase.TARGET):
            c.handle_key("return")
        elif c.phase is Phase.QTE:
            c.update(60.0)
        else:
            c.update(0.5)
    return False


def _fill(hero):
    hero.stamina = hero.max_stamina
    hero.mana = hero.max_mana
    for attr, value in (("rage", 80), ("lucidity", 80.0), ("spirit", 80), ("blood", 80), ("heat", 80)):
        if hasattr(hero, attr):
            setattr(hero, attr, value)


def _set_hand(c, hero, refs):
    cb = c._battle_for(hero)
    cb.hand = list(refs)
    return cb


def _play(c, hero, ref, target_idx=0):
    c._open_cards()
    entry = next(m for m in c.menu if m.kind == "card" and m.card == ref)
    assert entry.enabled, f"{ref} is not payable"
    c._activate(entry)
    if c.phase is Phase.TARGET:
        c.target_idx = target_idx
        c.handle_key("return")


def _setup(cls, relics=(), foes=1, parties=None):
    classes = parties or (PlayerClass[cls],)
    st, c = _fight(classes, relics=relics, min_foes=foes)
    hero = st.players[0]
    assert _ready(c, hero)
    for foe in c.enemies_alive():
        foe.hp = foe.max_hp = 100000
    _fill(hero)
    return st, c, hero


def _dealt(foe):
    return 100000 - foe.hp


class RegistryTests(unittest.TestCase):
    def test_counts_after_the_first_v4_batch(self):
        self.assertEqual(len(CARDS), 48)
        self.assertEqual(len(V4_CARDS), 24)
        self.assertEqual(len(RELICS), 12)
        self.assertEqual(len(V4_RELICS), 6)
        self.assertEqual(len(shared_cards()), 8)
        for cls in CLASSES:
            self.assertGreaterEqual(len(class_cards(cls)), MIN_CLASS_CARDS, cls)

    def test_the_five_thin_classes_now_own_exactly_five(self):
        for cls in ("TANK", "ROGUE", "KITSUNE", "VAMPIRE", "DRAGONKIN"):
            self.assertEqual(len(class_cards(cls)), 5, cls)
        self.assertEqual([len(class_cards(c)) for c in ("WARRIOR", "WITCH", "ANGEL")], [5, 5, 5])

    def test_packs_are_tracked(self):
        self.assertEqual({k for k, p in cs.CARD_PACKS.items() if p == card_data_v4.PACK_NAME}, set(V4_CARDS))
        self.assertEqual({k for k, p in cs.RELIC_PACKS.items() if p == card_data_v4.PACK_NAME}, set(V4_RELICS))
        self.assertEqual(cs.content_counts()["cards"], 48)

    def test_whole_registry_validates(self):
        self.assertEqual(validate_cards(), [])
        self.assertEqual(validate_relics(), [])

    def test_every_new_card_is_tagged_and_every_tag_still_used(self):
        for key in V4_CARDS:
            self.assertTrue(CARDS[key].tags, key)
        self.assertEqual({t for c in CARDS.values() for t in c.tags}, set(TAGS))

    def test_duplicate_registration_is_an_error(self):
        with self.assertRaises(ValueError):
            register_card(CARDS["strike"])
        with self.assertRaises(ValueError):
            register_relic(RELICS["steady_hands"])
        with self.assertRaises(TypeError):
            register_card({"key": "x"})  # type: ignore[arg-type]

    def test_bad_specs_are_rejected_with_the_card_named(self):
        with self.assertRaisesRegex(ValueError, "oops"):
            card_from_spec(dict(key="oops", name="x"))                       # missing fields
        with self.assertRaisesRegex(ValueError, "oops2"):
            card_from_spec({**card_data_v4.CARD_SPECS[0], "key": "oops2", "surprise": 1})   # unknown field

    def test_starting_decks_are_untouched_by_the_new_content(self):
        for cls in CLASSES:
            for ref in starter_deck(cls):
                self.assertNotIn(parse_ref(ref)[0].key, V4_CARDS, f"{cls} starts with a draft-only V4 card")


class ValidatorTests(unittest.TestCase):
    """Each rule must actually fire (a validator that never fails proves nothing)."""

    def _problems_with(self, **overrides):
        base = dict(key="zz_test", name="ZZ Test", ctype="attack", rarity="common", cost_kind="stamina", cost=10, target="enemy",
                    ops=({"op": "damage", "mult": 1.0, "dtype": "PHYSICAL"},), text="Test.", tags=("STRIKE",), class_key="WARRIOR",
                    face="face_blood")
        base.update(overrides)
        card = Card(**base)
        try:
            CARDS[card.key] = card
            return validate_cards()
        finally:
            CARDS.pop(card.key, None)

    def test_a_clean_card_passes(self):
        self.assertEqual(self._problems_with(), [])

    def test_untagged_new_card_fails(self):
        self.assertTrue(any("no tags" in p for p in self._problems_with(tags=())))

    def test_tag_that_no_op_performs_fails(self):
        self.assertTrue(any("tag SILENCE but no op" in p for p in self._problems_with(tags=("STRIKE", "SILENCE"))))

    def test_cost_kind_the_class_does_not_have_fails(self):
        problems = self._problems_with(cost_kind="mana", class_key="KITSUNE")           # the CARD-02 shape
        self.assertTrue(any("could never be played" in p for p in problems), problems)
        self.assertTrue(any("could never be played" in p for p in self._problems_with(cost_kind="rage", class_key=None)))

    def test_gaining_a_pool_the_class_lacks_fails(self):
        ops = ({"op": "damage", "mult": 1.0}, {"op": "gain", "res": "blood", "n": 5})
        self.assertTrue(any("no such pool" in p for p in self._problems_with(ops=ops, class_key="WARRIOR")))

    def test_bad_target_type_cost_rarity_face_and_class(self):
        self.assertTrue(any("unknown target" in p for p in self._problems_with(target="ally")))
        self.assertTrue(any("unknown card type" in p for p in self._problems_with(ctype="ritual")))
        self.assertTrue(any("unknown cost kind" in p for p in self._problems_with(cost_kind="gold")))
        self.assertTrue(any("cost must be" in p for p in self._problems_with(cost=-1)))
        self.assertTrue(any("no art file" in p for p in self._problems_with(face="face_does_not_exist")))
        self.assertTrue(any("unknown class" in p for p in self._problems_with(class_key="BARD")))
        with self.assertRaises(ValueError):
            Card(**{**dict(key="q", name="Q", ctype="attack", rarity="mythic", cost_kind="free", cost=0, target="self", ops=(), text="t")})

    def test_op_parameters_are_checked(self):
        self.assertTrue(any("needs mult" in p for p in self._problems_with(ops=({"op": "damage", "mult": 0},))))
        self.assertTrue(any("unknown op" in p for p in self._problems_with(ops=({"op": "explode"},))))
        self.assertTrue(any("unknown status" in p for p in self._problems_with(ops=({"op": "status", "status": "DOOM", "turns": 1},), tags=("SETUP",))))
        self.assertTrue(any("needs turns" in p for p in self._problems_with(ops=({"op": "mark", "turns": 0},), tags=("SETUP",))))
        self.assertTrue(any("unknown resource" in p for p in self._problems_with(ops=({"op": "damage", "mult": 1}, {"op": "gain", "res": "xp", "n": 1}))))
        self.assertTrue(any("unknown damage type" in p for p in self._problems_with(ops=({"op": "damage", "mult": 1, "dtype": "VOID"},))))

    def test_target_and_effect_must_agree(self):
        self.assertTrue(any("enemy-only op" in p for p in self._problems_with(target="self", ops=({"op": "damage", "mult": 1.0},))))
        self.assertTrue(any("no enemy effect" in p for p in self._problems_with(ops=({"op": "ward", "turns": 1},), tags=("WARD",))))
        self.assertTrue(any("no area effect" in p for p in self._problems_with(target="all", ops=({"op": "ward", "turns": 1},), tags=("WARD",))))

    def test_duplicate_display_name_fails(self):
        self.assertTrue(any("already used" in p for p in self._problems_with(name="Steady Strike")))

    def test_class_floor_fires(self):
        with mock.patch.object(cs, "MIN_CLASS_CARDS", 6):
            problems = validate_cards()
        self.assertEqual(sum("class cards (V4 floor" in p for p in problems), 8)

    def test_legacy_untagged_set_is_frozen_to_real_untagged_cards(self):
        self.assertEqual({k for k, c in CARDS.items() if not c.tags}, set(cs.UNTAGGED_LEGACY))

    def test_relic_validator_requires_a_declared_hook(self):
        r = Relic("zz_relic", "ZZ Relic", "Does something.")
        try:
            RELICS["zz_relic"] = r
            self.assertTrue(any("no entry in RELIC_HOOKS" in p for p in validate_relics()))
            RELIC_HOOKS["zz_relic"] = "effective_cost"
            self.assertEqual(validate_relics(), [])
        finally:
            RELICS.pop("zz_relic", None)
            RELIC_HOOKS.pop("zz_relic", None)
        self.assertEqual(validate_relics(), [])

    def test_relic_validator_other_rules(self):
        try:
            RELICS["zz_a"] = Relic("zz_a", "Steady Hands", "dup name", "BARD")
            RELIC_HOOKS["zz_a"] = "x"
            problems = validate_relics()
            self.assertTrue(any("already used" in p for p in problems))
            self.assertTrue(any("unknown class" in p for p in problems))
            RELIC_HOOKS["zz_ghost"] = "x"
            self.assertTrue(any("unknown relic zz_ghost" in p for p in validate_relics()))
        finally:
            for d in (RELICS, RELIC_HOOKS):
                d.pop("zz_a", None)
                d.pop("zz_ghost", None)
        self.assertEqual(validate_relics(), [])


class PoolAccessorTests(unittest.TestCase):
    def test_class_and_shared_pools_partition_the_registry(self):
        keys = [c.key for c in shared_cards()] + [c.key for cls in CLASSES for c in class_cards(cls)]
        self.assertEqual(sorted(keys), sorted(CARDS))
        for cls in CLASSES:
            self.assertEqual({c.key for c in card_pool(cls)}, {c.key for c in shared_cards() + class_cards(cls) if c.rarity != "signature"})

    def test_relic_pool_respects_class_and_ownership(self):
        self.assertIn("hymnal_of_chains", {r.key for r in relic_pool("ANGEL")})
        self.assertNotIn("hymnal_of_chains", {r.key for r in relic_pool("WARRIOR")})
        owned = {r.key for r in relic_pool("WARRIOR")}
        self.assertEqual(relic_pool("WARRIOR", owned), [])
        self.assertEqual(len(relic_pool("WARRIOR")), 11)
        self.assertEqual(len(relic_pool("ANGEL")), 12)

    def test_rarity_weights_cover_every_rarity_and_rise_with_depth(self):
        self.assertEqual(set(cs.RARITY_WEIGHT), set(cs.RARITIES))
        rare = CARDS["disrupt"]
        common = CARDS["strike"]
        self.assertGreater(draft_weight(rare, 10, []), draft_weight(rare, 1, []))
        self.assertEqual(draft_weight(common, 10, []), draft_weight(common, 1, []), "commons do not scale with depth")
        self.assertGreater(draft_weight(CARDS["rending_cleave"], 1, []), draft_weight(common, 1, []), "class cards are favoured")
        self.assertLess(draft_weight(common, 1, ["strike"] * 3), draft_weight(common, 1, ["strike"] * 2))

    def test_new_cards_actually_get_offered(self):
        """Every V4 card is reachable through the real draft for its class (a card that never appears is dead content)."""
        for cls in CLASSES:
            seen = set()
            for seed in range(900):
                for o in offer_draft(random.Random(seed), cls, 6, starter_deck(cls), []):
                    if o.kind == "card":
                        seen.add(o.key)
            expected = {c.key for c in class_cards(cls) if c.key in V4_CARDS}
            self.assertTrue(expected <= seen, f"{cls}: never offered {sorted(expected - seen)}")

    def test_drafts_stay_reproducible_with_the_bigger_pool(self):
        for cls in CLASSES:
            for seed in range(30):
                a = offer_draft(random.Random(seed), cls, 4, starter_deck(cls), ["steady_hands"])
                b = offer_draft(random.Random(seed), cls, 4, starter_deck(cls), ["steady_hands"])
                self.assertEqual(a, b)
                self.assertEqual(len({(o.kind, o.key) for o in a}), len(a))


class UnlockHookTests(unittest.TestCase):
    def test_default_hook_is_open(self):
        for c in CARDS.values():
            self.assertTrue(cs.is_unlocked(c))
            self.assertTrue(cs.is_unlocked(c, object()))

    def test_a_locked_card_is_never_offered_or_transformed_into(self):
        locked = set(V4_CARDS)
        hook = lambda card, profile: card.key not in locked           # noqa: E731
        for cls in CLASSES:
            self.assertFalse({c.key for c in card_pool(cls, None, hook)} & locked)
            for seed in range(200):
                for o in offer_draft(random.Random(seed), cls, 5, starter_deck(cls), [], unlocked=hook):
                    if o.kind == "card":
                        self.assertNotIn(o.key, locked)
                deck = starter_deck(cls)
                transform_card(deck, 0, cls, random.Random(seed), unlocked=hook)
                self.assertNotIn(deck[0], locked)

    def test_hook_receives_the_profile(self):
        calls = []
        sentinel = object()
        offer_draft(random.Random(1), "WITCH", 3, starter_deck("WITCH"), [], profile=sentinel,
                    unlocked=lambda card, profile: calls.append(profile) or True)
        self.assertTrue(calls)
        self.assertTrue(all(p is sentinel for p in calls))

    def test_patching_the_module_hook_is_honoured_without_touching_draft_code(self):
        """Mastery (S8) will replace ``is_unlocked``; the draft must call whatever is there at call time."""
        with mock.patch.object(cs, "is_unlocked", lambda card, profile=None: card.class_key is None):
            for cls in CLASSES:
                self.assertTrue(all(c.class_key is None for c in card_pool(cls)))
                for seed in range(60):
                    for o in offer_draft(random.Random(seed), cls, 5, starter_deck(cls), []):
                        if o.kind == "card":
                            self.assertIsNone(CARDS[o.key].class_key)
        self.assertTrue(any(c.class_key for c in card_pool("WITCH")))

    def test_locking_everything_never_crashes_or_hangs(self):
        deny = lambda card, profile: False                            # noqa: E731
        for seed in range(40):
            opts = offer_draft(random.Random(seed), "ROGUE", 3, starter_deck("ROGUE"), [], unlocked=deny)
            self.assertLessEqual(len(opts), 3)
            self.assertTrue(all(o.kind != "card" for o in opts))
        deck = starter_deck("ROGUE")
        before = list(deck)
        msg = transform_card(deck, 0, "ROGUE", random.Random(1), unlocked=deny)
        self.assertEqual(deck, before)
        self.assertIn("nothing to transform", msg)

    def test_main_passes_the_profile_to_the_draft(self):
        import inspect
        import main
        self.assertIn("profile=", inspect.getsource(main.GameApp._start_draft))


class SaveCompatTests(unittest.TestCase):
    def test_new_refs_survive_sanitize_and_old_decks_are_unchanged(self):
        deck = starter_deck("TANK") + ["shield_slam", "hold_the_line+", "taunting_blow", "bastion_breaker+"]
        self.assertEqual(sanitize_deck(deck, "TANK"), deck)
        old = starter_deck("KITSUNE")
        self.assertEqual(sanitize_deck(old, "KITSUNE"), old)
        self.assertEqual(sanitize_deck(old + ["not_a_card"], "KITSUNE"), old)

    def test_deck_with_new_cards_round_trips_through_a_save(self):
        st = GameState(seed=5)
        st.new_run([PlayerConfig("T", PlayerClass.TANK), PlayerConfig("V", PlayerClass.VAMPIRE)], "Normal", endless=False)
        st.players[0].deck_cards = starter_deck("TANK") + ["shield_slam", "hold_the_line+"]
        st.players[1].deck_cards = starter_deck("VAMPIRE") + ["mist_form", "sanguine_feast+"]
        st.relics = ["bloodstone_locket", "ironbound_psalter"]
        restored = GameState.from_dict(st.to_dict())
        self.assertEqual(restored.players[0].deck_cards, st.players[0].deck_cards)
        self.assertEqual(restored.players[1].deck_cards, st.players[1].deck_cards)
        self.assertEqual(restored.relics, ["bloodstone_locket", "ironbound_psalter"])


# ----------------------------------------------------------------------------- the 24 cards in real combat
class NewCardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        logging.disable(logging.CRITICAL)

    @classmethod
    def tearDownClass(cls):
        logging.disable(logging.NOTSET)

    def play(self, cls, ref, foes=1, parties=None, prep=None, upgraded=False):
        st, c, hero = _setup(cls, foes=foes, parties=parties)
        foe = c.enemies_alive()[0]
        if prep:
            prep(c, hero, foe)
        key = ref + ("+" if upgraded else "")
        _set_hand(c, hero, [key])
        before = {"hp": hero.hp, "foe": foe.hp, "stamina": hero.stamina, "mana": hero.mana}
        for attr in ("rage", "spirit", "blood", "heat", "bastion", "lucidity"):
            if hasattr(hero, attr):
                before[attr] = getattr(hero, attr)
        _play(c, hero, key)
        return st, c, hero, foe, before

    # ---- Warrior
    def test_bloodied_edge(self):
        _st, _c, hero, foe, b = self.play("WARRIOR", "bloodied_edge")
        self.assertEqual(hero.hp, b["hp"] - 8)
        self.assertGreater(_dealt(foe), 0)
        self.assertGreaterEqual(hero.rage, min(100, b["rage"] + 20))

    def test_shatter_guard(self):
        _st, _c, _h, foe, _b = self.play("WARRIOR", "shatter_guard")
        self.assertIn(Status.EXPOSED, foe.statuses)
        self.assertGreater(_dealt(foe), 0)

    # ---- Tank
    def test_shield_slam(self):
        _st, _c, hero, foe, b = self.play("TANK", "shield_slam")
        self.assertEqual(hero.bastion, min(hero.BASTION_MAX, b["bastion"] + 1))
        self.assertGreater(_dealt(foe), 0)

    def test_hold_the_line_wards_the_whole_living_party(self):
        _st, c, hero, _foe, _b = self.play("TANK", "hold_the_line", parties=(PlayerClass.TANK, PlayerClass.WITCH, PlayerClass.ROGUE))
        for ally in c.players_alive():
            self.assertIn(Status.WARDED, ally.statuses, ally.name)

    def test_taunting_blow(self):
        _st, _c, hero, foe, _b = self.play("TANK", "taunting_blow")
        self.assertIn(Status.EXPOSED, foe.statuses)
        self.assertIn(Status.PROVOKE, hero.statuses)

    def test_bastion_breaker_silences_a_charge_and_hits(self):
        def prep(c, hero, foe):
            foe.intent = Intent(IntentKind.CHARGE)
        _st, c, _h, foe, _b = self.play("TANK", "bastion_breaker", prep=prep)
        self.assertEqual(c.intent_preview(foe).label, "Staggered")
        self.assertGreater(_dealt(foe), 0)

    # ---- Rogue
    def test_shiv_flurry_hits_twice_and_cashes_a_mark_once(self):
        _st, c, _h, foe, _b = self.play("ROGUE", "shiv_flurry", prep=lambda c, h, f: f.add_status(Status.MARK, 3))
        self.assertNotIn(Status.MARK, foe.statuses)
        hits = [e for e in c.events if e.kind in (EventKind.DAMAGE, EventKind.CRIT) and e.uid == foe.uid and not e.data.get("burn")]
        self.assertEqual(len(hits), 2)

    def test_smoke_bomb_wards_sheds_aggro_and_draws(self):
        st, c, hero = _setup("ROGUE")
        hero.aggro = 50.0
        cb = _set_hand(c, hero, ["smoke_bomb"])
        _play(c, hero, "smoke_bomb")
        self.assertIn(Status.WARDED, hero.statuses)
        self.assertLess(hero.aggro, 50.0)
        self.assertGreaterEqual(len(cb.hand), 1)

    def test_exploit_weakness_consumes_statuses_for_more_damage(self):
        _s, _c, _h, plain, _b = self.play("ROGUE", "exploit_weakness")
        def prep(c, hero, foe):
            foe.add_status(Status.MARK, 3)
            foe.add_status(Status.BURN, 2)
            foe.burn_power = 3
        _s, _c, _h, loaded, _b = self.play("ROGUE", "exploit_weakness", prep=prep)
        self.assertGreater(_dealt(loaded), _dealt(plain) * 1.6)
        self.assertNotIn(Status.MARK, loaded.statuses)
        self.assertNotIn(Status.BURN, loaded.statuses)

    def test_garrote(self):
        def prep(c, hero, foe):
            foe.intent = Intent(IntentKind.CHARGE)
        _st, c, _h, foe, _b = self.play("ROGUE", "garrote", prep=prep)
        self.assertEqual(c.intent_preview(foe).label, "Staggered")
        self.assertGreater(_dealt(foe), 0)

    # ---- Witch / Angel
    def test_mirror_ward(self):
        _st, _c, hero, _f, b = self.play("WITCH", "mirror_ward")
        self.assertEqual(hero.mana, b["mana"] - 8)
        self.assertEqual(hero.statuses[Status.WARDED], 2)

    def test_binding_verdict_marks_and_never_removes_a_chain(self):
        st, c = _fight((PlayerClass.ANGEL,))
        angel = st.players[0]
        angel.restraints.update({Restraint.ANCHOR, Restraint.MANACLES})
        self.assertTrue(_ready(c, angel))
        foe = c.enemies_alive()[0]
        foe.hp = foe.max_hp = 100000
        _fill(angel)
        _set_hand(c, angel, ["binding_verdict"])
        _play(c, angel, "binding_verdict")
        self.assertIn(Status.MARK, foe.statuses)
        self.assertGreater(_dealt(foe), 0)
        self.assertTrue({Restraint.ANCHOR, Restraint.MANACLES} <= angel.restraints)

    # ---- Kitsune (CARD-02: Spirit, not Mana)
    def test_foxfire_familiar_is_finally_playable_and_spends_spirit(self):
        _st, _c, hero, foe, b = self.play("KITSUNE", "foxfire_familiar")
        self.assertEqual(hero.mana, 0)
        self.assertLessEqual(hero.spirit, b["spirit"] - 20 + 3 * 8 + 3 * 8, "spirit was paid (damage may refund a little)")
        self.assertGreater(_dealt(foe), 0)

    def test_kindle_wisp(self):
        _st, _c, _h, foe, _b = self.play("KITSUNE", "kindle_wisp")
        self.assertIn(Status.BURN, foe.statuses)

    def test_illusory_step(self):
        st, c, hero = _setup("KITSUNE")
        hero.aggro = 40.0
        hero.spirit = 10
        _set_hand(c, hero, ["illusory_step"])
        _play(c, hero, "illusory_step")
        self.assertEqual(hero.spirit, 20)
        self.assertLess(hero.aggro, 40.0)

    def test_spirit_seal(self):
        def prep(c, hero, foe):
            foe.intent = Intent(IntentKind.CHARGE)
        _st, c, hero, foe, b = self.play("KITSUNE", "spirit_seal", prep=prep)
        self.assertEqual(hero.spirit, b["spirit"] - 15)
        self.assertEqual(c.intent_preview(foe).label, "Staggered")
        self.assertIn(Status.EXPOSED, foe.statuses)

    def test_ember_pounce_cashes_statuses(self):
        _s, _c, _h, plain, _b = self.play("KITSUNE", "ember_pounce")
        def prep(c, hero, foe):
            foe.add_status(Status.MARK, 3)
            foe.add_status(Status.BURN, 2)
            foe.burn_power = 3
        _s, _c, hero, loaded, b = self.play("KITSUNE", "ember_pounce", prep=prep)
        self.assertGreater(_dealt(loaded), _dealt(plain) * 1.5)
        # Mark proves the consumption. (Burn is not asserted: a Fire hit on a fire-weak foe re-applies Burn by the
        # normal elemental rule, which is intended and shared by every Fire card.)
        self.assertNotIn(Status.MARK, loaded.statuses)
        self.assertLess(hero.spirit, b["spirit"])

    # ---- Vampire
    def test_blood_scent(self):
        _st, _c, hero, foe, b = self.play("VAMPIRE", "blood_scent")
        self.assertIn(Status.MARK, foe.statuses)
        self.assertGreaterEqual(hero.blood, min(100, b["blood"] + 10) - 0)

    def test_vein_opener(self):
        st, c, hero = _setup("VAMPIRE")
        hero.blood = 20
        foe = c.enemies_alive()[0]
        _set_hand(c, hero, ["vein_opener"])
        _play(c, hero, "vein_opener")
        self.assertGreater(_dealt(foe), 0)
        self.assertGreaterEqual(hero.blood, 20 + 15)

    def test_sanguine_feast_pays_blood_heals_and_cashes_statuses(self):
        def prep(c, hero, foe):
            hero.hp = hero.max_hp - 40
            foe.add_status(Status.MARK, 3)
        _st, _c, hero, foe, b = self.play("VAMPIRE", "sanguine_feast", prep=prep)
        self.assertNotIn(Status.MARK, foe.statuses)
        self.assertGreater(hero.hp, b["hp"])
        self.assertLess(hero.blood, b["blood"], "30 Blood paid (damage refunds at most 10)")

    def test_mist_form(self):
        st, c, hero = _setup("VAMPIRE")
        hero.blood = 60
        hero.aggro = 50.0
        _set_hand(c, hero, ["mist_form"])
        _play(c, hero, "mist_form")
        self.assertEqual(hero.blood, 45)
        self.assertIn(Status.WARDED, hero.statuses)
        self.assertLess(hero.aggro, 50.0)

    # ---- Dragonkin
    def test_drake_hide(self):
        def prep(c, hero, foe):
            hero.hp = hero.max_hp - 30
        _st, _c, hero, _f, b = self.play("DRAGONKIN", "drake_hide", prep=prep)
        self.assertIn(Status.WARDED, hero.statuses)
        self.assertEqual(hero.hp, b["hp"] + 8)

    def test_cinder_brand(self):
        _st, _c, _h, foe, _b = self.play("DRAGONKIN", "cinder_brand")
        self.assertIn(Status.BURN, foe.statuses)
        self.assertGreaterEqual(foe.burn_power, 4)

    def test_searing_pyre_detonates_every_foe(self):
        def prep(c, hero, foe):
            for f in c.enemies_alive():
                f.hp = f.max_hp = 100000
                f.add_status(Status.MARK, 3)
        _st, c, hero, _foe, b = self.play("DRAGONKIN", "searing_pyre", foes=2, prep=prep)
        foes = c.enemies_alive()
        self.assertGreaterEqual(len(foes), 2)
        for f in foes:
            self.assertGreater(_dealt(f), 0)
            self.assertNotIn(Status.MARK, f.statuses)
        self.assertLess(hero.heat, b["heat"])

    def test_tail_sweep(self):
        def prep(c, hero, foe):
            foe.intent = Intent(IntentKind.CHARGE)
        _st, c, _h, foe, _b = self.play("DRAGONKIN", "tail_sweep", prep=prep)
        self.assertEqual(c.intent_preview(foe).label, "Staggered")
        self.assertGreater(_dealt(foe), 0)

    # ---- the safety net: every card in the game, plain and upgraded, through the real combat loop
    def test_every_card_plain_and_upgraded_resolves_without_errors_and_is_deterministic(self):
        for key, card in CARDS.items():
            cls = card.class_key or "WARRIOR"
            for upgraded in (False, True):
                outcomes = []
                for _ in range(2):                                    # same seed twice = same result
                    st, c, hero = _setup(cls, foes=2 if card.target == "all" else 1)
                    foe = c.enemies_alive()[0]
                    ref = key + ("+" if upgraded else "")
                    cb = _set_hand(c, hero, [ref])
                    _play(c, hero, ref)
                    errors = [e.text for e in c.events if e.kind is EventKind.ERROR]
                    self.assertEqual(errors, [], f"{ref}: {errors}")
                    self.assertTrue(ref in cb.discard or ref in cb.exhausted, f"{ref} was not played")
                    outcomes.append((_dealt(foe), hero.hp, sorted(s.name for s in hero.statuses), sorted(s.name for s in foe.statuses)))
                self.assertEqual(outcomes[0], outcomes[1], f"{key} is not deterministic")


class RelicTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        logging.disable(logging.CRITICAL)

    @classmethod
    def tearDownClass(cls):
        logging.disable(logging.NOTSET)

    def test_every_relic_has_a_declared_hook_and_a_description(self):
        for key, r in RELICS.items():
            self.assertTrue(RELIC_HOOKS.get(key), key)
            self.assertTrue(r.text.strip())

    def test_bloodstone_locket_and_mana_lantern_cut_costs(self):
        tithe, _ = parse_ref("crimson_tithe")
        lance, _ = parse_ref("frost_lance")
        self.assertEqual(effective_cost(tithe, False), 10)
        self.assertEqual(effective_cost(tithe, False, ("bloodstone_locket",)), 7)
        self.assertEqual(effective_cost(lance, False, ("mana_lantern",)), effective_cost(lance, False) - 3)
        self.assertEqual(effective_cost(tithe, False, ("mana_lantern",)), 10, "mana lantern leaves HP cards alone")
        self.assertEqual(effective_cost(lance, False, ("bloodstone_locket",)), 12, "locket leaves mana cards alone")
        free, _ = parse_ref("catch_breath")
        self.assertEqual(effective_cost(free, False, ("bloodstone_locket", "mana_lantern")), 0)

    def test_locket_cost_reduction_is_really_paid_in_combat(self):
        st, c, hero = _setup("VAMPIRE", relics=("bloodstone_locket",))
        hp = hero.hp
        foe = c.enemies_alive()[0]
        _set_hand(c, hero, ["crimson_tithe"])
        _play(c, hero, "crimson_tithe")
        # 7 HP paid, 8 healed by the card itself
        self.assertEqual(hero.hp, min(hero.max_hp, hp - 7 + 8))
        self.assertGreater(_dealt(foe), 0)

    def _damage(self, cls, ref, relics, prep=None):
        st, c, hero = _setup(cls, relics=relics)
        foe = c.enemies_alive()[0]
        if prep:
            prep(foe)
        _set_hand(c, hero, [ref])
        _play(c, hero, ref)
        return _dealt(foe), foe, hero

    def test_hunters_monocle_raises_the_mark_bonus_only(self):
        mark = lambda f: f.add_status(Status.MARK, 3)                       # noqa: E731
        base, *_ = self._damage("WARRIOR", "strike", (), mark)
        boosted, *_ = self._damage("WARRIOR", "strike", ("hunters_monocle",), mark)
        self.assertAlmostEqual(boosted / base, 1.75 / 1.5, delta=0.06)
        unmarked_a, *_ = self._damage("WARRIOR", "strike", ())
        unmarked_b, *_ = self._damage("WARRIOR", "strike", ("hunters_monocle",))
        self.assertEqual(unmarked_a, unmarked_b, "no mark, no effect")

    def test_rimed_whetstone_boosts_frost_only(self):
        base, *_ = self._damage("WITCH", "frost_lance", ())
        boosted, *_ = self._damage("WITCH", "frost_lance", ("rimed_whetstone",))
        self.assertGreater(boosted, base)
        self.assertAlmostEqual(boosted / base, 1.2, delta=0.08)
        fire_a, *_ = self._damage("WITCH", "ignite", ())
        fire_b, *_ = self._damage("WITCH", "ignite", ("rimed_whetstone",))
        self.assertEqual(fire_a, fire_b)

    def test_cinder_ledger_extends_burn_from_cards(self):
        _d, foe, _h = self._damage("WITCH", "ignite", ())
        _d, foe2, _h = self._damage("WITCH", "ignite", ("cinder_ledger",))
        self.assertEqual(foe2.statuses[Status.BURN], foe.statuses[Status.BURN] + 1)

    def test_ironbound_psalter_extends_ward_and_guard(self):
        for ref, status in (("brace", Status.WARDED), ("riposte", Status.GUARD)):
            _d, _f, plain = self._damage("WARRIOR", ref, ())
            _d, _f, longer = self._damage("WARRIOR", ref, ("ironbound_psalter",))
            self.assertEqual(longer.statuses[status], plain.statuses[status] + 1, ref)

    def test_psalter_also_extends_party_wards(self):
        st, c, hero = _setup("TANK", relics=("ironbound_psalter",), parties=(PlayerClass.TANK, PlayerClass.WITCH))
        _set_hand(c, hero, ["hold_the_line"])
        _play(c, hero, "hold_the_line")
        for ally in c.players_alive():
            self.assertEqual(ally.statuses[Status.WARDED], 3)

    def test_relics_stack_and_old_relics_still_work(self):
        st, c, hero = _setup("WARRIOR", relics=("steady_hands", "thin_blade", "ironbound_psalter", "hunters_monocle"))
        cb = c._battle_for(hero)
        self.assertEqual(cb.hand_size, cs.HAND_SIZE + 1)
        self.assertEqual(effective_cost(CARDS["strike"], False, cb.relics), 12)


if __name__ == "__main__":
    unittest.main()
