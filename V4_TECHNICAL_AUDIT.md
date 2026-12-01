# V4 Technical Audit — Chains of the Abyssal Choir (V3 baseline)

Audit date: 2026-11-15 · Baseline commit: `aaf0df7` (unmodified V3 zip imported) · Auditor session: V4 Part 1.

## 0. Evidence legend (used everywhere in V4 docs)

| Label | Meaning |
|---|---|
| **VERIFIED-RUN** | I executed it this session and saw the output |
| **VERIFIED-READ** | I read the source and the claim follows from it |
| **REPORTED** | A repo document says so; I could not reproduce it |
| **UNVERIFIED** | Not checked |
| **NOT RUN ON REAL PYGAME-CE** | Applies to *everything* visual/audible — see VER-01 |

## 1. Environment and baseline (all VERIFIED-RUN)

Python 3.12.3, NumPy 2.5.4, Pillow 13.0.0. **pygame-ce and pytest are absent and cannot be installed** (bash has no network: `Name or service not known`). Same limitation the V3 session reported.

| Check | Result |
|---|---|
| `python -m compileall -q .` | PASS (rc 0) |
| `python -m unittest discover -s tests` | **243 tests, 6.6 s: 239 pass, 2 skipped, 2 errors** — matches `TEST_REPORT.md` |
| error 1 `test_all_skins_palette_changes_render_model` | `TypeError: Surface() takes no arguments` (import-only stub) |
| error 2 `test_tutorial_sparring_fight_launches_for_all_classes` | `AttributeError: module 'pygame' has no attribute 'mixer'` (stub) |
| `tools/validate_content.py` | PASS: 8 classes, 8 sprites, 37 abilities, 8 archetypes, 4 boss identities, 12 halls, 24 cards, 19 restraint trials |
| `tools/smoke_test.py` | PASS: seed 20261024, 14 turns, score 881, save/load, idempotent leaderboard |
| `tools/draft_flow_check.py` | PASS: all 11 flags true (draft, shrine flows; PIL emulation) |
| `tools/render_preview.py` | All scenes render without exception (PIL emulation, **not** pygame-ce) |
| `tools/balance_sim.py --runs 6 --skill 0.75` | 0 errors, 0 stuck fights. Avg stage: Warrior 5.0, Tank 7.5, Rogue 4.0, Witch 4.0, Angel 1.0, Kitsune 4.0, Vampire 6.5, Dragonkin 7.8; Tank+Rogue+Kitsune clears 50% (n=6, noisy) |

The two errors are environmental, but **they have never passed in any environment I can see**; treat them as unproven until run on pygame-ce.

Code size: 27,892 lines of `.py` total (includes a 767-line dev emulation stub and a 1,239-line archived legacy renderer). Largest live files: `main.py` 3,884 · `ui/renderer.py` 2,887 · `entities/player.py` 2,606 · `systems/audio_system.py` 1,658 · `systems/combat_system.py` 1,422 · `systems/qte_system.py` 1,083 · `systems/restraint_trials.py` 920 · `core/game_state.py` 826.

## 2. Findings

Severity: **P0** = fix before any V4 feature work · **P1** = fix during foundation/early V4 · **P2** = polish.

### P0

**BUG-01 — Run mode is lost in every autosave (VERIFIED-RUN, emulated GameApp).**
`GameApp._start_run` never writes `state.run_mode`; `new_run` only ever sets `story`/`endless`; the real mode is copied into the state only in `_finish()` (`main.py` ~2504). I instantiated `GameApp` under the emulation for all six modes: `boss_rush`, `daily`, `training` all serialize as `run_mode: "story"`, `arena` as `"endless"`. Consequences (VERIFIED-READ from `_continue_latest` → `self.run_mode = loaded.run_mode`):
- Continuing a Boss Rush autosave turns it into the normal Story from hall 5 onward (the `stage += 3` hop only fires when `run_mode == "boss_rush"`).
- A Training Grounds run (starts with 999 gold) that is continued becomes a Story run and can post a **Story leaderboard record** (training is only excluded when `run_mode == "training"` at finish).
Fix: set `state.run_mode` at run start, add regression tests for all six modes through save → continue → finish.

