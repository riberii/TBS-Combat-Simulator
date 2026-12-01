# HANDOFF - Part 8
Added Disruptor Core + Halo-Tails (CONTROL_RULES.md 9), arrow-input gate (10), sidebar DEVICES visuals, `devices` preview scene. 619 tests, STUB only.
The 'one push solves the arrow restraint' bug was NOT reproduced headless; real-window check needed. Sexual-assault content remains out of scope.

---

# HANDOFF - Part 7
Added Spotlight Bind, Heel order, slow Angel defeat beats (see CONTROL_RULES.md 5/2/8). Sexual-assault / explicit sexual humiliation / 'fill her' content was again requested and NOT written; do not add it. 605 tests, STUB only, no real pygame run.

---

# HANDOFF - Part 6 (Choir's Hold) - newest, read first
Added on top of Part 5: **Choir's Hold** (CONTROL_RULES.md section 6) - lone Angel is bound and attack-locked with a 1-HP floor for round 1, released in round 2.
Content scope note: the owner asked for sexual-assault / sexualised-humiliation / prolonged-torture-death content; that was NOT written and
should not be added. Restraint mechanics stay dark-fantasy gameplay (chains, seals, collar shock, barred wings). Evidence: STUB tests only
(see TEST_REPORT / ci_check output); real pygame-ce still NOT run. No git commit made.
Still open: whole-battlefield grid for all heroes, on-body art for new bindings, S4.5 Boss Overtures, Canticle choice screen, hover tooltips.

---

# HANDOFF - Part 5 (owner-requested control/menu rework) - read first
Done on top of Part 4 interim (CONTROL_RULES.md, CHANGELOG_V4.md "Part 5"): minimal Attack/Skill/Item/Command menu, Angel Command
(Bind / Set Trap / Step / Stand Down), 3x3 coordinate grid with shock glyphs, six bindings, collar shock. CI: 597 tests, 0 failures,
4 skipped, balance tripwire identical to V3, 43 emulated PNGs; real window NOT DONE. No git commit was made (owner asked for files only).
Still open from Part 4: S4.5 Boss Overtures, Canticle choice screen, hover tooltips, real-pygame check. New ideas not built: whole-battlefield
grid for all heroes, on-body art for the new bindings, Resonance/Overture interplay with the grid.

---

# HANDOFF — Part 4 INTERIM (read this block first; the Part 3 handoff below is still the base)

**Verify against the repo** (`git log`, `python3 tools/ci_check.py`). Evidence: STUB/EMULATION only; never run on real pygame-ce.
- Commits on top of Part 3: UI rework (sidebar/gag/action list), then S4 milestones. CI at hand-off: **564 tests, 0 failures,
  0 errors, 4 skipped**; balance tripwire identical to V3; "launch in a real window" NOT DONE. NOT PUSHED (no remote).
- **Done (see CHANGELOG_V4.md "Part 4"):** owner UI fixes (`ui/combat_layout.py`, `ui/restraint_map.py`, per-restraint body
  silhouettes, simple action list + mouse), S4.1 switch (settings `resonance`/`resonance_pips`), S4.2 HUD (`ui/resonance_view.py`,
  meter, Echo chips, `[C]` Canticle), S4.3 VFX, S4.4 SFX (generated, never heard), S4.6 tutorial page, S4.7 previews except overture.
- **NOT done — do these next:** S4.5 **Boss Overtures** (whole item: pure enemy-side data module, 2-measure telegraph, cancel by a
  specific Counterpoint, banner, determinism/cancel/fail/save tests, `overture` preview); Canticle choice screen; hover tooltips
  (text in `ui/resonance_view.py`); fuzz with the UI consumer attached; inspect the `counterpoint` preview; owner real-pygame check
  of: mouse hover/click on the action list, gag/blindfold/sabatons placement, sidebar at the real window size.
- Known limits: procedural fallback sprite has no hover targets for gag/blindfold/sabatons (art path is fine); `main.py` grew
  (HUD/pip drawing lives in Painter); tests that build a bare `GameApp` have no `state`/`settings`, so new code reads them defensively.

---

# HANDOFF TO NEXT CLAUDE — end of V4 Part 3 (roadmap S2 + S3)

**Verify everything below against the real repo before trusting it** (`git log`, `python3 tools/ci_check.py`).

