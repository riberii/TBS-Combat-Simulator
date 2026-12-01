"""Turn resolution, damage maths, aggro, intercepts, enemy actions and the player menu flow.

Pure logic (no pygame). The UI feeds key names via `handle_key`, calls `update(dt)` and
drains `events` to drive logs and visual effects.

Tactical layer
--------------
* Telegraphs: every round each enemy's intent is announced with an `EventKind.INTENT` event and
  is available on demand through `intent_preview(foe)` (label, hint, damage, target, hits).
  Single-target attacks lock onto a hero at round start; Provoke and Guard intercepts are the
  counter-play. Sensory Deprivation (`intent_hidden`) masks the preview for the acting hero.
* Boss phases: bosses (`Enemy.is_boss`, or any enemy that has shown CHARGE/DEVASTATE) change at
  66% HP (ENRAGED: +20% power, staggered) and 33% HP (DESPERATE: +40% power, extra flurry hit,
  an extra chain on the Fallen Angel, intent re-rolled).
* Every state change the UI cares about is a structured `CombatEvent` (see `EventKind`).
"""
from __future__ import annotations

import logging
import random
from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING, Any, Callable, Optional

from core.config import Color, Pal, QteKind, max_single_hit
from core.elements import (BASE_STATUS_CHANCE, RESIST_AT, SHOCK_BONUS, STATUS_FOR, WEAK_AT, DamageType, affinity,
                            affinity_tag, attack_element, element_of_ability)
from core.perks import PERK_CAPS
from entities.base_entity import Ability, BaseEntity, Status, Target
from entities.enemy import Enemy, IntentKind
from entities.player import FallenAngel, Player, Restraint, Tank
from systems.inventory_system import ItemDef, apply_item
from systems.qte_system import ANGEL_WORDS, QTE, TypingQTE, create_qte
from systems.card_system import (CARDS, RELICS, CardBattle, can_pay, cost_label, card_text, effective_cost, pay,
                                 parse_ref, resolve as resolve_card, sanitize_deck, starter_deck)
from systems import control as ctl
from systems import devices as dev
from systems.hand_view import PILES, HandView, build_hand_view
from systems.resonance_effects import ResonanceDriver
from systems.restraint_trials import TrialLibrary, TrialMixin, trial_tier

if TYPE_CHECKING:
    from core.game_state import GameState

_LOG = logging.getLogger(__name__)

RESOLVE_DELAY = 0.9
ENEMY_DELAY = 0.75
QTE_WATCHDOG = 30.0            # seconds before a stuck QTE is force-failed
MAX_QUEUE_SKIPS = 64           # hard stop for dead/duplicate entries in the turn queue
MAX_STALLED_ROUNDS = 3         # rounds in a row with no actor before the encounter is aborted
GUARD_HEAVY_FACTOR = 0.6       # Guard keeps 60% of heavy / area / boss damage
BOSS_PHASE_THRESHOLDS = (0.66, 0.33)   # HP ratios that open phase 2 and phase 3
BOSS_PHASE_POWER = (1.0, 1.2, 1.4)     # enemy attack multiplier per boss phase
LOW_STAMINA = 20
_PHASE_NAMES = {2: "ENRAGED", 3: "DESPERATE"}
_RESOURCE_ATTRS = ("hp", "stamina", "mana", "lucidity")


class Phase(Enum):
    MENU = "menu"
    TARGET = "target"
    QTE = "qte"
    RESOLVE = "resolve"
    ENEMY = "enemy"
    VICTORY = "victory"
    DEFEAT = "defeat"


class EventKind(Enum):
    DAMAGE = "damage"
    CRIT = "crit"
    HEAL = "heal"
    LOG = "log"
    ALERT = "alert"
    SHAKE = "shake"
    LUNGE = "lunge"
    DEATH = "death"
    # --- structured events for UI popups -------------------------------------------------
    INTENT = "intent"                        # enemy telegraph (uid=foe, amount=dmg/hit, source_uid=target hero)
    INTERCEPT = "intercept"                  # uid=intercepting tank, source_uid=hero that was protected
    BOSS_PHASE = "boss_phase"                # uid=boss, amount=new phase (2 or 3), power=attack multiplier
    RESTRAINT_APPLIED = "restraint_applied"  # uid=angel, amount=chains now worn, text=label
    RESTRAINT_BROKEN = "restraint_broken"    # uid=angel, amount=chains still worn, text=label
    GOLD = "gold"                            # amount=total gold earned (victory only)
    XP = "xp"                                # amount=total XP earned (victory only)
    ERROR = "error"                          # recoverable problem; text explains it
    ACTION = "action"                        # committed player action; data carries action/item key for UI/audio
    LUCIDITY = "lucidity"                    # Fallen Angel lost lucidity; amount is the loss
    DODGE = "dodge"                          # prepared evasion avoids a committed single-target hit
    # --- V4 Choir Resonance (emitted only while GameState.resonance.enabled) --------------------------------------
    ECHO = "echo"                            # uid=site (foe uid, 0 = party), amount=Echoes now on it, text=tag, data.action=add|refresh|evict|consume|expire|drop
    COUNTERPOINT = "counterpoint"            # uid=site, amount=meter gained, text=name, source_uid=hero who completed it, data.kind/echo_tag/action_tag/meter
    CANTICLE = "canticle"                    # uid=casting hero, text=name, data.canticle=RUIN|REFUGE|UNBINDING


@dataclass
class CombatEvent:
    kind: EventKind
    uid: int = 0
    amount: int = 0
    text: str = ""
    color: Color = Pal.TEXT
    power: float = 0.0
    source_uid: int = 0                      # entity that caused the event (0 = none/unknown)
    data: dict[str, Any] = field(default_factory=dict)   # extra structured payload (see emit sites)


@dataclass
class MenuEntry:
    label: str
    cost: str = ""
    enabled: bool = True
    hint: str = ""
    ability: Optional[Ability] = None
    item: Optional[ItemDef] = None
    kind: str = ""                  # '' (ability/item) | 'items' | 'skills' | 'command' | 'cards' | 'card' | 'mulligan' | 'back' | see _activate
    card: Optional[str] = None      # card ref ('strike' / 'strike+') for kind == 'card'
    card_index: int = -1
    payload: str = ""              # kind 'bind' -> Binding name; 'trapcell' / 'stepcell' -> cell label


@dataclass(frozen=True)
class IntentPreview:
    """What the UI should show above an enemy. `hidden` previews carry no information."""
    uid: int
    kind: Optional[IntentKind]
    label: str
    hint: str
    power: float = 0.0
    hits: int = 1
    damage: int = 0            # raw damage per hit before armour / Guard
    target_uid: int = 0        # hero the attack is locked on (0 = random / everyone / none)
    area: bool = False
    hidden: bool = False
    phase: int = 1
    color: Color = Pal.TEXT


_GUARD_CUT = round((1.0 - GUARD_HEAVY_FACTOR) * 100)
_INTENT_INFO: dict[IntentKind, tuple[str, str, Color]] = {
    IntentKind.SKIP: ("Dazed", "Loses its turn.", Pal.DIM),
    IntentKind.ATTACK: ("Attack", "One hit on the marked hero. A guarding Tank intercepts; Provoke redirects.", Pal.TEXT),
    IntentKind.HEAVY: ("Heavy strike", f"Big hit on the marked hero. Guard cuts it by {_GUARD_CUT}%; a guarding Tank intercepts.", Pal.ORANGE),
    IntentKind.MULTI: ("Flurry", "Several hits on random heroes. A guarding Tank intercepts each one.", Pal.TEXT),
    IntentKind.CHARGE: ("Gathering power", "Next turn it DEVASTATES everyone. Stun or burst it down now.", Pal.ORANGE),
    IntentKind.DEVASTATE: ("Devastation", f"Hits every hero, cannot be intercepted. Guard cuts it by {_GUARD_CUT}%.", Pal.RED),
    IntentKind.CURSE: ("Binding curse", "Chains the Fallen Angel and drains lucidity. Break chains or kill it first.", Pal.PURPLE),
}
_DAMAGE_KINDS = frozenset({IntentKind.ATTACK, IntentKind.HEAVY, IntentKind.MULTI, IntentKind.DEVASTATE})
_TARGETED_KINDS = frozenset({IntentKind.ATTACK, IntentKind.HEAVY})


