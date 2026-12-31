# Local Blender backend on Windows

Use Windows PowerShell from the Blender Edition repository. Install Python 3.10 or newer and Blender 4.5 LTS or 5.x. The Windows demo was run with Blender 5.3.1. The backend needs no Python dependencies, AI API or standalone FFmpeg binary.

```powershell
$blender = 'C:\Program Files\Blender Foundation\Blender 5.3\blender.exe'
& $blender --version
python -m unittest discover -s tests -v
python -m blender_edition.backend examples/local_demo.json --blender $blender
```

The demo renders at 1280 × 720 in Eevee. It animates the camera and a cube from frames 1 to 4 at 24 fps. The command prints the path to `report.json`. Pass `--output` to select another root. Each run gets its own directory under `renders/` by default, which Git ignores. It contains the saved scene, requested renders, Blender log and a JSON report. During a failed render, partial files can remain for diagnosis. Check the report status or CLI exit code before using the outputs.

To validate the rendered demo, use the directory containing the report.

```powershell
$env:ANIMEFORGE_DEMO_RUN = 'renders\shot-REPLACE_WITH_ACTUAL_DIRECTORY'
python -m unittest discover -s tests -v
```

## Scene JSON

Use [local_demo.json](../examples/local_demo.json) as the starting point. The scene is configured with inclusive integer `start` and `end` frames, integer `fps`, `width`, `height`, and one or more `render` modes. `still` renders the start frame. `frames` writes one PNG per frame. `video` writes a silent H.264 MP4.

- **Project**. Set `project` to a local `.blend` file to use its active scene. Omit it to begin from an empty scene.
- **Assets**. Use `collections` entries such as `{"file": "actors.blend", "name": "Raven"}` to append named collections, including rigs and environment objects. Paths are absolute or relative to the JSON file. Use unique Blender object names across the project and libraries and refer to the scene object names in `objects`.
- **Transforms and camera**. An object entry uses `name` and can set `transform` with three-number `location`, `rotation_euler` in radians, or `scale` vectors. Set the root `camera` to the active camera object name. Camera objects accept `lens` in millimeters. Lights accept `energy` and area lights accept `size`.
- **Timeline**. Add `keys` entries such as `{"frame": 4, "transform": {"location": [1, 0, 0]}}` to key transforms. Set `action` on the matching armature or object to bind an existing Blender Action. Use `actions` at the root to append named Actions independently, with the same file/name structure as collections. For multi-slot Actions, set `slot` to the Blender slot identifier.
- **Face**. A key on a mesh can include `"shapes": {"Smile": 0.5}` when the mesh contains that shape key. For a bone-based face rig, supply a compatible Blender Action. The backend does not retarget Actions or create facial rigs.
- **Procedural objects**. `create` supports `cube`, `camera`, and `AREA`, `POINT`, `SUN`, or `SPOT` lights.

Use local asset projects prepared for background rendering. Keep external textures available or pack them into the project, and use matching rigs and Action slots. The backend disables Blender auto-execution of embedded scripts.

The procedural demo exercises timeline and camera/object movement. Raven and Dr. Kael assets, synchronized dialogue and a 15-second character performance are separate milestones.
