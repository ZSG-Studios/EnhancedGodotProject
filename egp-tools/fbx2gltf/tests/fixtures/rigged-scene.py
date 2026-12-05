"""Create an original binary FBX fixture from a stock Blender installation."""

import math
import pathlib
import sys

import bpy


def export_scene(output):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = 24
    scene.frame_start = 1
    scene.frame_end = 13

    armature_data = bpy.data.armatures.new("FixtureSkeleton")
    armature = bpy.data.objects.new("FixtureArmature", armature_data)
    scene.collection.objects.link(armature)
    bpy.context.view_layer.objects.active = armature
    armature.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    root = armature_data.edit_bones.new("RootJoint")
    root.head = (0, 0, 0)
    root.tail = (0, 0, 1)
    tip = armature_data.edit_bones.new("TipJoint")
    tip.parent = root
    tip.use_connect = True
    tip.head = (0, 0, 1)
    tip.tail = (0, 0, 2)
    bpy.ops.object.mode_set(mode="OBJECT")

    mesh = bpy.data.meshes.new("FixtureMesh")
    mesh.from_pydata([(-0.5, 0, 0), (0.5, 0, 0), (0.5, 0, 2), (-0.5, 0, 2)], [], [(0, 1, 2, 3)])
    mesh.update()
    uv = mesh.uv_layers.new(name="FixtureUV")
    coords = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    for loop in mesh.loops:
        uv.uv[loop.index].vector = coords[loop.vertex_index]
    mesh_obj = bpy.data.objects.new("FixtureSkinnedQuad", mesh)
    scene.collection.objects.link(mesh_obj)
    mesh_obj.parent = armature
    mesh.materials.append(bpy.data.materials.new("FixtureMaterial"))
    root_group = mesh_obj.vertex_groups.new(name="RootJoint")
    tip_group = mesh_obj.vertex_groups.new(name="TipJoint")
    root_group.add([0, 1], 1.0, "REPLACE")
    root_group.add([2], 0.25, "REPLACE")
    tip_group.add([2], 0.75, "REPLACE")
    tip_group.add([3], 1.0, "REPLACE")
    skin = mesh_obj.modifiers.new("FixtureSkin", "ARMATURE")
    skin.object = armature

    mesh_obj.shape_key_add(name="Basis")
    shape = mesh_obj.shape_key_add(name="LiftCorner")
    shape.data[3].co.y += 0.5
    for frame, weight in [(1, 0.0), (7, 1.0), (13, 0.0)]:
        shape.value = weight
        shape.keyframe_insert(data_path="value", frame=frame)

    pose = armature.pose.bones["TipJoint"]
    pose.rotation_mode = "XYZ"
    for frame, angle in [(1, 0), (7, 45), (13, 0)]:
        pose.rotation_euler.x = math.radians(angle)
        pose.keyframe_insert(data_path="rotation_euler", frame=frame)

    light_data = bpy.data.lights.new("FixtureSpot", "SPOT")
    light_data.energy = 10
    light = bpy.data.objects.new("FixtureSpot", light_data)
    scene.collection.objects.link(light)
    light.location = (0, -2, 4)
    camera_data = bpy.data.cameras.new("FixtureCamera")
    camera = bpy.data.objects.new("FixtureCamera", camera_data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    scene.frame_set(1)

    result = bpy.ops.export_scene.fbx(
        filepath=str(output),
        add_leaf_bones=False,
        bake_anim_use_nla_strips=False,
        bake_anim_use_all_actions=False,
        bake_anim_simplify_factor=0.0,
    )
    if "FINISHED" not in result:
        raise RuntimeError(f"FBX export failed with {result!r}")


if __name__ == "__main__":
    export_scene(pathlib.Path(sys.argv[sys.argv.index("--") + 1]).resolve())
