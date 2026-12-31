"""Executed by Blender's Python after --background scene.blend --python render_shot.py -- <args>.

Example (from project root):
blender --background assets/models/test_scene.blend --python blender_edition/blender_scripts/render_shot.py -- --start 1 --end 12 --output //renders/test/frame_
"""
import argparse
import sys


def main():
    # bpy exists only in Blender's embedded Python.
    import bpy
    arguments = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", type=int, required=True)
    parser.add_argument("--end", type=int, required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args(arguments)
    if args.start < 0 or args.end < args.start:
        raise ValueError("Invalid inclusive frame range")
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE_NEXT" if hasattr(bpy.app, "version") and bpy.app.version >= (4, 2, 0) else "BLENDER_EEVEE"
    scene.frame_start = args.start
    scene.frame_end = args.end
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = args.output
    bpy.ops.render.render(animation=True)


if __name__ == "__main__":
    main()
