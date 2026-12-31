"""Apply a JSON scene using Blender's embedded Python."""
import json
import math
from pathlib import Path
import sys

import bpy


TRANSFORMS = {"location", "rotation_euler", "scale"}


def numeric(value):
    return type(value) in (float, int) and math.isfinite(value)


def set_transform(obj, values):
    for name, vector in values.items():
        if name not in TRANSFORMS or not isinstance(vector, list) or len(vector) != 3 or not all(map(numeric, vector)):
            raise ValueError(f"{obj.name}: invalid transform {name!r}")
        if name == "rotation_euler" and obj.rotation_mode in ("QUATERNION", "AXIS_ANGLE"):
            raise ValueError(f"{obj.name}: Euler transform requires an Euler rotation mode")
        setattr(obj, name, vector)


def get_object(scene, entry):
    name = entry["name"]
    kind = entry.get("create")
    if kind is None:
        obj = scene.objects.get(name)
        if obj is None:
            raise ValueError(f"Scene object not found: {name}")
        return obj
    if bpy.data.objects.get(name):
        raise ValueError(f"An object named {name!r} already exists")
    if kind == "cube":
        bpy.ops.mesh.primitive_cube_add()
        obj = bpy.context.object
        obj.name = name
        return obj
    if kind == "camera":
        data = bpy.data.cameras.new(name)
    elif kind in {"AREA", "POINT", "SUN", "SPOT"}:
        data = bpy.data.lights.new(name, kind)
    else:
        raise ValueError(f"Unsupported object type: {kind}")
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    return obj


def configure_object(scene, entry):
    obj = get_object(scene, entry)
    if "action" in entry:
        action = bpy.data.actions.get(entry["action"])
        if action is None:
            raise ValueError(f"{obj.name}: action {entry['action']!r} was not found")
        animation = obj.animation_data_create()
        animation.action = action
        if "slot" in entry:
            slot = next((slot for slot in action.slots if slot.identifier == entry["slot"]), None)
            if slot is None:
                raise ValueError(f"{obj.name}: action slot {entry['slot']!r} was not found")
            animation.action_slot = slot
        if len(action.slots) > 1 and "slot" not in entry:
            raise ValueError(f"{obj.name}: specify a slot for the multi-slot action")
    set_transform(obj, entry.get("transform", {}))
    for setting, kinds in {"lens": {"CAMERA"}, "energy": {"LIGHT"}, "size": {"LIGHT"}}.items():
        if setting in entry:
            value = entry[setting]
            if obj.type not in kinds or not hasattr(obj.data, setting) or not numeric(value) or value <= 0:
                raise ValueError(f"{obj.name}: invalid {setting}")
            setattr(obj.data, setting, value)
    for key in entry.get("keys", []):
        frame = key["frame"]
        if type(frame) is not int or not scene.frame_start <= frame <= scene.frame_end:
            raise ValueError(f"{obj.name}: keyframe {frame} is outside the timeline")
        values = key.get("transform", {})
        set_transform(obj, values)
        for name in values:
            if not obj.keyframe_insert(data_path=name, frame=frame):
                raise RuntimeError(f"{obj.name}: could not key {name}")
        for name, value in key.get("shapes", {}).items():
            shapes = getattr(obj.data, "shape_keys", None)
            shape = shapes.key_blocks.get(name) if shapes else None
            if shape is None or shape == shapes.reference_key:
                raise ValueError(f"{obj.name}: adjustable shape key {name!r} was not found")
            if not numeric(value) or not shape.slider_min <= value <= shape.slider_max:
                raise ValueError(f"{obj.name}: invalid value for shape key {name!r}")
            shape.value = value
            if not shape.keyframe_insert(data_path="value", frame=frame):
                raise RuntimeError(f"{obj.name}: could not key shape {name!r}")
    return obj


