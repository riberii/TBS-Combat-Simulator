# TEST_REPORT — Chains of the Abyssal Choir (V3 base; V3.0.1-dev, V4 Part 3 / S3 Resonance core)

## Latest run — Part 4 combat UI rework (2026-11-30)

`python3 tools/ci_check.py`: compileall PASS (STATIC) - unit tests **564 run, 0 failures, 0 errors, 4 skipped** (STUB +
EMULATION; 536 old + 14 `test_combat_ui_layout` + 14 `test_resonance_ui`) - validate_content PASS - smoke PASS - balance tripwire identical to V3
(Resonance OFF) - 37+ emulated PNGs. "Launch in a real window": **NOT DONE**. Emulated renders inspected by hand
(`combat_menu8`, `restraints`): sidebar ends far above the pile counters; gag on the mouth, blindfold on the eyes. Mouse
handling is **not verified** (no test, no real window). The CI run before the sidebar tweak showed 1 failure
(`test_always_visible_sidebar_renders_history_and_all_six_restraint_descriptions`); the sidebar was changed to keep one
description line per restraint instead of editing that test.

## Previous run — V4 Part 3 / roadmap S3 (2026-11-29)

Obtained by running `python3 tools/ci_check.py` (full, not `--quick`) in a Linux container (Python 3.13). **pygame-ce was not
installed (no package access): REAL pygame-ce was involved in no row.** Nothing here shows the game opens a window, looks right
or sounds right, and no human has played Resonance (it is OFF by default and has no UI yet).

| Check | Evidence | Result |
|---|---|---|
| `compileall` | STATIC | PASS |
| `python3 -m unittest discover -s tests` | STUB (+ EMULATION subprocesses) | **536 tests, 0 failures, 0 errors, 4 skipped** (the same 4 that need real pygame-ce) |
| `tools/validate_content.py` | STUB | PASS |
| `tools/smoke_test.py` | STUB | PASS |
| asset provenance report current | STATIC | PASS |
| run-mode flow / profile-bonus flow / draft-shrine flow | EMULATION | PASS (observations only) |
| balance tripwire (strict, `--cards never`, Resonance OFF) | NUMERIC/STUB | PASS: 11 parties identical to the V3 baseline, 0 errors, 0 stuck |
| render every screen | EMULATION | PASS: 37 emulated PNGs (not pygame-ce pixels) |
| launch in a real window | NOT DONE | needs the owner: `QA/OWNER_FIRST_RUN_CHECKLIST.md` |

New S3 tests (counts from running each file alone): `test_resonance_core.py` 37, `test_resonance_combat.py` 38,
`test_save_fixtures_v4.py` 16, and `test_combat_robustness.py` 7 (2 existing + 5 Resonance fuzz). Existing tests were not
weakened; `tests/test_cards.py` was changed in S2 only (explained in that commit).

**Resonance fuzz (STUB).** The same seeded random-input fuzz as the existing robustness test, with Resonance enabled: 24 fights,
plus 24 fights where a full meter is forced and a Canticle is cast whenever the game allows it. Checked every step: HP/mana/
stamina bounds, meter within 0..100, at most 3 Echoes per site, no Echo older than 2 rounds, no Echo on a dead foe, no guarded
hook raising, every fight ends. A guard test asserts the fuzz really produces Echoes, Counterpoints and Canticle casts. Reproducible:
the same seed gives the same events, state and Resonance block (uids compared by position because they come from a global counter).

**Sample runs of `tools/balance_sim.py` (NUMERIC, bot at skill 0.75, 12 runs per party — small, noisy, NOT a balance finding):**

| Policy | Result |
|---|---|
| `--cards never`, Resonance off | 0% clear for all solo parties; trio TANK+ROGUE+KITSUNE 33% (avg stage 11.8); 0 errors, 0 stuck |
| `--cards never --resonance` | every solo party identical to off (a solo hero cannot pair with themselves); trio TANK+ROGUE+KITSUNE 67% (avg 11.9); other trios +0.1–0.3 avg stage; 702 fights, 370 Refuge + 39 Ruin casts; 0 errors, 0 stuck |
| `--cards draft`, Resonance off | 24/24 V4 cards drafted, 21/24 played, 6/6 relics; 0 errors, 0 stuck |

