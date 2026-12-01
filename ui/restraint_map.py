"""Which on-body silhouette shows which gameplay restraint (pure data, no pygame).

Before this module the renderer's four silhouettes were paired with the active restraints *by list position*, so a
restraint's hover target and picture depended on what else was bound (the Iron Gag ended up on the wrists). Now every
gameplay restraint has one fixed silhouette placed where it belongs on the body.
"""
from __future__ import annotations

# gameplay Restraint member name -> RestraintKind value (see ui.renderer.RestraintKind)
GAME_TO_VISUAL: dict[str, str] = {
    "MANACLES": "sacred_rune_bindings",   # wrist cuffs
    "IRON_GAG": "iron_gag",               # strap across the mouth
    "DEPRIVATION": "blindfold",           # band across the eyes
    "SABATONS": "spiked_sabatons",        # spiked ankle bands
    "BARBED_WINGS": "shadow_thorn_vines",  # thorn vines at the shoulder blades
    "ANCHOR": "gothic_chains",            # the chain that hangs to the floor
}


def visual_value(game_restraint_name: str) -> str | None:
    return GAME_TO_VISUAL.get(str(game_restraint_name))
