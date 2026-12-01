# Part 5 - minimal JRPG menu, Angel Command, 3x3 trap grid, bindings (owner request)

Implemented, tested headless (STUB), rendered in EMULATION; never run on real pygame-ce. Rules: `CONTROL_RULES.md`.
* Combat menu is now Attack / Skill / Item (+ Command for the Fallen Angel); the separate "Cards" row is merged into Skill.
* New `systems/control.py`: 3x3 grid with coordinates, shock glyph traps, six bindings (Cuffs, Chain, Cords, Magic Bind, Wing Bar,
  Obedience Collar), shock numbers, Stand Down order. Hooks in `FallenAngel` and `CombatSystem`; grid drawn in the command panel, cells clickable.
* Tests: +33 (`test_control_grid`, `test_minimal_menu_and_control`). Three old tests that looked for abilities/"Cards" on the flat root menu
  (`test_cards`, `test_restraint_integration`, `test_resonance_combat` harness) now look under Skill: they asserted the old menu shape, not a rule.
* `tools/balance_sim.py` plays the V3 flat list via `legacy_menu()`: balance tripwire identical to V3. `[E]` struggle now reads the hero's abilities, not the menu.
* New preview scenes: `command_root`, `command_grid`, `command_bind`. S4.5 Boss Overtures and the Canticle choice screen are STILL NOT DONE.

# CHANGELOG — V4 (work in progress)

Current build label: **V3.0.1-dev** (`core/version.py`). No V4 *feature* has shipped; this log records the foundation
work. Evidence labels: STUB (import-only pygame stub), EMULATION (dev-only PIL pygame emulation), REAL (real pygame-ce).
**Nothing in this project has been run on REAL pygame-ce.** See `TEST_REPORT.md`.

## Part 4 (in progress) — combat UI rework (owner screenshots), before roadmap S4

Owner-reported problems, fixed and checked in EMULATION only (never seen on real pygame-ce):
- **Left-side overlap.** The chronicle sidebar was a fixed 552 px tall and covered the Draw/Discard/Exhaust/Hand counters
  and the first hand cards. It now sizes itself to its content (name + one truncated description line per restraint; the full
  text stays in the hover tooltip and the H journal) and is capped by `ui/combat_layout.SIDEBAR_MAX_H`, so it cannot reach
  the piles. All fixed combat zones live in `ui/combat_layout.py` and a test proves they never overlap (1-3 heroes).
- **Iron Gag hit box / visual.** The six gameplay restraints were paired with the renderer's four silhouettes *by list
  position*, so the gag landed on the wrist cuffs. `ui/restraint_map.py` now fixes one silhouette per restraint, placed on the
  body: Iron Gag = mouth, Sensory Deprivation = eyes (new blindfold), Spiked Sabatons = ankles (new), Manacles = wrists,
  Barbed Wings = shoulder-blade thorns, Abyssal Anchor = hanging chain. Anchors were measured on `fallen_angel.png`; other
  classes use generic estimates (only the Fallen Angel is ever restrained). Known limit: the procedural fallback sprite (used
  only when art is missing) has no hover targets for the three new silhouettes; Break Restraint in the menu still works.
- **Action menu rework.** A plain single-column list of names (8 rows, scrolls beyond that) with a detail column (name, cost,
  up to 5 description lines) and one key-hint line. Costs/descriptions no longer share the list row. Mouse: hover highlights an
  enabled row, left click uses it (same path as Enter).
- Tests: `tests/test_combat_ui_layout.py` (14). The old sidebar contract test still passes unchanged.

## Part 4 (in progress) — roadmap S4, milestones 1-4 + 6 done; Overtures NOT started

- **Switch (S4.1).** Settings `resonance` (default OFF = `RESONANCE_DEFAULT_ENABLED`) and `resonance_pips` (default ON), both
  persisted in settings.json and shown in the Settings menu. `resonance` applies to NEW runs (`_start_run`); a loaded run keeps
  what its save says. Default stays OFF, so the balance tripwire is unchanged (identical to V3).
- **Combat UI (S4.2).** `ui/resonance_view.py` (pure, tested) turns `ResonanceState` into view objects; `main.py` only draws them:
  Echo chips on each foe card and under the meter for the party (tag, rounds left, dot = source hero), the meter bar, and a
  pulsing `[C] Canticle of ...` prompt only when `combat.can_cast_canticle()`. Key **C** casts it (turn-free). Not done: Canticle
  *choice* screen before a run/fight (the party default / `select()` is used), hover tooltips (text exists in
  `ui/resonance_view.py` and the tutorial page).
