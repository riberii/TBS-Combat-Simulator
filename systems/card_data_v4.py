"""V4 content pack, batch 1: +24 class cards and +6 relics, as PLAIN DATA (no imports on purpose).

``systems.card_system`` turns these specs into ``Card`` / ``Relic`` objects through ``register_card`` /
``register_relic``; the validators in card_system and tools/validate_content.py then check them. Keeping the pack
import-free means it can never create an import cycle and a future batch is just another module like this one.

Batch goal (roadmap S2): bring Tank, Rogue, Kitsune, Vampire and Dragonkin from 1 class card to 5, and give
Warrior (3), Witch (4) and Angel (4) a fifth. Every card carries at least one tactical tag so it can take part in a
Counterpoint (S3). Card art reuses the existing ``Assets/Art/cards/face_*.png`` faces; no new art is added.

Op vocabulary used here (all implemented in ``card_system.resolve``): damage, mark, status, status_self,
status_party, detonate, silence, shift, ward, guard, heal, gain, draw, summon.
"""
from __future__ import annotations

PACK_NAME = "v4_batch1"


def _dmg(mult: float, dtype: str = "PHYSICAL", **kw):
    return {"op": "damage", "mult": mult, "dtype": dtype, **kw}


CARD_SPECS: tuple[dict, ...] = (
    # ------------------------------------------------------------------ WARRIOR (3 -> 5)
    dict(key="bloodied_edge", name="Bloodied Edge", ctype="attack", rarity="rare", cost_kind="hp", cost=8, target="enemy",
         ops=(_dmg(2.3), {"op": "gain", "res": "rage", "n": 20}),
         text="Pay 8 HP: 2.3x damage, +20 Rage.", tags=("STRIKE",), class_key="WARRIOR", face="face_blood"),
    dict(key="shatter_guard", name="Shatter Guard", ctype="setup", rarity="common", cost_kind="stamina", cost=15, target="enemy",
         ops=(_dmg(0.8), {"op": "status", "status": "EXPOSED", "turns": 2}),
         text="0.8x damage and Expose the foe for 2 turns.", tags=("SETUP",), class_key="WARRIOR", face="face_blood"),
    # ------------------------------------------------------------------ TANK (1 -> 5)
    dict(key="shield_slam", name="Shield Slam", ctype="attack", rarity="common", cost_kind="stamina", cost=20, target="enemy",
         ops=(_dmg(1.4), {"op": "gain", "res": "bastion", "n": 1}),
         text="1.4x damage, +1 Bastion.", tags=("STRIKE",), class_key="TANK", face="face_resonance"),
    dict(key="hold_the_line", name="Hold the Line", ctype="defence", rarity="rare", cost_kind="stamina", cost=25, target="self",
         ops=({"op": "status_party", "status": "WARDED", "turns": 2},),
         text="Ward the whole living party for 2 turns.", tags=("WARD",), class_key="TANK", face="face_resonance"),
    dict(key="taunting_blow", name="Taunting Blow", ctype="setup", rarity="common", cost_kind="stamina", cost=15, target="enemy",
         ops=(_dmg(0.8), {"op": "status", "status": "EXPOSED", "turns": 2}, {"op": "status_self", "status": "PROVOKE", "turns": 1}),
         text="0.8x damage, Expose the foe for 2 turns and Provoke for a turn.", tags=("SETUP", "SHIFT"), class_key="TANK", face="face_resonance"),
    dict(key="bastion_breaker", name="Bastion Breaker", ctype="attack", rarity="epic", cost_kind="stamina", cost=30, target="enemy",
         ops=(_dmg(1.2), {"op": "silence"}),
         text="1.2x damage, then cancel a charging, cursing or rallying foe (otherwise Suppress it).", tags=("STRIKE", "SILENCE"),
         class_key="TANK", face="face_blood"),
    # ------------------------------------------------------------------ ROGUE (1 -> 5)
    dict(key="shiv_flurry", name="Shiv Flurry", ctype="attack", rarity="common", cost_kind="stamina", cost=15, target="enemy",
         ops=(_dmg(0.7), _dmg(0.7)),
         text="Two 0.7x strikes. The first cashes in a Mark.", tags=("STRIKE",), class_key="ROGUE", face="face_blood"),
    dict(key="smoke_bomb", name="Smoke Bomb", ctype="technique", rarity="rare", cost_kind="stamina", cost=20, target="self",
         ops=({"op": "ward", "turns": 1}, {"op": "shift"}),
         text="Gain Warded for a turn, shed aggro and draw a card.", tags=("WARD", "SHIFT"), class_key="ROGUE", face="face_fate"),
    dict(key="exploit_weakness", name="Exploit Weakness", ctype="payoff", rarity="rare", cost_kind="stamina", cost=30, target="enemy",
         ops=({"op": "detonate", "base": 1.2},),
         text="Consume Mark/Burn/Chill/Shock/Suppression on the target: 1.2x +0.6x per status consumed.", tags=("DETONATE",),
         class_key="ROGUE", face="face_flame"),
    dict(key="garrote", name="Garrote", ctype="technique", rarity="rare", cost_kind="stamina", cost=20, target="enemy",
         ops=(_dmg(0.6), {"op": "silence"}),
         text="0.6x damage, then cancel a charging, cursing or rallying foe (otherwise Suppress it).", tags=("SILENCE",),
         class_key="ROGUE", face="face_frost"),
    # ------------------------------------------------------------------ WITCH (4 -> 5)
    dict(key="mirror_ward", name="Mirror Ward", ctype="defence", rarity="common", cost_kind="mana", cost=8, target="self",
         ops=({"op": "ward", "turns": 2},),
         text="Gain Warded (+50% defence) for 2 turns.", tags=("WARD",), class_key="WITCH", face="face_frost"),
    # ------------------------------------------------------------------ ANGEL (4 -> 5)
    dict(key="binding_verdict", name="Binding Verdict", ctype="setup", rarity="rare", cost_kind="stamina", cost=15, target="enemy",
         ops=(_dmg(0.8, "HOLY", scale_restraints=0.2), {"op": "mark", "turns": 2}),
         text="0.8x Holy damage, +20% per active restraint, and Mark the target for 2 turns. Never removes a chain.",
         tags=("SETUP",), class_key="ANGEL", face="face_resonance"),
    # ------------------------------------------------------------------ KITSUNE (1 -> 5)
    dict(key="kindle_wisp", name="Kindle Wisp", ctype="setup", rarity="common", cost_kind="stamina", cost=12, target="enemy",
         ops=(_dmg(0.8, "FIRE"), {"op": "status", "status": "BURN", "turns": 2, "burn": 3}),
         text="0.8x Fire damage and set the foe Burning.", tags=("SETUP",), class_key="KITSUNE", face="face_flame"),
    dict(key="illusory_step", name="Illusory Step", ctype="technique", rarity="common", cost_kind="stamina", cost=10, target="self",
         ops=({"op": "shift"}, {"op": "gain", "res": "spirit", "n": 10}),
         text="Shed aggro, draw a card and gain 10 Spirit.", tags=("SHIFT",), class_key="KITSUNE", face="face_fate"),
    dict(key="spirit_seal", name="Spirit Seal", ctype="technique", rarity="rare", cost_kind="spirit", cost=15, target="enemy",
         ops=({"op": "silence"}, {"op": "status", "status": "EXPOSED", "turns": 1}),
         text="Spend 15 Spirit: cancel a charging, cursing or rallying foe (otherwise Suppress it) and Expose it for a turn.",
         tags=("SILENCE", "SETUP"), class_key="KITSUNE", face="face_frost"),
    dict(key="ember_pounce", name="Ember Pounce", ctype="payoff", rarity="rare", cost_kind="spirit", cost=30, target="enemy",
         ops=({"op": "detonate", "base": 1.0, "dtype": "FIRE"},),
         text="Spend 30 Spirit. Consume Mark/Burn/Chill/Shock/Suppression: 1.0x +0.6x per status consumed, as Fire.",
         tags=("DETONATE",), class_key="KITSUNE", face="face_flame"),
    # ------------------------------------------------------------------ VAMPIRE (1 -> 5)
    dict(key="blood_scent", name="Blood Scent", ctype="setup", rarity="common", cost_kind="stamina", cost=10, target="enemy",
         ops=({"op": "mark", "turns": 3}, {"op": "gain", "res": "blood", "n": 10}),
         text="Mark a foe for 3 turns and gain 10 Blood.", tags=("SETUP",), class_key="VAMPIRE", face="face_blood"),
    dict(key="vein_opener", name="Vein Opener", ctype="attack", rarity="common", cost_kind="stamina", cost=15, target="enemy",
         ops=(_dmg(1.4, "SHADOW"), {"op": "gain", "res": "blood", "n": 15}),
         text="1.4x Shadow damage and gain 15 Blood.", tags=("STRIKE",), class_key="VAMPIRE", face="face_blood"),
    dict(key="sanguine_feast", name="Sanguine Feast", ctype="payoff", rarity="rare", cost_kind="blood", cost=30, target="enemy",
         ops=({"op": "detonate", "base": 1.0, "dtype": "SHADOW"}, {"op": "heal", "n": 6}),
         text="Spend 30 Blood. Consume Mark/Burn/Chill/Shock/Suppression: 1.0x +0.6x per status consumed, as Shadow. Heal 6.",
         tags=("DETONATE",), class_key="VAMPIRE", face="face_blood"),
    dict(key="mist_form", name="Mist Form", ctype="technique", rarity="rare", cost_kind="blood", cost=15, target="self",
         ops=({"op": "ward", "turns": 1}, {"op": "shift"}),
         text="Spend 15 Blood: Warded for a turn, shed aggro and draw a card.", tags=("WARD", "SHIFT"), class_key="VAMPIRE", face="face_fate"),
    # ------------------------------------------------------------------ DRAGONKIN (1 -> 5)
    dict(key="drake_hide", name="Drake Hide", ctype="defence", rarity="rare", cost_kind="stamina", cost=20, target="self",
         ops=({"op": "ward", "turns": 2}, {"op": "heal", "n": 8}),
         text="Gain Warded for 2 turns and heal 8.", tags=("WARD",), class_key="DRAGONKIN", face="face_resonance"),
    dict(key="cinder_brand", name="Cinder Brand", ctype="setup", rarity="common", cost_kind="stamina", cost=12, target="enemy",
         ops=(_dmg(1.0, "FIRE"), {"op": "status", "status": "BURN", "turns": 2, "burn": 4}),
         text="1.0x Fire damage and set the foe Burning.", tags=("SETUP",), class_key="DRAGONKIN", face="face_flame"),
    dict(key="searing_pyre", name="Searing Pyre", ctype="payoff", rarity="rare", cost_kind="heat", cost=25, target="all",
         ops=({"op": "detonate", "base": 0.7, "dtype": "FIRE"},),
         text="Spend 25 Heat. Every foe: consume Mark/Burn/Chill/Shock/Suppression for 0.7x +0.6x per status consumed, as Fire.",
         tags=("DETONATE",), class_key="DRAGONKIN", face="face_flame"),
    dict(key="tail_sweep", name="Tail Sweep", ctype="technique", rarity="rare", cost_kind="stamina", cost=20, target="enemy",
         ops=(_dmg(0.8), {"op": "silence"}),
         text="0.8x damage, then cancel a charging, cursing or rallying foe (otherwise Suppress it).", tags=("SILENCE",),
         class_key="DRAGONKIN", face="face_blood"),
)

RELIC_SPECS: tuple[dict, ...] = (
    dict(key="bloodstone_locket", name="Bloodstone Locket", text="Cards that cost HP cost 3 less."),
    dict(key="mana_lantern", name="Mana Lantern", text="Mana cards cost 3 less."),
    dict(key="hunters_monocle", name="Hunter's Monocle", text="A STRIKE card that cashes in a Mark deals +75% instead of +50%."),
    dict(key="rimed_whetstone", name="Rimed Whetstone", text="Frost cards deal +20% damage."),
    dict(key="cinder_ledger", name="Cinder Ledger", text="Burn applied by your cards lasts 1 turn longer."),
    dict(key="ironbound_psalter", name="Ironbound Psalter", text="Ward and Guard gained from your cards last 1 turn longer."),
)