**PUB-01 — Asset provenance is undocumented and `ASSET_CREDITS.md` is false (VERIFIED-READ).**
`ASSET_CREDITS.md` and README state that no external image files are bundled and all art is procedural. The archive contains **351 files / ~20 MB**: anime-style character portraits and full-body models, boss art, backgrounds (JPG), card faces, icons, FX, GIF/PNG sheets, and four generated WAVs. `Assets/Art/ART_SOURCES.json` has 79 entries (not analysed) and the README says art was extracted "from the supplied concept boards". I cannot establish who owns these boards or under what licence. **Nothing may be called publishable until the owner documents provenance and licence per asset.** This also gates the "original sprites" goal: V4 must not add more art of unknown origin.

**VER-01 — V3 has never been run on real pygame-ce, by its own documentation (REPORTED, consistent across README, TEST_REPORT, QA/POLISH_PASS_STATUS).**
`QA/RELEASE_READINESS.md` contradicts this, claiming Windows 11 / Python 3.14.2 / pygame-ce 2.5.6 / 83 tests passing (a V2.0-era claim; the suite has since grown to 243). `RELEASE_ACCEPTANCE_CHECKLIST.md` is dated 2026-10-25 and likewise claims a Windows run. I cannot reproduce or refute either. Treat fonts, blending, input latency, animation feel, audio, and the whole V3 card tray as **UNVERIFIED on pygame-ce**. The owner must run the game once and report before V4 art/UI work is judged.

### P1

**BAL-01 — "Mastery XP beyond level 30" is effectively unreachable (VERIFIED-RUN arithmetic from `claim_victory`).**
Encounter XP = Σ(30 + 10·stage) per enemy (×2 boss) × modifier. A complete 12-hall Story yields **1,860 XP → hero level 7**. Level 30 needs 34,800 XP (`80·level` per level), reached at roughly **Endless stage ~72** (1 enemy/stage, boss every 4th). Therefore mastery is dead content in practice, and the V3 plan to "unlock mastery rewards after 30" would be invisible to nearly all players. V4 must re-base mastery (see Design Proposal §5C).

**CARD-01 — Card and relic content is very thin and lopsided (VERIFIED-RUN).**
24 cards total: 8 shared; class cards Warrior 3, Tank **1**, Rogue **1**, Witch 4, Angel 4, Kitsune **1**, Vampire **1**, Dragonkin **1**. Only **6 relics**, 10 shop items. Drafts of three will repeat constantly; five classes have almost no deckbuilding identity. Comparison: Monster Train advertises 220+ cards / 88 artifacts; Across the Obelisk 500+ cards.

**BAL-02 — Balance-sim tripwires (VERIFIED-RUN, bot caveats in TEST_REPORT).** Solo Fallen Angel dies in hall 1; Rogue/Witch/Kitsune stall at the hall-4 boss. The bot ignores restraints, intents and decks, so this is "unknown", not "broken" — but it shows the bot cannot currently judge the new card/resonance content. A smarter reference bot is part of the roadmap.

**DOC-01 — Documentation contradicts the game and itself (VERIFIED-READ).**
- `GAME_DESIGN.md`: "Only Story and Endless appear in the shipped mode menu"; `main.py` lists Story, Endless, Boss Rush, Arena, Daily (Training reachable via the Academy path, `main.py` ~3612); the checklist lists six modes.
- README says "24 class passives"; `SKILL_TREE` has **48** nodes (README lists 24 in one place, TEST_REPORT says 48).
- `COMBAT_DESIGN_BIBLE.md` describes a different game: ability/resource names such as *Cleaving Arc, Rift Sigil, Aegis Guard, Sanctuary Veil, Shield Breaker* have **0 hits** in the code; Warrior "Momentum" vs code "Rage". Treat the Bible as aspirational, not as a spec.
- README says Daily has a "preset party"; code reads the player's own setup (`self.setup.configs`). Daily also seeds from the local clock (`datetime.now()`), so it differs per timezone.
- Version strings: `config.TITLE`, title screen and QA docs say "V2.0"; the archive is "V3".
- README top still reads "R2 (build notes)". Checklist uses CRLF line endings (noted in POLISH_PASS_STATUS).
Fix: one truthful `README.md` + `GAME_DESIGN.md`; mark the Bible `ASPIRATIONAL` until Resonance ships.

**ABIL-01 — Echo/Counterpoint does not exist (VERIFIED-READ).** `grep` finds no counterpoint/overture logic. Ability objects have **no tags** (`entities/player.py` contains 0 occurrences of "tags"). Only **cards** carry tags (`SETUP`, `STRIKE`, `WARD`, `SHIFT`, …). The "Choir Resonance" bar and ultimates likewise do not exist. The only live "resonance" strings are an SFX name and a card-face art key.

