# AnimeForge 2.0 — Blender Edition

A separate, local-first production controller for **Beyond the Lens** and future animated films.

**Status:** Early migration. This repository is intentionally independent from [AnimeForge 1.x](https://github.com/techguyt12/AnimeForge). Nothing here changes the original renderer.

## Direction

- **Blender** handles persistent 3D characters, rigs, animation, cameras, cel-shaded materials, and rendering.
- **AnimeForge 2.0** handles story contracts, shot plans, scene schedules, audio cues, quality checks, and orchestration.
- **No paid AI API required** for deterministic scene execution. Creative authoring can happen outside the engine.
- **Target PC:** Windows 11; i7-13650HX; 16 GB RAM; RTX 3050 Laptop 6 GB.
- **First milestone:** 15-second dialogue test between Raven and Kael, then a 2-minute Chapter One for Beyond the Lens.

## Migration boundaries

The new repository selectively ports reusable *source*, tests, and planning concepts. The legacy SVG/stick-figure renderer, browser studio, and unrelated demo assets must **not** be imported.

Work on feature branches and review before merging to main. Do not push generated frames, audio models, large .blend assets, or personal files to Git.

See `docs/MIGRATION.md` and `docs/ARCHITECTURE.md` when the initial migration branch is ready.