- **VFX (S4.3).** `ui/vfx.py`: Counterpoint toast + ring + burst, Echo add/refresh burst, Canticle toast + full-screen flash;
  shake/flash/bursts respect `reduced_motion` and `screen_shake`.
- **SFX (S4.4).** `echo_add`, `counterpoint`, `canticle` procedural cues in `systems/audio_system.py` — GENERATED, numerically
  checked (finite, length, peak), **never listened to**.
- **Tutorial (S4.6).** New "Choir Resonance" lesson in `core/tutorials.py`.
- **Previews (S4.7).** `resonance_echo`, `counterpoint`, `canticle` scenes in `tools/render_preview.py` (canticle + echo
  inspected by hand; `counterpoint` rendered, not inspected). No `overture` scene yet.
- Tests: `tests/test_resonance_ui.py` (14: HUD/pip view, settings persistence incl. old files, help text coverage, real fight with
  the VFX consumer attached, reduced-motion, SFX numerics).
- **NOT DONE:** S4.5 Boss Overtures (all of it), in-game help page beyond the tutorial, Canticle choice screen, hover tooltips,
  an Overture preview scene, a fuzz run with the UI consumer attached over many fights.


## Part 2 / roadmap S1 — Foundation and P0 fixes

### Bugs fixed
- **BUG-01 — run mode lost on Continue.** `_start_run` never stored the mode in the run state, so autosave + Continue turned
  Boss Rush / Daily / Training into Story and Arena into Endless, and let Training (and the Class Academy sparring fight)
  post Story leaderboard records. The mode is now stored at run start and restored on load.
- **BUG-03 (new in Part 2) — leaderboard locked by ranked modes.** The leaderboard *wrote* Boss Rush / Arena / Daily records
  but its *reader* rejected them, so after one such result every later read and write failed with "invalid mode" until the
  user deleted `leaderboard.json`. Reader and writer now share one mode table. Existing locked files load again.
  (BUG-01 had been hiding this: demoted modes never reached it.)
- **BUG-02 — silent profile-bonus failure.** A failing skill-tree profile used to be swallowed by `except: pass`. It is now
  logged with a traceback and shown to the player as a log line and toast; the run still starts.

### Refactors
- `core/run_modes.py`: one table for mode titles, endless set, ranked/practice sets, Boss Rush hop, daily seed, start rules.
- `core/version.py`: single version string (title bar, title screen, docs test).

### Documentation made truthful (DOC-01)
README header/modes/skill-tree count, GAME_DESIGN mode table, `COMBAT_DESIGN_BIBLE.md` marked ASPIRATIONAL,
`RELEASE_ACCEPTANCE_CHECKLIST.md` flagged as not evidence, `ASSET_CREDITS.md` / `CREDITS.md` now state the real asset
contents and that licence/provenance is UNKNOWN.

### Save format
- **Payload version 1 → 2 (scaffolding only).** New saves are written as `version: 2`; v1 (every V3 save) loads through a
  no-op migration chain. v2 carries no new content yet. **One-way:** older builds refuse v2 files. Envelope schema is still 1.
  Details: `SAVE_FORMAT.md`.
- V3 compatibility fixtures generated by the pre-change code: `tests/fixtures/saves_v3/`.

### Test infrastructure
- `tools/ci_check.py`: one command, evidence-labelled table; `tests/fixtures/balance_baseline_v3.json` (generated by the pre-change code;
  identical to the post-refactor numbers) feeds a strict balance tripwire.
- `tools/pygame_flavour.py` tells REAL pygame-ce from the PIL emulation and the import-only stub; the two tests that need real
  pygame-ce are now skipped (not erroring) elsewhere.
- `tests/test_v2_features.py` no longer depends on another test installing the stub first.

## V4 Part 3 — S2: content data layer (V3.0.1-dev, still no shipped V4 feature)

### Bug found and fixed
- **CARD-02 — Kitsune's only class card could never be played.** *Foxfire Familiar* cost Mana, but a Kitsune has no Mana pool.
  Regression test `tests/test_card_payability.py` failed on the unfixed code, then passed. The card now spends 20 Spirit.
  New cost kinds `spirit` / `blood` / `heat` exist so each class can pay from a pool it really has; the validator now rejects
  any card whose cost or `gain` resource its class does not own (the shape of this bug).

