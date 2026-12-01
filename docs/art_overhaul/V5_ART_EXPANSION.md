# V5 Art Expansion Pack

New image files have been placed in `Assets/Art/overhaul/`:

- `v5_device_and_vfx_asset_sheet.png` — visual reference sheet for halo/circlet, harness-like fantasy apparatus, lattice, tether, feathers, runes, chains and energy effects.
- `angel_guardian_concept.png` — angelic character concept.
- `cathedral_environment_concept.png` — environment concept.
- `v5_game_feature_board.png` — feature/presentation reference.

## Loading from code
The asset manager now includes `AssetManager.overhaul_art(name, size=None)`, which loads a PNG by basename from `Art/overhaul/`, using the existing cached/fail-soft loader. Example: `assets.overhaul_art("v5_device_and_vfx_asset_sheet")`.

These images are concept/visual-reference assets and are not automatically sliced into production sprite frames. Device mechanics and animation implementations must be validated separately before being described as complete.
