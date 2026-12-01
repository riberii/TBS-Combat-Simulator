"""One command for the whole local verification suite, with an honest evidence table.

  python tools/ci_check.py              # everything
  python tools/ci_check.py --quick      # skip the slower emulated render + balance checks
  python tools/ci_check.py --json out.json
  python tools/ci_check.py --update-balance-baseline   # only after a DELIBERATE balance change

Every row is labelled with what it can actually prove:

  STATIC     compile / parse / data checks; no game window involved
  STUB       game logic run against the import-only pygame stub (tools/headless_bootstrap.py)
  EMULATION  GameApp driven under the dev-only PIL emulation (tools/devpygame): NOT pygame-ce, NOT a real window
  REAL       run on genuine pygame-ce (only when it is installed; this tool never pretends otherwise)
  NOT DONE   could not run here

The last line states whether REAL pygame-ce was involved. Exit code 0 only when every executed check passed.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Callable, Optional

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools import pygame_flavour  # noqa: E402

BALANCE_BASELINE = ROOT / "tests" / "fixtures" / "balance_baseline_v3.json"
BALANCE_ARGS = ("--runs", "6", "--skill", "0.75")
PASS, FAIL, SKIP = "PASS", "FAIL", "NOT DONE"


@dataclass
class Row:
    check: str
    evidence: str
    result: str
    detail: str = ""
    seconds: float = 0.0
    extra: dict = field(default_factory=dict)


# ---------------------------------------------------------------------------------------- pure helpers (tested)
def logic_label(flavour: str) -> str:
    """Evidence label for game *logic* checks given what ``import pygame`` yields."""
    return "REAL" if flavour == pygame_flavour.REAL else "STUB"


def parse_unittest_summary(output: str) -> dict:
    """Extract counts from a ``unittest`` run. Returns ints for ran/skipped/failures/errors and ok flag."""
    ran = re.search(r"^Ran (\d+) tests?", output, re.M)
    status = re.search(r"^(OK|FAILED)(?: \(([^)]*)\))?\s*$", output, re.M)
    counts = {"failures": 0, "errors": 0, "skipped": 0}
    if status and status.group(2):
        for key, value in re.findall(r"(failures|errors|skipped)=(\d+)", status.group(2)):
            counts[key] = int(value)
    return {"ran": int(ran.group(1)) if ran else 0, "ok": bool(status and status.group(1) == "OK"), **counts}


def compare_balance(baseline: dict, current: dict, tolerance: float = 0.0) -> list[str]:
    """Problems found when comparing a balance_sim JSON result with the stored baseline ([] = tripwire quiet)."""
    problems: list[str] = []
    if current.get("errors", 0):
        problems.append(f"{current['errors']} simulation error(s)")
    if current.get("stuck", 0):
        problems.append(f"{current['stuck']} stuck fight(s)")
    base_rows = {r["party"]: r for r in baseline.get("rows", [])}
    cur_rows = {r["party"]: r for r in current.get("rows", [])}
    for party in sorted(set(base_rows) | set(cur_rows)):
        if party not in cur_rows:
            problems.append(f"{party}: missing from current run")
            continue
        if party not in base_rows:
            problems.append(f"{party}: not in baseline")
            continue
        for key in ("avg_stage", "median_stage", "clear_pct"):
            before, after = float(base_rows[party][key]), float(cur_rows[party][key])
            scale = 1.0 if key != "clear_pct" else 100.0  # tolerance is a fraction of a stage / of 100 %
            if abs(after - before) > tolerance * scale + 1e-9:
                problems.append(f"{party}: {key} {before:g} -> {after:g}")
    return problems


def render_table(rows: list[Row], flavour: str) -> str:
    headers = ("Check", "Evidence", "Result", "Detail", "Sec")
    body = [(r.check, r.evidence, r.result, r.detail, f"{r.seconds:.1f}") for r in rows]
    widths = [max(len(str(x)) for x in col) for col in zip(headers, *body)]
    widths[3] = min(widths[3], 78)

    def fmt(cells) -> str:
        cut = list(cells)
        if len(cut[3]) > widths[3]:
            cut[3] = cut[3][: widths[3] - 1] + "…"
        return "| " + " | ".join(str(c).ljust(w) for c, w in zip(cut, widths)) + " |"

    line = "|-" + "-|-".join("-" * w for w in widths) + "-|"
    out = [fmt(headers), line] + [fmt(b) for b in body]
    real = flavour == pygame_flavour.REAL
    executed_ok = all(r.result in (PASS, SKIP) for r in rows)
    out.append("")
    note = " (tests fall back to the import-only stub)" if flavour == pygame_flavour.MISSING else ""
    out.append(f"pygame in this environment: {flavour}{note}. "
               + ("Real pygame-ce WAS available: STUB rows above were run on it." if real else
                  "REAL pygame-ce was NOT involved in any row: nothing here proves the game runs in a real window."))
    out.append("OVERALL: " + ("all executed checks passed" if executed_ok else "FAILURES PRESENT"))
    return "\n".join(out)


# ---------------------------------------------------------------------------------------------- runners
def _run(args: list[str], timeout: int, cwd: Path = ROOT) -> tuple[int, str, float]:
    start = time.time()
    try:
        proc = subprocess.run([sys.executable, "-B", *args], cwd=cwd, capture_output=True, text=True, timeout=timeout)
        return proc.returncode, (proc.stdout or "") + (proc.stderr or ""), time.time() - start
    except subprocess.TimeoutExpired as exc:
        return 124, f"TIMEOUT after {timeout}s\n{exc.stdout or ''}", time.time() - start


def _last(output: str, n: int = 1) -> str:
    lines = [ln.strip() for ln in output.strip().splitlines() if ln.strip()]
    return " / ".join(lines[-n:])[:200]


def check_compile(flavour: str) -> Row:
    rc, out, sec = _run(["-m", "compileall", "-q", "."], 300)
    return Row("compileall", "STATIC", PASS if rc == 0 else FAIL, "all modules compile" if rc == 0 else _last(out, 3), sec)


def check_unittests(flavour: str) -> Row:
    rc, out, sec = _run(["-m", "unittest", "discover", "-s", "tests"], 900)
    info = parse_unittest_summary(out)
    detail = (f"{info['ran']} tests, {info['failures']} failures, {info['errors']} errors, {info['skipped']} skipped"
              " (some tests drive GameApp in EMULATION subprocesses)")
    ok = rc == 0 and info["ok"] and info["failures"] == 0 and info["errors"] == 0 and info["ran"] > 0
    return Row("unit tests (tests/)", logic_label(flavour), PASS if ok else FAIL, detail, sec, extra=info)


def check_script(label: str, script: str, evidence: str, ok_text: Optional[str] = None, timeout: int = 300,
                 ok_detail: str = "") -> Row:
    rc, out, sec = _run([f"tools/{script}"], timeout)
    ok = rc == 0 and (ok_text is None or ok_text in out)
    return Row(label, evidence, PASS if ok else FAIL, (ok_detail or _last(out, 1)) if ok else _last(out, 3), sec)


def check_asset_audit() -> Row:
    rc, out, sec = _run(["tools/asset_provenance_audit.py", "--check"], 120)
    return Row("asset provenance report current", "STATIC", PASS if rc == 0 else FAIL, _last(out, 2), sec)


def check_balance(flavour: str, update: bool) -> Row:
    with tempfile.TemporaryDirectory() as tmp:
        out_json = Path(tmp) / "balance.json"
        rc, out, sec = _run(["tools/balance_sim.py", *BALANCE_ARGS, "--json", str(out_json)], 600)
        if rc != 0 or not out_json.is_file():
            return Row("balance tripwire", "NUMERIC/" + logic_label(flavour), FAIL, _last(out, 2), sec)
        current = json.loads(out_json.read_text(encoding="utf-8"))
    if update:
        BALANCE_BASELINE.write_text(json.dumps(current, indent=1) + "\n", encoding="utf-8")
        return Row("balance tripwire", "NUMERIC/" + logic_label(flavour), PASS, "BASELINE REWRITTEN (deliberate change)", sec)
    if not BALANCE_BASELINE.is_file():
        return Row("balance tripwire", "NUMERIC/" + logic_label(flavour), FAIL, "no baseline file", sec)
    problems = compare_balance(json.loads(BALANCE_BASELINE.read_text(encoding="utf-8")), current)
    detail = f"{len(current['rows'])} parties identical to V3 baseline, 0 errors, 0 stuck" if not problems else "; ".join(problems[:4])
    return Row("balance tripwire", "NUMERIC/" + logic_label(flavour), FAIL if problems else PASS, detail, sec)


def check_render() -> Row:
    with tempfile.TemporaryDirectory() as tmp:
        rc, out, sec = _run(["tools/render_preview.py", tmp], 600)
        pngs = len(list(Path(tmp).glob("*_emulated.png")))
    ok_lines = len(re.findall(r"\bok\b", out))
    ok = rc == 0 and pngs > 0 and "Traceback" not in out
    return Row("render every screen", "EMULATION", PASS if ok else FAIL,
               f"{pngs} emulated PNGs, {ok_lines} 'ok' lines (not real pygame-ce pixels)" if ok else _last(out, 3), sec)


def check_real_pygame(flavour: str) -> Row:
    if flavour == pygame_flavour.REAL:
        return Row("launch in a real window", "NOT DONE", SKIP, "pygame-ce is installed but this tool does not open a window; "
                   "follow QA/OWNER_FIRST_RUN_CHECKLIST.md")
    return Row("launch in a real window", "NOT DONE", SKIP, "no real pygame-ce here; follow QA/OWNER_FIRST_RUN_CHECKLIST.md")


def run_all(quick: bool, update_balance: bool) -> tuple[list[Row], str]:
    flavour = pygame_flavour.detect()
    steps: list[Callable[[], Row]] = [
        lambda: check_compile(flavour),
        lambda: check_unittests(flavour),
        lambda: check_script("validate_content", "validate_content.py", logic_label(flavour),
                                  ok_detail="classes, abilities, enemies, bosses, halls, cards, trials validate"),
        lambda: check_script("smoke_test (combat->save->leaderboard)", "smoke_test.py", logic_label(flavour), "passed",
                                  ok_detail="seeded fight, rewards, save/load, idempotent leaderboard"),
        lambda: check_asset_audit(),
        lambda: check_script("run-mode flow (6 modes, Continue)", "run_mode_flow_check.py", "EMULATION", '"engine": "EMULATION"',
                                  ok_detail="6 modes + sparring: start, autosave, restart, Continue, finish (observations only)"),
        lambda: check_script("profile-bonus warning flow", "profile_bonus_flow_check.py", "EMULATION", '"engine": "EMULATION"',
                                  ok_detail="run start with a broken and a healthy profile (observations only)"),
    ]
    if not quick:
        steps += [
            lambda: check_script("draft/shrine flow", "draft_flow_check.py", "EMULATION", '"opens": true',
                                  ok_detail="draft pick/skip/forge/back and shrine screens respond"),
            lambda: check_balance(flavour, update_balance),
            check_render,
        ]
    steps.append(lambda: check_real_pygame(flavour))
    rows = []
    for step in steps:
        row = step()
        print(f"  {row.result:8} {row.check}", file=sys.stderr, flush=True)
        rows.append(row)
    return rows, flavour


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--json", default="")
    ap.add_argument("--update-balance-baseline", action="store_true")
    args = ap.parse_args(argv)
    rows, flavour = run_all(args.quick, args.update_balance_baseline)
    print(render_table(rows, flavour))
    if args.json:
        Path(args.json).write_text(json.dumps({"pygame": flavour, "rows": [asdict(r) for r in rows]}, indent=1), encoding="utf-8")
    return 0 if all(r.result in (PASS, SKIP) for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