## 1. State
- **Project:** Chains of the Abyssal Choir (Python / pygame-ce). **Version string `3.0.1-dev`** (`core/version.py`). No V4 feature is playable yet, so it stays below 4.0.0.
- **Session:** V4 Part 3 = roadmap **S2 (content data layer)** and **S3 (Resonance core, logic only)**. No UI/VFX/SFX, no Expedition, no new art, no new classes.
- **Branch `main`.** Chain: `846aefb` (transfer baseline) → Part 2 commits (…`97ab95b`, `94fabaf`) → **`ad6f97d` S2** → **`786a3df` S3** → the handoff commit on top (`git log -3`).
- **GitHub: NOT PUSHED.** GitHub is not linked in this environment and there is no remote (`git remote -v` is empty). Nothing left this machine. The plan when access exists is unchanged: `git remote add origin https://github.com/riberii/TBS-Combat-Simulator`, `git fetch`, push a NEW branch (e.g. `v4-part3`), verify with `git ls-remote`, never force-push `main`, never claim a push without that evidence. The remote is known to hold a broken, non-compiling merge snapshot of this project.
- **Environment limits (unchanged):** no network from bash ⇒ pygame-ce/pytest cannot be installed. Every automated result is STUB or EMULATION. **The game has never been run on real pygame-ce**; no real screenshot, no audio heard.

## 2. Real results obtained (Python 3.13, pygame MISSING ⇒ stub)
`python3 tools/ci_check.py` (full): compileall PASS (STATIC) · unit tests **536 run, 0 failures, 0 errors, 4 skipped** (STUB + EMULATION subprocesses; same 4 skips as before, they need real pygame-ce) · validate_content PASS · smoke PASS · asset audit current · run-mode / profile-bonus / draft-shrine flows PASS (EMULATION) · **balance tripwire: 11 parties identical to the V3 baseline** (Resonance OFF) · 37 emulated PNGs · "launch in a real window" **NOT DONE**.
Per-file counts of the new tests: `test_resonance_core` 37, `test_resonance_combat` 38, `test_save_fixtures_v4` 16, `test_combat_robustness` 7 (5 new Resonance fuzz). S2: `test_ability_tags` 10, `test_card_content_v4` 69, `test_balance_sim_draft` 6, `test_card_payability`.
Resonance fuzz (STUB): 24 plain + 24 forced-full-meter-with-casting fights, invariants checked every step, 0 stuck, 0 guarded-hook failures; a guard test proves the fuzz produces Echoes/Counterpoints/casts.
Balance sim samples (12 runs/party, noisy, NOT a balance finding): see `TEST_REPORT.md`.

