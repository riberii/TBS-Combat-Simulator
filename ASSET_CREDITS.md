# Asset Credits and Provenance

> **Status: provenance and licence are UNRESOLVED for everything under `Assets/`.**
> This file previously claimed that no external image files were bundled and that no third-party attribution
> was required. That was **false**: this archive contains 208 files under `Assets/` (10.6 MiB). The statement
> was removed rather than softened. No licence is asserted here because none is documented anywhere in the
> repository. **Do not describe the game as publication-ready, "original art only" or "no attribution required"
> until the owner resolves the items under "Owner action" below.**

<!-- asset-files: 214 -->

## What is actually in the archive

Counts are of the files present in the archive audited on 2026-11-15; `QA/ASSET_PROVENANCE_AUDIT.md` lists every
file with its size, hash and claimed source, and `python tools/asset_provenance_audit.py --check` re-verifies the
counts below.

| Location | Files | What they are | Source claimed in the repo | Licence |
|---|---:|---|---|---|
| `Assets/Art/` (`models`, `portraits`, `backgrounds`, `bosses`, `cards`, `fx`, `icons`, `companions`) | 80 art files + `ART_SOURCES.json` | Illustrated hero standees, portraits, backgrounds, boss portraits, card art, FX and icons, **cut out of larger "concept boards"** | `Assets/Art/ART_SOURCES.json` names the source board and crop box for 79 of the 80 files (boards such as "Fallen Angel Game Asset Sheet-1", "Dark Fantasy Anime Game Asset Showcase-9", "Dark Fantasy Anime Game Asset Sheet-7"). `portraits/kitsune.png` has **no** entry. The boards themselves are not in the archive, and **nothing records who made them or under what terms** (hand-drawn, commissioned, stock or machine-generated are all unknown). | **UNKNOWN** |
| `Assets/Generated/R2/` | 126 (incl. 1 markdown note) | Generated sprite sheets, UI panels, restraint icons, element VFX sheets, card/item/companion/background sheets, and **4 WAV sound effects** | `Assets/ASSET_MANIFEST_HANDOFF.md` and `ASSET_MANIFEST_R2.md` call them "GENERATED" for an earlier implementation handoff. The tool or process that produced them is not recorded. | **UNKNOWN** (creator and terms not documented) |
| `Assets/ASSET_MANIFEST_HANDOFF.md` | 1 | Inventory document | — | n/a (documentation) |

Some of these files are not used by the game; `ASSET_MANIFEST_R2.md` lists which are INTEGRATED and which are
GENERATED-but-unused. "Integrated" there means loaded by the code, not visually verified (nothing has been viewed in a
real pygame-ce window).

## What is not an external file

- **Procedural visuals:** the fallback hero/enemy/environment drawing code in `entities/player.py`, `entities/enemy.py`,
  `ui/renderer.py`, `main.py` and `ui/vfx.py`. If `Assets/Art` is absent the game draws these instead.
- **Most sound:** sound effects and short music layers are synthesised at runtime by `systems/audio_system.py`
  (NumPy + pygame-ce), except the four WAVs above.
- **Fonts:** no font file is bundled; the OS serif fallbacks are used unless the user supplies `assets/fonts/main.ttf`.

## Code and licence

The MIT notice and copyright in `LICENSE.txt` (Copyright (c) 2026 Marquis Verino) cover the project's **source code**
as stated there. They are **not shown to cover the `Assets/` files**. The linked
[TBS-Combat-Simulator](https://github.com/riberii/TBS-Combat-Simulator) repository is credited as a project reference in
`CREDITS.md`; it is not a media asset, and its contents were not used to establish the art's provenance.

## Owner action required before any release claim

1. State, for each source board named in `ART_SOURCES.json`, who created it and under what licence (including whether
   it was machine-generated and under which tool's terms).
2. Do the same for `Assets/Generated/R2/` (including the 4 WAVs).
3. If any item cannot be documented, remove it and let the procedural fallback draw instead, or replace it.
4. Only then replace the "UNKNOWN" cells above with the real facts. Until then, V4 policy is to add **no new art**.