class CombatSystem:
    """Runs one encounter from first round to victory/defeat."""

    def __init__(self, state: GameState) -> None:
        self.state = state
        self.rng = state.rng
        self.events: list[CombatEvent] = []
        self.phase = Phase.RESOLVE
        self.timer = 0.0
        self.round_no = 0
        self.active: Optional[BaseEntity] = None
        self.menu: list[MenuEntry] = []
        self.menu_idx = 0
        self.in_items = False
        self.menu_mode = "root"                           # root | skill | item | cards | command | bind | trap | step
        self.hand_focus = False                           # V3: True while the keyboard steers the hand tray
        self.hand_idx = 0                                 # V3: cursor inside the hand
        self.pile_view: Optional[str] = None              # V3: "draw" / "discard" / "exhaust" while the pile viewer is open
        self._from_hand = False                           # the pending card was chosen from the tray (Esc returns there)
        self.targets: list[BaseEntity] = []
        self.target_idx = 0
        self.qte: Optional[QTE] = None
        self._cur_dtype = DamageType.PHYSICAL             # element of the ability currently resolving
        self.card_battles: dict[int, CardBattle] = {}     # hero uid -> this battle's draw/hand/discard piles
        self.trials = TrialLibrary()                      # R2 anti-repetition picker (seeded through self.rng)
        self.trial_id: Optional[str] = None
        self.trial_result: Optional[dict[str, Any]] = None   # outcome of the last restraint trial, read by FallenAngel.use
        self.rewards: tuple[int, int] = (0, 0)   # (gold, xp) reported on victory
        self._entry: Optional[MenuEntry] = None
        self._target: Optional[BaseEntity] = None
        self._reported: set[int] = set()
        self._acted: set[int] = set()                    # uids that already took a turn this round
        self._locked: dict[int, int] = {}                # foe uid -> hero uid named by the telegraph
        self._intent_sig: dict[int, tuple] = {}          # last announced telegraph per foe
        self._boss_phase: dict[int, int] = {}
        self._boss_like: set[int] = set()
        for hero in state.players:                         # Perk: Measured Release
            if isinstance(hero, FallenAngel):
                hero.break_momentum = max(hero.break_momentum, min(hero.MOMENTUM_MAX, int(getattr(hero, "momentum_start", 0) or 0)))
        self._staggered: set[int] = set()
        self._restraint_snap: dict[int, frozenset] = {}
        self._turns_this_round = 0
        self._stalled_rounds = 0
        self._phase_clock = 0.0
        self._outcome_done = False
        self.resonance = ResonanceDriver(self)            # V4: no-op unless state.resonance.enabled
        self.resonance.begin_encounter()
        for hero in state.players:                         # V4 control: a fresh grid and no party bindings each fight
            if isinstance(hero, FallenAngel):
                hero.reset_control()
        self._begin_choir_hold()
        self._init_boss_phases()
        self._sync_restraints()
        self._begin_round()

    # ======================= event helpers (used by entities) ===========================
    def _emit(self, kind: EventKind, uid: int = 0, amount: int = 0, text: str = "",
              color: Color = Pal.TEXT, power: float = 0.0, source_uid: int = 0,
              data: Optional[dict[str, Any]] = None) -> None:
        self.events.append(CombatEvent(kind, uid, int(amount), text, color, power, source_uid,
                                       dict(data) if data else {}))

    def drain(self) -> list[CombatEvent]:
        out, self.events = self.events, []
        return out

    def log(self, text: str, color: Color = Pal.TEXT) -> None:
        self.state.add_log(text, color)
        self._emit(EventKind.LOG, text=text, color=color)

    def alert(self, text: str, color: Color = Pal.GOLD) -> None:
        self.state.add_log(text, color)
        self._emit(EventKind.ALERT, text=text, color=color)

    def shake(self, power: float) -> None:
        self._emit(EventKind.SHAKE, power=power)

    def _error(self, text: str) -> None:
        """Recoverable problem: logged for developers, shown to the UI, never raised."""
        _LOG.warning("combat: %s", text)
        self.state.add_log(text, Pal.RED)
        self._emit(EventKind.ERROR, text=text, color=Pal.RED)

    def _guarded(self, label: str, fn: Callable[..., Any], *args: Any) -> bool:
        """Run entity/item code; a crash becomes an ERROR event instead of a dead encounter."""
        try:
            fn(*args)
        except Exception:  # noqa: BLE001 - deliberate: keep the encounter alive
            _LOG.exception("combat: %s raised", label)
            self._error(f"{label} failed; the turn continues.")
            return False
        return True

    def enemies_alive(self) -> list[Enemy]:
        return [e for e in self.state.enemies if e.alive]

    def players_alive(self) -> list[Player]:
        return [p for p in self.state.players if p.alive]

    @property
    def intent_hidden(self) -> bool:
        """Sensory Deprivation hides enemy intent from the acting hero."""
        return isinstance(self.active, Player) and self.active.blackout

    @property
    def pending_entry(self) -> Optional[MenuEntry]:
        """Action currently being targeted, exposed read-only for the combat HUD."""
        return self._entry

    # ============================= damage API ==========================================
    # ---- R2: elements, perks ------------------------------------------------------------
    def _perk(self, hero: BaseEntity, name: str) -> float:
        """A hero's permanent perk value (0 for enemies / unknown), clamped to its design cap."""
        if not isinstance(hero, Player):
            return 0.0
        value = float(getattr(hero, name, 0) or 0)
        cap = PERK_CAPS.get(name)
        return min(cap, value) if cap is not None else value

    def _last_gasp(self, defender: BaseEntity, dmg: int) -> int:
        """Perk: survive a lethal blow at 1 HP, a limited number of times per battle."""
        if (isinstance(defender, Player) and dmg >= defender.hp > 1
                and int(getattr(defender, "perk_lastgasp", 0) or 0) > int(getattr(defender, "lastgasp_used", 0) or 0)):
            defender.lastgasp_used = int(getattr(defender, "lastgasp_used", 0) or 0) + 1
            self.alert(f"{defender.name} REFUSES TO FALL!", Pal.GOLD)
            self.log(f"{defender.name}'s last gasp holds at 1 HP.", Pal.GOLD)
            return defender.hp - 1
        return dmg

    def _reflect(self, attacker: BaseEntity, defender: BaseEntity, dealt: int) -> None:
        """Perk: Thorns return part of the damage a hero took to an enemy attacker."""
        pct = self._perk(defender, "perk_thorns")
        if pct > 0 and dealt > 0 and isinstance(attacker, Enemy) and attacker.alive:
            back = attacker.take_damage(max(1, int(dealt * pct)))
            if back:
                self._emit(EventKind.DAMAGE, attacker.uid, back, source_uid=defender.uid, data={"thorns": True})
                self.log(f"{defender.name}'s thorns lash {attacker.name} for {back}.", Pal.CYAN)
                self._check_death(attacker)

    def _apply_element_status(self, defender: BaseEntity, dt: DamageType, mult: float, dealt: int) -> Optional[Status]:
        """Elemental hits may leave a status. Weakness always does, a resisted hit never does."""
        spec = STATUS_FOR.get(dt)
        if spec is None or dealt <= 0 or not defender.alive or mult <= RESIST_AT:
            return None
        if mult < WEAK_AT and self.rng.random() >= BASE_STATUS_CHANCE:
            return None
        status, turns = Status[spec[0]], spec[1]
        if status is Status.BURN:
            defender.burn_power = max(defender.burn_power, max(2, int(dealt * 0.25)))
        defender.add_status(status, turns)
        self.log(f"{defender.name} is afflicted: {status.value}.", dt.color)
        return status

    def strike(self, attacker: BaseEntity, defender: BaseEntity, mult: float, *, true_damage: bool = False,
               crit_chance: float = 0.0, force_crit: bool = False, dtype: Optional[DamageType] = None) -> int:
        """Resolve one attack. Returns damage dealt (0 if either side is already dead).

        ``dtype`` defaults to the element of the ability being resolved (heroes) or the attacker's own element
        (enemies). Affinity, Shock and hero perks all apply here, so every damaging action shares one rule set."""
        if not attacker.alive or not defender.alive:
            return 0
        dt = dtype or (self._cur_dtype if isinstance(attacker, Player) else attack_element(attacker))
        raw = max(0.0, attacker.attack_power * mult)
        pet = getattr(self.state, "pet", None)
        if isinstance(attacker, Player) and pet == "hound":
            raw *= 1.10
        elif isinstance(defender, Player) and pet == "beetle":
            raw = max(0.0, raw - 3.0)
        if isinstance(attacker, FallenAngel) and attacker.restraints:
            # Remaining bound is never a free cosmetic state: every chain suppresses weapon output.
            bound_factor = max(0.34, 1.0 - 0.105 * len(attacker.restraints) - 0.075 * attacker.tightness)
            raw *= bound_factor
        raw *= 1.0 + self._perk(attacker, "perk_dmg")
        aff = 1.0 if true_damage else affinity(defender, dt)
        raw *= aff
        shocked = False
        if not true_damage and defender.has(Status.SHOCK):
            raw *= SHOCK_BONUS
            defender.statuses.pop(Status.SHOCK, None)
            shocked = True
        crit = force_crit or self.rng.random() < min(1.0, max(0.0, crit_chance))
        if crit:
            raw *= 1.8 + self._perk(attacker, "perk_crit_dmg")
        final = defender.mitigate(raw, true_damage=true_damage)
        guard = self._perk(defender, "perk_guard")
        if guard > 0 and not true_damage:
            final = max(1, int(final * (1.0 - guard)))
        final = self._last_gasp(defender, final)
        dealt = max(0, defender.take_damage(final))
        tag = affinity_tag(aff)
        self._emit(EventKind.CRIT if crit else EventKind.DAMAGE, defender.uid, dealt,
                   source_uid=attacker.uid, data={"crit": crit, "true": true_damage, "dtype": dt.name,
                                                  "affinity": tag, "shock": shocked})
        self._emit(EventKind.LUNGE, attacker.uid)
        self.shake(min(1.0, dealt / max(1, defender.max_hp) * 4 + (0.25 if crit else 0.0)))
        attacker.on_deal_damage(dealt)
        defender.on_hit_taken(dealt)
        color = Pal.GREEN if isinstance(attacker, Player) else Pal.RED
        note = {"weak": " WEAK!", "resist": " (resisted)"}.get(tag, "") + (" SHOCKED!" if shocked else "")
        elem = f" [{dt.value}]" if dt is not DamageType.PHYSICAL else ""
        self.log(f"{attacker.name} hits {defender.name} for {dealt}{elem}{' (CRIT!)' if crit else ''}{note}.", color)
        if not true_damage:
            self._apply_element_status(defender, dt, aff, dealt)
        self._reflect(attacker, defender, dealt)
        self._check_death(defender)
        if not defender.alive and isinstance(defender, Enemy):
            kill_heal = int(self._perk(attacker, "perk_kill_heal"))
            if kill_heal > 0 and attacker.alive:
                self.heal(attacker, kill_heal)
        self._update_boss_phases()
        self.resonance.note_damage(attacker, defender, dealt)
        return dealt

    def hurt_self(self, player: Player, amount: int, *, lethal: bool = False) -> int:
        """Self-inflicted HP cost (Overcast, Writhe...). Never lethal unless asked."""
        if not player.alive:
            return 0
        amount = amount if lethal else min(amount, player.hp - 1)
        if amount <= 0:
            return 0
        dealt = max(0, player.take_damage(amount))
        self._emit(EventKind.DAMAGE, player.uid, dealt, source_uid=player.uid, data={"self": True})
        self._check_death(player)
        return dealt

    def heal(self, target: BaseEntity, amount: int) -> int:
        healed = max(0, target.heal(max(0, amount)))
        if healed > 0:
            self._emit(EventKind.HEAL, target.uid, healed)
        return healed

    def report_rewards(self, gold: int = 0, xp: int = 0) -> None:
        """Emit GOLD / XP popups. Events only: the caller still owns granting the rewards."""
        gold, xp = max(0, int(gold)), max(0, int(xp))
        self.rewards = (gold, xp)
        if gold:
            self._emit(EventKind.GOLD, amount=gold, text=f"+{gold} gold", color=Pal.GOLD)
        if xp:
            self._emit(EventKind.XP, amount=xp, text=f"+{xp} XP", color=Pal.CYAN)

    def _check_death(self, entity: BaseEntity) -> None:
        if not entity.alive and entity.uid not in self._reported:
            self._reported.add(entity.uid)
            self._emit(EventKind.DEATH, entity.uid)
            self.log(f"{entity.name} falls!", Pal.GOLD if isinstance(entity, Enemy) else Pal.RED)
            if isinstance(entity, Player):
                self.state.party_deaths = getattr(self.state, "party_deaths", 0) + 1
            elif isinstance(entity, Enemy) and getattr(entity, "boss", False):
                self.state.elites_slain = getattr(self.state, "elites_slain", 0) + 1

    # ===================== consistency pass (runs after every action) ==================
    def _settle(self) -> None:
        """Clamp resources, report deaths/restraints/phases and refresh telegraphs."""
        for entity in [*self.state.players, *self.state.enemies]:
            self._clamp_resources(entity)
            if entity.alive:
                self._reported.discard(entity.uid)   # revived: a later death must be reported again
            else:
                self._check_death(entity)
        for p in self.state.players:
            if p.alive:
                self.state.lowest_hero_hp = min(getattr(self.state, "lowest_hero_hp", 999), p.hp)
        self._sync_restraints()
        self._update_boss_phases()
        self._refresh_intents()

    @staticmethod
    def _clamp_resources(entity: BaseEntity) -> None:
        for attr in _RESOURCE_ATTRS:
            value = getattr(entity, attr, None)
            if isinstance(value, (int, float)) and not isinstance(value, bool) and value < 0:
                try:
                    setattr(entity, attr, type(value)(0))
                except (AttributeError, TypeError):
                    pass

    # ============================ restraints ===========================================
    def _sync_restraints(self, source: Optional[BaseEntity] = None) -> None:
        """Diff every Fallen Angel's chains against the last snapshot and announce changes."""
        for hero in self.state.players:
            if not isinstance(hero, FallenAngel):
                continue
            now = frozenset(hero.restraints)
            before = self._restraint_snap.get(hero.uid, frozenset())
            if now == before:
                continue
            self._restraint_snap[hero.uid] = now
            for restraint in Restraint:
                if restraint in now and restraint not in before:
                    if source is not None:
                        self.alert(f"{source.name} binds {hero.name}: {restraint.label}", Pal.PURPLE)
                    else:
                        self.alert(f"{hero.name} is bound: {restraint.label}", Pal.PURPLE)
                    self._emit(EventKind.RESTRAINT_APPLIED, hero.uid, len(now), restraint.label, Pal.PURPLE,
                               source_uid=source.uid if source is not None else 0,
                               data={"restraint": restraint.name, "count": len(now)})
                elif restraint in before and restraint not in now:
                    self.log(f"{hero.name} breaks free: {restraint.label}", Pal.CYAN)
                    self._emit(EventKind.RESTRAINT_BROKEN, hero.uid, len(now), restraint.label, Pal.CYAN,
                               data={"restraint": restraint.name, "count": len(now)})

    def _bind_angels(self, source: BaseEntity, count: int) -> bool:
        """Chain every living Fallen Angel with up to `count` new restraints. Returns True if any was targeted."""
        hit = False
        for hero in self.players_alive():
            if not isinstance(hero, FallenAngel):
                continue
            hit = True
            free = [r for r in Restraint if r not in hero.restraints]
            picks = self.rng.sample(free, min(max(0, count), len(free)))
            for restraint in picks:
                hero.restraints.add(restraint)
            # Already fully chained: the curse bites into lucidity instead of fizzling.
            lucidity_before = hero.lucidity
            hero.lucidity = max(0.0, hero.lucidity - (15.0 if picks else 25.0))
            lost = lucidity_before - hero.lucidity
            if lost > 0:
                self._emit(EventKind.LUCIDITY, hero.uid, int(round(lost)),
                           f"{hero.name} loses {lost:g} lucidity", Pal.PURPLE,
                           source_uid=source.uid, data={"lost": lost, "reason": "binding curse"})
            self._sync_restraints(source)
        return hit

    # ============================ boss phases ==========================================
    def _is_boss(self, foe: Enemy) -> bool:
        flag = getattr(foe, "is_boss", None)
        if callable(flag):
            flag = flag()
        if flag is not None:
            return bool(flag)
        return foe.uid in self._boss_like

    @staticmethod
    def _phase_for(foe: Enemy) -> int:
        ratio = foe.hp / max(1, foe.max_hp)
        return 1 + sum(1 for threshold in BOSS_PHASE_THRESHOLDS if ratio <= threshold)

    def _phase_of(self, foe: Enemy) -> int:
        return self._boss_phase.get(foe.uid, 1) if self._is_boss(foe) else 1

    def _phase_power(self, foe: Enemy) -> float:
        return BOSS_PHASE_POWER[min(self._phase_of(foe), len(BOSS_PHASE_POWER)) - 1]

    def _init_boss_phases(self) -> None:
        for foe in self.state.enemies:
            if self._is_boss(foe):
                self._boss_phase[foe.uid] = self._phase_for(foe)

    def _note_boss_like(self, foe: Enemy) -> None:
        """Fallback boss detection: CHARGE / DEVASTATE are boss-only signature moves."""
        intent = foe.intent
        if intent is not None and intent.kind in (IntentKind.CHARGE, IntentKind.DEVASTATE) \
                and foe.uid not in self._boss_like:
            self._boss_like.add(foe.uid)
            self._boss_phase.setdefault(foe.uid, self._phase_for(foe))

    def _update_boss_phases(self) -> None:
        for foe in self.enemies_alive():
            if not self._is_boss(foe):
                continue
            current = self._boss_phase.get(foe.uid)
            target = self._phase_for(foe)
            if current is None:
                self._boss_phase[foe.uid] = target     # first sighting: adopt silently
                continue
            while current < target:                    # phases only ever advance
                current += 1
                self._boss_phase[foe.uid] = current
                self._boss_transition(foe, current)

    def _cancel_charge(self, foe: Enemy) -> None:
        if getattr(foe, "charging", False):
            foe.charging = False
            self.log(f"{foe.name}'s gathered power scatters!", Pal.CYAN)

    def _boss_transition(self, foe: Enemy, phase: int) -> None:
        mult = BOSS_PHASE_POWER[min(phase, len(BOSS_PHASE_POWER)) - 1]
        pct = round((mult - 1.0) * 100)
        name = _PHASE_NAMES.get(phase, f"PHASE {phase}")
        self._cancel_charge(foe)
        if phase == 2:
            # ENRAGED: stronger, but the transition staggers it - a window for the party.
            self.alert(f"{foe.name} IS {name}! +{pct}% power, but it reels and loses its next action.", Pal.RED)
            self.shake(0.7)
            self._staggered.add(foe.uid)
        else:
            # DESPERATE: stronger, extra flurry hit, chains lash at the Angel, new plan.
            self.alert(f"{foe.name} GROWS {name}! +{pct}% power, extra flurry hit, chains lash out.", Pal.RED)
            self.shake(1.0)
            self._bind_angels(foe, 1)
            if foe.uid not in self._acted and foe.uid not in self._staggered:
                foe.intent = foe.choose_intent(self.rng, self.state.has_angel)
                self._lock_target(foe)
        self._emit(EventKind.BOSS_PHASE, foe.uid, phase, f"{foe.name}: {name}", Pal.RED, power=mult,
                   data={"phase": phase, "name": name, "power_mult": mult, "staggered": foe.uid in self._staggered})

    # ============================ telegraphs ===========================================
    def _expected_target(self, foe: Enemy) -> Optional[Player]:
        """Hero a single-target attack will hit right now, or None if it is still random."""
        heroes = self.players_alive()
        locked_uid = self._locked.get(foe.uid)
        locked = next((h for h in heroes if h.uid == locked_uid), None)
        provokers = [h for h in heroes if h.has(Status.PROVOKE)]
        if provokers:
            if locked in provokers:
                return locked
            return provokers[0] if len(provokers) == 1 else None
        return locked

    def _lock_target(self, foe: Enemy) -> None:
        intent = foe.intent
        if intent is None or intent.kind not in _TARGETED_KINDS:
            self._locked.pop(foe.uid, None)
            return
        target = self._pick_target()
        if target is None:
            self._locked.pop(foe.uid, None)
        else:
            self._locked[foe.uid] = target.uid

    @staticmethod
    def _has_status(entity: BaseEntity, name: str) -> bool:
        member = getattr(Status, name, None)
        return member is not None and entity.has(member)

    def _hits_for(self, foe: Enemy, intent: Any) -> int:
        base = max(1, int(getattr(intent, "hits", 1) or 1))
        return base + (1 if self._phase_of(foe) >= 3 else 0)

    def intent_preview(self, foe: Enemy) -> Optional[IntentPreview]:
        """Telegraph for the UI. None when the foe is dead, has no plan, or already acted this round."""
        intent = foe.intent
        if not foe.alive or intent is None or foe.uid in self._acted:
            return None
        if self.intent_hidden:
            return IntentPreview(foe.uid, None, "???", "Sensory Deprivation hides what it intends.",
                                 hidden=True, color=Pal.DIM)
        kind = intent.kind
        phase = self._phase_of(foe)
        if foe.uid in self._staggered:
            return IntentPreview(foe.uid, IntentKind.SKIP, "Staggered",
                                 "Reeling from its phase change: it loses its next action.", phase=phase, color=Pal.DIM)
        if self._has_status(foe, "STUN"):
            return IntentPreview(foe.uid, IntentKind.SKIP, "Stunned", "Loses its turn.", phase=phase, color=Pal.DIM)
        label, hint, color = _INTENT_INFO.get(kind, (kind.name.replace("_", " ").title(), "", Pal.TEXT))
        power = float(intent.power) * self._phase_power(foe)
        hits = self._hits_for(foe, intent) if kind is IntentKind.MULTI else 1
        damage = int(max(0.0, foe.attack_power * power)) if kind in _DAMAGE_KINDS else 0
        target = self._expected_target(foe) if kind in _TARGETED_KINDS else None
        return IntentPreview(foe.uid, kind, label, hint, power, hits, damage,
                             target.uid if target is not None else 0, kind is IntentKind.DEVASTATE,
                             False, phase, color)

    def _intent_text(self, foe: Enemy, preview: IntentPreview) -> str:
        if preview.hidden:
            return f"{foe.name}: ???"
        parts = [f"{foe.name}: {preview.label}"]
        hero = next((h for h in self.state.players if h.uid == preview.target_uid), None) if preview.target_uid else None
        if hero is not None:
            parts.append(f"-> {hero.name}")
        if preview.area:
            parts.append("(all heroes)")
        if preview.damage:
            parts.append(f"~{preview.damage}" + (f" x{preview.hits}" if preview.hits > 1 else ""))
        return " ".join(parts)

    def _refresh_intents(self, *, force: bool = False) -> None:
        """Emit an INTENT event for every telegraph that is new or changed since last announced."""
        for foe in self.state.enemies:
            preview = self.intent_preview(foe)
            if preview is None:
                self._intent_sig.pop(foe.uid, None)
                continue
            sig = (preview.label, preview.damage, preview.hits, preview.target_uid, preview.hidden, preview.phase)
            if not force and self._intent_sig.get(foe.uid) == sig:
                continue
            self._intent_sig[foe.uid] = sig
            self._emit(EventKind.INTENT, foe.uid, preview.damage, self._intent_text(foe, preview), preview.color,
                       power=preview.power, source_uid=preview.target_uid,
                       data={"kind": preview.kind.name if preview.kind else "HIDDEN", "label": preview.label,
                             "hint": preview.hint, "hits": preview.hits, "area": preview.area,
                             "hidden": preview.hidden, "phase": preview.phase})

    # ============================= round flow ==========================================
    def _check_outcome(self) -> bool:
        """Move to VICTORY/DEFEAT when one side is gone. True if the encounter is over."""
        if self.phase in (Phase.VICTORY, Phase.DEFEAT):
            return True
        if not self.enemies_alive():
            self._set_outcome(Phase.VICTORY)
        elif not self.players_alive():
            self._set_outcome(Phase.DEFEAT)
        else:
            return False
        return True

    @staticmethod
    def _reward_of(foe: Enemy, attr: str) -> int:
        try:
            return max(0, int(getattr(foe, attr, 0) or 0))
        except (TypeError, ValueError):
            return 0

    def _set_outcome(self, phase: Phase) -> None:
        self.phase = phase
        self.qte = None
        self._entry = self._target = None
        if self._outcome_done:
            return
        self._outcome_done = True
        if phase is Phase.VICTORY:
            gold = sum(self._reward_of(f, "gold") for f in self.state.enemies)
            xp = sum(self._reward_of(f, "xp") for f in self.state.enemies)
            self.report_rewards(gold, xp)
        else:
            self.alert("The party has fallen...", Pal.RED)

    def _begin_round(self) -> None:
        st = self.state
        if self._check_outcome():
            return
        self.round_no += 1
        if self.round_no > ctl.HOLD_ROUNDS:
            self._end_choir_hold()
        self._guarded("Resonance", self.resonance.begin_round, self.round_no)
        self.active = None
        self._acted.clear()
        self._locked.clear()
        self._intent_sig.clear()
        self._turns_this_round = 0
        st.queue.build(st.players, st.enemies)
        for foe in self.enemies_alive():
            foe.intent = foe.choose_intent(self.rng, st.has_angel)
            self._note_boss_like(foe)
        for hero in st.players:
            hero.aggro *= 0.7
        for foe in self.enemies_alive():
            self._lock_target(foe)
        self.log(f"-- Round {self.round_no} --", Pal.DIM)
        self._refresh_intents(force=True)
        self._start_turn()

    def _start_turn(self) -> None:
        if self._check_outcome():
            return
        queue = self.state.queue
        actor = queue.current
        skips = 0
        # Skip the dead and anyone who already acted this round (no double turns).
        while actor is not None and (not actor.alive or actor.uid in self._acted):
            skips += 1
            if skips > MAX_QUEUE_SKIPS or not queue.advance():
                actor = None
                break
            actor = queue.current
        if actor is None:
            self._end_round()
            return
        self._acted.add(actor.uid)
        self._turns_this_round += 1
        self.active = actor
        if isinstance(actor, Player):
            self._begin_player_turn(actor)
        else:
            self._refresh_intents()
            self.phase, self.timer = Phase.ENEMY, ENEMY_DELAY

    def _begin_player_turn(self, hero: Player) -> None:
        lucidity_before = float(hero.lucidity) if isinstance(hero, FallenAngel) else 0.0
        self._guarded(f"{hero.name}'s turn start", hero.on_turn_start, self)
        cb = self._battle_for(hero)
        self.hand_idx, self.hand_focus, self.pile_view = 0, False, None
        if cb is not None and hero.alive:
            cb.draw(1)                      # one fresh card per turn (the opening hand was dealt on first use)
        if isinstance(hero, FallenAngel) and hero.lucidity < lucidity_before:
            lost = lucidity_before - hero.lucidity
            self._emit(EventKind.LUCIDITY, hero.uid, int(round(lost)),
                       f"{hero.name} loses {lost:g} lucidity", Pal.PURPLE,
                       data={"lost": lost, "reason": "turn start"})
        self._settle()                       # also re-evaluates intent_hidden (blackout)
        pet = getattr(self.state, "pet", None)
        if pet == "wisp" and hero.alive:
            hero.mana = min(hero.max_mana, hero.mana + 5)
            hero.stamina = min(hero.max_stamina, hero.stamina + 5)
        elif pet == "sprite" and hero.alive and hero.hp < hero.max_hp:
            self.heal(hero, 5)
        if self._check_outcome():
            return
        if not hero.alive:
            self.phase, self.timer = Phase.RESOLVE, 0.0
            return
        if hero.stamina < LOW_STAMINA:
            self.alert(f"{hero.name}: LOW STAMINA", Pal.ORANGE)
        if hero.hp_ratio < 0.25:
            self.alert(f"{hero.name}: CRITICAL HEALTH", Pal.RED)
        if isinstance(hero, FallenAngel) and hero.bloodlust_turns > 0:
            self._bloodlust_turn(hero)
        else:
            self._open_menu()

    def _bloodlust_turn(self, angel: FallenAngel) -> None:
        self.alert(f"{angel.name} FLAILS IN BLOODLUST!", Pal.RED)
        for _ in range(2):
            foes = self.enemies_alive()
            if not foes or not angel.alive:
                break
            self.strike(angel, self.rng.choice(foes), 1.3, dtype=DamageType.SHADOW)
            if angel.alive:
                self.hurt_self(angel, max(1, int(angel.max_hp * 0.06)))
        angel.bloodlust_turns = max(0, angel.bloodlust_turns - 1)
        if angel.bloodlust_turns <= 0:
            angel.lucidity = 35.0
            self.log(f"{angel.name} gasps; awareness crawls back.", Pal.CYAN)
        self._settle()
        self.phase, self.timer = Phase.RESOLVE, RESOLVE_DELAY

    def _finish_turn(self) -> None:
        self._settle()
        if self._check_outcome():
            return
        if self.state.queue.advance():
            self._start_turn()
        else:
            self._end_round()

    def _end_round(self) -> None:
        for entity in [*self.state.players, *self.state.enemies]:
            if not entity.alive:
                continue
            burn = entity.end_round()
            if burn and burn > 0:
                self._emit(EventKind.DAMAGE, entity.uid, burn, data={"burn": True})
                self.log(f"{entity.name} burns for {burn}.", Pal.ORANGE)
                self._check_death(entity)
        self._settle()
        if self._check_outcome():
            return
        if self._turns_this_round == 0:
            self._stalled_rounds += 1
            if self._stalled_rounds >= MAX_STALLED_ROUNDS:
                self._error("The turn queue produced no actors; ending the encounter.")
                self._set_outcome(Phase.DEFEAT)
                return
        else:
            self._stalled_rounds = 0
        self._begin_round()

    # ============================ enemy behaviour ======================================
    def _pick_target(self) -> Optional[Player]:
        heroes = self.players_alive()
        if not heroes:
            return None
        provokers = [h for h in heroes if h.has(Status.PROVOKE)]
        if provokers:
            return self.rng.choice(provokers)
        def weight(h: Player) -> float:
            w = max(1.0, h.aggro)
            if isinstance(h, FallenAngel) and ctl.Binding.SPOTLIGHT in h.binds:
                w *= ctl.SPOTLIGHT_AGGRO          # the spotlight drags every foe's eye onto her
            return w
        return self.rng.choices(heroes, weights=[weight(h) for h in heroes])[0]

    def _resolve_target(self, foe: Enemy) -> Optional[Player]:
        """Honour the telegraph unless Provoke / death changed things since it was announced."""
        expected = self._expected_target(foe)
        target = expected if expected is not None else self._pick_target()
        if target is not None and not target.has(Status.PROVOKE):
            decoys = [hero for hero in self.players_alive()
                      if getattr(hero, "decoy_turns", 0) > 0 and getattr(hero, "evasion_charges", 0) > 0]
            if decoys:
                target = decoys[0]
                self.log(f"{foe.name} follows the Paper Moon instead of the real target.", Pal.CYAN)
        locked_uid = self._locked.get(foe.uid)
        if target is not None and locked_uid and target.uid != locked_uid and target.has(Status.PROVOKE):
            self.log(f"{foe.name} is drawn to {target.name}!", Pal.BLUE)
        return target

    def _intercept(self, target: Player) -> Player:
        tanks = [t for t in self.players_alive()
                 if isinstance(t, Tank) and t.has(Status.GUARD) and t is not target]
        if not tanks:
            return target
        tank = max(tanks, key=lambda t: t.hp)
        self.log(f"{tank.name} intercepts the blow meant for {target.name}!", Pal.BLUE)
        self._emit(EventKind.INTERCEPT, tank.uid, text=f"{tank.name} intercepts!", color=Pal.BLUE,
                   source_uid=target.uid)
        return tank

    def _enemy_hit(self, foe: Enemy, target: Optional[Player], power: float, *, heavy: bool, aoe: bool = False) -> None:
        if target is None or not foe.alive or not target.alive:
            return
        # Evasion is resolved by the simulation, before shield interception or damage.
        evade = getattr(target, "consume_evasion", None)
        if not aoe and callable(evade) and evade():
            self._emit(EventKind.DODGE, target.uid, 0, f"{target.name} evades {foe.name}'s strike", Pal.CYAN,
                       source_uid=foe.uid, data={"prepared": True})
            self.log(f"{target.name} dissolves into foxfire; {foe.name} strikes an afterimage.", Pal.CYAN)
            return
        if not aoe:
            target = self._intercept(target)
        el = attack_element(foe)
        aff = affinity(target, el)
        dmg = target.mitigate(foe.attack_power * power * self._phase_power(foe) * aff)
        guard = self._perk(target, "perk_guard")
        if guard > 0:
            dmg = max(1, int(dmg * (1.0 - guard)))
        if heavy and target.has(Status.GUARD):
            dmg = max(1, int(dmg * GUARD_HEAVY_FACTOR))  # Guard mitigates heavy / boss damage
        # A single ordinary hit cannot delete a full-health hero. Multi-hit
        # enemy intents still matter because this cap applies independently per hit.
        dmg = min(max(0, int(dmg)), max_single_hit(target.max_hp))
        dmg = self._last_gasp(target, dmg)
        dealt = max(0, target.take_damage(max(0, dmg)))
        self._emit(EventKind.DAMAGE, target.uid, dealt, source_uid=foe.uid,
                   data={"heavy": heavy, "aoe": aoe, "dtype": el.name, "affinity": affinity_tag(aff)})
        self.shake(min(1.0, dealt / max(1, target.max_hp) * 3 + (0.3 if heavy else 0.0)))
        lucidity_before = float(target.lucidity) if isinstance(target, FallenAngel) else 0.0
        target.on_hit_taken(dealt)
        if isinstance(target, FallenAngel) and target.lucidity < lucidity_before:
            lost = lucidity_before - target.lucidity
            self._emit(EventKind.LUCIDITY, target.uid, int(round(lost)),
                       f"{target.name} loses {lost:g} lucidity", Pal.PURPLE,
                       source_uid=foe.uid, data={"lost": lost, "reason": "damage"})
        tag = affinity_tag(aff)
        elem = f" [{el.value}]" if el is not DamageType.PHYSICAL else ""
        note = {"weak": " WEAK!", "resist": " (resisted)"}.get(tag, "")
        self.log(f"{foe.name} hits {target.name} for {dealt}{elem}{note}.", Pal.RED)
        self._reflect(foe, target, dealt)
        self._check_death(target)

    def _enemy_act(self, foe: Enemy) -> None:
        intent = foe.intent
        if foe.uid in self._staggered:
            self._staggered.discard(foe.uid)
            self._cancel_charge(foe)
            self.log(f"{foe.name} reels from the transformation; its action is lost.", Pal.DIM)
            return
        if intent is None or intent.kind is IntentKind.SKIP or self._has_status(foe, "STUN"):
            if getattr(foe, "charging", False):
                foe.charging = False
                self.alert(f"{foe.name}'s charge is interrupted!", Pal.CYAN)
            self.log(f"{foe.name} stumbles, dazed.", Pal.DIM)
            return
        self._emit(EventKind.LUNGE, foe.uid)
        kind = intent.kind
        if kind in (IntentKind.ATTACK, IntentKind.HEAVY):
            self._enemy_hit(foe, self._resolve_target(foe), intent.power, heavy=kind is IntentKind.HEAVY)
        elif kind is IntentKind.MULTI:
            for _ in range(self._hits_for(foe, intent)):
                if not self.players_alive():
                    break
                self._enemy_hit(foe, self._pick_target(), intent.power, heavy=False)
        elif kind is IntentKind.CHARGE:
            foe.charging = True
            self.alert(f"{foe.name} GATHERS RUINOUS POWER!", Pal.RED)
            self.shake(0.35)
        elif kind is IntentKind.DEVASTATE:
            foe.charging = False
            self.alert(f"{foe.name} UNLEASHES DEVASTATION!", Pal.RED)
            self.shake(1.0)
            for hero in self.players_alive():
                self._enemy_hit(foe, hero, intent.power, heavy=True, aoe=True)
        elif kind is IntentKind.CURSE:
            count = 3 if self._phase_of(foe) >= 3 else 2
            if not self._bind_angels(foe, count):
                self.log(f"{foe.name}'s curse finds no vessel.", Pal.DIM)
        else:
            self.log(f"{foe.name} hesitates.", Pal.DIM)

    # ============================ player menu flow =====================================
    @staticmethod
    def _split_abilities(hero: Player) -> tuple[Optional[Ability], list[Ability]]:
        """(basic attack, other skills): the basic attack is the first single-target offensive ability."""
        abilities = list(hero.abilities())
        attack = next((a for a in abilities if a.target is Target.ENEMY), None)
        return attack, [a for a in abilities if a is not attack]

    def _open_menu(self) -> None:
        """Root menu, JRPG style: Attack / Skill / Item (+ Command for the Fallen Angel). Cards live in Skill and the tray."""
        hero = self.active
        if not isinstance(hero, Player) or not hero.alive:
            self.phase, self.timer = Phase.RESOLVE, 0.0
            return
        self.in_items = False
        self.menu_mode = "root"
        self.hand_focus = False
        self.pile_view = None
        self._from_hand = False
        attack, skills = self._split_abilities(hero)
        self.menu = []
        if attack is not None:
            self.menu.append(MenuEntry("Attack", attack.cost, attack.enabled, f"{attack.label}. {attack.hint}".strip(), ability=attack))
        cb = self._battle_for(hero)
        cards_ok = False
        if cb is not None:
            cb.ensure_playable(lambda ref: self._card_playable(hero, ref))
            cards_ok = any(self._card_playable(hero, ref) for ref in cb.hand)
        n_skill = len(skills) + (len(cb.hand) if cb is not None else 0)
        self.menu.append(MenuEntry("Skill", f"{n_skill} known", any(a.enabled for a in skills) or cards_ok,
                                   "Class skills and the cards in your hand.", kind="skills"))
        has_items = bool(self.state.inventory.usable(self.state.players))
        self.menu.append(MenuEntry("Item", "party bag", has_items, "Use a shared party item.", kind="items"))
        if isinstance(hero, FallenAngel):
            self.menu.append(MenuEntry("Command", "bind  trap  grid", True,
                                       "Keep her in check: bind, trap, step or order.",
                                       kind="command"))
        if not any(m.enabled for m in self.menu):
            self.alert(f"{hero.name} has no usable action and loses the turn.", Pal.ORANGE)
            self.phase, self.timer = Phase.RESOLVE, RESOLVE_DELAY
            return
        self.menu_idx = next((i for i, m in enumerate(self.menu) if m.enabled), 0)
        self.phase = Phase.MENU

    def legacy_menu(self) -> list[MenuEntry]:
        """The flat pre-JRPG action list (every ability, Cards, Items). Only tools/balance_sim uses it, so its bot keeps
        making exactly the V3 choices and the balance tripwire stays a real comparison. The player never sees this list."""
        hero = self.active
        if not isinstance(hero, Player):
            return list(self.menu)
        entries = [MenuEntry(a.label, a.cost, a.enabled, a.hint, ability=a) for a in hero.abilities()]
        cb = self._battle_for(hero)
        if cb is not None:
            entries.append(MenuEntry(f"Cards ({len(cb.hand)})", "hand", bool(cb.hand), "Play a card from your hand.", kind="cards"))
        entries.append(MenuEntry("Items", "party bag", bool(self.state.inventory.usable(self.state.players)), "Use a shared party item.", kind="items"))
        return entries

    def _open_skills(self) -> None:
        hero = self.active
        if not isinstance(hero, Player):
            self._open_menu()
            return
        self.in_items, self.menu_mode, self.hand_focus = True, "skill", False
        _attack, skills = self._split_abilities(hero)
        entries = [MenuEntry(a.label, a.cost, a.enabled, a.hint, ability=a) for a in skills]
        cb = self._battle_for(hero)
        if cb is not None:
            entries += [self._card_entry(hero, cb, i) for i in range(len(cb.hand))]
        entries.append(MenuEntry("Back", "", True, "Return to the main menu.", kind="back"))
        self.menu = entries
        self.menu_idx = next((i for i, m in enumerate(entries) if m.enabled), 0)

    # ============================ V4 Angel control (grid, bindings, orders) ========================
    def shock(self, angel: BaseEntity, reason: str = "defiance") -> int:
        """The collar / a glyph shocks the Angel: -HP (never lethal) and -LUC. No RNG."""
        if not isinstance(angel, FallenAngel) or not angel.alive:
            return 0
        dealt = self.hurt_self(angel, ctl.SHOCK_HP)
        angel.lucidity = max(0.0, angel.lucidity - ctl.SHOCK_LUC)
        why = {"defiance": "The collar punishes defiance", "glyph": "A shock glyph fires under her feet",
               "frenzy": "The collar shocks the frenzy out of her"}.get(reason, "She is shocked")
        angel.core_add(self, dev.CORE_SHOCK)
        self.alert("SHOCK!", Pal.CYAN)
        self.log(f"{why}: -{dealt} HP, -{ctl.SHOCK_LUC:g} LUC.", Pal.CYAN)
        self.shake(0.4)
        return dealt

    def _begin_choir_hold(self) -> None:
        """A lone Angel opens the fight seized by the Choir (round 1 only; see systems/control.py)."""
        heroes = [h for h in self.state.players if h.alive]
        if len(heroes) != 1 or not isinstance(heroes[0], FallenAngel):
            return
        if not getattr(self.state, "opening_hold", True):
            return
        heroes[0].begin_hold()
        self.log("The Choir seizes her: cuffed, chained, wings barred, collared. She cannot strike this round.", Pal.PURPLE)

    def _end_choir_hold(self) -> None:
        for hero in self.state.players:
            if isinstance(hero, FallenAngel) and hero.held:
                hero.end_hold()
                self.log("The Choir's grip slackens. She can act - if she can break free.", Pal.CYAN)

    def control_lunge(self, angel: FallenAngel, target: Optional[BaseEntity]) -> None:
        """Aerial Dash drops her on the front row of the foe's column; a glyph there fires."""
        foes = list(getattr(self.state, "enemies", ()) or ())
        idx = foes.index(target) if target in foes else 0
        if angel.grid.lunge(ctl.lunge_cell(idx)):
            self.shock(angel, "glyph")

    def control_view(self) -> Optional[dict]:
        """Grid snapshot for the UI while a Command menu is open; None otherwise (what is drawn is a function of this)."""
        hero = self.active
        if (self.phase is not Phase.MENU or self.menu_mode not in ("command", "bind", "trap", "step")
                or not isinstance(hero, FallenAngel) or not hero.alive):
            return None
        view = hero.grid.view()
        view["mode"] = self.menu_mode
        view["binds"] = [b.label for b in hero.active_binds()]
        view["pickable"] = [e.payload for e in self.menu if e.kind in ("trapcell", "stepcell")]
        return view

    def _open_command(self) -> None:
        hero = self.active
        if not isinstance(hero, FallenAngel) or not hero.alive:
            self._open_menu()
            return
        self.in_items, self.menu_mode, self.hand_focus = True, "command", False
        g = hero.grid
        self.menu = [
            MenuEntry("Bind", "cuff chain tie", True, "Fasten a restraint on her. Costs her power, calms her mind.", kind="bindmenu"),
            MenuEntry("Set Trap", f"{ctl.TRAP_MP} MP  {len(g.traps)}/{ctl.MAX_TRAPS}",
                      len(g.traps) < ctl.MAX_TRAPS and hero.mana >= ctl.TRAP_MP,
                      "Lay a shock glyph. A step or Dash onto it shocks her.",
                      kind="trapmenu"),
            MenuEntry("Step", "free  1/turn", not g.moved,
                      f"Move her 1 cell (now {ctl.cell_label(g.pos)}). Once per turn.", kind="stepmenu"),
            MenuEntry("Vent Core", f"{dev.VENT_MP} MP  free  1/turn", hero.can_vent(),
                      f"Bleed {dev.CORE_VENT} charge from the Disruptor Core ({hero.dev.charge}/{dev.CORE_MAX}, {hero.dev.stage}). "
                      "At 100 it discharges into her.", kind="ventcore"),
            MenuEntry("Throttle: " + ("ON" if hero.dev.throttled else "OFF"), "free",
                      True, f"Halve the Core's charge gain, but she recovers {-dev.THROTTLE_REGEN} less STA each turn.",
                      kind="throttle"),
            MenuEntry("Heel", "free  1/turn", not g.moved and g.pos != ctl.CENTER,
                      "Drag her back to B2 (a glyph there fires). Uses her step.", kind="heel"),
            MenuEntry("Stand Down", "ends turn",
                      True, f"She holds: +{ctl.STAND_DOWN_STA} STA, +{ctl.STAND_DOWN_LUC:g} LUC, no shock.",
                      kind="standdown"),
            MenuEntry("Back", "", True, "Return to the main menu.", kind="back"),
        ]
        self.menu_idx = next((i for i, m in enumerate(self.menu) if m.enabled), 0)

    def _open_bind(self) -> None:
        hero = self.active
        if not isinstance(hero, FallenAngel):
            self._open_menu()
            return
        self.menu_mode = "bind"
        entries = [MenuEntry(b.label + (" *" if hero.has_bind(b) else ""), f"{b.mp} MP", hero.can_bind(b), b.desc,
                             kind="bind", payload=b.name) for b in ctl.Binding]
        entries.append(MenuEntry("Release All", "free", bool(hero.binds), "Remove every binding the party put on her.", kind="unbind"))
        entries.append(MenuEntry("Back", "", True, "Return to Command.", kind="backcmd"))
        self.menu = entries
        self.menu_idx = next((i for i, m in enumerate(entries) if m.enabled), 0)

    def _open_cells(self, mode: str) -> None:
        hero = self.active
        if not isinstance(hero, FallenAngel):
            self._open_menu()
            return
        self.menu_mode = mode
        g = hero.grid
        if mode == "trap":
            cells = [c for c in ctl.all_cells() if g.can_set_trap(c)] if hero.mana >= ctl.TRAP_MP else []
            entries = [MenuEntry(ctl.cell_label(c), f"{ctl.TRAP_MP} MP", True,
                                 f"Lay a shock glyph on {ctl.cell_label(c)}.", kind="trapcell", payload=ctl.cell_label(c)) for c in cells]
        else:
            entries = [MenuEntry(ctl.cell_label(c), "free", g.can_step(c),
                                 f"Step to {ctl.cell_label(c)}." + (" A glyph is armed there!" if c in g.traps else ""),
                                 kind="stepcell", payload=ctl.cell_label(c)) for c in g.neighbours()]
        entries.append(MenuEntry("Back", "", True, "Return to Command.", kind="backcmd"))
        self.menu = entries
        self.menu_idx = next((i for i, m in enumerate(entries) if m.enabled), 0)

    def pick_cell(self, cell_text: str) -> bool:
        """Mouse/keyboard shortcut: select the menu entry for grid cell ``cell_text`` (e.g. 'B2') and activate it."""
        if self.phase is not Phase.MENU:
            return False
        for i, entry in enumerate(self.menu):
            if entry.kind in ("trapcell", "stepcell") and entry.payload == str(cell_text).upper() and entry.enabled:
                self.menu_idx = i
                self._activate(entry)
                return True
        return False

    def _back(self) -> None:
        """Escape / Back: one level up."""
        if self.menu_mode in ("bind", "trap", "step"):
            self._open_command()
        else:
            self._open_menu()

    def _do_command(self, hero: FallenAngel, entry: MenuEntry) -> None:
        kind = entry.kind
        if kind == "bindmenu":
            self._open_bind()
        elif kind == "trapmenu":
            self._open_cells("trap")
        elif kind == "stepmenu":
            self._open_cells("step")
        elif kind == "backcmd":
            self._open_command()
        elif kind == "bind":
            b = ctl.Binding[entry.payload] if entry.payload in ctl.Binding.__members__ else None
            if b is None or not hero.apply_bind(b):
                self._error("She cannot be bound that way right now.")
            else:
                self.alert(f"{b.label.upper()} FASTENED", Pal.CYAN)
                self.log(f"{hero.name} is bound: {b.desc}", Pal.CYAN)
                self._sync_restraints()
            self._open_bind()
        elif kind == "unbind":
            for b in list(hero.binds):
                if b.restraint:
                    hero.restraints.discard(Restraint[b.restraint])
            hero.binds.clear()
            self.log(f"{hero.name} is released from every binding.", Pal.CYAN)
            self._sync_restraints()
            self._open_command()
        elif kind == "trapcell":
            cell = ctl.parse_cell(entry.payload)
            if cell is None or hero.mana < ctl.TRAP_MP or not hero.grid.set_trap(cell):
                self._error("A glyph cannot be laid there.")
            else:
                hero.mana -= ctl.TRAP_MP
                self.log(f"A shock glyph is laid on {entry.payload}.", Pal.CYAN)
            self._open_command()
        elif kind == "stepcell":
            cell = ctl.parse_cell(entry.payload)
            if cell is None or not hero.grid.can_step(cell):
                self._error("She cannot step there.")
            else:
                self.log(f"{hero.name} steps to {entry.payload}.", Pal.DIM)
                if hero.dev.drag:
                    hero.stamina = max(0, hero.stamina - hero.dev.drag)
                    self.log(f"Her weight drags: -{hero.dev.drag} STA.", Pal.ORANGE)
                if hero.grid.step(cell):
                    self.shock(hero, "glyph")
                    self._settle()
            if hero.alive and self.phase is Phase.MENU:
                self._open_command()
        elif kind == "ventcore":
            if hero.vent_core():
                self.alert("CORE VENTED", Pal.CYAN)
                self.log(f"The Disruptor Core is vented: charge {hero.dev.charge}/{dev.CORE_MAX}.", Pal.CYAN)
            else:
                self._error("The Core cannot be vented right now.")
            self._open_command()
        elif kind == "throttle":
            on = hero.toggle_throttle()
            self.log("The Core is throttled." if on else "The Core runs free.", Pal.CYAN)
            self._open_command()
        elif kind == "heel":
            if hero.grid.moved or hero.grid.pos == ctl.CENTER:
                self._error("She is already at heel.")
            else:
                hero.grid.moved = True
                self.log(f"{hero.name} is hauled back to B2.", Pal.DIM)
                if hero.grid.lunge(ctl.CENTER):
                    self.shock(hero, "glyph")
                    self._settle()
            if hero.alive and self.phase is Phase.MENU:
                self._open_command()
        elif kind == "standdown":
            hero.stamina = min(hero.max_stamina, hero.stamina + ctl.STAND_DOWN_STA)
            hero.lucidity = min(100.0, hero.lucidity + ctl.STAND_DOWN_LUC)
            self.log(f"{hero.name} stands down at the party's command.", Pal.CYAN)
            self._entry = self._target = None
            self._settle()
            self.phase, self.timer = Phase.RESOLVE, RESOLVE_DELAY

    # ============================ R2 cards ============================================
    def _battle_for(self, hero: BaseEntity) -> Optional[CardBattle]:
        """This hero's per-battle card piles, created on first use. Seeded from the run seed, never from the combat RNG."""
        if not isinstance(hero, Player):
            return None
        cb = self.card_battles.get(hero.uid)
        if cb is None:
            hero.deck_cards = sanitize_deck(getattr(hero, "deck_cards", []), hero.pclass.name)
            relics = tuple(getattr(self.state, "relics", ()) or ())
            slot = self.state.players.index(hero) if hero in self.state.players else 0   # uids are process-global; slots are stable
            rng = random.Random(f"{self.state.seed}|{self.state.stage}|{slot}|{hero.pclass.name}")
            cb = self.card_battles[hero.uid] = CardBattle.start(rng, hero.deck_cards, relics)
        return cb

    def _card_playable(self, hero: Player, ref: str) -> bool:
        card, up = parse_ref(ref)
        cb = self.card_battles.get(hero.uid)
        return can_pay(hero, card, up, cb.relics if cb else ())

    def _card_entry(self, hero: Player, cb: CardBattle, i: int) -> MenuEntry:
        ref = cb.hand[i]
        card, up = parse_ref(ref)
        tags = (" [" + "/".join(card.tags) + "]") if card.tags else ""
        return MenuEntry(card.name + ("+" if up else ""), cost_label(card, up, cb.relics),
                         can_pay(hero, card, up, cb.relics), f"{card_text(card, up)}{tags}",
                         kind="card", card=ref, card_index=i)

    # ---- V3 hand tray -----------------------------------------------------------------------------
    def hand_view(self, since: int = 0) -> Optional[HandView]:
        """Snapshot of the acting hero's hand for the UI, or None when there is nothing to draw."""
        hero = self.active
        if not isinstance(hero, Player) or not hero.alive or self.phase not in (Phase.MENU, Phase.TARGET, Phase.RESOLVE):
            return None
        cb = self.card_battles.get(hero.uid)
        if cb is None:
            return None
        pending = -1
        if self.phase is Phase.TARGET and self._entry is not None and self._entry.kind == "card" and self._entry.card in cb.hand:
            pending = cb.hand.index(self._entry.card)
        return build_hand_view(hero, cb, selected=self.hand_idx, focused=self.hand_focus and self.phase is Phase.MENU,
                               pending=pending, pile_view=self.pile_view, phase=self.phase.name, since=since)

    def _focus_hand(self, on: bool) -> None:
        hero = self.active
        cb = self.card_battles.get(hero.uid) if isinstance(hero, Player) else None
        if on and (cb is None or not cb.hand):
            self._error("Your hand is empty.")
            return
        if on and self.in_items:
            self._open_menu()
        self.hand_focus = on
        if cb is not None:
            self.hand_idx = max(0, min(self.hand_idx, len(cb.hand) - 1))

    def _hand_key(self, key: str) -> bool:
        """Keys that belong to the hand tray / pile viewer. Returns True when the key was consumed."""
        hero = self.active
        cb = self.card_battles.get(hero.uid) if isinstance(hero, Player) else None
        if cb is None:
            return False
        if self.pile_view is not None:
            if key == "v":
                i = PILES.index(self.pile_view) + 1
                self.pile_view = PILES[i] if i < len(PILES) else None
            elif key in ("left", "a", "right", "d"):
                step = -1 if key in ("left", "a") else 1
                self.pile_view = PILES[(PILES.index(self.pile_view) + step) % len(PILES)]
            else:
                self.pile_view = None
            return True
        if key == "v":
            self.pile_view = PILES[0]
            return True
        if key == "tab":
            self._focus_hand(not self.hand_focus)
            return True
        if not self.hand_focus:
            return False
        n = len(cb.hand)
        if n == 0:
            self.hand_focus = False
            return True
        self.hand_idx = max(0, min(self.hand_idx, n - 1))
        if key in ("left", "a"):
            self.hand_idx = (self.hand_idx - 1) % n
        elif key in ("right", "d"):
            self.hand_idx = (self.hand_idx + 1) % n
        elif key in ("up", "w", "down", "s", "escape"):
            self.hand_focus = False
        elif key == "m":
            if cb.mulligans > 0 and cb.mulligan():
                self.log(f"{hero.name} mulligans a fresh hand.", Pal.CYAN)
                cb.ensure_playable(lambda ref: self._card_playable(hero, ref))
                self.hand_idx = 0
            else:
                self._error("No mulligans left.")
        elif key in ("return", "space") or (key.isdecimal() and 0 < int(key) <= n):
            if key.isdecimal():
                self.hand_idx = int(key) - 1
            entry = self._card_entry(hero, cb, self.hand_idx)
            if not entry.enabled:
                self._error(f"{entry.label} cannot be paid for right now.")
            else:
                self._from_hand = True
                self._activate(entry)
        else:
            return False
        return True

    def _open_cards(self) -> None:
        hero = self.active
        cb = self._battle_for(hero) if hero is not None else None
        if cb is None or not isinstance(hero, Player):
            self._open_menu()
            return
        self.in_items = True
        self.menu_mode = "cards"
        self.hand_focus = False
        self._from_hand = False
        entries: list[MenuEntry] = [self._card_entry(hero, cb, i) for i in range(len(cb.hand))]
        if cb.mulligans > 0:
            entries.append(MenuEntry(f"Mulligan ({cb.mulligans} left)", "free", True,
                                     "Discard your hand and draw a fresh one. Does not use your turn.", kind="mulligan"))
        entries.append(MenuEntry("Back", "", True, "Return to actions.", kind="back"))
        self.menu = entries
        self.menu_idx = next((i for i, m in enumerate(entries) if m.enabled), 0)

    def _card_targets(self, card: Any) -> list[BaseEntity]:
        if card.target == "enemy":
            return list(self.enemies_alive())
        return [self.active] if isinstance(self.active, BaseEntity) else []

    def interrupt(self, foe: Enemy) -> None:
        """SILENCE: the foe loses its next action (its telegraph reads 'Staggered')."""
        self._cancel_charge(foe)
        self._staggered.add(foe.uid)
        self._refresh_intents(force=True)

    def _execute_card(self) -> None:
        hero, entry = self.active, self._entry
        self.qte = None
        if entry is None or entry.card is None or not isinstance(hero, Player):
            self._error("The card lost its context; the turn is skipped.")
            self.phase, self.timer = Phase.RESOLVE, RESOLVE_DELAY
            return
        cb = self._battle_for(hero)
        card, up = parse_ref(entry.card)
        target = self._target
        if cb is None or entry.card not in cb.hand or not can_pay(hero, card, up, cb.relics):
            self._error(f"{card.name} can no longer be played.")
            self._entry = self._target = None
            self._open_menu()
            return
        if target is not None and not target.alive:
            pool = self.enemies_alive()
            target = pool[0] if pool else None
        if card.target == "enemy" and target is None:
            self._error("The target is gone; the card is not spent.")
            self._entry = self._target = None
            self._open_menu()
            return
        idx = cb.hand.index(entry.card)
        foes_before = list(self.enemies_alive())
        pay(hero, card, up, self, cb.relics)
        cb.play(idx)
        self._emit(EventKind.ACTION, hero.uid, text=card.name, data={"action_key": card.key, "action_type": "card"})
        self.log(f"{hero.name} plays {card.name}{'+' if up else ''}.", Pal.CYAN)
        try:
            self.resonance.start_action()
            for note in resolve_card(card, up, hero, target, self, cb, cb.relics):
                self.log(note, Pal.CYAN)
            hit = foes_before if card.target == "all" else ([target] if card.target == "enemy" and target is not None else [])
            self._guarded("Resonance", self.resonance.finish_action, hero, tuple(card.tags), hit)
        except Exception:  # noqa: BLE001 - a bad card must never wedge combat
            _LOG.exception("combat: card %s raised", card.key)
            self._error(f"{card.name} fizzled.")
        self._entry = self._target = None
        self._settle()
        self.phase, self.timer = Phase.RESOLVE, RESOLVE_DELAY

    def can_cast_canticle(self) -> bool:
        """V4: a full Resonance meter on a hero's turn (turn-free, so any menu state of that turn). Always False while Resonance is off."""
        return self.resonance.can_cast()

    def cast_canticle(self) -> Optional[str]:
        """V4: spend a full meter on the party's Canticle without using the turn. Returns the Canticle key or None."""
        result: list[Optional[str]] = [None]
        self._guarded("Canticle", lambda: result.__setitem__(0, self.resonance.cast_canticle()))
        return result[0]

    def can_struggle(self, owner: FallenAngel, restraint: Restraint) -> bool:
        """True when [E] on a hovered restraint may start the Break Restraint QTE right now."""
        if self.phase is not Phase.MENU or owner is not self.active or restraint not in owner.restraints:
            return False
        return any(a.key == "break" and a.enabled for a in owner.abilities())   # Break lives under Skill now; [E] works from any menu level

    def struggle(self, owner: FallenAngel, restraint: Restraint) -> bool:
        """Hover + [E]: run Break Restraint aimed at one specific chain instead of the highest-priority one."""
        if not self.can_struggle(owner, restraint):
            return False
        brk = next(a for a in owner.abilities() if a.key == "break")
        entry = MenuEntry(brk.label, brk.cost, brk.enabled, brk.hint, ability=brk)
        owner.struggle_target = restraint
        self._activate(entry)
        return self.phase is not Phase.MENU

    def _open_items(self) -> None:
        inv = self.state.inventory
        usable = list(inv.usable(self.state.players))
        if not usable:
            self._error("No usable items.")
            self._open_menu()
            return
        self.in_items = True
        self.menu_mode = "item"
        self.menu = [MenuEntry(i.name, f"x{inv.count(i.key)}", True, i.desc, item=i) for i in usable]
        self.menu.append(MenuEntry("Back", "", True, "Return to actions."))
        self.menu_idx = 0

    def _move_menu(self, delta: int) -> None:
        for _ in range(len(self.menu)):
            self.menu_idx = (self.menu_idx + delta) % len(self.menu)
            if self.menu[self.menu_idx].enabled:
                return

    @staticmethod
    def _ability_ready(hero: Player, ability: Ability) -> bool:
        return any(a.key == ability.key and a.enabled for a in hero.abilities())

    def _activate(self, entry: MenuEntry) -> None:
        hero = self.active
        if self.phase is not Phase.MENU or not entry.enabled or not isinstance(hero, Player) or not hero.alive:
            return
        if entry.kind == "card" and entry.card is not None:
            self._activate_card(entry)
            return
        if entry.kind == "mulligan":
            cb = self._battle_for(hero)
            if cb is not None and cb.mulligan():
                self.log(f"{hero.name} mulligans a fresh hand.", Pal.CYAN)
                cb.ensure_playable(lambda ref: self._card_playable(hero, ref))
            self._open_cards()
            return
        if entry.ability is None and entry.item is None:
            if entry.kind == "cards":
                self._open_cards()
            elif entry.kind == "skills":
                self._open_skills()
            elif entry.kind == "command":
                self._open_command()
            elif entry.kind in ("bindmenu", "trapmenu", "stepmenu", "backcmd", "bind", "unbind", "trapcell", "stepcell", "standdown", "heel", "ventcore", "throttle"):
                if isinstance(hero, FallenAngel):
                    self._do_command(hero, entry)
                else:
                    self._open_menu()
            elif entry.kind == "items" or entry.label in ("Items", "Item"):
                self._open_items()
            elif entry.kind == "back":
                self._back()
            else:
                self._open_menu()
            return
        # Re-validate against live state: costs/stock may have changed since the menu was built.
        if entry.ability is not None and not self._ability_ready(hero, entry.ability):
            self._error(f"{entry.label} is not available right now.")
            self._open_menu()
            return
        if entry.item is not None and self.state.inventory.count(entry.item.key) <= 0:
            self._error(f"No {entry.item.name} left.")
            self._open_menu()
            return
        self._entry = entry
        target_kind = entry.ability.target if entry.ability else entry.item.target  # type: ignore[union-attr]
        if target_kind is Target.ENEMY:
            self.targets = list(self.enemies_alive())
        elif target_kind is Target.ALLY:
            self.targets = list(self.players_alive())
        else:
            self.targets = [hero]
        if not self.targets:
            self._error("There is no valid target.")
            self._open_menu()
            return
        self.target_idx = 0
        if target_kind in (Target.ENEMY, Target.ALLY) and len(self.targets) > 1:
            self.phase = Phase.TARGET
        else:
            self._begin_execute(None if target_kind is Target.ALL_ENEMIES else self.targets[0])

    def _activate_card(self, entry: MenuEntry) -> None:
        hero = self.active
        cb = self._battle_for(hero) if hero is not None else None
        card, up = parse_ref(entry.card or "")
        if cb is None or entry.card not in cb.hand or not isinstance(hero, Player):
            self._error("That card is no longer in your hand.")
            self._open_cards()
            return
        if not can_pay(hero, card, up, cb.relics):
            self._error(f"{card.name} cannot be paid for right now.")
            self._open_cards()
            return
        self._entry = entry
        self.targets = self._card_targets(card)
        if not self.targets:
            self._error("There is no valid target.")
            self._open_cards()
            return
        self.target_idx = 0
        if card.target == "enemy" and len(self.targets) > 1:
            self.phase = Phase.TARGET
        else:
            self._begin_execute(self.targets[0] if card.target != "all" else None)

    def _begin_execute(self, target: Optional[BaseEntity]) -> None:
        entry, hero = self._entry, self.active
        if entry is None or not isinstance(hero, Player):
            self._error("The chosen action was lost.")
            self._open_menu()
            return
        self._target = target
        if entry.kind == "card":
            self._execute_card()
            return
        kind: Optional[QteKind] = entry.ability.qte if entry.ability else hero.item_qte()
        if kind is None:
            self._execute(None)
            return
        title = "SWALLOW!" if entry.item else None
        try:
            tier = 1 + self.state.stage // 4
            if isinstance(hero, FallenAngel) and entry.ability is not None and entry.ability.key == "pull":
                tier = dev.pull_tier(hero.dev.tail_mass)             # heavier tails: narrower timing window
            trial = self._pick_restraint_trial(hero, entry, kind)
            if trial is not None:
                self.qte = trial
            elif isinstance(hero, FallenAngel) and kind is QteKind.TYPING and Restraint.MANACLES in hero.restraints:
                word = self.rng.choice(ANGEL_WORDS)
                self.qte = TypingQTE(word, limit=max(5.2, 2.7 + len(word) * 0.34 - min(0.8, tier * 0.08)), fatal_mistake=True)
            else:
                self.qte = create_qte(kind, self.rng, tier, title)
        except Exception:  # noqa: BLE001 - never strand the player on a broken minigame
            _LOG.exception("combat: create_qte(%s) raised", kind)
            self._error("The timing challenge failed to start; resolving without it.")
            self._execute(None)
            return
        self._phase_clock = 0.0
        self.phase = Phase.QTE

    def _pick_restraint_trial(self, hero: BaseEntity, entry: MenuEntry, kind: QteKind) -> Optional[QTE]:
        """R2: a Fallen Angel's restraint challenges come from the data-driven trial library, not a bare mash.

        Break Restraint, gagged item use and manacled attacks each draw a themed, tier-scaled, anti-spam trial.
        Returns None for every other hero/action so the classic QTEs are untouched."""
        self.trial_id = None
        if not isinstance(hero, FallenAngel) or not hero.restraints:
            return None
        key = entry.ability.key if entry.ability else ""
        families: Optional[tuple[str, ...]] = None
        if key == "break":
            aimed = hero.struggle_target if hero.struggle_target in hero.restraints else None
            theme = aimed or next((r for r in Restraint if r in hero.restraints), None)
        elif entry.item is not None and Restraint.IRON_GAG in hero.restraints:
            theme = Restraint.IRON_GAG
        elif kind is QteKind.TYPING and Restraint.MANACLES in hero.restraints:
            theme, families = Restraint.MANACLES, ("word",)
        else:
            return None
        tier = trial_tier(self.state.stage, hero.tightness, len(hero.restraints))
        boss = next((e.name for e in self.enemies_alive() if getattr(e, "boss", False)), None)
        defn, trial = self.trials.pick(theme.name if theme else None, tier, self.rng, boss=boss, families=families)
        self.trial_id = defn.id
        slip = int(getattr(hero, "trial_slip", 0) or 0)
        if slip > 0:
            self._grant_slips(trial, slip)
        self.log(f"Restraint trial [{trial.tier_name}]: {trial.title.title()}.", Pal.PURPLE)  # type: ignore[attr-defined]
        return trial  # type: ignore[return-value]

    @staticmethod
    def _grant_slips(trial: Any, extra: int) -> None:
        """Perk (Practiced Hands): forgiving trials allow ``extra`` more mistakes. Fatal (0-slip) and unbounded ones are untouched."""
        stages = getattr(trial, "stages", None)
        for t in (list(stages) if stages else [trial]):
            if 0 < getattr(t, "max_slips", 0) < 99:
                t.max_slips += extra

    def _record_trial(self, qte: Optional[QTE]) -> None:
        """Remember how a finished restraint trial went so consequences can name their cause."""
        if not isinstance(qte, TrialMixin):
            self.trial_result = None
            return
        if qte.success:
            reason = ""
        else:
            reason = (qte.feedback or "").strip() or "Time ran out."
        hero = self.active
        if qte.success and isinstance(hero, FallenAngel) and "hymnal_of_chains" in (getattr(self.state, "relics", ()) or ()):
            cb = self._battle_for(hero)
            if cb is not None and cb.draw(1):
                self.log("Hymnal of Chains: the passed trial draws a card.", Pal.CYAN)
        if qte.success and isinstance(hero, FallenAngel):
            clarity = float(getattr(hero, "trial_clarity", 0) or 0)
            if clarity > 0 and hero.lucidity < 100.0:
                hero.lucidity = min(100.0, hero.lucidity + clarity)
                self.log(f"Lucid Penance: the passed trial steadies {hero.name} (+{clarity:g} LUC).", Pal.CYAN)
        self.trial_result = {"id": self.trial_id, "title": qte.title, "tier": qte.tier, "tier_name": qte.tier_name,
                             "success": bool(qte.success), "quality": qte.quality, "slips": int(qte.slips), "reason": reason}

    def _execute(self, ok: Optional[bool]) -> None:
        entry, hero = self._entry, self.active
        self.qte = None
        if entry is None or not isinstance(hero, Player):
            self._error("The action lost its context; the turn is skipped.")
            self.phase, self.timer = Phase.RESOLVE, RESOLVE_DELAY
            return
        target = self._target
        if target is not None and not target.alive:
            pool: list[BaseEntity] = list(self.enemies_alive() if isinstance(target, Enemy) else self.players_alive())
            if not pool:
                self._error("The target is gone; the action fizzles.")
                self._entry = self._target = None
                self.phase, self.timer = Phase.RESOLVE, RESOLVE_DELAY
                return
            target = pool[0]
            self.log(f"{hero.name} retargets {target.name}.", Pal.DIM)
        if entry.ability:
            self._emit(EventKind.ACTION, hero.uid, text=entry.ability.label,
                       data={"action_key": entry.ability.key, "action_type": "ability"})
            lucidity_before = float(hero.lucidity) if isinstance(hero, FallenAngel) else 0.0
            self._cur_dtype = element_of_ability(entry.ability.key)
            foes_before = list(self.enemies_alive())
            self.resonance.start_action()
            try:
                self._guarded(entry.label, hero.use, entry.ability.key, target, ok, self)
            finally:
                self._cur_dtype = DamageType.PHYSICAL
            a_target = entry.ability.target
            hit = foes_before if a_target is Target.ALL_ENEMIES else ([target] if a_target is Target.ENEMY and target is not None else [])
            self._guarded("Resonance", self.resonance.finish_action, hero, self.resonance.ability_tags_for(hero, entry.ability.key), hit)
        elif entry.item:
            self._emit(EventKind.ACTION, hero.uid, text=entry.item.name,
                       data={"action_key": entry.item.key, "action_type": "item"})
            lucidity_before = float(hero.lucidity) if isinstance(hero, FallenAngel) else 0.0
            self._guarded(entry.label, apply_item, self.state.inventory, entry.item, hero, target, ok, self)
        else:
            lucidity_before = float(hero.lucidity) if isinstance(hero, FallenAngel) else 0.0
        if isinstance(hero, FallenAngel) and hero.lucidity < lucidity_before:
            lost = lucidity_before - hero.lucidity
            self._emit(EventKind.LUCIDITY, hero.uid, int(round(lost)),
                       f"{hero.name} loses {lost:g} lucidity", Pal.PURPLE,
                       data={"lost": lost, "reason": "action"})
        self._entry = self._target = None
        self.trial_result = None
        self._settle()
        self.phase, self.timer = Phase.RESOLVE, RESOLVE_DELAY

    # ============================ input & update =======================================
    def handle_key(self, key: str, text: str = "") -> None:
        if not isinstance(key, str):
            return
        if key.startswith("[") and key.endswith("]") and key[1:-1].isdecimal():
            key = key[1:-1]
        elif key.startswith("kp ") and key[3:].isdecimal():
            key = key[3:]
        if self.phase is Phase.MENU:
            if not self.menu:
                return
            if self._hand_key(key):
                return
            if key in ("up", "w"):
                self._move_menu(-1)
            elif key in ("down", "s"):
                self._move_menu(1)
            elif key in ("return", "space"):
                if 0 <= self.menu_idx < len(self.menu):
                    self._activate(self.menu[self.menu_idx])
            elif key == "escape" and self.in_items:
                self._back()
            elif key.isdecimal() and 0 < int(key) <= len(self.menu):
                self.menu_idx = int(key) - 1
                self._activate(self.menu[self.menu_idx])
        elif self.phase is Phase.TARGET:
            self.targets = [t for t in self.targets if t.alive]
            if not self.targets:
                self._open_menu()
                return
            self.target_idx %= len(self.targets)
            if key in ("left", "up", "a", "w"):
                self.target_idx = (self.target_idx - 1) % len(self.targets)
            elif key in ("right", "down", "d", "s"):
                self.target_idx = (self.target_idx + 1) % len(self.targets)
            elif key in ("return", "space"):
                self._begin_execute(self.targets[self.target_idx])
            elif key == "escape":
                back_to_hand = self._from_hand
                self._open_menu()
                if back_to_hand:
                    self._focus_hand(True)
        elif self.phase is Phase.QTE and self.qte is not None:
            self.qte.handle_key(key, text)

    def update(self, dt: float) -> None:
        dt = dt if dt > 0 else 0.0
        if self.phase is Phase.QTE:
            if self.qte is None:                       # nothing to wait for: recover instead of hanging
                self._execute(None)
                return
            self._phase_clock += dt
            self.qte.update(dt)
            if self.qte.done:
                self._record_trial(self.qte)
                self._execute(self.qte.success)
            elif self._phase_clock > max(QTE_WATCHDOG, float(getattr(self.qte, "limit", 0.0)) + 8.0):
                self._error("The timing challenge stalled; it counts as failed.")
                self._execute(False)
        elif self.phase is Phase.RESOLVE:
            self.timer -= dt
            if self.timer <= 0:
                self._finish_turn()
        elif self.phase is Phase.ENEMY:
            self.timer -= dt
            if self.timer <= 0:
                foe = self.active
                acted = isinstance(foe, Enemy) and foe.alive
                if acted:
                    self._guarded(f"{foe.name}'s action", self._enemy_act, foe)  # type: ignore[union-attr]
                    self._settle()
                self.phase, self.timer = Phase.RESOLVE, RESOLVE_DELAY if acted else 0.0
        elif self.phase is Phase.MENU:
            if not self.menu:
                self._open_menu()
        elif self.phase is Phase.TARGET:
            self.targets = [t for t in self.targets if t.alive]
            if not self.targets:
                self._open_menu()
