# V4 Implementation Roadmap

Each session below is sized to fit one fresh Claude context (~one subsystem). Rules for every session: read `HANDOFF_TO_NEXT_CLAUDE.md`, **verify it against the real repo** (`git log`, test run), commit per milestone, stop at ~70% context and write a new handoff. Evidence labels as in the audit. Every session ends with `python tools/ci_check.py` (created in S1) and an updated `TEST_REPORT.md` row set containing only results actually obtained.

Binding scope: pillars A (Expedition + First Descent), B (Resonance), C (Mastery + content). **Last Canticle, ninth class, equipment, online play are out of V4.0.**

## Dependency graph

```
S1 Foundation ──> S2 Content data layer ──> S3 Resonance core ──> S4 Resonance UI + Overtures
        │                                                                  │
        └──────────> S5 Expedition core ──> S6 Expedition UI/nodes ──> S7 First Descent
                                                                           │
                          S8 Mastery ──> S9 Content batch + elites + balance ──> S10 Polish/docs ──> S11 RC
```
S3/S5 can swap order; S4 needs S3; S7 needs S4+S6; S9 needs S2+S3+S8.

---

## S0b — (small, optional, can merge into S1) Research completion
- ✅ **Done in Part 2 (S1):** sourced notes for **Gordian Quest** (Steam store page) and **Darkest Dungeon II** (wiki.gg pages) replaced the ⚠ rows in the design proposal §3; no ⚠ rows remain. No code.

## S1 — Foundation and P0 fixes  *(this is "Part 2")*
**Goal:** a trustworthy base. **No new gameplay.**
1. Add `.gitignore` (`__pycache__/`, `*.pyc`, `.pytest_cache/`, local saves). Remove stray artifacts. Commit.
2. **BUG-01**: set `state.run_mode` at run start (and when loading); regression test through `GameApp` for all six modes: start → autosave → continue → finish → leaderboard mode correct; training never reaches the leaderboard even after continue.
3. **BUG-02**: replace the silent `except Exception: pass` around `apply_profile_bonuses` with a logged, user-visible warning; add a test with a deliberately failing profile.
4. Extract run-mode rules from `main.py` into `core/run_modes.py` (pure functions: `start_state(mode, …)`, `after_victory(mode, state)`, Boss-Rush hop). Behaviour-preserving; existing tests must stay green.
5. **VER/DOC**: single truthful version string (decide V3.1 vs V4-dev; update `config.TITLE`, title screen, archive name); rewrite README header, `GAME_DESIGN.md` mode section, `ASSET_CREDITS.md` (state the real contents and *unknown* provenance, do **not** invent a licence), mark `COMBAT_DESIGN_BIBLE.md` as `ASPIRATIONAL — see V4_DESIGN_PROPOSAL.md`; fix README skill-node count (48); normalise CRLF where touched.
6. Tests: make the 2 pygame-dependent tests `skipUnless` real pygame (not emulation, not stub) with a clear reason.
7. Commit **V3 save fixtures** (`tests/fixtures/saves_v3/`) generated from commit `aaf0df7`/current code; add fixture-load tests.
8. Payload `version` 2 scaffold: `_SUPPORTED_SAVE_VERSIONS = {1, 2}`, `_migrate_save` v1→v2 (no-op defaults), tests. Nothing writes v2 content yet except `version`.
9. `tools/ci_check.py` (compile, unittest, validate_content, smoke_test, balance tripwire at small n, emulated render) printing an evidence table that distinguishes STUB / EMULATION / REAL.
10. **Provenance audit report** `QA/ASSET_PROVENANCE_AUDIT.md`: for each of 351 files list path, size, claimed source (from `ART_SOURCES.json`), and "licence: UNKNOWN — owner must supply". No edits to the art.
11. Real-pygame owner checklist `QA/OWNER_FIRST_RUN_CHECKLIST.md` (10 minutes: install, launch, title, new run, combat, card tray TAB, save/continue, quit; "paste any traceback").
**Exit:** CI table green-or-skipped; BUG-01 test exists and failed before the fix (show it); docs consistent; commit + zip.
**Files likely touched:** `main.py`, new `core/run_modes.py`, `core/game_state.py`, `core/config.py`, `tests/*`, `tools/ci_check.py`, docs.

## S2 — Content data layer
- Add `tags` to all 37 abilities via a data table in a new `core/ability_tags.py` (not scattered in `player.py`); validator in `validate_content.py` (every ability has ≥1 tag; tags ∈ allowed set).
- Card/relic framework hardening: data-driven registration, per-class pool accessors, rarity weights, validators for counts/uniqueness/target/ops; draft logic respects Mastery-locked cards via a hook (`is_unlocked(card, profile)`), default open.
- Add first batch: **+24 cards** (bring Tank, Rogue, Kitsune, Vampire, Dragonkin to ≥5 each) and **+6 relics**; each card with tags and a test in the existing `test_cards` style.
- Sim: add card-policy to `balance_sim.py` (draft-aware bot) so the new cards are exercised.
**Exit:** `validate_content` reports new counts; all card tests pass; sim shows no crash/stuck.

