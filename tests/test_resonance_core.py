"""S3: pure Resonance rules (systems/resonance.py): Echoes, pairings, cap, expiry, meter, Canticle, serialisation."""
from __future__ import annotations

import json
import unittest

from tools.headless_bootstrap import install_import_stub_if_missing

install_import_stub_if_missing()

from core.ability_tags import ABILITY_TAGS, TAG_VOCABULARY  # noqa: E402
from systems import resonance as R  # noqa: E402
from systems.resonance import Counterpoint, Echo, ResonanceState  # noqa: E402

A, B, C = 1, 2, 3          # hero uids
FOE, FOE2 = 10, 11         # foe uids


def on() -> ResonanceState:
    return ResonanceState(enabled=True)


class PairingTableTests(unittest.TestCase):
    def test_the_table_is_exactly_the_designed_four_pairings(self):
        self.assertEqual(set(R.PAIRINGS.values()), {R.RESONANT_RUPTURE, R.SANCTUARY_VEIL, R.HARMONIC_BLAST, R.STAGGERING_CADENCE})
        self.assertEqual(R.PAIRINGS[("SETUP", "STRIKE")], R.RESONANT_RUPTURE)
        self.assertEqual(R.PAIRINGS[("SETUP", "DETONATE")], R.HARMONIC_BLAST)
        self.assertEqual(R.PAIRINGS[("SILENCE", "STRIKE")], R.STAGGERING_CADENCE)
        self.assertEqual(R.PAIRINGS[("WARD", "SHIFT")], R.SANCTUARY_VEIL)
        self.assertEqual(R.PAIRINGS[("SHIFT", "WARD")], R.SANCTUARY_VEIL, "friendly pairs work in either order")

    def test_every_tag_in_the_table_is_in_the_shared_vocabulary(self):
        for echo_tag, action_tag in R.PAIRINGS:
            self.assertIn(echo_tag, TAG_VOCABULARY)
            self.assertIn(action_tag, TAG_VOCABULARY)
        self.assertTrue(R.ECHO_TAGS <= set(TAG_VOCABULARY))
        self.assertEqual(R.FRIENDLY_TAGS | R.HOSTILE_TAGS, set(TAG_VOCABULARY))
        self.assertFalse(R.FRIENDLY_TAGS & R.HOSTILE_TAGS)

    def test_every_pairing_fires_across_two_different_heroes(self):
        cases = [("SETUP", "STRIKE", R.RESONANT_RUPTURE, FOE), ("SETUP", "DETONATE", R.HARMONIC_BLAST, FOE),
                 ("SILENCE", "STRIKE", R.STAGGERING_CADENCE, FOE), ("WARD", "SHIFT", R.SANCTUARY_VEIL, R.PARTY_SITE),
                 ("SHIFT", "WARD", R.SANCTUARY_VEIL, R.PARTY_SITE)]
        for primer, payoff, kind, site in cases:
            with self.subTest(pair=(primer, payoff)):
                s = on()
                self.assertEqual(s.on_action(A, FOE if site else R.PARTY_SITE, [primer], 1), [])
                self.assertEqual(len(s.echoes), 1)
                fired = s.on_action(B, FOE if site else R.PARTY_SITE, [payoff], 1)
                self.assertEqual(len(fired), 1)
                cp = fired[0]
                self.assertEqual((cp.kind, cp.actor_uid, cp.source_uid, cp.site, cp.echo_tag, cp.action_tag),
                                 (kind, B, A, site, primer, payoff))
                self.assertEqual(s.meter, R.METER_PER_COUNTERPOINT)
                self.assertEqual(s.counterpoints_total, 1)
                self.assertFalse(any(e.tag == primer and e.source_uid == A for e in s.echoes), "the Echo is consumed")

    def test_pairs_that_are_not_in_the_table_never_fire(self):
        for primer in R.ECHO_TAGS:
            for payoff in TAG_VOCABULARY:
                if (primer, payoff) in R.PAIRINGS:
                    continue
                with self.subTest(pair=(primer, payoff)):
                    s = on()
                    site = R.PARTY_SITE if primer in R.FRIENDLY_TAGS else FOE
                    s.on_action(A, site, [primer], 1)
                    self.assertEqual(s.on_action(B, site, [payoff], 1), [])
                    self.assertEqual(s.meter, 0)


