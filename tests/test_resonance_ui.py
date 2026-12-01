"""Resonance UI state (S4): what is drawn is a function of state; settings persist; every rule has help text."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tools.headless_bootstrap import install_import_stub_if_missing

install_import_stub_if_missing()

from systems import resonance as R  # noqa: E402
from systems.settings_system import DEFAULT_SETTINGS, SettingsError, SettingsStore  # noqa: E402
from ui import resonance_view as V  # noqa: E402


class HudViewTests(unittest.TestCase):
    def test_hidden_when_resonance_off(self):
        self.assertFalse(V.hud_view(R.ResonanceState(enabled=False), ["WITCH"], False).visible)

    def test_meter_fraction_and_ready_flag(self):
        res = R.ResonanceState(enabled=True)
        res.meter = 50
        hv = V.hud_view(res, ["WITCH", "WARRIOR"], False)
        self.assertTrue(hv.visible)
        self.assertAlmostEqual(hv.fraction, 0.5)
        self.assertFalse(hv.ready)
        self.assertTrue(V.hud_view(res, ["WITCH"], True).ready)

    def test_canticle_name_follows_choice(self):
        res = R.ResonanceState(enabled=True)
        res.select(R.CANTICLE_REFUGE)
        self.assertEqual(V.hud_view(res, ["WARRIOR"], False).canticle_name, R.CANTICLE_NAMES[R.CANTICLE_REFUGE])

    def test_meter_is_clamped(self):
        res = R.ResonanceState(enabled=True)
        res.meter = 999
        self.assertEqual(V.hud_view(res, ["WITCH"], False).meter, R.METER_MAX)


class PipTests(unittest.TestCase):
    def test_pips_show_tag_rounds_left_and_hero_slot(self):
        res = R.ResonanceState(enabled=True)
        res.on_action(11, 77, ["SETUP"], 3)
        pips = V.pips_at(res, 77, 3, [10, 11, 12])
        self.assertEqual(len(pips), 1)
        self.assertEqual((pips[0].tag, pips[0].rounds_left, pips[0].source_slot), ("SETUP", R.ECHO_LIFETIME_ROUNDS, 1))
        self.assertEqual(V.pips_at(res, 77, 4, [10, 11, 12])[0].rounds_left, R.ECHO_LIFETIME_ROUNDS - 1)
        self.assertEqual(V.pips_at(res, 77, 99, [11])[0].rounds_left, 0)

    def test_party_and_foe_pips_are_separate(self):
        res = R.ResonanceState(enabled=True)
        res.on_action(1, R.PARTY_SITE, ["WARD"], 1)
        res.on_action(1, 5, ["SILENCE"], 1)
        self.assertEqual([p.tag for p in V.party_pips(res, 1, [1])], ["WARD"])
        self.assertEqual([p.tag for p in V.pips_at(res, 5, 1, [1])], ["SILENCE"])
        self.assertEqual(V.pips_at(res, 6, 1, [1]), [])


class HelpTextTests(unittest.TestCase):
    def test_every_counterpoint_and_canticle_has_text_from_the_rules(self):
        for kind in R.COUNTERPOINT_NAMES:
            self.assertIn(kind, V.COUNTERPOINT_TEXT)
            self.assertTrue(V.counterpoint_tooltip(kind).startswith(R.COUNTERPOINT_NAMES[kind]))
        for key in R.CANTICLES:
            self.assertTrue(R.CANTICLE_TEXT[key])


class SettingsTests(unittest.TestCase):
    def test_defaults_keep_resonance_off_and_pips_on(self):
        self.assertFalse(DEFAULT_SETTINGS["resonance"])
        self.assertTrue(DEFAULT_SETTINGS["resonance_pips"])

    def test_roundtrip_persists_switch_and_hide_pips(self):
        with tempfile.TemporaryDirectory() as d:
            store = SettingsStore(Path(d) / "settings.json")
            data = dict(DEFAULT_SETTINGS)
            data.update(resonance=True, resonance_pips=False)
            store.save(data)
            back = SettingsStore(Path(d) / "settings.json").load()
            self.assertTrue(back["resonance"])
            self.assertFalse(back["resonance_pips"])

    def test_old_settings_file_without_new_keys_still_loads(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "settings.json"
            path.write_text('{"schema": %d, "music_volume": 0.3}' % DEFAULT_SETTINGS["schema"], encoding="utf-8")
            back = SettingsStore(path).load()
            self.assertFalse(back["resonance"])

    def test_non_bool_switch_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            store = SettingsStore(Path(d) / "settings.json")
            bad = dict(DEFAULT_SETTINGS)
            bad["resonance"] = "yes"
            with self.assertRaises(SettingsError):
                store.save(bad)


if __name__ == "__main__":
    unittest.main()


class EventConsumerTests(unittest.TestCase):
    """A real Resonance fight with the UI-side consumers attached: nothing may raise and the visible state must follow."""

    def test_vfx_and_views_follow_a_full_cast(self):
        import logging
        from core.config import PlayerClass
        from systems.combat_system import EventKind
        try:
            from test_resonance_combat import Harness
        except ModuleNotFoundError:
            from tests.test_resonance_combat import Harness
        from ui.vfx import VFX
        logging.disable(logging.CRITICAL)
        try:
            h = Harness((PlayerClass.WARRIOR, PlayerClass.VAMPIRE))
            vfx = VFX({"big": object(), "mid": object()})
            seen = set()
            h.res.meter = R.METER_MAX
            hero = h.heroes[0]
            h.goto(hero)
            self.assertTrue(h.c.can_cast_canticle())
            hud = V.hud_view(h.res, [p.pclass.name for p in h.heroes], h.c.can_cast_canticle())
            self.assertTrue(hud.ready)
            h.c.cast_canticle()
            events = h.c.drain()
            vfx.consume(events)
            seen.update(e.kind for e in events)
            self.assertIn(EventKind.CANTICLE, seen)
            self.assertTrue(any("Canticle" in t.text for t in vfx.toasts))
            hud2 = V.hud_view(h.res, [p.pclass.name for p in h.heroes], h.c.can_cast_canticle())
            self.assertEqual(hud2.meter, 0)
            self.assertFalse(hud2.ready)
        finally:
            logging.disable(logging.NOTSET)

    def test_reduced_motion_suppresses_flash_and_shake_but_keeps_the_toast(self):
        from systems.combat_system import CombatEvent, EventKind
        from ui.vfx import VFX
        vfx = VFX({"big": object(), "mid": object()})
        vfx.reduced_motion = True
        vfx.consume([CombatEvent(EventKind.CANTICLE, uid=1, text="Canticle of Ruin", data={"canticle": "RUIN"}),
                     CombatEvent(EventKind.COUNTERPOINT, uid=2, text="Resonant Rupture", data={"kind": R.RESONANT_RUPTURE})])
        self.assertEqual(vfx.flash, 0.0)
        self.assertEqual(vfx.trauma, 0.0)
        self.assertGreaterEqual(len(vfx.toasts), 1)


class ResonanceSfxTests(unittest.TestCase):
    """Numeric checks only. The sounds are GENERATED and have never been listened to (no audio device here)."""

    def test_new_cues_are_registered_finite_and_not_clipped(self):
        import numpy as np
        from systems import audio_system as A
        rng = __import__("random").Random(1)
        sr = 44100
        for name, lo, hi in (("echo_add", 0.08, 0.5), ("counterpoint", 0.2, 0.9), ("canticle", 0.6, 1.6)):
            self.assertIn(name, A._SFX_SYNTHS)
            buf = np.asarray(A._SFX_SYNTHS[name](sr, rng), dtype=float)
            self.assertEqual(buf.ndim, 2)
            self.assertEqual(buf.shape[1], 2)
            self.assertTrue(np.isfinite(buf).all(), name)
            seconds = buf.shape[0] / sr
            self.assertTrue(lo <= seconds <= hi, (name, seconds))
            peak = float(np.abs(buf).max())
            self.assertTrue(0.05 < peak <= 1.0, (name, peak))