## S3 — Resonance core (pure)
**Status: DONE in V4 Part 3 (STUB evidence; OFF by default; see `RESONANCE_RULES.md`).**
- `systems/resonance.py`: `Echo`, `ResonanceState`, pairing table, `on_action(actor, target, tags)` → list of `Counterpoint` events, meter, Canticle availability. Serialisable (`to_dict/from_dict`).
- Minimal hooks in `CombatSystem` (action resolution + round tick); emit new `EventKind`s (`ECHO`, `COUNTERPOINT`, `CANTICLE`); effects via existing damage/status APIs. **No new RNG in resolution.**
- Three Canticles with fixed numbers (tuned later).
- Save: `GameState.to_dict/from_dict` gets optional `resonance` block (version 2).
- Tests: every pairing; same-hero doesn’t trigger; expiry after 2 rounds; max 3 Echoes; determinism; save/load mid-fight-boundary; stuck-fight fuzz; sim tripwire.
**Exit:** combat with Resonance enabled passes robustness fuzz (`test_combat_robustness` extended).

## S4 — Resonance UI, VFX/SFX, boss Overtures
- Echo pips, meter, Canticle button/key, Counterpoint toast and VFX (reuse `ui/vfx.py`), tooltip text, setting to hide pips; procedural SFX for echo/counterpoint/canticle (numeric tests; "not listened to").
- Overtures for the 4 bosses: two-measure telegraph, counter-Counterpoint cancels; Overture banner; tutorials page for Resonance.
- `tools/render_preview.py` scenes: `resonance_echo`, `counterpoint`, `canticle`, `overture`.
**Exit:** emulated renders inspected; owner asked for a real-pygame screenshot; docs updated.

## S5 — Expedition core (pure)
- `core/expedition.py`: DAG generation (rules in design §5A), node types, act/floor/position state, `choose_node()`, serialization. Seeded via `_plan_rng`.
- `GameState`: optional `expedition`; `spawn_encounter` accepts a node-derived template (act scaling replaces raw stage ladder only when expedition is set); Story/Endless code paths untouched.
- Rewards: elite relic choice, boss rare pick, rest options (heal 30% / upgrade).
- Tests: ≥200 seeds satisfy all DAG invariants; determinism; save/load mid-map; v3 save still loads; Story/Endless regression (existing suite untouched and green).
**Exit:** headless sim can play an entire expedition using a path-choosing bot.

## S6 — Expedition UI and node handlers
- `ui/map_view.py` + `Screen.MAP` (extracted into `ui/screens/`), node icons drawn procedurally, hover/keyboard path selection, current/visited/available states, legend.
- Handlers: Rest screen, Event screen + `core/events.py` with **10 events** (seeded, outcomes tested), Treasure, Merchant/Shrine integration, Mode Select entry, Continue support, leaderboard mode `expedition`, daily task integration (optional).
- Dissonance 0–3 first (ranks 4–10 in S9).
- Emulated scenes `map`, `rest`, `event`.
**Exit:** scenario test: start expedition → traverse map → autosave → continue → finish; leaderboard row correct.

## S7 — First Descent
- Fixed-seed guided mini-expedition (2 heroes Warrior+Witch), prompt overlays for intents, cards, Counterpoint, map fork; first-launch offer + Class Academy replay; completion flag in profile; shard reward.
- Tests: scripted input run completes; prompts fire once; skip works; flag persists.
**Exit:** new profile reaches a win via scripted bot within the guided path; docs.

## S8 — Class Mastery
- `core/mastery.py`: XP formula, rank thresholds, rewards table; profile schema 2 migration (+tests with old profile fixture); Mastery screen; unlock hook from S2 enforced in drafts; run-end award with summary screen; Training excluded.
**Exit:** deterministic award tests; V3 profile loads; unlocking a card makes it appear in drafts (test).

## S9 — Content batch, elites, balance
- Remaining cards (to 72 class + 16 shared) and relics (to 24), 6 elites, Dissonance 4–10, +4 events (→14 shop items etc. per proposal).
- Smarter reference bot; balance tripwire JSON; fix any class that cannot clear Act I at skill 0.75 *only if bot limitation is ruled out* — otherwise label "needs human playtest".
**Exit:** `validate_content` counts match targets; sim tripwires committed.

## S10 — Polish, docs, accessibility
- Combat layout pass **only if** the owner supplied real screenshots; reduced-motion respected for new FX; keyboard-only completeness check of every new screen; README/GAME_DESIGN/SAVE_FORMAT/CHANGELOG_V4/TEST_REPORT rewritten from evidence; `RELEASE_ACCEPTANCE_CHECKLIST.md` rewritten with evidence-backed ticks only.

## S11 — Release candidate
- Version bump, `tools/package_release.py` clean archive + SHA-256, owner real-pygame full checklist, triage. **Publication-ready only if** PUB-01 resolved by owner and the owner-side real run is reported clean; otherwise state precisely what blocks.

## Stretch (V4.1, not planned)
Last Canticle 4th act + 2 bosses, music tracks, equipment idea revisited, original sprite replacement pipeline (after provenance decision).

---

## Per-session test discipline (all sessions)
1. Run the baseline (`ci_check.py`) **first**; record numbers before editing.
2. New feature ⇒ new tests in the same commit.
3. Never delete or weaken an existing test to get green; if one is wrong, explain in the commit message.
4. Report evidence with the legend labels; never call stub/emulation results "pygame-ce".
5. Save-affecting change ⇒ fixture test + `.bak` check.

## Risk-driven checkpoints
- After **S1**: owner runs first-run checklist on real pygame-ce → decides whether UI sessions are safe.
- After **S4** and **S6**: owner screenshots requested.
- Before **S11**: owner resolves/declares provenance.
