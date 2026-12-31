# AnimeForge 2.0 — Blender Edition

Local-first production controller for **Beyond the Lens** and future animated films.

> **Early alpha:** a new repository, not an automated 3D animation studio yet.

## Roles
- **AnimeForge 2.0:** ending-first story contracts, quality gates, shot manifests, future orchestration.
- **Blender:** persistent 3D character rigs, animation, lighting, cameras, cel-shaded Eevee rendering.
- **Human creative director:** approves character appearance, performance, story and final cuts.
- **No paid AI API required** for deterministic local execution.

## Hardware target
Windows 11, Intel i7-13650HX, 16 GB RAM, NVIDIA RTX 3050 Laptop GPU 6 GB. Start with 720p test renders; benchmark on-device.

## What exists
- Selectively ported story-room contract/review modules from original AnimeForge (MIT).
- New, separate `blender_edition` package containing strict shot-manifest parsing.
- Starter Blender-internal frame renderer and small unittest suite.
- Architecture, migration boundaries, and a first 15-second Raven/Kael shot placeholder.

## Test the Python planning layer
```powershell
py -m unittest discover -s tests
```

## Example render after creating a Blender test scene
```powershell
blender --background assets/models/raven_kael_test.blend --python blender_edition/blender_scripts/render_shot.py -- --start 1 --end 24 --output "//renders/test/frame_"
```

The example `.blend` model does **not** exist yet. This is the interface we will test after a real rig is ready. The Blender executable must be installed and reachable on PATH or invoked by its full path.

## Separation
Original repository: https://github.com/techguyt12/AnimeForge — unchanged.

Read [Migration](docs/MIGRATION.md) and [Architecture](docs/ARCHITECTURE.md). No legacy SVG renderer, web studio, demo WAV/MP4 files or sample cartoon cast were migrated.
