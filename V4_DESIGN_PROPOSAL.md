# V4 Design Proposal — "The Choir Answers"

Companion documents: `V4_TECHNICAL_AUDIT.md` (facts and bugs), `V4_IMPLEMENTATION_ROADMAP.md` (session plan).
Evidence labels as defined in the audit. Anything about the game's current content is VERIFIED-READ/RUN unless stated.

## 1. Vision

V3 is a competent one-fight-after-another tactical RPG with a lot of *systems* (8 classes, restraint trials, QTEs, cards, shrine, skill tree) but three structural gaps: the run has no **shape** (a fixed ladder of 12 halls), the party has no **reason to be a party** (classes never interact; the documented Echo/Counterpoint system was never built), and the long game has no **destination** (Story ends at hero level ~7; level cap 30 and mastery are unreachable).

V4's promise, in one sentence: **every run is a route you choose, every fight is a duet your party plays together, and every class you play leaves you permanently stronger.**

Three pillars, plus a foundation phase that must come first:

| # | Pillar | One-line description |
|---|---|---|
| A | **Abyssal Expedition** (incl. **First Descent** onboarding) | A branching 3-act route map: skirmishes, elites, rest, merchant, shrine, events, boss. |
| B | **Choir Resonance** | Echo/Counterpoint combos between different heroes, a resonance meter, three party "Canticle" ultimates, boss Overtures. |
| C | **Class Mastery & content depth** | Account-level per-class Mastery Ranks that unlock new cards/perks, plus card/relic pools brought to a viable size. |
| F | **Foundation** (not a pillar) | P0 fixes, save v2 scaffold, `main.py` extraction, truthful docs, CI script. |

## 2. Target audiences

- **New players** (high priority): need a short, guided, winnable first run (First Descent), readable intents, a map that explains risk, and decks that don't feel empty. Today the first 3 halls are 1 enemy each and the card pool repeats within two drafts.
- **Returning V3 players** (high): keep all modes, saves and the skill tree; gain a new mode, new combat verbs and meaningful long-term unlocks. Nothing they own is removed.
- **Replayability seekers**: seeded maps, 8 classes × party combinations × draft/relic variety, optional difficulty ranks.

## 3. Competitive research

