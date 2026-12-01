# Angel Control Rules (menu rework + grid + bindings)

Evidence: implemented and tested headless (STUB) and rendered in EMULATION. **Never run on real pygame-ce, never played by hand.**
All rules live in `systems/control.py` (pure data) and the small hooks in `entities/player.py` (`FallenAngel`) and
`systems/combat_system.py`. Nothing here is saved: the grid and the bindings belong to one fight and start empty in the next.

## 1. The minimal combat menu (all classes)
Root menu, JRPG style: **Attack / Skill / Item**, plus **Command** for the Fallen Angel.
* **Attack** = the hero's first single-target offensive ability (so every class keeps a one-press basic hit).
* **Skill** = every other ability **and** the cards in hand, in one list (there is no separate "Cards" row any more).
  The hand tray (TAB / mouse) still works exactly as before.
* **Item** = the shared party bag. `Esc` / `Back` goes up one level; number keys 1-4 pick root rows; mouse hover/click as before.
* `[E]` on a hovered restraint (Break Restraint aimed at one chain) still works from any menu level.
* `CombatSystem.legacy_menu()` rebuilds the old flat list **only** for `tools/balance_sim.py`, so the V3 balance tripwire still compares like with like.

## 2. Command (Fallen Angel only)
| Entry | Cost | Effect |
|---|---|---|
| **Bind** | MP per binding | Put a restraint on her (table below). Turn-free. `Release All` removes them (free). |
| **Set Trap** | 8 MP, turn-free | Lay a shock glyph on an empty grid cell (max 3). |
| **Step** | free, once per turn | Move her one cell (orthogonal) on the grid. |
| **Heel** | free, uses her step | Haul her back to B2; a glyph there fires. |
| **Stand Down** | ends the turn | She holds: +15 STA, +10 LUC, never shocked, no tightening. |

## 3. The grid
3x3, columns A-C, rows 1-3 (`A1` top-left). She starts on `B2`. A glyph fires when she **steps** onto it or **Aerial Dash lunges**
her onto it (Dash lands on row 1 of the target foe's column: foe #1 -> A1, #2 -> B1, #3 -> C1, then wraps). A fired glyph is spent.
The grid is drawn inside the command panel whenever a Command menu is open; in Set Trap / Step the cells are clickable.

## 4. Shock
-8 HP (never lethal) and -8 LUC, `SHOCK!` alert, small screen shake. No RNG: same inputs, same result.
Triggers: a glyph firing; with the Collar worn: defying an order (Break Restraint, Writhe in Chains, Pierce Palm) or sinking to 0 lucidity.

## 5. Bindings (each also gives +3 LUC at the start of her turn, capped at +9)
| Binding | MP | What it does |
|---|---|---|
| Cuffs | 6 | Also sets Penitent Manacles: attacks need a typing QTE. |
| Chain | 6 | Also sets Abyssal Anchor: -4 STA regen, Aerial Dash locked. |
| Cords | 6 | Aerial Dash locked; Break Restraint costs +10 STA. |
| Magic Bind | 10 | Halo Detonation sealed. |
| Wing Bar | 8 | Cursed wings barred: Aerial Dash locked, Barbed Wings can no longer bleed her. |
| Spotlight Bind | 8 | Pinned in the Choir's light: foes weigh her x3 when choosing a target. |
| Obedience Collar | 12 | Shocks defiance; at 0 lucidity she is shocked and dragged back to 15 LUC instead of going into bloodlust. |

Cuffs/Chain disappear from her list when Break Restraint shatters the matching curse.

## 6. Choir's Hold (round-1 opening, lone Angel only)
A lone Fallen Angel opens every fight seized by the Choir: Cuffs, Chain, Wing Bar and Collar are on her for free, **Slash, Dash and
Halo are locked**, and her HP can never drop below 1 during round 1 (she can be hurt badly, not killed). Round 2 lifts the lock and
the floor; the bindings stay until she breaks them (Break Restraint is still collar-shocked, shock is never lethal). In a party with
other heroes nothing changes. `state.opening_hold = False` switches it off (the balance sim does, to keep the V3 tripwire comparable).
Rules: `systems/control.py` (HOLD_*), `FallenAngel.begin_hold/end_hold/take_damage/_apply_hold`, `CombatSystem._begin_choir_hold`. Tests: `tests/test_choir_hold.py`.

## 7. Known limits (honest list)
* No new art: Cords / Magic Bind / Wing Bar / Collar show as cyan badges and in the Bind list, not as new on-body sprites (art provenance is still unresolved).
* The grid belongs to the Angel only. A whole-battlefield grid for every hero and foe is NOT implemented.
* Numbers are first-pass and untuned. The balance bot cannot judge them.
* Bindings and the grid are not saved (a save/load mid-fight restarts the fight state anyway).
* Never run on real pygame-ce; the grid panel was only seen in the emulated render (`QA/emulated_previews`, scenes `command_root`, `command_grid`, `command_bind`).

## 8. Slow defeat (lone Angel)
When a party containing the Fallen Angel is defeated, the result screen reveals `story.ANGEL_DEFEAT_BEATS` one beat per 2.4 s under a pulsing blood vignette (dark horror, nothing sexual). Never seen on real pygame-ce.

## 9. Disruptor Core and Halo-Tails (Angel devices; rules in `systems/devices.py`, tests `tests/test_devices.py`)
Per fight, never saved, no RNG, never lethal. A lone Angel's Choir's Hold starts her at tail mass 2 and Core 25.
**Disruptor Core** (arcane governor under her ribs): charge 0..100. Gains +8/turn, +2 per curse restraint, +1 per 8 tail mass, +25 Halo
Detonation, +15 any shock, +10 failed tail pull; breaking a restraint -10. HUMMING (40+): no mana regen. SEIZING (70+): every action +3 STA.
At 100 it DISCHARGES: -12 HP (never lethal), -15 LUC, mana 0, -10 STA, charge back to 30. Command: **Vent Core** (6 MP, free, 1/turn, -35)
and **Throttle** (toggle: gain halved, she recovers 3 less STA/turn).
**Halo-Tails**: mass 1..32, doubles at the start of each of her turns unless a Pull succeeded since the last (not on her first turn).
Weight: every action and every grid Step costs +mass//4 STA and her STA recovery drops by the same. Mass >=16: Aerial Dash locked.
Mass 32 (PINNED): only Pull Tails and Break Restraint remain. **Pull Tails** (6 STA, timing QTE; tier = 1 + mass//4, so heavier = narrower):
success halves mass (leaving <=2 buys one slack turn), failure doubles it at once, -5 LUC, +10 Core.
Visuals: DEVICES block in the combat sidebar (Core ring that fills/pulses cyan->amber->red; tail fan with one strand per doubling),
CORE/TAILS badges, CORE/TAIL class bars, alerts (TAILS GROW / TAILS SURGE / CORE DISCHARGE). Seen only in the emulated render (`devices` scene).

## 10. Arrow-input hardening
Rune, Sigil-Court and Memory arrow answers now ignore (a) any press in the first 0.2 s after the input phase opens (a press carried over from the
menu) and (b) presses closer than 0.08 s (key-repeat / held key). The headless probe found no single press that wins any trial, so the exact
"one push finishes it" report was NOT reproduced; this hardening targets the likely causes. Tell me the exact restraint if it persists.
