# Blender Edition — planned architecture

```text
Story writer / storyboard JSON
      |
      v
Story contract + continuity checks  <-- selectively imported from AnimeForge
      |
      v
Production manifest (scenes, shots, asset IDs, timing, audio cues)
      |
      v
Blender scene adapter -> persistent rigs, actions, material presets, camera
      |
      v
Eevee renders -> encoded video -> post-render QA -> human approval
```

## Hard boundaries
- `stickmotion/`: selected compatibility modules. Do not import `stickmotion.render`, `puppet`, `cinema`, or UI.
- `blender_edition/`: new engine-independent scene manifest and Blender scripts.
- `blender_edition/blender_scripts/`: entrypoints executed **inside Blender's bundled Python**, where `bpy` exists.
- `assets/`: only approved, portable metadata in Git; large models and renders are local or in a separate artifact store.
- `tests/`: Python unit tests that do not require Blender or network.

## Versioned scene schema
The first manifest is intentionally minimal: fps, frame range, output settings, shot ID, Blender asset paths, camera and render resolution. Asset availability and render success are separate checks. No arbitrary Python statements from external story data.

## Design targets
Windows 11, Intel i7-13650HX, 16 GB RAM, NVIDIA RTX 3050 Laptop 6 GB; start at 720p with Eevee, then benchmark 1080p. No paid API runtime requirement.

## Not yet implemented
Model creation, rig retargeting, voices, automatic animation choreography, reliable scene-to-script translation, timeline render assembly, GPU benchmarking and frame-level QA.