With 12 runs per party a swing from 33% to 67% is 4 of 12 runs against 8 of 12; this says only that Resonance does something in
a trio and nothing breaks. It says nothing about whether the numbers are right.

**Not done / still unproven:** no real pygame-ce run; no human playtest; no audio/visual work (S4); Canticle and Counterpoint
numbers are untuned; Echoes are not saved by design (documented in `SAVE_FORMAT.md`).

---

## Previous run — V4 Part 2 / roadmap S1 (2026-11-16)

Everything in this section was obtained by running `python tools/ci_check.py` in a Linux container (Python 3.13.18, NumPy,
Pillow). **pygame-ce was not installed (no package access): REAL pygame-ce was involved in no row.** Nothing here shows the
game opens a real window, looks right, or sounds right.

| Check | Evidence | Result |
|---|---|---|
| `compileall` | STATIC | PASS |
| `python -m unittest discover -s tests` | STUB (+ EMULATION subprocesses) | **353 tests, 0 failures, 0 errors, 4 skipped** |
| `tools/validate_content.py` | STUB | PASS |
| `tools/smoke_test.py` | STUB | PASS |
| asset provenance report current | STATIC | PASS |
| run-mode flow, 6 modes + sparring (`tools/run_mode_flow_check.py`) | EMULATION | PASS (observations; expectations are in `tests/test_run_mode_flow.py`) |
| profile-bonus warning flow | EMULATION | PASS |
| draft/shrine flow | EMULATION | PASS |
| balance tripwire (`--runs 6 --skill 0.75`, strict) | NUMERIC | PASS: all 11 parties identical to the baseline generated by the pre-change code; 0 errors, 0 stuck |
| render every screen | EMULATION | PASS: 37 emulated PNGs (not pygame-ce pixels) |
| launch in a real window | NOT DONE | needs the owner: `QA/OWNER_FIRST_RUN_CHECKLIST.md` |

**Change from the V3 baseline below (243 tests, 2 errors, 2 skips):** +110 tests; the 2 errors were the stub lacking
`pygame.Surface` / `pygame.mixer`. Those two tests are now `skipUnless` *real* pygame-ce (`tools/pygame_flavour.py`), so
here they are **skipped, not passing** — they have still never run anywhere. The 4 skips are those 2 plus the 2 font-rendering
tests; on a real pygame-ce machine all four should run for the first time.
Also fixed: `tests/test_v2_features.py` only passed when another test module had installed the stub first; every
`tests/test_*.py` now passes when run on its own (checked).

New regression coverage: BUG-01/BUG-03 (`test_run_mode_flow.py`; red on the unfixed code: 23 failures + 1 error), BUG-02
(`test_profile_bonus_warning.py`; verified silent before the fix), `core/run_modes.py` (`test_run_modes.py`), docs truthfulness,
V3 save fixtures generated by the pre-change code (`test_save_fixtures_v3.py`), save payload v2 (`test_save_payload_v2.py`),
`ci_check` helpers and the pygame detector.

**Retracted claims.** `RELEASE_ACCEPTANCE_CHECKLIST.md` and `QA/RELEASE_READINESS.md` state a Windows 11 / Python 3.14.2 /
pygame-ce 2.5.6 test run ("83 passed"). No evidence supports that, `QA/CODEX_HANDOFF.md` says the figure was never re-run and that no
pygame-ce was available, and this report has always said the game was never run on real pygame-ce. Both files now carry a warning banner.

---

## V3 baseline as recorded in V4 Part 1 (kept for comparison)


**Read this first.** Real Pygame-ce could not be installed in the build environment (PyPI, GitHub and apt were blocked), so
**the game was never launched on real Pygame-ce, no real screenshot or recording exists, and no audio was ever listened to.**
Everything below is labelled by what it actually proves.

| Evidence level | Meaning |
|---|---|
| **STATIC** | compile / parse / data validation; no code of the game is run in a window |
| **UNIT (stub)** | `unittest` against real game logic with an import-only Pygame stub (`tools/headless_bootstrap.py`) |
| **EMULATED** | `GameApp` driven under the dev-only PIL emulation of Pygame (`tools/devpygame`), rendered to PNG. Catches Python errors in draw paths and gross layout faults. **Not** a Pygame-ce capture: fonts, blending, scaling and timing differ |
| **NUMERIC** | signal / simulation numbers computed by script |
| **NOT DONE** | real Pygame-ce window, real screenshots, real input timing, audio listening, gameplay feel |

