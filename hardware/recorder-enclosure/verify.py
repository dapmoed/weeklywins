"""Check assembly contact and animation after reopening the delivered .blend."""
import itertools
import json
import struct
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

output = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
scene = bpy.context.scene
objects = bpy.data.objects
shell, base, key = (objects[name] for name in ("Оболочка · STL", "Дно · STL", "Клавиша · STL"))
test_meshes = bpy.data.collections.new("Временные тела проверки")
scene.collection.children.link(test_meshes)


def bounds(obj):
    coords = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
    return [(min(point[i] for point in coords), max(point[i] for point in coords)) for i in range(3)]


def intersection(a, b):
    if any(min(amax, bmax) - max(amin, bmin) < 0.0001
           for (amin, amax), (bmin, bmax) in zip(bounds(a), bounds(b))):
        return 0.0
    deps = bpy.context.evaluated_depsgraph_get()
    ma = bpy.data.meshes.new_from_object(a.evaluated_get(deps))
    probe = bpy.data.objects.new("Пересечение", ma)
    test_meshes.objects.link(probe)
    probe.matrix_world = a.matrix_world.copy()
    boolean = probe.modifiers.new("Проверка объёма", "BOOLEAN")
    boolean.operation, boolean.solver, boolean.object = "INTERSECT", "EXACT", b
    bpy.context.view_layer.update()
    evaluated = probe.evaluated_get(bpy.context.evaluated_depsgraph_get())
    bm = bmesh.new()
    bm.from_mesh(evaluated.data)
    volume = abs(bm.calc_volume(signed=True))
    bm.free()
    bpy.data.objects.remove(probe, do_unlink=True)
    bpy.data.meshes.remove(ma)
    return volume


def has_no_overlap(name, pairs):
    results = [(a.name, b.name, intersection(a, b)) for a, b in pairs]
    maximum = max((v for _, _, v in results), default=0)
    if maximum > .02:
        raise ValueError(f"{name}: " + str([line for line in results if line[2] > .02]))
    return {"pairs": len(results), "max_intersection_mm3": round(maximum, 5)}


def meshes(collection):
    return [obj for obj in bpy.data.collections[collection].objects if obj.type == "MESH"]


scene.frame_set(1)
bpy.context.view_layer.update()
electronics = [meshes(name) for name in ("01 · ESP32-S3", "02 · microSD", "03 · INMP441",
                                          "04 · DC-DC", "05 · Батарейка и клипса")]
switch = meshes("06 · Механический переключатель")
report = {
    "enclosure_seam": has_no_overlap("Шов", [(base, shell)]),
    "electronics_vs_enclosure": has_no_overlap("Электроника и корпус",
        itertools.product([base, shell], itertools.chain.from_iterable(electronics))),
    "electronics_vs_each_other": has_no_overlap("Электроника между собой",
        (pair for a, b in itertools.combinations(electronics, 2) for pair in itertools.product(a, b))),
    "switch_vs_enclosure": has_no_overlap("Проём свитча", itertools.product([shell], switch)),
}

# Probe the four actual blind holes and the assembled screw envelopes.
hardware = json.loads(Path(__file__).with_name("dimensions.json").read_text())["housing_fastener"]
inserts = [obj for obj in objects if obj.name.startswith("Вплавляемая вставка")]
screws = [obj for obj in objects if obj.name.startswith(("Метрический винт", "Головка винта"))]
assert len(inserts) == 4 and len(screws) == 8
for insert in inserts:
    x, y, center_z = insert.matrix_world.translation
    seam = center_z - hardware["insert_length"]/2
    probe_height = seam - .2
    direction = Vector((0, 0, 1))
    hit, point, *_ = shell.ray_cast(Vector((x, y, probe_height)), direction)
    assert hit and abs(point.z - seam - hardware["screw_relief_depth"]) < .001
    inside_seat = (hardware["insert_hole_diameter"]+hardware["screw_clearance_hole"])/4
    hit, point, *_ = shell.ray_cast(Vector((x+inside_seat, y, probe_height)), direction)
    assert hit and abs(point.z - seam - hardware["insert_hole_depth"]) < .001
    outside_bore = hardware["insert_hole_diameter"]/2 + .1
    hit, point, *_ = shell.ray_cast(Vector((x+outside_bore, y, seam+.5)), Vector((0, 0, -1)))
    assert hit and point.z >= seam-.001, (x, y, point)
report["heat_set_blind_seats_checked"] = len(inserts)
report["cover_screws_vs_printed_housing"] = has_no_overlap("Винты корпуса", itertools.product(screws, [base, shell]))

