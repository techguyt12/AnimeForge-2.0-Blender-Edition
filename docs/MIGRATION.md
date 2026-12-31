# Migration from original AnimeForge

## Isolation
- Source repository: https://github.com/techguyt12/AnimeForge (untouched).
- Destination repository: this project; **no git subtree, remote merge, shared output directory, or source renderer dependency**.
- Branch: feature/initial-blender-migration.

## Ported, with original MIT license retained
- `stickmotion/story_room/{__init__,package,release}.py`: ending-first story contract and review.
- `stickmotion/story_critic.py`: offline evidence-based continuity checks.
- `stickmotion/performance.py`: reusable speech shape and performance constants, not old rendering.
- `stickmotion/physics.py`: lightweight numeric helpers required by performance.
- A minimal `stickmotion/__init__.py` namespace for compatibility.

These files are **compatibility code**, not a finished Blender backend. They still use older narrative schemas and may require changes to support full-length shots and Blender actor IDs.

## Deliberately NOT ported
- SVG/stick-character renderer, HTML studio, puppet, existing animation/rig code, scene encoder.
- Old Odd Spark character cast, WAV demos, web assets, generated videos, .blend or model files.
- Legacy full story/voice managers that import the old renderer.
- Original GitHub actions and tests that assume old render output.

## Next migration steps
1. Run `python -m unittest discover -s tests` in the new repo.
2. Install Blender on the Windows machine and verify the executable location.
3. Build Blender exporter/importer contract, create **one rigged character**, and render a still.
4. Add movement / facial animation and lip sync from approved audio files.
5. Create independent character asset manifests and QA checks for continuity.
6. Render a 15-second Raven–Kael interaction, visually review, then produce 2-minute Chapter One.

## Project safety
Never overwrite the old AnimeForge source. Store render output under a **distinct directory** per repository. Review imported dependencies and licenses before future reuse.
