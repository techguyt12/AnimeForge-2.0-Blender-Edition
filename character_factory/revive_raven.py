"""Revise the saved Raven v001 rig in place in memory, then save as v002."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
import time

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_character import MeshBuilder, aim, materials


EXPRESSIONS = {
    "neutral": (1, 1, 0, 0, 0),
    "suspicious": (.78, .75, .17, .025, -.42),
    "protective": (1.18, 1.5, -.03, -.012, .30),
    "angry": (1.25, 2.4, .04, -.021, .57),
    "sad": (.78, 1.25, .18, .018, -.38),
    "smirk": (1.18, 1.1, -.27, .023, -.10),
}


def key(object_, prop, value, frame):
    setattr(object_, prop, value)
    object_.keyframe_insert(data_path=prop, frame=frame)


def expression(face, name, frame=None):
    width, opening, angle, lift, tilt = EXPRESSIONS[name]
    mouth, jaw, left, right = face
    values = [
        (mouth, "scale", (width, 1, opening)),
        (mouth, "rotation_euler", (0, angle, 0)),
        (jaw, "scale", (1, 1, 1 + (opening - 1)*.052)),
        (jaw, "location", (0, -.041, 1.576 - (opening-1)*.009)),
        (left, "location", (-.055, -.113, 1.734 + lift)),
        (right, "location", (.055, -.113, 1.734 + lift*.38)),
        (left, "rotation_euler", (0, tilt, 0)),
        (right, "rotation_euler", (0, -tilt*.85, 0)),
    ]
    for obj, prop, value in values:
        if frame is None:
            setattr(obj, prop, value)
        else:
            key(obj, prop, value, frame)


def render_still(scene, folder, name):
    scene.render.filepath = str(folder / f"{name}.png")
    bpy.ops.render.render(write_still=True)
    return f"{name}.png"


def render_video(scene, folder, name, frames):
    scene.frame_start, scene.frame_end = 1, frames
    scene.render.image_settings.media_type = "VIDEO"
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.audio_codec = "NONE"
    scene.render.filepath = str(folder / f"{name}-")
    then = time.perf_counter()
    bpy.ops.render.render(animation=True)
    elapsed = time.perf_counter() - then
    path = folder / f"{name}-0001-{frames:04}.mp4"
    clip = bpy.data.movieclips.load(str(path))
    assert (tuple(clip.size), clip.fps, clip.frame_duration) == ((1280, 720), 24, frames)
    return {"file":path.name,"frames":frames,"seconds":round(elapsed,2),
            "render_seconds_per_frame":round(elapsed/frames,3)}


def reset(rig):
    rig.animation_data.action = None
    for bone in rig.pose.bones:
        bone.rotation_mode = "XYZ"
        bone.rotation_euler = (0, 0, 0)
        bone.location = (0, 0, 0)


def camera(scene, name, point, focus, width):
    data = bpy.data.cameras.new(name)
    data.type, data.ortho_scale = "ORTHO", width
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    obj.location = point
    aim(obj, focus)
    return obj


def setup_look(scene):
    scene.eevee.taa_render_samples = 12
    for name, energy, color in (
        ("Key", 570, (1, .88, .77)), ("Fill", 230, (.73,.86,1)), ("Rim", 525, (.67,.83,1)),
    ):
        light = bpy.data.lights[name]
        light.energy, light.color = energy, color
    scene.world.use_nodes = True
    scene.world.node_tree.nodes.get("Background").inputs[0].default_value = (.075,.101,.145,1)


def revive(asset, rig):
    palette = materials({
        "skin":"#A36649", "hair":"#161725", "suit":"#272C3B", "armor":"#424958",
        "trim":"#955354", "gold":"#D5A451", "lens":"#0D1720", "lens_glint":"#45576C",
        "ink":"#14151D", "scar":"#714638",
    })
    # Assign material slots by their stable v001 roles before adding geometry.
    for obj in asset.objects:
        if obj.type == "MESH":
            for slot in obj.material_slots:
                name = slot.material.name.split(".",1)[0]
                if name in palette:
                    slot.material = palette[name]
            outline = obj.modifiers.get("Ink silhouette")
            if outline:
                outline.thickness = .0032
    build = MeshBuilder(rig, asset, palette, 1.0)
    oval, loft = build.oval, build.loft
    # Tailor the existing torso and face instead of swapping their meshes.
    for vertex in asset.objects["Tactical jacket"].data.vertices:
        x, y, z = vertex.co
        taper = .85 + .15 * min(1, max(0, (z-1.10)/.30))
        vertex.co = (x*taper, y*1.09, z)
    for name, scale in {
        "Face": (1.02,1.05,.965), "Jaw": (.94,1.08,.94), "Nose": (.96,1.05,.90),
        "Hair cap": (1.01,1.05,.98), "Collar": (1.12,1.10,1.6),
    }.items():
        asset.objects[name].scale = scale
    for sign, side in ((1,"L"),(-1,"R")):
        def p(x,y,z):
            return (sign*x,y,z)
        asset.objects[f"Shoulder panel {side}"].scale = (1.05,1.03,.78)
        asset.objects[f"Chest harness {side}"].data.materials[0] = palette["armor"]
        asset.objects[f"Glasses frame {side}"].scale = (1.05,1,.82)
        asset.objects[f"Black lens {side}"].scale = (1.04,1,.78)
        asset.objects[f"Lens reflection {side}"].scale = (.86,1,.76)
        asset.objects[f"Lens reflection {side}"].location.z -= .005
        for name in (f"Black lens {side}",f"Glasses frame {side}"):
            asset.objects[name].rotation_euler.y *= .58
        loft(f"Jacket hem {side}", p(.105,0,1.085), p(.120,.026,.893),
             [(0,.094,.094),(.62,.097,.100),(1,.086,.095)], f"thigh.{side}", "suit", 12)
        loft(f"Shoulder strap {side}", p(.199,-.078,1.44), p(.158,-.142,1.158),
             [(0,.026,.012),(1,.021,.010)], "spine", "armor", 8)
        oval(f"Upper sleeve band {side}", p(.296,-.004,1.288), (.073,.078,.022),
             f"upper_arm.{side}", "gold", sign*.27)
        oval(f"Glove knuckle {side}", p(.4,-.057,.843), (.035,.016,.036), f"hand.{side}", "armor")
    oval("High collar facing", (0,-.066,1.463), (.101,.038,.071), "spine", "suit")
    oval("Gold ear stud", (-.137,-.024,1.634), (.016,.011,.022), "head", "gold")
    oval("Chin beard", (0,-.092,1.539), (.040,.026,.032), "head", "hair")
    for i in range(5):
        oval(f"Rear swept lock {i+1}",(-.066+i*.028,.081,1.778-i*.009),
             (.028,.062,.034),"head","hair",-.72)
    brow_l = oval("Brow L",(-.055,-.113,1.734),(.040,.018,.009),"head","hair", outline=False)
    brow_r = oval("Brow R",(.055,-.113,1.734),(.040,.018,.009),"head","hair", outline=False)
    eyes, lids = [], []
    for x in (-.055,.055):
        eyes.append(oval("Concealed gaze",(x,-.115,1.686),(.012,.008,.013),"head","ink",outline=False))
        lids.append(oval("Concealed lid",(x,-.125,1.687),(.024,.004,.012),"head","skin",outline=False))
        lids[-1].scale.z = .04
    return (asset.objects["Face Controls"],asset.objects["Jaw"],brow_l,brow_r), eyes, lids


def verify_pose_changes(scene, rig, face):
    report = {}
    scene.frame_set(1)
    def vertex_positions(obj):
        graph = bpy.context.evaluated_depsgraph_get()
        visual = obj.evaluated_get(graph)
        mesh = visual.to_mesh()
        try:
            return [visual.matrix_world @ v.co for v in mesh.vertices]
        finally:
            visual.to_mesh_clear()
    expression(face,"neutral")
    bpy.context.view_layer.update()
    base = [vertex_positions(obj) for obj in face]
    for name in EXPRESSIONS:
        expression(face,name)
        bpy.context.view_layer.update()
        movement = max((a-b).length for obj,start in zip(face,base)
                       for a,b in zip(start,vertex_positions(obj)))
        assert name == "neutral" or movement > .005, name
        report[name] = round(movement,4)
    expression(face,"neutral")
    assert len(rig.pose.bones) == 17
    return report


def acting(rig, face, eyes, lids, scene, shot):
    # Deliberately paced silent acting beat: settle, listen, step/guard, then release.
    for frame, z, shift, head, arm, elbow, thigh, face_name in (
        (1,-.10,-.09,-.09,-.10,-.14,0,"neutral"),
        (25,-.06,-.09,.07,-.11,-.14,.01,"neutral"),
        (47,.14,-.04,.34,-.14,-.28,.09,"suspicious"),
        (70,.31,.13,.14,-.42,-.99,.32,"protective"),
        (92,.23,.18,-.13,-.61,-1.08,-.10,"angry"),
        (117,.08,.14,.03,-.20,-.44,-.03,"smirk"),
        (144,-.08,.14,-.04,-.12,-.19,0,"neutral"),
    ):
        key(rig,"rotation_euler",(0,0,z),frame)
        key(rig,"location",(shift,0,0),frame)
        values = {
            "head":(-.035,head,.035), "neck":(.02,.33*head,0),
            "spine":(-.11*arm,-.14*head,.11*shift),
            "upper_arm.R":(arm,.13,.21), "forearm.R":(elbow,0,0),
            "hand.R":(.11*elbow,0,.10), "upper_arm.L":(-.18*arm,-.07,-.14),
            "forearm.L":(-.22,0,0), "thigh.L":(thigh,0,0),
            "shin.L":(abs(thigh)*.68,0,0), "foot.L":(-.34*thigh,0,0),
            "thigh.R":(-.36*thigh,0,0), "shin.R":(.25*abs(thigh),0,0),
        }
        for bone, angles in values.items():
            key(rig.pose.bones[bone],"rotation_euler",angles,frame)
        key(rig.pose.bones["pelvis"],"location",(0,0,.023*math.sin(frame*.14)),frame)
        expression(face,face_name,frame)
        for eye,x in zip(eyes,(-.055,.055)):
            key(eye,"location",(x+head*.025,-.115,1.686),frame)
    for lid in lids:
        for blink in (30,82,124):
            for frame, value in ((blink-2,.04),(blink,1),(blink+2,.04)):
                key(lid,"scale",(1,1,value),frame)
    for frame, position in ((1,(2.3,-5,1.4)),(72,(1.6,-5.2,1.43)),(144,(2.1,-5,1.48))):
        shot.location = position
        aim(shot,(.05,0,1.03))
        shot.keyframe_insert(data_path="location",frame=frame)
        shot.keyframe_insert(data_path="rotation_euler",frame=frame)
    rig.animation_data.action.name = "raven.v002 | Acting test"
    rig.animation_data.action.use_fake_user = True
    scene.frame_set(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    source = Path(bpy.data.filepath)
    assert source.name == "raven.v001.blend" and args.reference.is_file()
    directory = args.output.resolve()
    directory.mkdir(parents=True)
    scene = bpy.context.scene
    assert (scene.render.resolution_x,scene.render.resolution_y,scene.render.fps)==(1280,720,24)
    asset=bpy.data.collections["raven.v001"]
    rig=bpy.data.objects["Raven Rig"]
    reset(rig)
    close = camera(scene,"Face review",(0,-4,1.70),(0,0,1.676),.69)
    scene.camera=close
    render_still(scene,directory,"v001-face")
    asset.name="raven.v002"
    asset["version"]=2
    asset["status"]="review_required"
    face, eyes, lids = revive(asset,rig)
    setup_look(scene)
    facial = verify_pose_changes(scene,rig,face)
    views={}
    for name in ("front","side","back","three-quarter"):
        scene.camera = bpy.data.objects[name]
        views[name]=render_still(scene,directory,name)
    scene.camera=close
    for name in EXPRESSIONS:
        expression(face,name)
        views[name]=render_still(scene,directory,f"face-{name}")
    expression(face,"neutral")
    scene.eevee.taa_render_samples=4
    shot=camera(scene,"Acting review",(2.3,-5,1.4),(.05,0,1.03),3.65)
    scene.camera=shot
    acting(rig,face,eyes,lids,scene,shot)
    scene.frame_end=144
    for action in bpy.data.actions:
        action.use_fake_user=True
    missing = [image.filepath for image in bpy.data.images if image.source=="FILE" and
               not image.packed_file and not Path(bpy.path.abspath(image.filepath)).is_file()]
    assert not missing, missing
    for obj in asset.objects:
        if obj.type=="MESH":
            bind=obj.modifiers.get("Skeletal deformation")
            assert (bind and bind.object==rig) or (obj.parent==rig and obj.parent_type=="BONE"), obj.name
    scene.render.image_settings.file_format="PNG"
    path=directory/"raven.v002.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(path))
    test=render_video(scene,directory,"acting",144)
    # Reopen the exact delivered rig for a neutral orbit, without changing the saved test.
    bpy.ops.wm.open_mainfile(filepath=str(path))
    scene=bpy.context.scene
    rig=bpy.data.objects["Raven Rig"]
    rig.animation_data.action=None
    rig.location=(0,0,0)
    rig.rotation_euler=(0,0,0)
    reset(rig)
    asset=bpy.data.collections["raven.v002"]
    for obj in asset.objects:
        if obj != rig:
            obj.animation_data_clear()
    expression(tuple(bpy.data.objects[n] for n in ("Face Controls","Jaw","Brow L","Brow R")),"neutral")
    orbit=camera(scene,"Turntable",(0,-6,1.35),(0,0,.99),3.72)
    scene.camera=orbit
    for i in range(9):
        t=math.tau*i/8
        orbit.location=(6*math.sin(t),-6*math.cos(t),1.35)
        aim(orbit,(0,0,.99))
        if i:
            orbit.rotation_euler.make_compatible(previous)
        previous=orbit.rotation_euler.copy()
        for prop in ("location","rotation_euler"):
            orbit.keyframe_insert(data_path=prop,frame=1+6*i)
    turn=render_video(scene,directory,"turntable",48)
    for file in views.values():
        assert tuple(bpy.data.images.load(str(directory/file)).size)==(1280,720)
    report={
        "character_id":"raven","version":2,"source_model_path":str(source),
        "candidate_model_path":str(path),"status":"review_required",
        "approved_design_reference":str(args.reference.resolve()),
        "reference_sha256":hashlib.sha256(args.reference.read_bytes()).hexdigest(),
        "blender_version":bpy.app.version_string,"renderer":scene.render.engine,
        "views":views,"acting_test":test,"turntable":turn,
        "validation":{"rig_present":True,"attachment_checks_pass":True,
                      "expression_motion_m":facial,"expressions_rendered":len(EXPRESSIONS),
                      "turntable_render_pass":True,"acting_test_pass":True,"visual_approval":False},
        "review_gaps":["FK segments need human clearance review at shoulders and hips",
                       "Opaque signature lenses conceal eye direction and blinks",
                       "No continuous skin deformation or production IK"],
    }
    (directory/"character-revival-report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")


if __name__=="__main__":
    main()