## Environment

Linux container, Python 3, NumPy, Pillow, OpenCV (art extraction only). pygame-ce **absent**. pytest absent (suite is `unittest`).

## Results (final run of the V3 build)

| Check | Level | Result |
|---|---|---|
| `python -m compileall -q .` | STATIC | PASS |
| `python tools/validate_content.py` | STATIC | PASS: 8 classes, 8 sprites, 37 abilities, 8 archetypes, 4 bosses, 12 halls, **24 cards, 19 restraint trials** |
| `python tools/smoke_test.py` | UNIT (stub) | PASS: seed 20261024, 14 turns, score 881, save/load, idempotent leaderboard |
| `python -m unittest discover -s tests` | UNIT (stub) + EMULATED | **243 tests: 239 pass, 2 skipped, 2 errors** (see below) |
| `tools/render_preview.py` (all screens) | EMULATED | renders without exceptions; PNGs named `*_emulated.png` |
| `tools/draft_flow_check.py` | EMULATED | draft screen pick / skip / forge / back flow passes |
| `tools/balance_sim.py` | NUMERIC | no crashes, no stuck fights (tables below) |
| R2 WAV effects (`tests/test_r2_audio.py`) | NUMERIC | no clipping, DC < 0.01, no edge clicks. **Not listened to** |

### The 2 test errors and 2 skips — investigated, not hidden
- `test_v2_features::test_all_skins_palette_changes_render_model` and `::test_tutorial_sparring_fight_launches_for_all_classes` need real `pygame.Surface` / `pygame.mixer`, which the import-only stub does not provide (`AttributeError: module 'pygame' has no attribute 'mixer'`). They are environment errors, not known game defects, and **have not passed in this environment**. Run them on a machine with pygame-ce.
- 2 skips: toast wrapping tests that need real pygame-ce font rendering.

### Test inventory added in R2 (all UNIT (stub) unless stated)
| File | What it proves |
|---|---|
| `test_restraint_trials.py` | every one of 19 trials is solvable by its reference solution at every allowed tier (12 seeds); blind mashing/holding at 8/25/60 Hz never clears any trial; `SpamGuard` fatigue; same seed → same trial; no immediate repeat; boss trials only for their boss; tier scaling monotonic |
| `test_restraint_integration.py` | trials inside real `CombatSystem`: themed selection, tier scaling, visible failure causes, recovery momentum, watchdog, boss trials, save/load |
| `test_intent_blackout.py` | Sensory Deprivation hides enemy intent in the combat preview and on enemy cards (bug reported by the user) |
| `test_skill_perks.py` | ≥6 skill nodes per class (48 total); each has a live runtime hook and changes behaviour; perks survive save/load |
| `test_elements.py` | affinities, statuses (Burn/Chill/Shock/Suppressed/Mark), enemy attack elements, determinism |
| `test_cards.py` | piles, seeded RNG, draw/discard/exhaust/reshuffle, drafts of three, upgrade/thin/transform, relics, tags, dead-hand prevention, Angel cards, save/load, card data validation |
| `test_draft_flow.py` | draft screen and shrine hub/screen flow via subprocess under EMULATION |
| `test_angel_cover.py` | no skin-coloured pixels left in the Fallen Angel's chest region; the cover script is idempotent; art sizes/alpha unchanged |
| `test_shrine.py` | shrine bargains: distinct seeded offers, costs shown and never lethal, refused bargains change nothing, gamble both outcomes, save/load of the once-per-hall flag |
| `test_assets_vfx.py` | every sheet/icon/ring/boss-art path exists and matches its declared grid; `Animation` timing, loop, one-shot, reduced-motion; art-effect lifecycle, cap, missing-art fallback; asset-root path jail |
| `test_r2_audio.py` | NUMERIC checks of the four R2 WAVs and loader errors |
| `test_hand_tray.py` (V3) | card event log is bounded and ordered; pile viewer never reveals draw order; TAB focus, wrap-around cursor, ENTER / number-key play from the tray, unaffordable card refused without losing the turn, Esc from targeting returns to the raised hand (two-foe fight), mulligan key is free and limited, pile viewer cycles/closes and swallows keys, plain menu unchanged without TAB, empty hand refused, focus resets each turn, 9 random keyboard-mashing fights always finish with a valid cursor |
| `test_hand_anim.py` (V3) | layout stays inside the tray for 1-9 cards; peek / raised / pending heights; opening hand dealt from the pile; play spawns a fading ghost; draws don't disturb other cards; mulligan; resync when the hand is edited without events; per-hero cursors; huge dt clamped |

