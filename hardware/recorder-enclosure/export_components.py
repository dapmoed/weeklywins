"""Export separate reference parts from the native recorder scene as millimeter STLs."""
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

out = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
out.mkdir(parents=True, exist_ok=True)
scene = bpy.context.scene
scene.frame_set(1)
bpy.context.view_layer.update()
source_collections = list(scene.collection.children)
scratch = bpy.data.collections.new("Объединение STL")
scene.collection.children.link(scratch)
deps = bpy.context.evaluated_depsgraph_get()


def parts(number, exclude=()):
    collection = next(col for col in source_collections if col.name.startswith(f"{number:02d} · "))
    return [obj for obj in collection.objects if obj.type == "MESH" and obj.name not in exclude]


def export(name, originals, rotation=Matrix.Identity(4)):
    copies = []
    for original in originals:
        mesh = bpy.data.meshes.new_from_object(original.evaluated_get(deps))
        mesh.transform(rotation @ original.matrix_world)
        copy = bpy.data.objects.new("Тело компонента", mesh)
        scratch.objects.link(copy)
        copies.append(copy)
    target, *operands = copies
    if operands:
        # The electronics are visual assemblies with intentional overlaps
        # between pads, cases and boards. Merge them into printable surfaces.
        bpy.ops.object.select_all(action="DESELECT")
        for copy in copies:
            copy.select_set(True)
        bpy.context.view_layer.objects.active = target
        bpy.ops.object.join()
        target.data.remesh_voxel_size = .12
        target.data.remesh_voxel_adaptivity = .12
        bpy.ops.object.voxel_remesh()
        simplify = target.modifiers.new("Упростить плоские участки", "DECIMATE")
        simplify.decimate_type = "DISSOLVE"
        simplify.angle_limit = math.radians(4)
        bpy.ops.object.modifier_apply(modifier=simplify.name)

    bm = bmesh.new()
    bm.from_mesh(target.data)
    bmesh.ops.triangulate(bm, faces=list(bm.faces))
    if not bm.faces or any(not edge.is_manifold or not edge.is_contiguous for edge in bm.edges):
        raise ValueError(f"{name}: non-manifold geometry")
    if any(face.calc_area() < 1e-8 for face in bm.faces) or bm.calc_volume(signed=True) <= 0:
        raise ValueError(f"{name}: degenerate or inverted geometry")
    lows = [min(v.co[i] for v in bm.verts) for i in range(3)]
    highs = [max(v.co[i] for v in bm.verts) for i in range(3)]
    shift = Vector((-(lows[0]+highs[0])/2, -(lows[1]+highs[1])/2, -lows[2]))
    for vertex in bm.verts:
        vertex.co += shift
    bm.to_mesh(target.data)
    bm.free()
    bpy.ops.object.select_all(action="DESELECT")
    target.select_set(True)
    bpy.ops.wm.stl_export(filepath=str(out / f"{name}.stl"), export_selected_objects=True)
    bpy.data.objects.remove(target, do_unlink=True)
    print(name, [round(hi-lo, 2) for lo, hi in zip(lows, highs)])


objects = bpy.data.objects
export("04-esp32-s3", parts(1))
export("05-microsd-adapter", parts(2, exclude=("Карта 16 GB",)))
export("06-microsd-card", [objects["Карта 16 GB"]])
export("07-inmp441-microphone", parts(3), Matrix.Rotation(-math.pi/2, 4, "X"))
export("08-dc-dc-converter", parts(4))
export("09-battery-9v", parts(5, exclude=("Клипса 9 В",)))
export("10-battery-clip", [objects["Клипса 9 В"]])
export("11-mechanical-switch", parts(6))
export("12-indicator-lens", [objects["Окно индикатора · вставка"]])
export("13-rubber-foot", [objects["Резиновая ножка Ø8"]])
export("14-screw", [objects["Метрический винт"], objects["Головка винта"]])
export("15-heat-set-insert", [objects["Вплавляемая вставка"]])
