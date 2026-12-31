# Raven character factory prototype

Raven v001 is based on the provisional SVG and the cast manifest's 189 cm design height. This is the first reviewable 3D asset in the factory. Its dark tactical outfit, red harness, black sunglasses, and two sheathed swords are part of the exported collection. The geometry and animation are authored locally and deterministic.

## Build on Windows

From the character factory worktree, using Blender 5.3.1:

```powershell
$blender = 'C:\Program Files\Blender Foundation\Blender 5.3\blender.exe'
& $blender -b --factory-startup --python-exit-code 2 --python character_factory/build_character.py -- assets/characters/beyond-the-lens/specifications/raven.v001.json renders/raven-v001
python character_factory/contact_sheet.py renders/raven-v001
```

The contact-sheet step requires Pillow. Choose a fresh output directory for each run. Add `--build-only` to generate and validate the Blender asset without rendering media.

## Use the asset

Open `raven.v001.blend`. The default action is Idle. In the Action Editor select `raven.v001 | Walk` or `raven.v001 | Signal` on **Raven Rig** to inspect the other actions. Walk is an in-place FK cycle. In another project, append the `raven.v001` collection and any additional Actions you want to use, then assign the desired Action to the rig. The collection is also marked as a Blender asset.

The **Face Controls** object has an independent `raven.v001 | Facial range` Action with neutral and four transform-driven mouth presets. Assign the action on the mouth object and step to the named timeline markers to inspect it. The presets are for visual review and do not contain phoneme timing. The mesh uses segmented, rigid bone weights with overlapping joints. Continuous skinning and IK are beyond this prototype.

Each build writes the versioned `.blend`, a machine-readable asset manifest and validation report, four Eevee cel-shaded 720p views, and three silent Workbench playback clips. The mesh signature allows comparison across builds. Output stays under the Git-ignored `renders/` root. Specs are versioned under `assets/characters/beyond-the-lens/specifications/`. The asset collection keeps the rig, clothing, and props together, while facial and body Actions remain individually reusable.

Future approved voice samples, profile files, and production assets should have distinct storage and versioned manifests. The existing local Kokoro installation is independent. Raven voice casting, approval, licensing review for monetized use, and voice-to-face timing come after character approval. This worktree adds no other characters or story animation.
