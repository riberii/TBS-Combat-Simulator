"""Applies Resonance results to a running fight (V4 S3). The ONLY place Counterpoints and Canticles touch combat.

``ResonanceDriver`` is owned by ``CombatSystem`` and called from five small hooks (encounter start, round start, action
start/finish, damage tally, Canticle cast). Every method returns immediately when ``state.resonance.enabled`` is False.

Effects use existing APIs only: ``add_status``, ``take_damage``/``_check_death``, ``interrupt`` and plain attribute writes.
They never call ``strike`` (it draws RNG for crits), never touch ``combat.rng`` and iterate in list order, so the same
seed always produces the same events. Numbers are first-pass constants, kept here and in systems/resonance.py.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any, Final, Optional

from core.ability_tags import ability_tags
from core.config import Pal
from entities.base_entity import BaseEntity, Status
from entities.enemy import Enemy, IntentKind
from entities.player import FallenAngel, Player
from systems import resonance as R

if TYPE_CHECKING:  # pragma: no cover
    from systems.combat_system import CombatSystem

RUPTURE_BONUS: Final[float] = 0.25            # +25% of the damage the striking action dealt to that foe
BLAST_SPLASH: Final[float] = 0.50             # splash to each adjacent foe = 50% of the damage dealt to the main target
VEIL_BARRIER: Final[int] = 15                 # barrier points for heroes that have a barrier pool (Witch)
VEIL_WARD_TURNS: Final[int] = 1
VEIL_AGGRO_FACTOR: Final[float] = 0.4         # threat shed: aggro x0.4 for both heroes
CADENCE_CANCELS: Final[frozenset[IntentKind]] = frozenset({IntentKind.CHARGE, IntentKind.HEAVY, IntentKind.DEVASTATE})
RUIN_ATTACK_MULT: Final[float] = 2.5
REFUGE_BARRIER: Final[int] = 25
REFUGE_WARD_TURNS: Final[int] = 2
HARMFUL_STATUSES: Final[frozenset[Status]] = frozenset({Status.BURN, Status.EXPOSED, Status.SUPPRESSED, Status.CHILL, Status.SHOCK})
ENEMY_BUFFS: Final[frozenset[Status]] = frozenset({Status.GUARD, Status.EMPOWERED, Status.WARDED, Status.PROVOKE})


class ResonanceDriver:
    def __init__(self, combat: "CombatSystem") -> None:
        self.c = combat
        self._dealt: dict[int, int] = {}          # foe uid -> damage the CURRENT hero action dealt to it
        self._active = False

    # ------------------------------------------------------------------ plumbing
    @property
    def res(self) -> R.ResonanceState:
        return self.c.state.resonance

    @property
    def on(self) -> bool:
        return bool(self.res.enabled)

    def _announce_changes(self) -> None:
        from systems.combat_system import EventKind
        for change in self.res.drain_changes():
            e = change.echo
            self.c._emit(EventKind.ECHO, e.site, len(self.res.echoes_at(e.site)), e.tag, Pal.CYAN, source_uid=e.source_uid,
                         data={"action": change.action, "tag": e.tag, "site": e.site, "created_round": e.created_round,
                               "expires_round": e.expires_round()})

    # ------------------------------------------------------------------ the five hooks
    def begin_encounter(self) -> None:
        if self.on:
            self.res.reset_encounter()
        self._dealt = {}
        self._active = False

    def begin_round(self, round_no: int) -> None:
        if not self.on:
            return
        self.res.tick(round_no)
        self._announce_changes()

    def start_action(self) -> None:
        if not self.on:
            return
        self._dealt = {}
        self._active = True

    def note_damage(self, attacker: BaseEntity, defender: BaseEntity, dealt: int) -> None:
        if self._active and dealt > 0 and isinstance(attacker, Player) and attacker is self.c.active:
            self._dealt[defender.uid] = self._dealt.get(defender.uid, 0) + dealt

    def finish_action(self, hero: Player, tags: tuple[str, ...], targets: list[BaseEntity]) -> list[R.Counterpoint]:
        """Register the action that just resolved and apply every Counterpoint it completed."""
        if not self.on:
            return []
        self._active = False
        if not tags:
            return []
        c, res = self.c, self.res
        res.prune(f.uid for f in c.enemies_alive())
        foes = [t for t in targets if isinstance(t, Enemy) and t.alive]
        sites = [f.uid for f in foes] or [R.PARTY_SITE]
        fired: list[R.Counterpoint] = []
        for i, site in enumerate(sites):
            # Friendly tags attach to the party once per action, even when the action hit several foes.
            these = tags if i == 0 else tuple(t for t in tags if t not in R.FRIENDLY_TAGS)
            fired.extend(res.on_action(hero.uid, site, these, c.round_no))
        self._announce_changes()
        for cp in fired:
            self._apply(cp, hero)
        res.prune(f.uid for f in c.enemies_alive())
        self._announce_changes()
        self._dealt = {}
        return fired

    # ------------------------------------------------------------------ tags of what a player just did
    @staticmethod
    def ability_tags_for(hero: Player, key: str) -> tuple[str, ...]:
        return ability_tags(hero.pclass.name, key)

    # ------------------------------------------------------------------ effects
    def _bonus_damage(self, attacker: BaseEntity, defender: BaseEntity, amount: int, label: str) -> int:
        """Unmitigated extra damage with no RNG: a fixed share of damage that already went through the normal pipeline."""
        from systems.combat_system import EventKind
        c = self.c
        if amount <= 0 or not defender.alive:
            return 0
        dealt = max(0, defender.take_damage(amount))
        c._emit(EventKind.DAMAGE, defender.uid, dealt, source_uid=attacker.uid,
                data={"crit": False, "true": True, "dtype": "PHYSICAL", "affinity": "", "shock": False, "resonance": label})
        c.log(f"{label}: {defender.name} takes {dealt} more.", Pal.CYAN)
        c._check_death(defender)
        c._update_boss_phases()
        return dealt

    def _foe(self, uid: int) -> Optional[Enemy]:
        return next((f for f in self.c.enemies_alive() if f.uid == uid), None)

    def _hero(self, uid: int) -> Optional[Player]:
        return next((p for p in self.c.players_alive() if p.uid == uid), None)

    def _apply(self, cp: R.Counterpoint, actor: Player) -> None:
        from systems.combat_system import EventKind
        c = self.c
        c._emit(EventKind.COUNTERPOINT, cp.site, cp.meter_gain, cp.name, Pal.GOLD, source_uid=cp.actor_uid,
                data={"kind": cp.kind, "echo_tag": cp.echo_tag, "action_tag": cp.action_tag, "echo_source": cp.source_uid,
                      "round": cp.round_no, "meter": self.res.meter})
        partner = self._hero(cp.source_uid)
        c.alert(f"COUNTERPOINT - {cp.name}!" + (f" ({partner.name} + {actor.name})" if partner else ""), Pal.GOLD)
        if cp.kind == R.RESONANT_RUPTURE:
            foe = self._foe(cp.site)
            if foe is not None:
                self._bonus_damage(actor, foe, int(self._dealt.get(foe.uid, 0) * RUPTURE_BONUS), cp.name)
                if foe.alive:
                    foe.add_status(Status.EXPOSED, 1)
        elif cp.kind == R.HARMONIC_BLAST:
            foe = self._foe(cp.site)
            if foe is not None:
                living = c.enemies_alive()
                base = int(self._dealt.get(cp.site, 0) * BLAST_SPLASH)
                idx = next((i for i, f in enumerate(living) if f.uid == cp.site), -1)
                for j in (idx - 1, idx + 1):
                    if idx >= 0 and 0 <= j < len(living):
                        self._bonus_damage(actor, living[j], base, cp.name)
        elif cp.kind == R.STAGGERING_CADENCE:
            foe = self._foe(cp.site)
            if foe is not None:
                intent = getattr(foe, "intent", None)
                if intent is not None and intent.kind in CADENCE_CANCELS:
                    c.interrupt(foe)
                else:
                    foe.add_status(Status.SUPPRESSED, 1)
        elif cp.kind == R.SANCTUARY_VEIL:
            for hero in (actor, partner):
                if hero is None or not hero.alive:
                    continue
                hero.add_status(Status.WARDED, VEIL_WARD_TURNS)
                hero.aggro *= VEIL_AGGRO_FACTOR
                self._grant_barrier(hero, VEIL_BARRIER)

    @staticmethod
    def _grant_barrier(hero: Any, amount: int) -> None:
        """Barrier is a Witch pool today; other heroes get the Ward that comes with every barrier effect."""
        if hasattr(hero, "barrier"):
            hero.barrier = int(hero.barrier) + amount
            hero.barrier_max = max(int(getattr(hero, "barrier_max", 0)), int(hero.barrier))
            hero.barrier_turns = max(int(getattr(hero, "barrier_turns", 0)), 2)

    # ------------------------------------------------------------------ Canticles
    def can_cast(self) -> bool:
        from systems.combat_system import Phase
        c = self.c
        return bool(self.on and self.res.canticle_available() and c.phase is Phase.MENU and isinstance(c.active, Player)
                    and c.active.alive and c.enemies_alive())

    def cast_canticle(self) -> Optional[str]:
        """Turn-free: spends the meter, applies the party's Canticle, never ends or starts a turn. Returns its key."""
        from systems.combat_system import EventKind
        c = self.c
        if not self.can_cast():
            return None
        heroes = c.players_alive()
        key = self.res.spend_canticle(p.pclass.name for p in c.state.players)
        if key is None:
            return None
        c._emit(EventKind.CANTICLE, c.active.uid if c.active else 0, 0, R.CANTICLE_NAMES[key], Pal.GOLD,
                data={"canticle": key, "cast": self.res.canticles_cast})
        c.alert(f"{R.CANTICLE_NAMES[key].upper()}!", Pal.GOLD)
        if key == R.CANTICLE_RUIN:
            caster = max(heroes, key=lambda h: (h.attack_power, -h.uid))
            damage = int(caster.attack_power * RUIN_ATTACK_MULT)
            for foe in list(c.enemies_alive()):
                self._bonus_damage(caster, foe, damage, R.CANTICLE_NAMES[key])
        elif key == R.CANTICLE_REFUGE:
            for hero in heroes:
                for st in [s for s in list(hero.statuses) if s in HARMFUL_STATUSES]:
                    hero.statuses.pop(st, None)
                hero.add_status(Status.WARDED, REFUGE_WARD_TURNS)
                self._grant_barrier(hero, REFUGE_BARRIER)
        elif key == R.CANTICLE_UNBINDING:
            for hero in heroes:
                if isinstance(hero, FallenAngel):
                    hero.restraints.clear()
                    if hasattr(hero, "tightness"):
                        hero.tightness = 0
            for foe in c.enemies_alive():
                for st in [s for s in list(foe.statuses) if s in ENEMY_BUFFS]:
                    foe.statuses.pop(st, None)
            c._sync_restraints()
        self.res.prune(f.uid for f in c.enemies_alive())
        self._announce_changes()
        c._settle()
        c._check_outcome()
        return key