def run(job):
    config = json.loads(job.read_text(encoding="utf-8"))
    directory = job.parent
    scene = bpy.context.scene
    if not config.get("project"):
        bpy.ops.object.select_all(action="SELECT")
        bpy.ops.object.delete(use_global=False)
    for source in config.get("collections", []):
        with bpy.data.libraries.load(source["file"], link=False) as (available, loaded):
            if source["name"] not in available.collections:
                raise ValueError(f"Collection {source['name']!r} missing in {source['file']}")
            loaded.collections = [source["name"]]
        scene.collection.children.link(loaded.collections[0])
    for source in config.get("actions", []):
        if bpy.data.actions.get(source["name"]):
            raise ValueError(f"Action name already in use: {source['name']}")
        with bpy.data.libraries.load(source["file"], link=False) as (available, loaded):
            if source["name"] not in available.actions:
                raise ValueError(f"Action {source['name']!r} missing in {source['file']}")
            loaded.actions = [source["name"]]

    scene.frame_start, scene.frame_end = config["start"], config["end"]
    render = scene.render
    render.engine = "BLENDER_EEVEE" if bpy.app.version >= (5, 0) else "BLENDER_EEVEE_NEXT"
    render.resolution_x, render.resolution_y = config["width"], config["height"]
    render.resolution_percentage = 100
    render.fps, render.fps_base = config["fps"], 1
    render.use_border = False
    render.use_file_extension = True
    objects = [configure_object(scene, entry) for entry in config.get("objects", [])]
    if "camera" in config:
        scene.camera = scene.objects.get(config["camera"])
    if scene.camera is None or scene.camera.type != "CAMERA":
        raise ValueError("The scene needs a valid active camera")

    samples = {}
    for frame in dict.fromkeys((scene.frame_start, scene.frame_end)):
        scene.frame_set(frame)
        graph = bpy.context.evaluated_depsgraph_get()
        samples[str(frame)] = {
            obj.name: list(obj.evaluated_get(graph).matrix_world.translation)
            for obj in objects
        }
    scene.frame_set(scene.frame_start)
    bpy.ops.wm.save_as_mainfile(filepath=str(directory / "scene.blend"), copy=True)
    artifacts = ["scene.blend"]
    settings = render.image_settings
    if "still" in config["render"] or "frames" in config["render"]:
        if hasattr(settings, "media_type"):
            settings.media_type = "IMAGE"
        settings.file_format = "PNG"
    if "still" in config["render"]:
        render.filepath = str(directory / "still.png")
        bpy.ops.render.render(write_still=True)
        artifacts.append("still.png")
    if "frames" in config["render"]:
        render.filepath = str(directory / "frame_")
        frames = [Path(render.frame_path(frame=frame)).name
                  for frame in range(scene.frame_start, scene.frame_end + 1)]
        bpy.ops.render.render(animation=True)
        artifacts.extend(frames)
    if "video" in config["render"]:
        scene.frame_set(scene.frame_start)
        if hasattr(settings, "media_type"):
            settings.media_type = "VIDEO"
        settings.file_format = "FFMPEG"
        render.ffmpeg.format = "MPEG4"
        render.ffmpeg.codec = "H264"
        render.ffmpeg.audio_codec = "NONE"
        render.filepath = str(directory / "video_")
        bpy.ops.render.render(animation=True)
        videos = list(directory.glob("video_*.mp4"))
        if len(videos) != 1:
            raise RuntimeError(f"Expected one MP4, got {len(videos)}")
        videos[0].rename(directory / "shot.mp4")
        artifacts.append("shot.mp4")
    summary = {
        "blender": bpy.app.version_string, "engine": render.engine,
        "start": scene.frame_start, "end": scene.frame_end, "fps": render.fps,
        "width": render.resolution_x, "height": render.resolution_y,
        "samples": samples, "artifacts": artifacts,
    }
    (directory / "blender-result.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")


if __name__ == "__main__":
    run(Path(sys.argv[sys.argv.index("--") + 1]))