class EchoRulesTests(unittest.TestCase):
    def test_a_hero_never_pairs_with_their_own_echo(self):
        for primer, payoff, site in (("SETUP", "STRIKE", FOE), ("WARD", "SHIFT", R.PARTY_SITE), ("SILENCE", "STRIKE", FOE)):
            s = on()
            s.on_action(A, site, [primer], 1)
            self.assertEqual(s.on_action(A, site, [payoff], 2), [], f"{primer}+{payoff} by one hero")
            self.assertEqual(s.meter, 0)
            self.assertEqual(len(s.echoes), 1 + (1 if payoff in R.ECHO_TAGS else 0))

    def test_one_action_cannot_pair_with_itself(self):
        s = on()
        self.assertEqual(s.on_action(A, FOE, ["SETUP", "STRIKE"], 1), [], "rend: leaves SETUP, strikes, no self pairing")
        self.assertEqual([e.tag for e in s.echoes], ["SETUP"])
        s = on()
        self.assertEqual(s.on_action(A, R.PARTY_SITE, ["WARD", "SHIFT"], 1), [])

    def test_payoff_tags_leave_no_echo(self):
        s = on()
        s.on_action(A, FOE, ["STRIKE", "DETONATE"], 1)
        self.assertEqual(s.echoes, [])

    def test_echo_sites_follow_the_tag_kind(self):
        s = on()
        s.on_action(A, FOE, ["SETUP", "WARD"], 1)
        by_tag = {e.tag: e.site for e in s.echoes}
        self.assertEqual(by_tag, {"SETUP": FOE, "WARD": R.PARTY_SITE})

    def test_hostile_tags_need_a_foe(self):
        s = on()
        s.on_action(A, R.PARTY_SITE, ["SETUP", "SILENCE"], 1)
        self.assertEqual(s.echoes, [], "no foe was targeted, so nothing to prime")

    def test_cap_of_three_per_site_evicts_the_oldest(self):
        s = on()
        s.on_action(A, FOE, ["SETUP"], 1)
        s.on_action(B, FOE, ["SILENCE"], 1)
        s.on_action(C, FOE, ["SETUP"], 2)
        self.assertEqual(len(s.echoes_at(FOE)), 3)
        s.drain_changes()
        s.on_action(B, FOE, ["SETUP"], 2)            # a 4th: (SETUP, A, round 1) is the oldest
        here = s.echoes_at(FOE)
        self.assertEqual(len(here), 3)
        self.assertNotIn(Echo("SETUP", A, FOE, 1), here)
        self.assertEqual([c.action for c in s.drain_changes()], ["evict", "add"])

    def test_cap_is_per_site_not_global(self):
        s = on()
        for hero, tag in ((A, "SETUP"), (B, "SILENCE"), (C, "SETUP")):
            s.on_action(hero, FOE, [tag], 1)
            s.on_action(hero, FOE2, [tag], 1)
        s.on_action(A, R.PARTY_SITE, ["WARD"], 1)
        self.assertEqual((len(s.echoes_at(FOE)), len(s.echoes_at(FOE2)), len(s.echoes_at(R.PARTY_SITE))), (3, 3, 1))
        self.assertLessEqual(max(len(s.echoes_at(x)) for x in (FOE, FOE2, R.PARTY_SITE)), R.MAX_ECHOES_PER_SITE)

    def test_never_more_than_three_under_a_random_barrage(self):
        import random
        rng = random.Random(7)
        s = on()
        for rnd in range(1, 60):
            s.on_action(rng.choice((A, B, C)), rng.choice((FOE, FOE2, R.PARTY_SITE)),
                        rng.sample(TAG_VOCABULARY, rng.randint(1, 3)), rnd // 3 + 1)
            s.tick(rnd // 3 + 1)
            for site in (FOE, FOE2, R.PARTY_SITE):
                self.assertLessEqual(len(s.echoes_at(site)), R.MAX_ECHOES_PER_SITE)
            self.assertLessEqual(s.meter, R.METER_MAX)

    def test_repeating_the_same_echo_refreshes_it(self):
        s = on()
        s.on_action(A, FOE, ["SETUP"], 1)
        s.on_action(A, FOE, ["SETUP"], 2)
        self.assertEqual(s.echoes, [Echo("SETUP", A, FOE, 2)])
        self.assertEqual([c.action for c in s.drain_changes()], ["add", "refresh"])

    def test_the_oldest_eligible_echo_is_consumed_first(self):
        s = on()
        s.on_action(A, FOE, ["SETUP"], 1)
        s.on_action(C, FOE, ["SETUP"], 2)
        fired = s.on_action(B, FOE, ["STRIKE"], 2)
        self.assertEqual([cp.source_uid for cp in fired], [A])
        self.assertEqual(s.echoes, [Echo("SETUP", C, FOE, 2)])

    def test_each_tag_and_each_echo_fire_at_most_once(self):
        s = on()
        s.on_action(A, FOE, ["SETUP"], 1)
        s.on_action(C, FOE, ["SILENCE"], 1)
        fired = s.on_action(B, FOE, ["STRIKE"], 1)           # one STRIKE tag: one Counterpoint, the oldest echo (SETUP)
        self.assertEqual([cp.kind for cp in fired], [R.RESONANT_RUPTURE])
        s2 = on()
        s2.on_action(A, FOE, ["SETUP"], 1)
        s2.on_action(C, FOE, ["SETUP"], 1)
        fired = s2.on_action(B, FOE, ["STRIKE", "DETONATE"], 1)   # two payoff tags, two echoes: two Counterpoints
        self.assertEqual(sorted(cp.kind for cp in fired), sorted([R.RESONANT_RUPTURE, R.HARMONIC_BLAST]))
        self.assertEqual(s2.echoes, [])
        self.assertEqual(s2.meter, 2 * R.METER_PER_COUNTERPOINT)

    def test_echoes_on_another_foe_do_not_pair(self):
        s = on()
        s.on_action(A, FOE, ["SETUP"], 1)
        self.assertEqual(s.on_action(B, FOE2, ["STRIKE"], 1), [])

    def test_unknown_tags_and_duplicates_are_ignored(self):
        s = on()
        s.on_action(A, FOE, ["SETUP", "SETUP", "FIREBALL"], 1)
        self.assertEqual(s.echoes, [Echo("SETUP", A, FOE, 1)])


class ExpiryTests(unittest.TestCase):
    def test_an_echo_lives_exactly_two_rounds(self):
        s = on()
        s.on_action(A, FOE, ["SETUP"], 3)
        self.assertEqual(s.tick(3), [])
        self.assertEqual(s.tick(4), [], "still alive in the round after it was made")
        self.assertEqual(len(s.echoes), 1)
        gone = s.tick(5)
        self.assertEqual(gone, [Echo("SETUP", A, FOE, 3)])
        self.assertEqual(s.echoes, [])
        self.assertEqual([c.action for c in s.drain_changes()], ["add", "expire"])

    def test_a_counterpoint_still_fires_in_the_second_round_but_not_the_third(self):
        s = on()
        s.on_action(A, FOE, ["SETUP"], 1)
        s.tick(2)
        self.assertEqual(len(s.on_action(B, FOE, ["STRIKE"], 2)), 1)
        s = on()
        s.on_action(A, FOE, ["SETUP"], 1)
        s.tick(3)
        self.assertEqual(s.on_action(B, FOE, ["STRIKE"], 3), [])

    def test_refreshing_extends_the_life(self):
        s = on()
        s.on_action(A, FOE, ["SETUP"], 1)
        s.on_action(A, FOE, ["SETUP"], 2)
        s.tick(3)
        self.assertEqual(len(s.echoes), 1)
        s.tick(4)
        self.assertEqual(s.echoes, [])

    def test_prune_drops_echoes_on_dead_foes_but_never_the_party_site(self):
        s = on()
        s.on_action(A, FOE, ["SETUP", "WARD"], 1)
        s.on_action(B, FOE2, ["SILENCE"], 1)
        gone = s.prune([FOE2])
        self.assertEqual([e.tag for e in gone], ["SETUP"])
        self.assertEqual({e.tag for e in s.echoes}, {"WARD", "SILENCE"})

    def test_reset_encounter_clears_echoes_and_keeps_the_meter(self):
        s = on()
        s.on_action(A, FOE, ["SETUP"], 1)
        s.on_action(B, FOE, ["STRIKE"], 1)
        s.on_action(A, FOE, ["SETUP"], 2)
        s.reset_encounter()
        self.assertEqual(s.echoes, [])
        self.assertEqual(s.meter, R.METER_PER_COUNTERPOINT)
        self.assertEqual(s.drain_changes(), [])


class MeterAndCanticleTests(unittest.TestCase):
    def _fill(self, s):
        for i in range(R.METER_MAX // R.METER_PER_COUNTERPOINT):
            s.on_action(A, FOE, ["SETUP"], i + 1)
            s.on_action(B, FOE, ["STRIKE"], i + 1)

    def test_four_counterpoints_fill_the_meter_and_it_is_capped(self):
        s = on()
        self._fill(s)
        self.assertEqual(s.meter, R.METER_MAX)
        self.assertTrue(s.canticle_available())
        s.on_action(A, FOE, ["SETUP"], 9)
        s.on_action(B, FOE, ["STRIKE"], 9)
        self.assertEqual(s.meter, R.METER_MAX, "capped")
        self.assertEqual(s.counterpoints_total, 5)

    def test_canticle_needs_a_full_meter_and_resets_it(self):
        s = on()
        self.assertFalse(s.canticle_available())
        self.assertIsNone(s.spend_canticle(["WARRIOR"]))
        self._fill(s)
        key = s.spend_canticle(["WARRIOR", "WITCH"])
        self.assertIn(key, R.CANTICLES)
        self.assertEqual((s.meter, s.canticles_cast), (0, 1))
        self.assertIsNone(s.spend_canticle(["WARRIOR"]))

    def test_manual_choice_overrides_the_party_default(self):
        s = on()
        self._fill(s)
        s.select(R.CANTICLE_REFUGE)
        self.assertEqual(s.spend_canticle(["WARRIOR"]), R.CANTICLE_REFUGE)
        with self.assertRaises(ValueError):
            s.select("OBLIVION")
        s.select("")
        self.assertEqual(s.canticle, "")

    def test_party_mix_picks_a_canticle(self):
        picks = {tuple(party): R.choose_canticle(party) for party in (["WARRIOR"], ["TANK"], ["ANGEL"], ["WITCH", "KITSUNE"], ["TANK", "VAMPIRE"])}
        self.assertTrue(set(picks.values()) <= set(R.CANTICLES))
        self.assertEqual(R.choose_canticle(["WARRIOR"]), R.CANTICLE_RUIN, "pure strikers lean to Ruin")
        self.assertEqual(R.choose_canticle(["TANK"]), R.CANTICLE_REFUGE, "wards and shifts lean to Refuge")
        self.assertEqual(R.choose_canticle([]), R.CANTICLE_RUIN, "an empty party falls back to the first Canticle")
        self.assertEqual(R.choose_canticle(["warrior"]), R.choose_canticle(["WARRIOR"]), "case-insensitive")

    def test_every_class_has_a_deterministic_default(self):
        for cls in ABILITY_TAGS:
            self.assertEqual(R.choose_canticle([cls]), R.choose_canticle([cls]))
            self.assertIn(R.choose_canticle([cls]), R.CANTICLES)

    def test_texts_exist_for_all_three(self):
        self.assertEqual(set(R.CANTICLE_NAMES), set(R.CANTICLES))
        self.assertEqual(set(R.CANTICLE_TEXT), set(R.CANTICLES))
        self.assertEqual(len(R.CANTICLES), 3)


class DisabledTests(unittest.TestCase):
    def test_a_disabled_state_does_nothing_at_all(self):
        s = ResonanceState()
        self.assertFalse(s.enabled, "OFF by default")
        self.assertEqual(s.on_action(A, FOE, ["SETUP"], 1), [])
        self.assertEqual(s.on_action(B, FOE, ["STRIKE"], 1), [])
        self.assertEqual((s.echoes, s.meter, s.counterpoints_total, s.drain_changes()), ([], 0, 0, []))
        self.assertEqual(s.tick(9), [])
        self.assertEqual(s.prune([]), [])
        self.assertFalse(s.canticle_available())
        self.assertTrue(s.is_idle())

    def test_the_default_switch_is_off(self):
        from core.config import RESONANCE_DEFAULT_ENABLED
        self.assertIs(RESONANCE_DEFAULT_ENABLED, False)


class DeterminismTests(unittest.TestCase):
    def _script(self):
        s = on()
        log = []
        seq = [(A, FOE, ["SETUP"]), (B, FOE, ["STRIKE"]), (C, R.PARTY_SITE, ["WARD"]), (A, R.PARTY_SITE, ["SHIFT"]),
               (B, FOE2, ["SILENCE"]), (C, FOE2, ["STRIKE", "DETONATE"]), (A, FOE, ["SETUP", "SILENCE"]), (B, FOE, ["DETONATE"])]
        for rnd, (hero, site, tags) in enumerate(seq, 1):
            log.append([(cp.kind, cp.actor_uid, cp.source_uid, cp.site) for cp in s.on_action(hero, site, tags, rnd // 2 + 1)])
            s.tick(rnd // 2 + 1)
        return log, s.to_dict()

    def test_same_inputs_same_outputs(self):
        self.assertEqual(self._script(), self._script())

    def test_the_module_uses_no_randomness(self):
        import inspect
        src = inspect.getsource(R)
        self.assertNotIn("import random", src)
        self.assertNotIn("random.", src)
        self.assertNotIn("import pygame", src)


class SerialisationTests(unittest.TestCase):
    def _busy(self):
        s = on()
        s.on_action(A, FOE, ["SETUP"], 1)
        s.on_action(B, FOE, ["SILENCE"], 2)
        s.on_action(C, R.PARTY_SITE, ["WARD"], 2)
        s.on_action(B, FOE, ["STRIKE"], 2)
        s.select(R.CANTICLE_UNBINDING)
        return s

    def test_round_trip_keeps_everything(self):
        s = self._busy()
        back = ResonanceState.from_dict(json.loads(json.dumps(s.to_dict())))
        self.assertEqual((back.enabled, back.echoes, back.meter, back.canticle, back.counterpoints_total, back.canticles_cast),
                         (s.enabled, s.echoes, s.meter, s.canticle, s.counterpoints_total, s.canticles_cast))
        self.assertEqual(back.to_dict(), s.to_dict())

    def test_run_saves_leave_echoes_out(self):
        s = self._busy()
        self.assertTrue(s.echoes)
        d = s.to_dict(include_echoes=False)
        self.assertEqual(d["echoes"], [])
        self.assertEqual(d["meter"], s.meter)

    def test_idle_means_nothing_to_save(self):
        self.assertTrue(ResonanceState().is_idle())
        self.assertTrue(on().is_idle())
        self.assertFalse(self._busy().is_idle())

    def test_missing_optional_keys_default(self):
        back = ResonanceState.from_dict({})
        self.assertEqual((back.enabled, back.meter, back.canticle, back.echoes), (False, 0, "", []))

    def test_malformed_blocks_are_rejected_whole(self):
        good = self._busy().to_dict()
        bad = [
            "nope", [], {"enabled": "yes"}, {"meter": -1}, {"meter": R.METER_MAX + 1}, {"meter": True}, {"meter": 2.5},
            {"canticle": "OBLIVION"}, {"counterpoints": -3}, {"echoes": "x"}, {"echoes": [1]},
            {"echoes": [{"tag": "STRIKE", "source": 1, "site": 5, "round": 1}]},                 # payoff tags are never echoes
            {"echoes": [{"tag": "SETUP", "source": 1, "site": 0, "round": 1}]},                   # hostile echo on the party site
            {"echoes": [{"tag": "WARD", "source": 1, "site": 5, "round": 1}]},                    # friendly echo on a foe
            {"echoes": [{"tag": "SETUP", "source": 0, "site": 5, "round": 1}]},
            {"echoes": [{"tag": "SETUP", "source": 1, "site": 5}]},
            {"echoes": [{"tag": "SETUP", "source": 1, "site": 5, "round": 1}] * 4},               # over the cap
            {"echoes": [{"tag": "SETUP", "source": 1, "site": 5, "round": 1}] * 65},
            {**good, "echoes": good["echoes"] + [{"tag": "SETUP", "source": 9, "site": FOE, "round": 1}] * 3},      # 1 existing + 3 = 4 on one site
        ]
        for block in bad:
            with self.subTest(block=str(block)[:70]), self.assertRaises(ValueError):
                ResonanceState.from_dict(block)


if __name__ == "__main__":
    unittest.main()