Sources: official store/developer pages and community wikis retrieved in V4 Parts 1 and 2 (Slay the Spire wiki.gg, Monster Train store/updates, Across the Obelisk store pages; and, added in Part 2, the Gordian Quest [Steam store page](https://store.steampowered.com/app/981430?l=english) and the Darkest Dungeon II wiki pages [Darkest Dungeon II](https://darkestdungeon.wiki.gg/wiki/Darkest_Dungeon_II) and [Confession](https://darkestdungeon.wiki.gg/wiki/Confession)). Every statement in the "observed" column was read from those pages; nothing was played. No mechanics are being copied verbatim; we adopt *principles*.

| Game | What was observed (retrieved) | Principle we adopt | What we deliberately do differently |
|---|---|---|---|
| **Slay the Spire** | Branching map of seven node types (monster, elite, rest, unknown, treasure, merchant, boss); rest = heal 30% or upgrade; elites reward relics; designer states the core is risk vs reward restated at every scale; meta-progression adds variety more than power. | Routes as chosen risk; elites ⇒ relic; rest = heal-or-improve; map seeded and pruned of unfair streaks. | Our fights are 1–3 hero parties with real-time QTEs and intents, so map is shorter (3 acts × 7 floors) and fights fewer but heavier. |
| **Monster Train** | 220–250+ cards, 88 artifacts, upgrade any card twice, duplication nodes, 25 difficulty ranks, clan levels unlocking cards, gold border for cleared cards. | Mastery-driven card unlocks; layered difficulty ranks; cosmetic mastery frames; duplication/upgrade as map choices. | We won't copy the lane/unit model; ranks capped at 10 to be testable. |
| **Across the Obelisk** | Party of 4 heroes from 16 across 4 classes, deck per hero, 500+ cards, optional "Corruption" fights adding risk and reward, perk points, upgradeable cards in multiple branches. | Party composition matters; optional harder fights for extra reward; per-hero progression. | Single player 1–3 heroes; cohesion via Counterpoint tags, not four separate decks only. |
| **Gordian Quest** | Steam page: "deckbuilding RPG" with turn-based combat; party of three from ten classes; "nearly 800" passive and active skills; weapons, armor and "enchanted trinkets"; four modes: a 4-act **Campaign**, a roguelite **Realm Mode** ("Complete 5 realms, or take on an endless challenge"), an end-game **Adventure Mode** of procedurally generated areas and solo challenges, and 1v1 Skirmish; an **Artifacts** system gives "carryover rewards and progression" across modes; Hardcore (permadeath) vs casual (death "only a setback"). | Same three-hero party scale as ours, so its framing of one campaign + one roguelite mode + an endgame mode is a useful template; account-level carry-over (our Class Mastery) can feel like its Artifacts without touching run balance. | Equipment is rejected for V4 (a second economy to balance next to cards and relics). Its skill breadth (~800) is out of reach; our depth comes from 72 class cards, not slots. |
| **Darkest Dungeon II** | Wiki: a four-hero party travels a ruined kingdom by stagecoach; each journey is a chain of regions the player picks at the Inn, with random modifiers and goals; **Confessions** are five sequential "acts", each a full playthrough that unlocks the next and **raises difficulty** (higher chance of buffed "ordained" enemies, different final boss, region count, Flame effects); heroes are unlocked with Candles of Hope; skills are upgraded by a Mastery Trainer; relationships (rapport/rivalry) give battle boons or cause mistakes, and maxed stress causes a meltdown. | Escalating, sequentially unlocked difficulty tiers with a distinct final boss each: this is the model for our later "Last Canticle" idea and for boss Overtures; choosing the next region at a safe stop supports Abyssal Expedition routes; relationships show that party composition can be felt in play. | Rejected for V4: a full relationship/stress simulation (large, hard to balance, hard to test); our Choir Resonance covers "party matters" more cheaply. The endgame tier ladder is deferred to V4.1 (Last Canticle). |

Honest limitation: conclusions about design *quality* of these games are from store text and wiki summaries, not from playing them. The Gordian Quest page does not explain how its card system works, so nothing is claimed about it.

## 4. Existing problems V4 addresses

Cross-reference to audit IDs: BUG-01 (mode loss), BAL-01 (mastery unreachable), CARD-01 (thin pools), ABIL-01 (no Echo/Counterpoint), DOC-01 (docs), ARCH-01 (monolith), PUB-01/VER-01 (provenance/real-pygame unknowns — *owner-side blockers; V4 cannot fix them by code*).

## 5. Selected major features

### 5A. Abyssal Expedition (and First Descent)

**What it is.** A new mode, `run_mode = "expedition"`, three acts. Each act is a seeded DAG of 7 floors (3–4 lanes) ending in an act boss. Story Campaign and Endless stay exactly as they are.

**Nodes (V4.0 set — all reuse an existing system or have a minimal new one):**
| Node | Content | Reuses |
|---|---|---|
| Skirmish | Normal fight scaled by act | `spawn_encounter`, drafts, rewards |
| Elite | Harder fight, guaranteed relic choice | draft/relic system; new elite enemies (§7) |
| Rest | Recover 30% HP **or** upgrade one card | `card_system.upgrade_card`, `rest_party` |
| Merchant | Existing shop with relic + card slot, escalating removal price | `inventory_system`, shop screen |
| Shrine | Existing risk/reward bargains | `systems/shrine.py` |
| Event | 10 short authored choices (V4.0), seeded, no combat | new `core/events.py` |
| Boss | Act boss drawn from the boss roster (Maelis / Orrick / Elowen / Vael), Act III always Vael | boss code, Overtures (5B) |

**Map generation rules (to be tested):** deterministic from run seed via a dedicated `_plan_rng("map", act)`; every node reachable from a floor-1 start and reaches the boss; no Elite on floors 1–2; at least 1 Rest and 1 Merchant per act; no two Rest/Merchant adjacent on one path; max 2 Elites in a row on any path is forbidden (anti-streak). No unreachable nodes after pruning.

**Boss/act arc and pacing target:** ~35–45 minutes per full run once tuned (UNVERIFIED target; needs playtest).

**First Descent (onboarding).** The first time a profile starts a game, the title menu offers "First Descent": a fixed-seed, 1-hero, 6-node mini-expedition (3 skirmish, 1 rest, 1 elite-lite, 1 boss-lite) with context prompts for: reading intent, drawing/playing a card, a Counterpoint (a fixed 2-hero party, Warrior + Witch, so a cross-hero Counterpoint can occur; no scripted NPC allies), choosing a path at a fork. Finishing it unlocks a normal Expedition and awards shards. Reuses `core/tutorials.py` text and sparring infrastructure. Skippable and replayable from the Class Academy.

**Save compatibility.** Payload `version` 1 → 2 adds an optional `expedition` object (`act`, `floor`, `node_id`, `map` seed + visited path, `cleared`, per-run flags). A V3 save loads in V4 unchanged (migration sets `expedition = None`). A V4 expedition save opened by V3 is rejected by the existing forward-compat error — acceptable and documented. Mid-node saves remain "at node entry" (enemies respawn), same as today.

### 5B. Choir Resonance (Echo / Counterpoint, scaled to be buildable)

Today only cards carry tags. V4 implements a reduced version of the Bible, in a **new pure module `systems/resonance.py`** with a handful of hooks in `combat_system.py`.

1. **Tags on abilities.** Add a `tags` tuple to all 37 existing abilities (mapping table in data, validated by `validate_content`). Tag set: `SETUP, STRIKE, WARD, SHIFT, SILENCE, DETONATE` (as in the Bible).
2. **Echo.** When a hero uses an ability or card, the target (or the acting hero's ally target for WARD/SHIFT) receives an **Echo** (tag, source hero, expires in 2 rounds; max 3 per target).
3. **Counterpoint.** When a *different* hero then acts on a target with an Echo and a complementary tag, it triggers (consuming the Echo):
   - SETUP + STRIKE → **Resonant Rupture**: +25% damage and Exposed-lite (Vulnerable) 1 round.
   - WARD + SHIFT → **Sanctuary Veil**: +15 barrier, threat shed.
   - SETUP + DETONATE → **Harmonic Blast**: splash to adjacent foes.
   - SILENCE + STRIKE → **Staggering Cadence**: cancels a telegraphed charge/heavy intent.
4. **Resonance meter.** Each Counterpoint adds charge (0–100). At 100 the party may spend a turn-free **Canticle**; there are three, chosen at run start by the party's tag mix (or manually in the pause menu): *Canticle of Ruin* (big AoE damage), *Canticle of Refuge* (party barrier + cleanse), *Canticle of Unbinding* (break all Angel restraints / strip enemy buffs). Three, not eight class ultimates, to stay buildable.
5. **Boss Overtures.** The four bosses gain a two-measure cycle: *Measure 1* announces a named Overture (visible on the intent line); *Measure 2* executes unless a specific Counterpoint lands. Replaces the single "charge → devastation" telegraph for them; ordinary enemies unchanged.
6. **Determinism.** Resonance consumes **no new RNG** in damage resolution; save/load round-trips Echoes and meter.
7. **Fairness/readability.** Echo pips shown above the target, tooltip text, Counterpoint toast + FX. Solo runs can still build Echoes on themselves for WARD/SHIFT but get no cross-hero Counterpoints — solo is intentionally weaker at this and balance accounts for it.

*Why this and not the Bible verbatim:* the Bible's resource names and abilities don't exist in code (audit DOC-01); a full rewrite of kits would break saves and tests. Tagging existing abilities is additive.

### 5C. Class Mastery & content depth

**Mastery re-base.** Hero level 30 is unreachable (audit BAL-01), so mastery cannot hang off it. Instead:
- **Mastery XP is account-level, per class, stored in the profile** (`core/meta_progression.py`, profile schema 1 → 2 with migration).
- Earned at run end: base by act reached + bosses + Counterpoints triggered (capped), win bonus; any mode except Training.
- **Ranks 1–10.** Rank thresholds are tuned so Rank 5 ≈ 6–8 runs with one class, Rank 10 ≈ 30+ runs (UNVERIFIED target).
- Rewards: odd ranks add a **new class card** to that class's draft pool (5 per class ⇒ 40 cards); even ranks grant a cosmetic (frame/title) or a small perk-slot; rank 10 adds a gold card-frame style and a title. No raw stat inflation.
- Existing `hero.mastery_xp` (level-30 overflow) stays as-is for compatibility and gains a modest shard conversion at run end (optional, low priority).

**Content depth targets (V4.0):** class cards ≥ 9 per class (72 total; Tank/Rogue/Kitsune/Vampire/Dragonkin raised from 1), shared pool 8 → 16, relics 6 → 24 (including 6 Resonance-themed), 10 → 14 shop items. Every new card has tags that exercise Counterpoint. `validate_content` gains count/uniqueness/tag checks.

**Difficulty ranks ("Dissonance 0–10", Expedition only):** each rank adds one explicit enemy modifier (e.g. +10% HP, elites on floor 2, fewer rest heals), cumulatively; unlocked by clearing the previous rank. Inspired by Monster Train/Slay the Spire ascension-style ladders; capped at 10.

**Shops/rewards.** Merchant: one relic slot, 3 card slots (class-weighted), removal price rises per use, reroll costs gold. Elite = relic choice of 3. Boss = rare card/relic pick. All drawn from seeded RNG streams.

## 6. Rejected or deferred features (with reasons)

| Feature | Decision | Reason |
|---|---|---|
| **The Last Canticle** postgame | **Deferred to V4.1**, designed on the Expedition engine as a 4th act (2 new bosses, Dissonance 10 entry gate) | Needs the map, Resonance and mastery first; building it first would mean building those twice. |
| **Ninth playable class** | **Rejected for V4** | 5 of 8 classes have 1 class card; each class costs sprite + kit + cards + 6 perks + tutorial; art provenance unresolved (PUB-01). Depth in existing classes has higher value. |
| Eight class ultimates | Rejected | 3 Canticles deliver the "team ultimate" fantasy at ~1/3 the cost. |
| Equipment slots (Gordian-style) | Rejected for V4 | Another economy to balance; cards/relics already fill that role. |
| Online/co-op | Rejected | Out of scope; determinism isn't network-grade. |
| New engine / renderer rewrite | Rejected | Pygame-ce remains authoritative; extract, don't rewrite. |
| New enemy sprite set / new music | Stretch only | Blocked on provenance; procedural FX/SFX only. |

## 7. Enemy and boss concepts (new)

Six **elites** (Expedition elite nodes; also usable in Endless later), each interacting with Resonance:
1. **Hollow Cantor** — eats Echoes (removes one per turn); punishes passive tag-stacking.
2. **Chain-Warden** — binds a hero (uses the Fallen Angel restraint vocabulary on other classes as a lighter "Bound" status).
3. **Gloam Matron** — summons two thralls; Harmonic Blast counters.
4. **Ember Acolytes (pair)** — linked HP; killing one enrages the other.
5. **Mirror Penitent** — copies the party's last Counterpoint tag onto itself as a defensive Echo.
6. **Bell-Ringer** — sets the boss-Overture tempo in its own mini form (teaches Overtures before the act boss).

Existing four bosses get Overtures (Maelis: *Gilded Verdict*; Orrick: *Dirge of Silence*; Elowen: *Briar Hymn*; Vael: *Unheard Hymn*). Names are placeholders to be finalised in S5.

## 8. Gameplay flow (V4)

```
TITLE → [First Descent (first launch, skippable)] → MODE_SELECT
  Story / Endless / Boss Rush / Colosseum / Daily   (unchanged, fixes applied)
  Abyssal Expedition → PARTY_SETUP → DISSONANCE (0–N) → MAP
        MAP → node → (fight | rest | shop | shrine | event | treasure | boss)
        fight → REWARDS/DRAFT → MAP … → act boss → next act → final boss → RESULTS
RESULTS → mastery XP award → Mastery screen (per class rank-ups) → TITLE
```

## 9. UI and art requirements

New screens (all drawn procedurally with existing palette/panels; no new third-party art): **Route Map**, **Event**, **Mastery** (rank track per class), **Dissonance select**, Resonance HUD (meter + Echo pips + Canticle button), Overture banner. Combat UI fix pass for the empty-centre layout and hero scale only after real-pygame screenshots exist.
Art policy: **no new raster art is added until PUB-01 is resolved by the owner.** New FX reuse the existing `ui/vfx.py` art-effect lifecycle and generated sheets; new SFX are procedural in `systems/audio_system.py` with numeric tests (and an explicit "not listened to" label).

## 10. Technical architecture

New modules (pure, testable without pygame): `core/expedition.py` (map generation + state), `core/events.py`, `core/mastery.py`, `core/run_modes.py` (extract mode logic from `main.py`; fixes BUG-01 structurally), `systems/resonance.py`. UI: `ui/map_view.py`, `ui/screens/` (staged extraction from `main.py`; start with new screens, migrate existing ones opportunistically, never a rewrite).
`GameState`: `version` 2 + optional `expedition`, `resonance` blocks; `_SUPPORTED_SAVE_VERSIONS = {1, 2}`; envelope schema stays 1 unless needed. Profile schema 1 → 2 for mastery.

## 11. Save compatibility approach

1. Commit a **real V3 fixture set** (generated by running the baseline commit) under `tests/fixtures/saves_v3/` (autosave per mode, mid-run with cards/relics/shrine, profile with skill tree).
2. Every schema bump ships with a migration function **and** tests loading those fixtures.
3. New fields have constructor defaults; unknown fields ignored (existing behavior).
4. V4 never silently overwrites a V3 save: first write after migration keeps the `.bak`.

## 12. Testing strategy

- Pure-module unit tests (map DAG properties over ≥200 seeds; resonance pairing table; mastery thresholds; event outcomes).
- Determinism tests (same seed ⇒ same map, offers, Counterpoints).
- GameApp scenario tests under the stub/emulation: mode start → autosave → continue → finish for every mode (closes BUG-01 class of bug).
- Save-fixture migration tests; save round-trip fuzz.
- `tools/balance_sim.py` upgraded: card-play policy, intent awareness, Counterpoint-seeking; tripwire thresholds committed in a JSON file.
- `tools/ci_check.py` prints an evidence table (compile, unittest, validate, smoke, sim, emulated render) and refuses to label anything "real pygame" unless `pygame.IS_CE` is truthy and not the emulation.
- Owner-side checklist (real pygame-ce, real audio) kept in `RELEASE_ACCEPTANCE_CHECKLIST.md`, rewritten to contain only ticks backed by evidence.

## 13. Development priorities

1. Foundation (P0 bugs, truthful docs, fixtures, CI, mode extraction).
2. Content data layer (ability tags, card/relic framework, validators).
3. Resonance core → Resonance UI/Overtures.
4. Expedition core → Expedition UI/nodes → First Descent.
5. Mastery + remaining content → elites/balance → polish → release candidate.

## 14. Feasibility and risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Real pygame-ce behaviour differs from stub/emulation | **High** (never run on V3) | High | Owner runs a smoke checklist after S1 and after each UI session; keep UI code simple; no reliance on emulation for acceptance |
| Asset provenance blocks release | Medium–High | **Critical** | Owner action; V4 adds no new art; swappable asset layer already exists (`ui/assets.py` path jail) |
| `main.py` grows further | High | Medium | S1 extraction + rule: new screens go in `ui/screens/` |
| Resonance makes combat unreadable | Medium | High | Max 3 Echoes/target, strict pip UI, playtest feedback loop, setting to hide Echo pips |
| Balance bot can't judge new systems | High | Medium | S4/S10 bot upgrade; explicit "balance UNVERIFIED by humans" label |
| Save migration bug corrupts V3 saves | Low | Critical | Fixtures, `.bak` retention, v1 read-only tests, no destructive rewrite |
| Scope creep (Last Canticle, 9th class) | Medium | High | Rejected/deferred list above is binding; changes require a written justification in the handoff |
| Content volume (72 cards, 24 relics, 10 events) | Medium | Medium | Data-driven tables + validators; written in batches of ~12 with sim runs |
