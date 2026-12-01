"""The detector that keeps stub/emulation results from being reported as real pygame-ce."""
from __future__ import annotations

import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools import pygame_flavour as pf  # noqa: E402


def _module(**attrs) -> types.ModuleType:
    mod = types.ModuleType("pygame")
    for key, value in attrs.items():
        setattr(mod, key, value)
    return mod


class ClassifyTests(unittest.TestCase):
    def test_nothing_is_missing(self) -> None:
        self.assertEqual(pf.classify(None), pf.MISSING)

    def test_import_only_stub_is_stub(self) -> None:
        stub = _module(Surface=type("Surface", (), {}), font=types.SimpleNamespace())
        self.assertEqual(pf.classify(stub), pf.STUB)

    def test_emulation_is_never_real_even_if_it_looks_complete(self) -> None:
        emu = _module(IS_EMULATION=True, IS_CE=True, __file__="/x/pygame.py", display=object(), mixer=object())
        self.assertEqual(pf.classify(emu), pf.EMULATION)

    def test_complete_pygame_ce_is_real(self) -> None:
        real = _module(IS_CE=True, __file__="/site-packages/pygame/__init__.py", display=object(), mixer=object())
        self.assertEqual(pf.classify(real), pf.REAL)

    def test_classic_pygame_or_partial_modules_are_not_real(self) -> None:
        self.assertEqual(pf.classify(_module(__file__="/x", display=object(), mixer=object())), pf.STUB)  # no IS_CE
        self.assertEqual(pf.classify(_module(IS_CE=True, display=object(), mixer=object())), pf.STUB)  # no __file__
        self.assertEqual(pf.classify(_module(IS_CE="yes", __file__="/x", display=object(), mixer=object())), pf.STUB)


class DetectTests(unittest.TestCase):
    def test_detect_uses_whatever_is_in_sys_modules_and_restores_it(self) -> None:
        saved = sys.modules.get("pygame")
        try:
            sys.modules["pygame"] = _module(IS_EMULATION=True)
            self.assertEqual(pf.detect(), pf.EMULATION)
            self.assertFalse(pf.is_real_pygame_ce())
            sys.modules["pygame"] = _module()
            self.assertEqual(pf.detect(), pf.STUB)
        finally:
            if saved is None:
                sys.modules.pop("pygame", None)
            else:
                sys.modules["pygame"] = saved


if __name__ == "__main__":
    unittest.main()
