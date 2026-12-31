"""Build the Raven prototype using Blender's Python. See docs/CHARACTER_FACTORY.md."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Matrix, Vector


def rgb(hex_color):
    raw = [int(hex_color[i:i+2], 16) / 255 for i in (1, 3, 5)]
    return [x / 12.92 if x < .04045 else ((x+.055)/1.055)**2.4 for x in raw]


def materials(palette):
    result = {}
    for name, color in palette.items():
        value = rgb(color)
        mat = bpy.data.materials.new(name)
        mat.diffuse_color = (*value, 1)
        mat.use_nodes = True
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        nodes.clear()
        output = nodes.new("ShaderNodeOutputMaterial")
        emission = nodes.new("ShaderNodeEmission")
        links.new(emission.outputs[0], output.inputs[0])
        if name == "ink":
            emission.inputs[0].default_value = (*value, 1)
            mat.use_backface_culling = True
        else:
            diffuse = nodes.new("ShaderNodeBsdfDiffuse")
            diffuse.inputs[0].default_value = (1, 1, 1, 1)
            lit = nodes.new("ShaderNodeShaderToRGB")
            ramp = nodes.new("ShaderNodeValToRGB")
            ramp.color_ramp.interpolation = "CONSTANT"
            ramp.color_ramp.elements[1].position = .53
            ramp.color_ramp.elements.new(.26)
            for index, factor in enumerate((.43,.75,1.12)):
                ramp.color_ramp.elements[index].color = (*(min(1, c*factor) for c in value), 1)
            for element in ramp.color_ramp.elements:
                assert max(element.color[:3]) <= max(value)*1.12 + .00001
            links.new(diffuse.outputs[0], lit.inputs[0])
            links.new(lit.outputs[0], ramp.inputs[0])
            links.new(ramp.outputs[0], emission.inputs[0])
        result[name] = mat
    return result


def make_rig(asset, scale):
    data = bpy.data.armatures.new("Raven Skeleton")
    rig = bpy.data.objects.new("Raven Rig", data)
    asset.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    rig.show_in_front = True
    bpy.ops.object.mode_set(mode="EDIT")

    def add(name, head, tail, parent=None):
        bone = data.edit_bones.new(name)
        bone.head = Vector(head) * scale
        bone.tail = Vector(tail) * scale
        if parent:
            bone.parent = data.edit_bones[parent]
        return bone

    add("root", (0, 0, .05), (0, 0, .26)).use_deform = False
    add("pelvis", (0, 0, .93), (0, 0, 1.04), "root")
    add("spine", (0, 0, 1.04), (0, 0, 1.37), "pelvis")
    add("neck", (0, 0, 1.37), (0, 0, 1.62), "spine")
    add("head", (0, 0, 1.62), (0, 0, 1.846), "neck")
    for sign, side in ((1, "L"), (-1, "R")):
        shoulder = (sign*.241, 0, 1.422)
        elbow = (sign*.344, 0, 1.127)
        wrist = (sign*.391, -.016, .881)
        hip, knee, ankle = (sign*.117, 0, .956), (sign*.132, -.024, .51), (sign*.141, .012, .125)
        add(f"upper_arm.{side}", shoulder, elbow, "spine")
        add(f"forearm.{side}", elbow, wrist, f"upper_arm.{side}")
        add(f"hand.{side}", wrist, (sign*.413, -.025, .79), f"forearm.{side}")
        add(f"thigh.{side}", hip, knee, "pelvis")
        add(f"shin.{side}", knee, ankle, f"thigh.{side}")
        add(f"foot.{side}", ankle, (ankle[0], -.172, .075), f"shin.{side}")
    bpy.ops.object.mode_set(mode="OBJECT")
    return rig


class MeshBuilder:
    def __init__(self, rig, asset, palette, scale):
        self.rig, self.asset, self.palette, self.scale = rig, asset, palette, scale

    def bind(self, obj, name, bone, color, outline):
        obj.name = name
        for collection in list(obj.users_collection):
            collection.objects.unlink(obj)
        self.asset.objects.link(obj)
        obj.parent = self.rig
        obj.data.materials.append(self.palette[color])
        for face in obj.data.polygons:
            face.use_smooth = True
        group = obj.vertex_groups.new(name=bone)
        group.add(list(range(len(obj.data.vertices))), 1, "REPLACE")
        modifier = obj.modifiers.new("Skeletal deformation", "ARMATURE")
        modifier.object = self.rig
        if outline:
            obj.data.materials.append(self.palette["ink"])
            shell = obj.modifiers.new("Ink silhouette", "SOLIDIFY")
            shell.thickness = .0022 * self.scale
            shell.offset = 1
            shell.use_flip_normals = True
            shell.use_rim = False
            shell.material_offset = 1
        return obj

    def oval(self, name, at, size, bone, color, angle=0, outline=True):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16,
                                             location=Vector(at)*self.scale)
        obj = bpy.context.object
        obj.scale = Vector(size)*self.scale
        obj.rotation_euler.y = angle
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        return self.bind(obj, name, bone, color, outline)

    def loft(self, name, start, end, rings, bone, color, sides=12):
        start, end = Vector(start), Vector(end)
        rotation = (end-start).to_track_quat("Z", "Y")
        points = []
        for t, width, depth in rings:
            for i in range(sides):
                angle = math.tau*i/sides
                delta = rotation @ Vector((width*math.cos(angle), depth*math.sin(angle), 0))
                points.append((start.lerp(end, t)+delta)*self.scale)
        faces = [tuple(reversed(range(sides)))]
        for row in range(len(rings)-1):
            for i in range(sides):
                a, b = row*sides+i, row*sides+(i+1)%sides
                faces.append((a, b, b+sides, a+sides))
        faces.append(tuple(range(len(points)-sides, len(points))))
        data = bpy.data.meshes.new(name)
        data.from_pydata(points, [], faces)
        data.update()
        obj = bpy.data.objects.new(name, data)
        self.asset.objects.link(obj)
        return self.bind(obj, name, bone, color, True)


def build_geometry(build):
    oval, loft = build.oval, build.loft
    oval("Tactical trousers waist", (0, 0, .978), (.205,.114,.113), "pelvis", "suit")
    loft("Tactical jacket", (0, 0, .99), (0, 0, 1.487),
         [(0,.176,.106),(.18,.175,.117),(.55,.212,.137),(.82,.243,.117),(1,.123,.089)],
         "spine", "suit", 20)
    oval("Buckle", (0, -.120, 1.016), (.068,.024,.021), "pelvis", "gold")
    oval("Neck", (0, .003, 1.499), (.087,.081,.101), "neck", "skin")
    oval("Collar", (0, .002, 1.453), (.110,.101,.042), "spine", "armor")
    oval("Face", (0, -.005, 1.658), (.119,.100,.165), "head", "skin")
    oval("Jaw", (0, -.041, 1.576), (.092,.074,.075), "head", "skin")
    oval("Nose", (0, -.112, 1.633), (.023,.035,.041), "head", "skin")
    oval("Hair cap", (0, .021, 1.752), (.120,.099,.075), "head", "hair")
    for index in range(7):
        oval(f"Swept lock {index+1}", (-.102 + index*.027, -.022+index*.009, 1.780+index*.004),
             (.039,.073,.047), "head", "hair", -.42)
    for sign, side in ((1, "L"), (-1, "R")):
        def x(value):
            return value*sign
        def p(a, y, z):
            return (x(a), y, z)
        oval(f"Ear {side}", p(.119, .001, 1.657), (.027,.027,.045), "head", "skin")
        oval(f"Glasses frame {side}", p(.055,-.101,1.688), (.066,.037,.034), "head", "ink", x(.10), False)
        oval(f"Black lens {side}", p(.055,-.130,1.687), (.055,.014,.025), "head", "lens", x(.10), False)
        oval(f"Lens reflection {side}", p(.058,-.141,1.696), (.041,.003,.003), "head", "lens_glint", x(.10), False)
        oval(f"Glasses temple {side}", p(.110,-.044,1.692), (.011,.062,.007), "head", "ink", outline=False)
        loft(f"Chest harness {side}", p(.048,-.124,1.132), p(.185,-.095,1.435),
             [(0,.020,.009),(1,.024,.012)], "spine", "trim", 8)
        loft(f"Upper sleeve {side}", p(.221,0,1.446), p(.344,0,1.12),
             [(0,.066,.073),(.19,.090,.083),(.65,.072,.068),(1,.057,.051)], f"upper_arm.{side}", "suit")
        oval(f"Shoulder panel {side}", p(.268,0,1.382), (.089,.086,.095), f"upper_arm.{side}", "armor", x(.36))
        oval(f"Elbow joint {side}", p(.344,0,1.127), (.058,.055,.064), f"upper_arm.{side}", "suit")
        loft(f"Forearm gauntlet {side}", p(.344,0,1.137), p(.391,-.016,.875),
             [(0,.054,.054),(.25,.062,.064),(.82,.045,.050),(1,.046,.044)], f"forearm.{side}", "armor")
        oval(f"Red cuff {side}", p(.389,-.014,.896), (.051,.051,.026), f"forearm.{side}", "trim")
        oval(f"Glove {side}", p(.399,-.025,.84), (.044,.035,.067), f"hand.{side}", "suit", x(-.22))
        oval(f"Thumb {side}", p(.374,-.053,.845), (.021,.022,.036), f"hand.{side}", "suit", x(-.38))
        loft(f"Trouser leg {side}", p(.116,0,1.023), p(.132,-.024,.50),
             [(0,.095,.101),(.20,.108,.107),(.75,.079,.083),(1,.069,.071)], f"thigh.{side}", "suit")
        oval(f"Knee protection {side}", p(.132,-.050,.514), (.071,.067,.078), f"shin.{side}", "armor")
        loft(f"Boot shaft {side}", p(.132,-.024,.52), p(.141,.012,.117),
             [(0,.069,.066),(.28,.076,.076),(.81,.057,.058),(1,.061,.064)], f"shin.{side}", "suit")
        oval(f"Boot upper {side}", p(.141,-.063,.093), (.078,.149,.078), f"foot.{side}", "suit")
        oval(f"Boot sole {side}", p(.141,-.068,.031), (.081,.151,.031), f"foot.{side}", "trim")
        loft(f"Sheathed sword {side}", p(-.286,.151,.82), p(.224,.159,1.682),
             [(0,.013,.016),(.06,.025,.022),(.96,.029,.022),(1,.020,.02)], "spine", "ink", 8)
        loft(f"Sword handle {side}", p(.218,.159,1.671), p(.329,.161,1.86),
             [(0,.023,.018),(.24,.020,.017),(.87,.020,.017),(1,.024,.020)], "spine", "armor", 8)
        oval(f"Sword guard {side}", p(.223,.159,1.675), (.056,.023,.014), "spine", "gold", x(-.48))
        for index in range(3):
            t = (index+1)/5
            oval(f"Sword grip wrap {side} {index}", p(.22+.107*t,.159,1.68+.176*t),
                 (.022,.021,.012), "spine", "ink", x(-.48), False)
    oval("Glasses bridge", (0,-.123,1.695), (.023,.013,.009), "head", "ink", outline=False)
    oval("Scar below lens", (-.068,-.091,1.632), (.006,.013,.018), "head", "scar", -.37, False)
    mouth = oval("Face Controls", (0,-.109,1.575), (.047,.016,.006), "head", "ink", outline=False)
    bpy.context.view_layer.update()
    matrix = mouth.matrix_world.copy()
    mouth.modifiers.remove(mouth.modifiers[0])
    mouth.parent_type = "BONE"
    mouth.parent_bone = "head"
    mouth.matrix_parent_inverse = (build.rig.matrix_world @ build.rig.pose.bones["head"].matrix @
                                  Matrix.Translation((0, build.rig.data.bones["head"].length, 0))).inverted()
    mouth.matrix_world = matrix
    return mouth


def create_actions(rig, identity):
    animation = rig.animation_data_create()
    clips = {}
    for name, duration in (("Idle", 48), ("Walk", 32), ("Signal", 40)):
        action = bpy.data.actions.new(f"{identity} | {name}")
        action.use_fake_user = True
        animation.action = action
        for bone in rig.pose.bones:
            bone.rotation_mode = "XYZ"
            bone.rotation_euler = (0,0,0)
            bone.location = (0,0,0)
        for frame, phase in zip(range(1, duration+2, duration//4), range(5)):
            cycle = math.sin(phase*math.pi/2)
            lifted = math.sin(phase*math.pi/4)
            pelvis = rig.pose.bones["pelvis"]
            pelvis.location.z = (.012 if name=="Idle" else .020) * abs(cycle)
            pelvis.keyframe_insert(data_path="location", frame=frame)
            spine = rig.pose.bones["spine"]
            spine.rotation_euler.x = (.035 if name=="Idle" else .063)*cycle
            spine.keyframe_insert(data_path="rotation_euler", frame=frame)
            for direction, side in ((1,"L"),(-1,"R")):
                for joint in ("thigh", "shin", "foot", "upper_arm", "forearm"):
                    bone = rig.pose.bones[f"{joint}.{side}"]
                    x = 0
                    if name == "Walk":
                        x = direction*cycle*{"thigh":.37,"shin":.22,"foot":.09,"upper_arm":-.29,"forearm":-.17}[joint]
                        if joint == "shin":
                            x += abs(cycle)*.26
                    if name == "Signal" and side == "R":
                        x = lifted * {"upper_arm":-.49,"forearm":-1.05}.get(joint, 0)
                    bone.rotation_euler = (x, 0, 0)
                    bone.keyframe_insert(data_path="rotation_euler", frame=frame)
        clips[name] = (action, animation.action_slot, duration)
        animation.action = None
    return clips


def apply_action(rig, clip):
    action, slot, _ = clip
    rig.animation_data.action = action
    rig.animation_data.action_slot = slot


def aim(obj, point):
    obj.rotation_euler = (Vector(point)-obj.location).to_track_quat("-Z", "Y").to_euler()


def setup_studio(scene):
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x, scene.render.resolution_y = 1280, 720
    scene.render.resolution_percentage = 100
    scene.render.fps = 24
    scene.view_settings.view_transform = "Standard"
    scene.world.color = (.13,.16,.21)
    scene.eevee.taa_render_samples = 12
    for name, position, power, size in (
        ("Key", (-3,-4,5), 490, 3.0),
        ("Fill", (3,-2,2.8), 155, 3.0),
        ("Rim", (0,3,3.8), 320, 2.2),
    ):
        data = bpy.data.lights.new(name, "AREA")
        data.energy, data.shape, data.size = power, "DISK", size
        light = bpy.data.objects.new(name, data)
        scene.collection.objects.link(light)
        light.location = position
        aim(light, (0,0,1))
    bpy.ops.mesh.primitive_plane_add(size=200)
    plane = bpy.context.object
    plane.name = "Neutral studio backdrop"
    plane.location.z = -.007
    material = bpy.data.materials.new("Studio slate")
    material.diffuse_color = (.095,.13,.19,1)
    material.use_nodes = True
    shader = material.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = material.diffuse_color
    shader.inputs["Roughness"].default_value = .9
    plane.data.materials.append(material)
    cameras = {}
    for name, position in {
        "front": (0,-6,1.01), "side": (6,0,1.01), "back": (0,6,1.01),
        "three-quarter": (3,-5,1.26),
    }.items():
        data = bpy.data.cameras.new(name)
        data.type, data.ortho_scale = "ORTHO", 3.85
        camera = bpy.data.objects.new(name, data)
        scene.collection.objects.link(camera)
        camera.location = position
        aim(camera, (0,0,.96))
        cameras[name] = camera
    return cameras


def validate(scene, rig, mouth, clips, asset, cameras, height):
    animated = rig.animation_data
    objects = sorted((obj for obj in asset.objects if obj.type=="MESH"), key=lambda obj: obj.name)
    def signature():
        content = [(obj.name, [mat.name for mat in obj.data.materials],
                    [tuple(v.co) for v in obj.data.vertices]) for obj in objects]
        return hashlib.sha256(json.dumps(content).encode()).hexdigest()
    before = signature()
    assert len(rig.data.bones) == 17
    assert all(obj.modifiers[0].object == rig for obj in objects if obj != mouth)
    assert mouth.parent == rig and mouth.parent_bone == "head"
    def world_vertices(obj):
        graph = bpy.context.evaluated_depsgraph_get()
        evaluation = obj.evaluated_get(graph)
        mesh = evaluation.to_mesh()
        try:
            return [evaluation.matrix_world @ vertex.co for vertex in mesh.vertices]
        finally:
            evaluation.to_mesh_clear()
    scene.frame_set(1)
    high = max(point.z for obj in objects for point in world_vertices(obj))
    low = min(point.z for obj in objects for point in world_vertices(obj))
    assert abs(high-low-height) < .03, (high, low, height)
    pose_checks = {}
    for name, clip in clips.items():
        apply_action(rig, clip)
        watch = {"Idle":"Tactical jacket","Walk":"Boot upper L","Signal":"Glove R"}[name]
        obj = asset.objects[watch]
        scene.frame_set(1)
        first = world_vertices(obj)
        scene.frame_set(1+clip[2]//4 if name != "Signal" else 21)
        delta = max((a-b).length for a,b in zip(first, world_vertices(obj)))
        assert delta > .007, (name, delta)
        pose_checks[name] = round(delta, 4)
    animated.action = None
    for bone in rig.pose.bones:
        bone.rotation_euler = bone.location = (0,0,0)
    scene.frame_set(1)
    base = world_vertices(mouth)
    expression_checks = {}
    expressions = {
        "Smile": ((1.25, 1, 1.3), (0, -.17, 0)),
        "Frown": ((.98, 1, .83), (0, .19, 0)),
        "Round": ((.56, 1, 3), (0, 0, 0)),
        "JawOpen": ((.9, 1, 4.5), (0, 0, 0)),
    }
    for index, (name, (size, angle)) in enumerate(expressions.items()):
        frame = 3 + index*5
        for moment, value, rotation in (
            (frame-2, (1,1,1), (0,0,0)), (frame, size, angle),
            (frame+2, (1,1,1), (0,0,0)),
        ):
            mouth.scale, mouth.rotation_euler = value, rotation
            mouth.keyframe_insert(data_path="scale", frame=moment)
            mouth.keyframe_insert(data_path="rotation_euler", frame=moment)
        scene.timeline_markers.new(name, frame=frame)
        scene.frame_set(frame)
        delta = max((a-b).length for a,b in zip(base,world_vertices(mouth)))
        assert delta > .005, (name, delta)
        expression_checks[name] = round(delta,4)
    face_animation = mouth.animation_data
    face_animation.action.name = f"{asset.name} | Facial range"
    face_animation.action.use_fake_user = True
    face_animation.action = None
    mouth.scale, mouth.rotation_euler = (1,1,1), (0,0,0)
    assert len({tuple(c.rotation_euler) for c in cameras.values()}) == 4
    assert before == signature()
    return {"mesh_signature":before,"mesh_count":len(objects),"bone_count":len(rig.data.bones),
            "neutral_height_m":round(high-low,3), "action_vertex_motion_m":pose_checks,
            "expression_vertex_motion_m":expression_checks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--build-only",action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    spec = json.loads(args.spec.read_text(encoding="utf-8"))
    if spec["id"] != "raven":
        raise ValueError("This factory version has one authored character template: Raven")
    output = args.output.resolve()
    output.mkdir(parents=True,exist_ok=False)
    scene = bpy.context.scene
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()
    scale = spec["height_m"]/1.89
    identity = f"{spec['id']}.v{spec['version']:03}"
    asset = bpy.data.collections.new(identity)
    asset.asset_mark()
    scene.collection.children.link(asset)
    asset["character_id"] = spec["id"]
    asset["version"] = spec["version"]
    rig = make_rig(asset,scale)
    mouth = build_geometry(MeshBuilder(rig,asset,materials(spec["palette"]),scale))
    clips = create_actions(rig,identity)
    cameras = setup_studio(scene)
    checks = validate(scene,rig,mouth,clips,asset,cameras,spec["height_m"])
    scene.camera = cameras["three-quarter"]
    scene.frame_start, scene.frame_end = 1, 49
    apply_action(rig,clips["Idle"])
    scene.frame_set(1)
    bpy.ops.object.select_all(action="DESELECT")
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.wm.save_as_mainfile(filepath=str(output/f"{identity}.blend"))
    manifest = {"character_id":spec["id"],"version":spec["version"],"status":spec["status"],
                "asset_collection":identity,"blend_file":f"{identity}.blend",
                "actions":[clip[0].name for clip in clips.values()],
                "facial_controls":list(checks["expression_vertex_motion_m"]),
                "design_source":spec["reference"]}
    (output/"manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    (output/"validation.json").write_text(json.dumps(checks,indent=2),encoding="utf-8")
    if args.build_only:
        return
    for name,camera in cameras.items():
        scene.camera = camera
        scene.render.filepath = str(output/f"{name}.png")
        bpy.ops.render.render(write_still=True)
    scene.camera = cameras["three-quarter"]
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.render_aa = "FXAA"
    scene.display.shading.color_type = "MATERIAL"
    scene.display.shading.show_shadows = True
    scene.render.image_settings.media_type = "VIDEO"
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    for name,clip in clips.items():
        apply_action(rig,clip)
        scene.frame_end = clip[2]
        scene.render.filepath = str(output/f"{name.lower()}-")
        bpy.ops.render.render(animation=True)
    for name, clip in clips.items():
        movie = bpy.data.movieclips.load(str(output/f"{name.lower()}-0001-{clip[2]:04}.mp4"))
        assert movie.frame_duration == clip[2] and movie.fps == 24
        assert tuple(movie.size) == (1280,720)
    for name in cameras:
        image = bpy.data.images.load(str(output/f"{name}.png"))
        assert tuple(image.size) == (1280,720)
    checks.update(previews=list(cameras), video_frames={name:clip[2] for name,clip in clips.items()})
    (output/"validation.json").write_text(json.dumps(checks,indent=2),encoding="utf-8")


if __name__=="__main__":
    main()
