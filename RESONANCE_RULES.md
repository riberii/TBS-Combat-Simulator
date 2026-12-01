# Resonance — rules as implemented (roadmap S3, logic only)

Status: **implemented and tested, OFF by default, no UI.** Nothing in the game shows or switches it on yet (S4). Evidence for
everything below is STUB-level (real combat code on the import-only pygame stub); it has never run on real pygame-ce, and no
human has played it. Every number is a first pass.

The switch: `core.config.RESONANCE_DEFAULT_ENABLED = False`; per run it is `GameState.resonance.enabled`.
With it off the combat code takes the old path (V3 tripwire identical, `tests/test_resonance_combat.py::OffByDefaultTests`).

## Vocabulary
Every card (`Card.tags`) and ability (`core/ability_tags.py`) carries tags: SETUP, STRIKE, WARD, SHIFT, SILENCE, DETONATE.

## Echoes
An action by hero A leaves an **Echo** when it carries SETUP or SILENCE (attached to each foe it targets) or WARD or SHIFT
(attached to the party). STRIKE and DETONATE are payoffs: they never leave an Echo. Rules:
- at most **3** Echoes per site (a foe, or the party); a new one evicts the oldest; the same tag from the same hero refreshes;
- an Echo lasts **2 rounds** (usable in the round after it was made, gone in the one after that);
- a hero never pairs with their own Echo, so solo parties get no Counterpoints;
- a dead foe loses its Echoes; every new fight starts with an empty board (Echoes are **not saved**).

## Counterpoints (the pairing table)
When hero B acts and an Echo from a *different* hero sits on the same site, the oldest matching Echo is consumed (once per
action) and a Counterpoint fires. Each fired Counterpoint adds **25** meter (max 100).

| Echo | B's action tag | Counterpoint | Effect |
|---|---|---|---|
| SETUP | STRIKE | Resonant Rupture | +25% of the damage B dealt to that foe, and Exposed |
| WARD / SHIFT | SHIFT / WARD | Sanctuary Veil | both heroes Warded 1 turn, threat x0.4, +15 barrier to heroes with a barrier pool (Witch only today) |
| SETUP | DETONATE | Harmonic Blast | 50% of the damage dealt splashes onto each adjacent foe |
| SILENCE | STRIKE | Staggering Cadence | cancels a Charge/Heavy/Devastate intent; if there is none, Suppresses the foe |

Bonus damage goes through `take_damage` directly (never `strike`), so it draws **no random numbers**: enabling Resonance
leaves the RNG stream untouched (tested). Items never leave Echoes.

## Canticles (turn-free, meter must be 100)
Cast with `CombatSystem.cast_canticle()` during a hero's MENU phase; it spends the meter and does not use the turn.
- **Ruin**: every foe takes 2.5x the strongest living hero's attack.
- **Refuge**: every living hero is cleansed of Burn/Exposed/Suppressed/Chill/Shock, gains Warded 2 turns and +25 barrier (Witch).
- **Unbinding**: every Fallen Angel's restraints break; every foe loses Guard/Empowered/Warded/Provoke.
The party default follows its tag mix (`choose_canticle`); `ResonanceState.select()` overrides it. The meter carries between fights.

## Events
`EventKind.ECHO` (data `action` = add / refresh / evict / expire / drop), `COUNTERPOINT`, `CANTICLE`. S4 can drive all UI from these.

## Known limits (deliberate or open)
- Barrier exists only on the Witch; elsewhere Veil/Refuge's barrier part does nothing.
- Cadence falls back to Suppressed when the foe is not charging.
- Fire/Shadow detonators can re-apply their own status on a weak foe (normal elemental rule).
- An ability that fails its resource check after being chosen would still register its tags (menu gating makes it near-unreachable).
- Meter gain, bonus sizes and Canticle strength are untuned; the sim bot cannot judge balance.