## Balance (NUMERIC, `tools/balance_sim.py --runs 20 --skill 0.75`)

A scripted bot plays the real combat system for 12 stages; skill = probability each QTE/trial is cleared. It is a **regression tripwire, not a tuning authority**: the bot never manages restraints, never reads intents, and never builds a deck.

Reaching stage ≥5 (n=200 per class, ability-only bot), original game vs R2: Warrior 46% → 43%, Tank 90% → 96%, Vampire 59% → 58%, Dragonkin 70% → 90%. Warrior, Tank and Vampire are within noise; Dragonkin improved (cause not isolated).
Average stage reached, 20 runs/config, ability-only bot: Warrior 5.0, Tank 7.5, Rogue 3.9, Witch 4.0, Fallen Angel 1.0, Kitsune 4.0, Vampire 6.4, Dragonkin 7.3; Tank+Rogue+Kitsune clears 25%.

Findings, stated plainly:
- **Rogue / Witch / Kitsune stall at the stage-4 boss, and solo Fallen Angel dies in stage 1, with this bot — identically in the original game.** The Fallen Angel is a deliberately punishing challenge class and the bot ignores restraints, so this says nothing about a skilled human. Treat as unknown, not as balanced.
- A first sim run showed a large Vampire regression after the card system landed. Bisecting showed it was the bot choosing the new "Cards" menu entry at random, not a game change. With `--cards never` R2 matches the original. With `--cards mixed` cards were initially clearly weaker than abilities, so card damage multipliers were raised ~30% (e.g. Steady Strike 1.0 → 1.3x). Afterwards card-playing bots reach about the same depth for Warrior/Tank/Dragonkin; Vampire card play still trails (Crimson Tithe costs HP, which the bot spends carelessly).
- A real balance pass needs human play.

## Visual review (EMULATED only)
V3 tray scenes `hand_peek`, `hand_focus`, `hand_target`, `hand_piles`, `hand_play` (`tools/render_preview.py`) were rendered and inspected as emulated images: the peek strip, raised hand with tooltip, targeting with the pending card lifted, the pile viewer and a played card flying out. **Real Pygame-ce font metrics, blending and animation feel are unverified.**
Screens inspected as emulated renders and fixed where faulty: title, setup (right-side class stage), combat, blackout combat, trials, draft (pick and deck mode), boss intro banner and boss art, restraint icons in sidebar/journal, hub, rewards, shop, victory/defeat, element and chain-ring FX. Fixed this pass: sidebar covering the draft and ending screens, hub hint colliding with party cards, ending title width. **Still unverified in real Pygame-ce:** font metrics, text fit, alpha blending, scaling quality, frame timing, all animation feel.

Known visual shortfalls: regular enemies are still the procedural low-poly silhouettes (the concept boards contain boss art and companion pets, not enemy sprites). Bosses use feathered concept-art portraits, not cut-outs. Hit/element FX are simple icon animations. Card hands are shown as menu entries, not as drawn cards in combat.

## Audio
Procedural cues (from V2) and four generated R2 WAVs are wired with a procedural fallback. Numeric checks only. **Nobody has listened to any of it.**

## Not done / needs a real machine
1. `pip install -r requirements.txt && python main.py` and play a full run.
2. Run the 2 erroring tests and the 2 skipped ones.
3. Capture real screenshots of the screens listed above; replace `*_emulated.png` claims with real ones.
4. Listen to every sound; check mix levels.
5. Human QTE/trial playtest at each tier, with attention to input-latency feel.
6. A human balance pass, in particular the Fallen Angel and the stage-4 boss.