# Probe the actual floor mesh: each flexure has two open relief slots with
# a solid tongue between them. Probe the lip above the board edge separately.
clip_probes = [(-47, 7.5, -1), (-12, 7.5, -1), (24, -9, 1), (26, 9.5, -1)]
for tip, edge, side in clip_probes:
    for offset, should_be_solid in [(-.14, False), (1.2, True), (2.54, False)]:
        hit, *_ = base.ray_cast(Vector((tip, edge+side*offset, -.5)), Vector((0, 0, 1)), distance=3.4)
        assert hit == should_be_solid, (tip, edge, offset, hit)
    hit, yz, *_ = base.ray_cast(Vector((tip, edge-side*.2, 18)), Vector((0, 0, -1)))
    assert hit and yz.z > 6.6, (tip, edge, yz)
report["pcb_snap_tongues_with_open_relief"] = len(clip_probes)


def port_probe(name, y, z, width, height):
    # Clear envelope for a representative plug body as it enters the notched wall.
    bpy.ops.mesh.primitive_cube_add(size=1, location=(-63.0, y, z))
    probe = bpy.context.object
    probe.name, probe.dimensions = name, (4, width, height)
    bpy.context.view_layer.update()
    return probe


ports = [port_probe("COM plug envelope", 16.5, 9.4, 11.5, 5.3),
         port_probe("Charging plug envelope", -21.0, 10.8, 11.5, 5.3)]
report["plug_bodies_vs_walls"] = has_no_overlap("Проход через стенку",
                                                itertools.product(ports, [base, shell]))
for probe in ports:
    bpy.data.objects.remove(probe, do_unlink=True)


def value(shader, name):
    return shader.inputs[name].default_value


shader = objects["Окно индикатора · вставка"].active_material.node_tree.nodes["Principled BSDF"]
for frame, mode in [(1, "off"), (35, "rec"), (85, "off"), (225, "pair")]:
    scene.frame_set(frame)
    emission = value(shader, "Emission Strength")
    color = value(shader, "Emission Color")
    if mode == "off":
        assert emission == 0
    elif mode == "rec":
        assert emission > 0 and color[0] > color[2]
    else:
        assert emission > 0 and color[2] > color[0]
report["indicator_frames"] = {"1": "off", "35": "red", "85": "off", "225": "blue"}

for frame in [1, 21, 23, 98, 150, 218]:
    scene.frame_set(frame)
    bpy.context.view_layer.update()
    report[f"key_motion_frame_{frame}"] = has_no_overlap("Ход клавиши",
        itertools.product([key], [shell, *switch]))
key_root = objects["Ход круглой клавиши"]
for frame in [1, 23]:
    scene.frame_set(frame)
    original = key_root.matrix_basis.copy()
    pivot = Vector((0, 0, 37 + original.translation.z))
    for axis in ("X", "Y"):
        for tilt in (-.35, .35):
            key_root.matrix_basis = (Matrix.Translation(pivot) @ Matrix.Rotation(tilt * 0.01745329252, 4, axis)
                                    @ Matrix.Translation(-pivot) @ original)
            bpy.context.view_layer.update()
            report[f"key_tilt_{frame}_{axis}_{tilt}"] = has_no_overlap("Малый перекос клавиши", [(key, shell)])
    key_root.matrix_basis = original
scene.frame_set(1)
assert abs(objects["Ход круглой клавиши"].location.z) < .0001
scene.frame_set(98)
assert abs(objects["Ход круглой клавиши"].location.z + 3.4) < .0001
scene.frame_set(218)
assert abs(objects["Ход круглой клавиши"].location.z + 3.4) < .0001
scene.frame_set(260)
lid = objects["Оболочка · подъём для обслуживания"]
assert abs(lid.location.z - 49) < .0001
for frame in [235, 260, 310]:
    scene.frame_set(frame)
    bpy.context.view_layer.update()
    report[f"lid_removal_frame_{frame}"] = has_no_overlap("Снятие оболочки",
        itertools.product([shell], [base, *itertools.chain.from_iterable(electronics)]))
assert abs(lid.location.y - 105) < .0001


def stl_dimensions(path):
    blob = path.read_bytes()
    count, = struct.unpack_from("<I", blob, 80)
    assert len(blob) == 84 + 50 * count
    vertices = [coords[3:12] for coords in struct.iter_unpack("<12fH", blob[84:])]
    points = [record[i:i+3] for record in vertices for i in (0, 3, 6)]
    mins = [min(point[i] for point in points) for i in range(3)]
    maxs = [max(point[i] for point in points) for i in range(3)]
    assert abs(mins[2]) < 0.001, (path, mins)
    return [round(hi-lo, 3) for lo, hi in zip(mins, maxs)]


report["stl_print_dimensions_mm"] = {
    name: stl_dimensions(output / name) for name in ("base.stl", "shell.stl", "key.stl")
}
(output / "assembly-validation.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report, indent=2))