## 3. What S2 and S3 delivered (files)
- **S2:** `core/ability_tags.py` (37 abilities tagged), registry/validators/unlock hook in `systems/card_system.py`, `systems/card_data_v4.py` (+24 cards = 48, +6 relics = 12; every class ≥5 class cards), `tools/balance_sim.py --cards draft`, **CARD-02 fixed** (Kitsune's only class card was unpayable).
- **S3 new:** `systems/resonance.py` (pure state/rules), `systems/resonance_effects.py` (`ResonanceDriver`: effects through existing APIs, no RNG), `RESONANCE_RULES.md` (**read this first for S4**), `tools/make_save_fixtures_v4.py`, `tests/fixtures/saves_v4/*` (5 saves + MANIFEST, frozen), `tests/{test_resonance_core,test_resonance_combat,test_save_fixtures_v4}.py`.
- **S3 modified:** `core/config.py` (`RESONANCE_DEFAULT_ENABLED = False`), `core/game_state.py` (`self.resonance`, optional `resonance` block), `systems/combat_system.py` (hooks, `can_cast_canticle`, `cast_canticle`, `EventKind.ECHO/COUNTERPOINT/CANTICLE`), `tools/balance_sim.py` (`--resonance`), `tests/test_combat_robustness.py`, docs (`SAVE_FORMAT.md`, `CHANGELOG_V4.md`, `TEST_REPORT.md`, roadmap status).

## 4. How Resonance works (API for S4)
- Switch: `GameState.resonance.enabled` (default from `core.config.RESONANCE_DEFAULT_ENABLED = False`). **Nothing in the UI sets it yet**; S4 decides how (a setting / run option) and flips the default only deliberately.
- State: `state.resonance` (`ResonanceState`): `echoes` (list of `Echo(tag, source_uid, site, created_round)`; `site` = foe uid or `PARTY_SITE` = 0), `meter` 0..100 (+25 per Counterpoint), `canticle` ("" or RUIN/REFUGE/UNBINDING), `counterpoints_total`, `canticles_cast`. `select(key)` chooses the Canticle; `effective_canticle(class_names)` gives the choice or the party default.
- Combat: `combat.can_cast_canticle()` / `combat.cast_canticle()` (turn-free, MENU phase only). Events carry everything the UI needs: `ECHO` (`data["action"]` = add / refresh / evict / expire / drop, `tag`, `created_round`, `expires_round`; `uid` = site, `source_uid` = hero), `COUNTERPOINT` (`data["kind"]`, `echo_tag`, `action_tag`, `echo_source`; `text` = display name), `CANTICLE` (`data["canticle"]`), and the bonus damage is an ordinary `DAMAGE` event with `data["resonance"]`.
- Numbers (all first pass, in `systems/resonance.py` / `resonance_effects.py`): Rupture +25%, Blast 50% splash, Veil ward 1 turn / threat ×0.4 / +15 barrier (Witch only), Cadence cancels Charge/Heavy/Devastate else Suppresses, Ruin 2.5× strongest ATK, Refuge cleanse + Ward 2 + 25 barrier, Unbinding frees Angels + strips foe buffs.
- Echoes are **never saved** (a fresh fight starts with an empty board); the meter, chosen Canticle and counters are (optional `resonance` block, payload version still 2).

## 5. Binding decisions (unchanged unless justified)
- Run-mode rules only in `core/run_modes.py`. Do not add `if mode == ...` chains to `main.py`.
- **Fixture policy:** `saves_v3/` and now `saves_v4/` are frozen and hash-checked. A later format gets `saves_v5/` generated by the code that introduces it. Never regenerate old ones.
- **Balance tripwire:** `tests/fixtures/balance_baseline_v3.json` is V3 behaviour with Resonance OFF. Only a *deliberate* balance change may use `--update-balance-baseline`, and the commit must say so. Turning Resonance on by default WILL change results and needs that, plus a conscious decision.
- Resonance logic stays out of `main.py` beyond the smallest hooks. No new RNG in Resonance resolution (determinism is tested: the RNG stream is identical on/off).
- Evidence labels everywhere: STATIC / STUB / EMULATION / REAL / NOT DONE.
- Entity uids come from a process-wide counter: compare uids by position in tests (see `Harness.signature`), never raw.

## 6. Known limits and risks
- Barrier exists only on the Witch, so Veil/Refuge barrier points do nothing elsewhere (Warded still applies). Decide in S4 whether to give other classes a visible equivalent.
- Cadence falls back to Suppressed when the foe is not charging; Fire/Shadow detonators can re-apply their status on a weak foe; an ability that fails its resource check after being chosen would still register tags (menu gating makes it near-unreachable).
- All Resonance numbers are untuned; the sim bot cannot judge balance (its trio results moved a lot on 12 runs). Do not claim balance.
- BAL-01 (Story ends ~hero level 7), `main.py` ≈ 3.9k lines, VER-01 (never run on real pygame-ce) remain. Asset provenance/licence is UNKNOWN for all of `Assets/`; the 351-vs-208 asset-count discrepancy from Part 2 stands.
- `DEFAULT_SAVE_DIR` is computed at import time: tests/tools that touch saves must set HOME/XDG before import or override `systems.save_system.DEFAULT_SAVE_DIR`.

## 7. Exact next steps
1. **Owner:** run `QA/OWNER_FIRST_RUN_CHECKLIST.md` on real pygame-ce and send the Report (real failures outrank S4); answer the asset-provenance question; link GitHub or provide a token so §1's push plan can run.
2. Next Claude session = **Part 4 = roadmap S4** (prompt below).

## 8. Files the user must upload to the next session
1. `ChainsOfTheAbyssalChoir_Pygame_V4_Part3.bundle` — **primary hand-off (full git history, under 30 MB).** Restore with `git clone ChainsOfTheAbyssalChoir_Pygame_V4_Part3.bundle ChainsOfTheAbyssalChoir_Pygame`. `…_Part3_worktree.zip` is the same tree without `.git` (reading only).
2. Optional but valuable: the filled-in Owner Report, tracebacks/screenshots from real pygame-ce, the asset licence statement, working GitHub access.

---

## 9. READY-TO-PASTE PROMPT FOR THE NEXT FRESH CLAUDE SESSION

(Paste this **after** the permanent "Chains of the Abyssal Choir V4 — Permanent Development Instructions" block.)

```
# PART 4 — RESONANCE UI, VFX/SFX AND BOSS OVERTURES (ROADMAP S4)

I have uploaded ChainsOfTheAbyssalChoir_Pygame_V4_Part3.bundle (a git bundle of the full repository; `git clone` it) and possibly the
_worktree.zip (same files, no .git). Part 3 delivered S2 (content data layer) and S3 (Resonance core: pure logic, OFF by default,
no UI). Part 3 pushed NOTHING (GitHub unlinked).

STEP 0 — VERIFY, DON'T TRUST
1. Extract/clone it. Run `git status`, `git branch`, `git log --oneline`, `git remote -v`. Part 3's commits: ad6f97d (S2), 786a3df (S3),
   then the handoff commit. If `.git` is missing, say so, initialise a repo, commit the snapshot as a transfer baseline, do not
   fabricate history.
2. Read HANDOFF_TO_NEXT_CLAUDE.md (§4 is the Resonance API), RESONANCE_RULES.md, V4_IMPLEMENTATION_ROADMAP.md (S4), V4_DESIGN_PROPOSAL.md
   (Resonance, Overtures), SAVE_FORMAT.md, CHANGELOG_V4.md, systems/resonance.py, systems/resonance_effects.py, ui/vfx.py.
3. Try to install pygame-ce and pytest. If you cannot, say so and continue with the stub (tools/headless_bootstrap.py) and
   emulation (tools/devpygame). Never call stub/emulation results "pygame-ce".
4. Record the baseline BEFORE editing: `python3 tools/ci_check.py`. Expected at hand-off: 536 tests, 0 failures, 0 errors, 4 skipped;
   balance tripwire identical to V3; "launch in a real window" NOT DONE. Explain any difference before continuing.
5. If the owner supplied a real-pygame report (QA/OWNER_FIRST_RUN_CHECKLIST.md), triage it first: real failures outrank S4.
6. GitHub: if access exists and push works, push a NEW branch (never force-push main) and verify with `git ls-remote`; otherwise
   state "NOT PUSHED" and why.

ASSIGNMENT — S4. Commit after each milestone (UI, audio, Overtures, docs).

 1. Switch: decide and implement how a player turns Resonance on (a setting and/or a run option) and persist it. Keep
    RESONANCE_DEFAULT_ENABLED False unless you consciously flip it; if you do, that is a deliberate balance change: say so, regenerate the
    tripwire baseline with --update-balance-baseline in a commit that says so, and keep a test proving the OFF path is still V3.
 2. Combat UI (ui/renderer.py, drawn from the existing events and state, no logic in the renderer): Echo pips on each foe and on the party
    (tag, source hero colour, rounds left), the Resonance meter, a Canticle button/key that is enabled only when
    combat.can_cast_canticle(), Canticle choice before the run or fight, Counterpoint toast (reuse ui/vfx.py toasts), tooltip text for every
    Counterpoint and Canticle (take it from RESONANCE_RULES.md; do not invent numbers), and a setting to hide the pips.
 3. VFX (reuse ui/vfx.py): a visible pulse when an Echo is added/consumed, a Counterpoint flash on the foe/party, a Canticle full-screen cue.
    Respect the existing reduced-motion / screen-shake settings.
 4. Procedural SFX for echo / counterpoint / canticle via systems/audio_system.py (numeric tests: length, peak, no NaN; label them
    "generated, never listened to").
 5. Boss Overtures for the 4 bosses (V4_DESIGN_PROPOSAL.md): a two-measure telegraph before a signature boss move; the player cancels it by
    landing a specific Counterpoint in time; an Overture banner; an enemy-side data table in a new pure module (no logic in main.py).
    Effects only through existing damage/status APIs; NO new RNG in resolution; the OFF path stays unchanged.
 6. A Resonance page in the tutorials (core/tutorials.py) and in-game help.
 7. tools/render_preview.py scenes: resonance_echo, counterpoint, canticle, overture. Inspect the emulated PNGs yourself and say what you saw.
 8. Tests: UI state tests on the stub/emulation (what is drawn is a function of state), Overture determinism and cancel/fail paths,
    save/load around Overtures, hide-pips setting persistence, robustness fuzz with the UI event consumer attached, tripwire identical with
    Resonance OFF. Extend, never weaken.
 EXIT: emulated renders inspected; the owner is asked for a real-pygame screenshot checklist; docs (RESONANCE_RULES.md, CHANGELOG_V4.md,
 TEST_REPORT.md, SAVE_FORMAT.md if anything is stored) updated; ci_check green.

RESTRICTIONS
- No Expedition code (S5+), no new art (provenance unresolved; use procedural drawing), no new classes, no engine change.
- Resonance rules/numbers live in systems/resonance*.py; the renderer only displays them. New logic goes in new pure modules; keep main.py
  hooks minimal.
- Never weaken or delete an existing test to get green; explain any change to a wrong test in the commit message.
- Evidence labels on every claim (Implemented / tested headless (STUB) / emulated / tested on real pygame-ce / not verified). Audio and
  visuals were never heard/seen on real hardware; say so.

COMPLETION
Follow the permanent instructions: final report (work done, files changed, real test results with evidence labels, remaining problems,
commit hash and push status), a git bundle of the repository (full history; under 30 MB) plus a working-tree zip without .git, a new
HANDOFF_TO_NEXT_CLAUDE.md, and a complete Part 5 prompt for roadmap S5 (Expedition core). If context reaches ~70%, stop, commit, and hand off.
```
