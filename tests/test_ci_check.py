"""tools/ci_check.py helpers: evidence labelling, unittest summary parsing, balance tripwire, table honesty."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools import ci_check as ci  # noqa: E402
from tools import pygame_flavour as pf  # noqa: E402


def _rows(parties):
    return {"errors": 0, "stuck": 0, "rows": [
        {"party": p, "clear_pct": c, "avg_stage": a, "median_stage": m, "runs": 6} for p, c, a, m in parties]}


class LabelTests(unittest.TestCase):
    def test_only_genuine_pygame_ce_is_labelled_real(self) -> None:
        self.assertEqual(ci.logic_label(pf.REAL), "REAL")
        for flavour in (pf.STUB, pf.EMULATION, pf.MISSING):
            self.assertEqual(ci.logic_label(flavour), "STUB")


class ParseTests(unittest.TestCase):
    def test_ok_with_skips(self) -> None:
        info = ci.parse_unittest_summary("....\n\nRan 339 tests in 14.4s\n\nOK (skipped=4)\n")
        self.assertEqual(info, {"ran": 339, "ok": True, "failures": 0, "errors": 0, "skipped": 4})

    def test_plain_ok(self) -> None:
        self.assertTrue(ci.parse_unittest_summary("Ran 5 tests in 0.1s\n\nOK\n")["ok"])

    def test_failures_and_errors(self) -> None:
        info = ci.parse_unittest_summary("Ran 10 tests in 1s\n\nFAILED (failures=2, errors=1, skipped=3)\n")
        self.assertEqual((info["ok"], info["failures"], info["errors"], info["skipped"]), (False, 2, 1, 3))

    def test_garbage_is_not_ok(self) -> None:
        info = ci.parse_unittest_summary("Traceback (most recent call last): ...")
        self.assertFalse(info["ok"])
        self.assertEqual(info["ran"], 0)


class BalanceTripwireTests(unittest.TestCase):
    BASE = _rows([("solo WARRIOR", 0.0, 5.0, 4.0), ("trio A", 50.0, 11.8, 12.0)])

    def test_identical_is_quiet(self) -> None:
        self.assertEqual(ci.compare_balance(self.BASE, self.BASE), [])

    def test_any_change_trips_at_zero_tolerance(self) -> None:
        moved = _rows([("solo WARRIOR", 0.0, 5.2, 4.0), ("trio A", 50.0, 11.8, 12.0)])
        problems = ci.compare_balance(self.BASE, moved)
        self.assertEqual(len(problems), 1)
        self.assertIn("avg_stage 5 -> 5.2", problems[0])

    def test_tolerance_allows_small_drift_only(self) -> None:
        moved = _rows([("solo WARRIOR", 0.0, 5.2, 4.0), ("trio A", 50.0, 11.8, 12.0)])
        self.assertEqual(ci.compare_balance(self.BASE, moved, tolerance=0.25), [])
        self.assertTrue(ci.compare_balance(self.BASE, moved, tolerance=0.1))

    def test_errors_stuck_and_missing_parties_trip(self) -> None:
        bad = _rows([("solo WARRIOR", 0.0, 5.0, 4.0)])
        bad["errors"], bad["stuck"] = 1, 2
        problems = " | ".join(ci.compare_balance(self.BASE, bad))
        self.assertIn("1 simulation error", problems)
        self.assertIn("2 stuck", problems)
        self.assertIn("trio A: missing", problems)

    def test_stored_baseline_matches_the_current_party_list(self) -> None:
        import json
        stored = json.loads(ci.BALANCE_BASELINE.read_text(encoding="utf-8"))
        self.assertEqual(stored["errors"], 0)
        self.assertEqual(stored["stuck"], 0)
        self.assertEqual(len(stored["rows"]), 11)


class TableTests(unittest.TestCase):
    def test_table_never_claims_real_pygame_without_it(self) -> None:
        rows = [ci.Row("x", "STUB", ci.PASS, "ok"), ci.Row("window", "NOT DONE", ci.SKIP, "no pygame")]
        text = ci.render_table(rows, pf.MISSING)
        self.assertIn("REAL pygame-ce was NOT involved", text)
        self.assertIn("all executed checks passed", text)

    def test_a_failure_is_reported_loudly(self) -> None:
        text = ci.render_table([ci.Row("x", "STUB", ci.FAIL, "boom")], pf.STUB)
        self.assertIn("FAILURES PRESENT", text)
        self.assertNotIn("all executed checks passed", text)


if __name__ == "__main__":
    unittest.main()