**BUG-02 — Silent exception swallowing hides lost perks (VERIFIED-READ).** `_start_run` wraps `apply_profile_bonuses` in `except Exception: pass`; a failing skill-tree bonus silently does nothing. 38 broad `except` clauses exist (audio 20, main 7, save 4, vfx 3, combat 3, assets 1) — most are legitimate audio/device guards; 3 are silent `pass`. The checklist claim "no broad silent exception handling" is false.

**MODE-01 — Boss Rush is a stage-mutation hack; Colosseum is Endless with a label (VERIFIED-READ/RUN).** Boss Rush sets `stage = 3`, then `stage += 3` after each victory. It works (probe: halls 4 → 8 → 12 in order, save round-trips if `run_mode` is saved) but is invisible to `GameState`. I found no Arena-specific reward logic in `core/` or `systems/` (grep only; not exhaustively verified) despite "increased rewards" in the docs.

**ARCH-01 — `main.py` is a 3,884-line monolith** containing the `Screen` enum (333 lines), `Popup`, `Painter`, every screen's key handler and draw routine. All V4 screens (map, event, mastery, resonance HUD) would pile into it. A staged extraction is required *before* the large features (Roadmap S1).

**REPO-01 — No git history shipped; no `.gitignore`.** `QA/CODEX_HANDOFF.md` refers to a recovery branch `polish-pass-checkpoint-2026-10-26` that does not exist in the archive. Baseline is now a single commit. There is no remote configured.

### P2

- **TEST-01** Suite is `unittest`; docs mention `pytest` (not installed). Two tests hard-depend on real pygame and error instead of skipping under the stub.
- **UI-01** The emulated combat screen leaves the centre of the battlefield empty and uses small hero art for 3-hero parties (VERIFIED-RUN image; real-pygame look UNVERIFIED). `QA/VISUAL_REVIEW_2026-10-26.md` findings were not re-reviewed this session.
- **AUDIO-01** All SFX/music are numerically checked only; nobody has listened (REPORTED).
- **ENEMY-01** Regular enemies are low-poly procedural silhouettes; only 4 bosses have portraits; 4 distinct boss intents-cycles with no phases beyond a 40% enrage.
- **DEV-01** `tools/devpygame` (PIL emulation) is a useful tripwire but can mask pygame-ce incompatibilities; never cite it as pygame evidence.

## 3. Architecture notes relevant to V4 (VERIFIED-READ)

Strengths worth preserving:
- `GameState` is authoritative and serializable; `CombatSystem` owns phases and emits events; renderer/VFX/audio only consume.
- Deterministic seeded RNG with a `_plan_rng(kind, stage)` pattern — new map generation should follow it so saves stay reproducible.
- Save system: JSON, atomic writes, `.bak` rotation, corrupt-slot quarantine, two version layers (envelope schema 1, payload `version` 1) with a migration registry (`_ENVELOPE_MIGRATIONS`, `_SUPPORTED_SAVE_VERSIONS`). Player stores class by enum name; unknown fields ignored.
- Card engine (`systems/card_system.py`): piles, upgrades, relics, drafts, `hand_view` snapshot decoupled from UI. Shrine, shop, draft screens exist and are reusable by an expedition map.
- Separate profile file (`core/meta_progression.py`, `_PROFILE_SCHEMA_VERSION = 1`) — the natural home for class mastery.

Constraints:
- `GameState.new_run` assumes the stage is a single integer ladder; encounter generation, boss placement (`BOSS_STAGES = (4, 8, 12)`, then every 4th) and rewards key off `stage`. An expedition map must feed `spawn_encounter` a node-derived template instead of redefining stage.
- Hero stat growth is flat (+12 HP, +2 ATK, +1 DEF per level); with Story ending at level ~7 the skill tree and cards, not levels, carry progression.
- Enemies are respawned on load rather than serialized mid-combat; a mid-node save must remain "at node entry" to stay compatible.

## 4. Test gaps to close before building on top

1. No test drives `GameApp` through mode start → autosave → continue → finish (this is why BUG-01 survived).
2. No committed V3 save fixture; migration tests would otherwise be fictional. (Generate fixtures from the V3 baseline commit.)
3. Every test touching real pygame surfaces/mixer must `skipUnless` real pygame so the suite is green-or-skipped, not red, on stub environments — while still failing loudly on a real pygame machine.
4. The balance bot has no card-play policy, no intent reading, no restraint handling.
5. No CI entry point; `tools/ci_check.py` should run compile + unittest + validate + smoke + sim tripwire and print an evidence table.
