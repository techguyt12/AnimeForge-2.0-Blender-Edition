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
- Local Blender backend for scene setup, keyframes, stills, PNG sequences and video.
- Architecture, migration boundaries, and a first 15-second Raven/Kael shot placeholder.

## Test the Python planning layer
```powershell
py -m unittest discover -s tests
```

## Render the included 720p demo
```powershell
python -m blender_edition.backend examples/local_demo.json --blender 'C:\Program Files\Blender Foundation\Blender 5.3\blender.exe'
```

See [Windows setup and scene configuration](docs/BLENDER.md) for asset loading and demo verification.

## Separation
Original repository: https://github.com/techguyt12/AnimeForge — unchanged.

Read [Migration](docs/MIGRATION.md) and [Architecture](docs/ARCHITECTURE.md). No legacy SVG renderer, web studio, demo WAV/MP4 files or sample cartoon cast were migrated.
