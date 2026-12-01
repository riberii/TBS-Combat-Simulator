# Abyssal Choir HD Art Integration

- `Assets/Art/backgrounds/abyssal_choir_portal.jpg`: optimized 1920x1080 illustrated arena backdrop, selected for stage 1 by `STAGE_BACKGROUNDS` in `ui/assets.py`.
- `Assets/Art/portraits/angelic_guardian_hd.png`: high-resolution angelic guardian illustration, preserved as transparent-capable PNG (RGBA format).
- `overhaul_concept_board.png`: concept/presentation board; not loaded at runtime.
- `abyssal_choir_portal_source.png`: source illustration for the new arena backdrop.

The renderer already supports illustrated backgrounds and stage-specific asset selection; this integration uses that existing pipeline rather than adding a parallel loader.