### Added
- `core/ability_tags.py`: tags for all 37 abilities as one data table (the card vocabulary, now defined once), with a pure
  validator wired into `tools/validate_content.py`. An ability without tags fails validation (tested).
- Card/relic registry: `register_card`/`register_relic` (duplicate keys are errors), `card_from_spec`, per-class accessors
  (`class_cards`, `shared_cards`, `relic_pool`, `cards_by_rarity`), `draft_weight`, `content_counts`, and the Mastery hook
  `is_unlocked(card, profile)` (default: open) honoured by `card_pool`, `offer_draft` and `transform_card`.
- Validators: unique names, valid types/targets/cost kinds, op parameters, resource ownership, face art exists, tags required
  (frozen `UNTAGGED_LEGACY` set), every tag must be performed by an op, class floor of 5, relics must declare `RELIC_HOOKS`.
- `systems/card_data_v4.py` (plain data): **+24 cards** (48 total; Tank/Rogue/Kitsune/Vampire/Dragonkin 1 -> 5, Warrior/Witch/Angel -> 5)
  and **+6 relics** (12 total). New ops: `status_party`; `gain` of spirit/blood/bastion/combo; `detonate` takes a damage type.
- `tools/balance_sim.py --cards draft`: drafts after every victory through the real `offer_draft`, reports which V4 cards were
  drafted/played. 24 runs/config: 24/24 cards drafted and played, 6/6 relics taken, 0 errors, 0 stuck (STUB evidence).

### Notes
- Balance tripwire unchanged: the default policy (`--cards never`) is identical to V3 for all 11 parties; no baseline update.
- `tests/test_cards.py::test_apply_card_relic_and_deck_editing_rules` depended on which option seed 1 happened to draw first; the
  bigger pool changed that draw. The assertion for the explicit relic step is kept and made independent of the draw (plus a
  no-duplicate check). No test was weakened.
- Fire/Shadow detonators re-apply Burn/Suppress on a weak target by the normal elemental rule; intended, shared by all such cards.
- Card numbers are first-pass and untested by humans; the sim bot cannot judge balance (its card policies are worse than the
  ability-only policy for several parties).

## V4 Part 3 — S3: Resonance core (V3.0.1-dev; logic only, OFF by default, no UI)

Rules and numbers: `RESONANCE_RULES.md`. Nothing here is reachable by a player yet: the switch is
`core.config.RESONANCE_DEFAULT_ENABLED = False` and S4 owns the UI.

### Added
- `systems/resonance.py` (pure, no pygame/entity imports): `Echo`, `Counterpoint`, `ResonanceState`, the pairing table, meter,
  Canticle availability/selection, strict `to_dict`/`from_dict`. Max 3 Echoes per site, 2-round life, a hero never pairs with themselves.
- `systems/resonance_effects.py`: `ResonanceDriver` applies the effects through the existing damage/status APIs only. No new RNG:
  bonus damage uses `take_damage`, never `strike`.
- `CombatSystem`: five small hooks (encounter start, round start, action start/finish for cards and abilities, damage note) and
  `can_cast_canticle()` / `cast_canticle()`; new `EventKind.ECHO`, `COUNTERPOINT`, `CANTICLE`. Every hook is `_guarded`.
- Save: optional `resonance` block, payload version still 2 (see `SAVE_FORMAT.md`); `tests/fixtures/saves_v4/` generated by
  `tools/make_save_fixtures_v4.py`.
- `tools/balance_sim.py --resonance`: enables the system and casts a Canticle whenever the meter is full; prints counts.

### Tests
- `test_resonance_core.py` (37), `test_resonance_combat.py` (38), `test_save_fixtures_v4.py` (16); `test_combat_robustness.py`
  gains 5 Resonance fuzz tests (forced-full-meter casting, invariants, reproducibility, off = no trace, non-vacuity guard).
- The balance tripwire is unchanged and passes: with Resonance OFF all 11 parties are identical to the V3 baseline.

### Notes for the next session
- Test fights compare uids through labels: entity uids come from a process-wide counter, so two identical fights differ in raw uids.
- Barrier exists only on the Witch; Veil/Refuge barrier points do nothing for other heroes (WARDED still applies).
- Echoes are not saved; the meter, chosen Canticle and counters are.
