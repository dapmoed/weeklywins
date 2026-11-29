"""Build the WeeklyWins recorder assembly with Blender's bundled Python."""
import json
import math
import struct
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parent
OUT = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
OUT.mkdir(parents=True, exist_ok=True)
D = json.loads((ROOT / "dimensions.json").read_text())
E = D["enclosure"]
W, DEPTH, R = E["width"], E["depth"], E["corner"]
FLOOR, TOP = E["floor"], E["height"]
INNER_ROOF = TOP - E["roof"]
TRAVEL = D["switch"]["travel"]
LEFT, FRONT = -W / 2, -DEPTH / 2
ESP_X, ESP_Y = -29, 22
SD_X, SD_Y = 34, -22
POWER_X, POWER_Y = 36, 22
BAT_X, BAT_Y = -35, -17
MIC_X, MIC_Y = 8.5, FRONT+5
COM_Y = ESP_Y-5.5

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = "METRIC"
scene.unit_settings.scale_length = .001
scene.unit_settings.length_unit = "MILLIMETERS"


def collection(name):
    result = bpy.data.collections.new(name)
    scene.collection.children.link(result)
    return result


def material(name, rgb, metallic=0, roughness=.44, emission=False):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*rgb, 1)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*rgb, 1)
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = metallic
    if emission:
        shader.inputs["Emission Color"].default_value = (*rgb, 1)
        shader.inputs["Emission Strength"].default_value = .25
    return mat


graphite = material("Графит · корпус", (.026, .032, .040), roughness=.64)
key_mat = material("Графит · клавиша", (.055, .064, .078), roughness=.58)
rubber = material("Резина / чёрный пластик", (.022, .025, .029))
metal = material("Экраны и разъёмы", (.39, .45, .5), .73)
blue = material("Синий текстолит", (.032, .19, .34))
green = material("Зелёный текстолит", (.075, .24, .12))
gold = material("Контакты", (.74, .4, .075), .55)
yellow = material("LiitoKala · жёлтая этикетка", (.72, .54, .044))
red = material("Метка клавиши", (.65, .025, .021))
white = material("Белые надписи", (.81, .86, .9))
floor_mat = material("Студийный фон", (.13, .15, .19), roughness=.7)
indicator_materials = {
    "off": material("Индикатор · выключен", (.19, .21, .23)),
    "rec": material("Индикатор · запись", (.95, .028, .022), emission=True),
    "pair": material("Индикатор · сопряжение", (.04, .27, 1), emission=True),
}


def move_to(obj, col, name, mat=None):
    for old in list(obj.users_collection):
        old.objects.unlink(obj)
    col.objects.link(obj)
    obj.name = name
    if mat:
        obj.data.materials.append(mat)
    return obj


def box(col, name, dimensions, pos, mat=None, bevel=0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=pos)
    obj = bpy.context.object
    obj.dimensions = dimensions
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel:
        mod = obj.modifiers.new("Скругление", "BEVEL")
        mod.width, mod.segments = bevel, 3
    return move_to(obj, col, name, mat)


def cylinder(col, name, diameter, depth, pos, mat=None, axis="Z"):
    rotation = {"X": (0, math.pi / 2, 0), "Y": (math.pi / 2, 0, 0), "Z": (0, 0, 0)}[axis]
    bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=diameter / 2, depth=depth,
                                      location=pos, rotation=rotation)
    return move_to(bpy.context.object, col, name, mat)


def label(col, name, content, location, size, mat, angle=0):
    data = bpy.data.curves.new(name, "FONT")
    data.body, data.size, data.align_x = content, size, "CENTER"
    obj = bpy.data.objects.new(name, data)
    col.objects.link(obj)
    obj.location, obj.rotation_euler.z = location, angle
    data.materials.append(mat)
    return obj


def parent_root(col, name, location):
    root = bpy.data.objects.new(name, None)
    col.objects.link(root)
    root.empty_display_size = 3
    root.location = location
    bpy.context.view_layer.update()
    for part in list(col.objects):
        if part != root and part.parent is None:
            part.parent = root
    return root


# Each piece is made at its own local origin before it is placed in the assembly.
components = {}
dims = D["esp32"]["size"]
esp = collection("01 · ESP32-S3")
box(esp, "Плата", (dims[0], dims[1], 1.6), (0, 0, 0), rubber, .25)
box(esp, "Экран ESP32-S3", (20, 17, 2.6), (15, 0, 2.1), metal, .45)
box(esp, "Антенна", (6, 17, .6), (24, 0, 1.1), green, .15)
for y, port in [(-5.5, "COM"), (5.5, "USB")]:
    box(esp, f"USB-C {port}", (7, 8.9, 3.2), (-dims[0]/2+3.5, y, 2.4), metal, .6)
    box(esp, f"Гнездо {port}", (.15, 6.7, 1.9), (-dims[0]/2-.07, y, 2.4), rubber, .06)
for y in (-12.8, 12.8):
    box(esp, "Гребёнка выводов", (54.4, 2.1, 2.4), (1, y, 2), rubber, .15)
    for index in range(22):
        box(esp, "Паяный контакт", (.7, 1, 4.9), (-25.4 + 2.54 * index, y, .1), gold, .08)
box(esp, "RGB платы", (2.6, 2.6, .6), (-6, -4, 1.1), white, .16)
label(esp, "Маркировка ESP32", "ESP32-S3", (15, -1, 3.43), 2, rubber)
components["esp32"] = parent_root(esp, "ESP32 · позиция и ориентация", (ESP_X, ESP_Y, 7))

sd = collection("02 · microSD")
length, width, _ = D["microsd"]["size"]
box(sd, "Плата адаптера", (length, width, 1.6), (0, 0, 0), blue, .25)
box(sd, "Слот карты", (15, 13, 2.6), (6, 0, 2.1), metal, .3)
box(sd, "Карта 16 GB", (15, 11, 1), (10, 0, 3.4), rubber, .3)
box(sd, "Контакты адаптера", (2, 15, 4), (-13.5, 0, 2.7), gold, .2)
label(sd, "Маркировка SD", "microSD", (5.5, -.9, 3.92), 2, white)
components["microsd"] = parent_root(sd, "microSD · позиция и ориентация", (SD_X, SD_Y, 5.6))

mic = collection("03 · INMP441")
cylinder(mic, "Круглая плата микрофона", D["microphone"]["diameter"], 1.6, (0, 0, 0), rubber, "Y")
box(mic, "Микрофон MEMS", (4.8, 1.5, 3.8), (0, -.95, 0), metal, .18)
cylinder(mic, "Акустический порт", 1, .25, (0, -1.76, 0), rubber, "Y")
box(mic, "Колодка микрофона", (9, 2.4, 3), (0, 2, 2), gold, .15)
components["microphone"] = parent_root(mic, "Микрофон · позиция и ориентация", (MIC_X, MIC_Y, 11.75))

power = collection("04 · DC-DC")
length, width, _ = D["converter"]["size"]
box(power, "Плата преобразователя", (length, width, 1.6), (0, 0, 0), blue, .25)
for x, y in [(-16, 5.5), (16, -5.5)]:
    cylinder(power, "Конденсатор", 7.8, 10, (x, y, 5.8), metal)
box(power, "Дроссель", (11, 10, 7), (-6, 0, 4.3), rubber, .9)
box(power, "Потенциометр", (8, 5, 7), (4, -6, 4.3), blue, .45)
box(power, "Преобразователь", (10, 9, 3.4), (9, 3.5, 2.5), rubber, .25)
label(power, "Маркировка питания", "DC-DC", (-5, -8.2, .83), 1.8, white)
components["converter"] = parent_root(power, "DC-DC · позиция и ориентация", (POWER_X, POWER_Y, 5.6))

battery = collection("05 · Батарейка и клипса")
length, width, height = D["battery"]["size"]
charge_y = D["battery"]["charge_offset_y"]
box(battery, "Корпус батарейки", (length, width, height), (0, 0, 0), yellow, 1.15)
box(battery, "Клипса 9 В", (D["battery"]["clip_length"], 24, 14), (26.85, 0, 0), rubber, .85)
box(battery, "Зарядный USB-C", (.28, 8.7, 3.5), (-24.06, charge_y, -1), metal, .18)
box(battery, "Гнездо зарядки", (.3, 6.6, 1.65), (-24.23, charge_y, -1), rubber, .12)
label(battery, "Маркировка батарейки", "LiitoKala  9 V", (-4, -1.4, 8.035), 4, rubber)
components["battery"] = parent_root(battery, "Батарейка · позиция и ориентация", (BAT_X, BAT_Y, 11.8))

switch = collection("06 · Механический переключатель")
switch_size = D["switch"]["size"]
box(switch, "Корпус свитча", (13.8, 13.8, switch_size[2]), (0, 0, -3.6), rubber, .25)
box(switch, "Фланец свитча", (switch_size[0], switch_size[1], 1.3), (0, 0, .65), white, .24)
for x in (-3.8, 3.8):
    box(switch, "Контакт свитча", (1, .65, 2.8), (x, -3.8, -8.8), gold, .08)
stem_a = box(switch, "Шток · поперечина", (4.05, 1.19, 5.4), (0, 0, 4.0), rubber, .15)
stem_b = box(switch, "Шток · продольная", (1.19, 4.05, 5.4), (0, 0, 4.0), rubber, .15)
components["switch"] = parent_root(switch, "Переключатель · позиция и ориентация", (0, 0, TOP))

# Carve the enclosure after establishing the independent component assembly.
base_col = collection("07 · Дно и крепления")
shell_col = collection("08 · Верхняя оболочка")
key_col = collection("09 · Круглая клавиша")
detail_col = collection("10 · Индикатор, кабели и крепёж")


def rounded(col, name, profiles, mat=None):
    verts, faces = [], []
    for width, depth, radius, z in profiles:
        for corner, (cx, cy) in enumerate([
            (width/2-radius, depth/2-radius), (-width/2+radius, depth/2-radius),
            (-width/2+radius, -depth/2+radius), (width/2-radius, -depth/2+radius),
        ]):
            for step in range(17):
                phi = (corner + step / 16) * math.pi / 2
                verts.append((cx + radius * math.cos(phi), cy + radius * math.sin(phi), z))
    count = 68
    faces.append(tuple(reversed(range(count))))
    for ring in range(len(profiles) - 1):
        start = ring * count
        for j in range(count):
            a, b = start + j, start + (j + 1) % count
            faces.append((a, b, b + count, a + count))
    faces.append(tuple(range(len(verts) - count, len(verts))))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    if mat:
        mesh.materials.append(mat)
    return obj


def boolean(obj, tool, op):
    mod = obj.modifiers.new(tool.name, "BOOLEAN")
    mod.operation, mod.solver, mod.object = op, "EXACT", tool
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.data.objects.remove(tool, do_unlink=True)


def cut(obj, tool):
    boolean(obj, tool, "DIFFERENCE")


def add(obj, tool):
    boolean(obj, tool, "UNION")


def stepped_hole(col, name, x, y, levels):
    segments = 64
    vertices = [(x + r*math.cos(i*math.tau/segments), y + r*math.sin(i*math.tau/segments), z)
                for z, r in levels for i in range(segments)]
    faces = [tuple(reversed(range(segments))), tuple(range(len(vertices)-segments, len(vertices)))]
    for ring in range(len(levels)-1):
        a = ring*segments
        for i in range(segments):
            j = (i+1) % segments
            faces.append((a+i, a+j, a+j+segments, a+i+segments))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    return obj


base = rounded(base_col, "Дно · STL", [(W-.6, DEPTH-.6, R-.3, 0),
    (W, DEPTH, R, .3), (W, DEPTH, R, FLOOR)], graphite)
shell = rounded(shell_col, "Оболочка · STL", [(W, DEPTH, R, FLOOR),
    (W, DEPTH, R, TOP-1), (W-2, DEPTH-2, R-1, TOP)], graphite)
wall = E["wall"]
cut(shell, rounded(shell_col, "Полость", [
    (W-2*wall, DEPTH-2*wall, R-wall, FLOOR-1),
    (W-2*wall, DEPTH-2*wall, R-wall, INNER_ROOF)]))
guide_locations = [(0, -14.2), (-12.3, 7.1), (12.3, 7.1)]
guide_pin_diameter, guide_bore_diameter = 4.4, 5.1
guide_bottom, pin_bottom = 22.6, 24.2
for x, y in guide_locations:
    bushing_top = INNER_ROOF + .35
    add(shell, cylinder(shell_col, "Втулка направляющей", 8, bushing_top-guide_bottom,
                        (x, y, (bushing_top+guide_bottom)/2)))
    cut(shell, cylinder(shell_col, "Отверстие направляющей", guide_bore_diameter,
                        TOP-guide_bottom+2, (x, y, (TOP+guide_bottom)/2)))
open_width = D["switch"]["opening"]
cut(shell, box(shell_col, "Проём свитча", (open_width, open_width, 5), (0, 0, TOP-1)))
cut(shell, box(shell_col, "Выборка под защёлки свитча", (16.4, 16.4, 2),
               (0, 0, TOP-2.5)))
LED_X, LED_Y = 29, 20
cut(shell, cylinder(shell_col, "Окно световода", 3.4, 5, (LED_X, LED_Y, TOP-1)))
for dx in (-3, 0, 3):
    cut(shell, cylinder(shell_col, "Акустическое отверстие", 1.8, 6,
                        (MIC_X+dx, FRONT+1, 11.75), axis="Y"))

# Port slots reach the seam so plugs can approach from outside and the top
# shell prints face-down without bridging over a port.
port_data = [("COM", COM_Y, 13, 13), ("Зарядка", BAT_Y+charge_y, 13, 15)]
for name, y, width, high in port_data:
    low = FLOOR - .4
    cut(shell, box(shell_col, name, (8, width, high-low), (LEFT+1, y, (high+low)/2)))
# The COM cable is only used after the battery clip is disconnected.
label(detail_col, "Обозначение COM", "COM", (LEFT+9, COM_Y, TOP+.02), 2.45, white, math.pi/2)
label(detail_col, "Обозначение зарядки", "CHG", (LEFT+9, BAT_Y+charge_y, TOP+.02), 2.45, white, math.pi/2)

fasteners = []
hardware = D["housing_fastener"]
thread = hardware["thread_diameter"]
insert_depth = hardware["insert_hole_depth"]
relief_depth = hardware["screw_relief_depth"]
head_seat = hardware["head_recess_depth"]
screw_length = hardware["screw_length"]
head_height = hardware["screw_head_height"]
insert_length = hardware["insert_length"]
insert_material = material("Латунная вплавляемая вставка", (.62, .34, .065), .68)
for x in (LEFT+11, -LEFT-11):
    for y in (FRONT+4.2, -FRONT-4.2):
        add(shell, cylinder(shell_col, "Стойка под вплавляемую вставку", hardware["boss_diameter"], INNER_ROOF-FLOOR+.3,
                            (x, y, (INNER_ROOF+FLOOR)/2+.15)))
        radius = hardware["insert_hole_diameter"]/2
        relief = hardware["screw_clearance_hole"]/2
        cut(shell, stepped_hole(shell_col, "Посадка вставки и запас для винта", x, y, [
            (FLOOR-.25, radius+.5), (FLOOR+.25, radius),
            (FLOOR+insert_depth, radius), (FLOOR+insert_depth, relief), (FLOOR+relief_depth, relief),
        ]))
        cut(base, cylinder(base_col, "Сквозное отверстие винта", hardware["screw_clearance_hole"],
                           FLOOR+2, (x, y, FLOOR/2)))
        cut(base, cylinder(base_col, "Выборка под головку", hardware["head_recess_diameter"],
                           head_seat+.3, (x, y, (head_seat-.3)/2)))
        insert = cylinder(detail_col, "Вплавляемая вставка", hardware["insert_diameter"],
                          insert_length, (x, y, FLOOR+insert_length/2), insert_material)
        cut(insert, cylinder(detail_col, "Проход резьбы", thread, insert_length+1,
                             (x, y, FLOOR+insert_length/2)))
        insert["Стойка"] = "Оболочка"
        fasteners.extend([
            cylinder(detail_col, "Метрический винт", thread, screw_length, (x, y, head_seat+screw_length/2), metal),
            cylinder(detail_col, "Головка винта", hardware["screw_head_diameter"], head_height,
                     (x, y, head_seat-head_height/2), metal),
        ])

# Pads establish board height and leave the pin rows clear underneath.
# Low stops locate the battery without clipping it.
for name, size, position in [
    ("ESP32", (20, 17, 3.25), (ESP_X, ESP_Y, 4.575)),
    ("microSD", (21, 17, 1.85), (SD_X, SD_Y, 3.875)),
    ("DC-DC", (30, 16, 1.85), (POWER_X, POWER_Y, 3.875)),
    ("Батарейка", (36, 20, .85), (BAT_X, BAT_Y, 3.375)),
    ("Микрофон", (12, 3, 1.35), (MIC_X, MIC_Y, 3.625)),
]:
    add(base, box(base_col, f"Площадка {name}", size, position))


def pcb_hook(name, x, edge_y, side, pcb_top):
    # A shallow ledge catches the bare PCB rim. The sloped top helps insertion.
    profile = [(.35, .2), (2.05, .2), (2.05, pcb_top+1.5),
               (.35, pcb_top+1.5), (-.55, pcb_top+.45),
               (-.55, pcb_top+.22), (.35, pcb_top+.22)]
    vertices = [(u, edge_y + side * offset, z) for u in (x-1.9, x+1.9)
                for offset, z in profile]
    count = len(profile)
    faces = [tuple(reversed(range(count))), tuple(range(count, 2*count))]
    for i in range(count):
        j = (i+1) % count
        faces.append((i, j, j+count, i+count))
    if side < 0:
        faces = [face[::-1] for face in faces]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    base_col.objects.link(obj)
    return obj


# Slots isolate horizontal springs from the bottom plate. The springs start
# at the build surface and need no floating horizontal cantilever to print.
for board, y, width, top, fixed, flexible in [
    ("ESP32", ESP_Y, D["esp32"]["size"][1], 7.8, (-47, -12), ((-47, -30), (-12, -27))),
    ("microSD", SD_Y, D["microsd"]["size"][1], 6.4, (24, 46), ((24, 42),)),
    ("DC-DC", POWER_Y, D["converter"]["size"][1], 6.4, (23, 46), ((26, 43),)),
]:
    flex_side = 1 if board == "microSD" else -1
    edge = y + flex_side * width/2
    opposite = y - flex_side * width/2
    for x in fixed:
        add(base, pcb_hook(f"Неподвижный упор {board}", x, opposite, -flex_side, top))
    for tip, root in flexible:
        free_direction = 1 if tip > root else -1
        release_end = tip + 1.95 * free_direction
        channel_span = abs(release_end - root)
        channel_midpoint = (release_end + root)/2
        add(base, pcb_hook(f"Упругая защёлка {board}", tip, edge, flex_side, top))
        for offset in (-.14, 2.54):
            cut(base, box(base_col, "Продольная прорезь защёлки", (channel_span, .96, FLOOR+1),
                          (channel_midpoint, edge+flex_side*offset, FLOOR/2)))
        cut(base, box(base_col, "Торцевая прорезь защёлки", (.96, 3.62, FLOOR+1),
                      (release_end+.40*free_direction, edge+flex_side*1.2, FLOOR/2)))
for x, y, height in [(3.48, ESP_Y, 4.6), (12.55, SD_Y-6, 2.7),
                     (59.0, POWER_Y, 2.7), (13.0, POWER_Y, 2.7)]:
    add(base, box(base_col, "Торцевой упор платы", (1.1, 5, height),
                  (x, y, FLOOR+height/2-.05)))
for xy, dimensions in [((BAT_X, -32), (26, 1.5, 3)), ((BAT_X, -2), (26, 1.5, 3)),
                       ((-3, -26), (1.5, 6, 3)), ((-3, -8), (1.5, 6, 3))]:
    add(base, box(base_col, "Упор батарейки", dimensions, (*xy, 4.45)))
# Pads and foam are consumables. Keep them editable independently of plastic.
for x in (-40, 40):
    for y in (-31, 31):
        cylinder(detail_col, "Резиновая ножка Ø8", 8, 1.2, (x, y, -.6), rubber)

# Round cap with a printable cross socket. The visible face prints bed-side.
KEY_TOP, KEY_RIM = 38.8, 35.0
key = cylinder(key_col, "Клавиша · STL", E["key_diameter"], KEY_TOP-KEY_RIM,
               (0, 0, (KEY_TOP+KEY_RIM)/2), key_mat)
cut(key, cylinder(key_col, "Полость под клавишей", E["key_diameter"]-3.4, 2.3,
                  (0, 0, 35.25)))
HUB_LOW = 36.10
add(key, cylinder(key_col, "Ступица клавиши", 8.0, 1.4, (0, 0, HUB_LOW+.7)))
for x, y in guide_locations:
    pin_top = 36.8
    add(key, cylinder(key_col, "Штифт направляющей", guide_pin_diameter, pin_top-pin_bottom,
                      (x, y, (pin_top+pin_bottom)/2)))
cross_w, cross_t = D["switch"]["cross_width"], D["switch"]["cross_thickness"]
for size in [(cross_w, cross_t, 2.13), (cross_t, cross_w, 2.13)]:
    cut(key, box(key_col, "Крестовое гнездо", size, (0, 0, 37.07)))
# Paint mark is shown in the preview and applied after printing.
cylinder(key_col, "Красная точка · краска", 4, .025, (0, 0, KEY_TOP+.012), red)
key_root = bpy.data.objects.new("Ход круглой клавиши", None)
key_col.objects.link(key_root)
key_root.empty_display_size = 2
for obj in list(key_col.objects):
    if obj != key_root:
        obj.parent = key_root

lens = cylinder(detail_col, "Окно индикатора · вставка", 3.15, 2.4, (LED_X, LED_Y, TOP-1.17),
                indicator_materials["off"])


def route(name, points, radius, mat):
    data = bpy.data.curves.new(name, "CURVE")
    data.dimensions, data.bevel_depth, data.bevel_resolution = "3D", radius, 3
    spline = data.splines.new("BEZIER")
    spline.bezier_points.add(len(points) - 1)
    for point, co in zip(spline.bezier_points, points):
        point.co = co
        point.handle_left_type = point.handle_right_type = "AUTO"
    obj = bpy.data.objects.new(name, data)
    detail_col.objects.link(obj)
    data.materials.append(mat)
    return obj


route("Питание от клипсы · пример укладки", [(-5,-17,12), (6,-9,10), (7,5,10), (9,19,10)], .65, red)
route("Общая земля · пример укладки", [(-5,-22,13), (7,-11,10), (7,2,9), (10,16,9)], .58, rubber)
route("Шина microSD · пример укладки", [(14,-22,10), (10,-10,7), (5,-4,7),
      (-12,4,7), (-17,11,9)], .58, white)
route("Шина микрофона · пример укладки", [(MIC_X,MIC_Y+3,14), (7,-33,9), (5,-27,7),
      (4,-13,7), (-7,3,7), (-22,11,9)], .50, gold)
light_mat = material("Гибкий световод", (.43, .67, .81), roughness=.3)
light_pipe = route("Световод Ø2 · предполагаемая трасса", [(ESP_X-6,ESP_Y-4,8.6),
                   (-29,18,15), (-17,18,20), (6,20,21), (24,20,23), (29,20,28.5)], 1, light_mat)
route("Питание платы · пример укладки", [(45,24,7), (51,12,8), (47,6,7),
      (22,6,7), (5,6,7), (-12,10,9)], .50, red)

# Animate the lid as a service view and move the stem together with the cap.
def assembly_root(name, objects):
    root = bpy.data.objects.new(name, None)
    detail_col.objects.link(root)
    for obj in objects:
        obj.parent = root
    return root


lid = assembly_root("Оболочка · подъём для обслуживания",
                    [shell, lens, key_root, components["switch"],
                     bpy.data.objects["Обозначение COM"], bpy.data.objects["Обозначение зарядки"],
                     *(obj for obj in detail_col.objects if obj.get("Стойка") == "Оболочка")])
screws = assembly_root("Крепёж · извлечение снизу", fasteners)
for frame, offset in [(1, 0), (220, 0), (230, -14), (310, -14)]:
    screws.location.z = offset
    screws.keyframe_insert(data_path="location", index=2, frame=frame)
switch_wire = route("Провод свитча · демонстрация", [(-3.8,-3.8,22), (-9,1,16),
                    (-10,9,11), (-15,12,9)], .48, blue)
for obj in (switch_wire, light_pipe):
    obj.hide_render = False
    obj.keyframe_insert(data_path="hide_render", frame=190)
    obj.keyframe_insert(data_path="hide_viewport", frame=190)
    obj.hide_render = obj.hide_viewport = True
    obj.keyframe_insert(data_path="hide_render", frame=230)
    obj.keyframe_insert(data_path="hide_viewport", frame=230)

for frame, down in [(1, False), (20, False), (23, True), (27, False),
                    (72, False), (75, True), (79, False), (95, False),
                    (98, True), (218, True), (223, False), (280, False)]:
    key_root.location.z = -TRAVEL if down else 0
    key_root.keyframe_insert(data_path="location", index=2, frame=frame)
    for stem in (stem_a, stem_b):
        stem.location.z = 4.0 - TRAVEL if down else 4.0
        stem.keyframe_insert(data_path="location", index=2, frame=frame)
for frame, offset in [(1, 0), (230, 0), (260, 49), (280, 49), (310, 12)]:
    lid.location.z = offset
    lid.keyframe_insert(data_path="location", index=2, frame=frame)
for frame, offset in [(1, 0), (260, 0), (280, 105), (310, 105)]:
    lid.location.y = offset
    lid.keyframe_insert(data_path="location", index=1, frame=frame)


def animate_indicator():
    # Animate one material so the preview always shows the active state.
    mat = indicator_materials["off"]
    shader = mat.node_tree.nodes.get("Principled BSDF")
    for frame, name in [(1, "off"), (27, "rec"), (79, "off"), (218, "pair")]:
        state = indicator_materials[name]
        rgba = state.diffuse_color
        mat.diffuse_color = rgba
        mat.keyframe_insert("diffuse_color", frame=frame)
        for socket_name, value in [
            ("Base Color", rgba), ("Emission Color", rgba),
            ("Emission Strength", 0 if name == "off" else 1.25),
        ]:
            socket = shader.inputs[socket_name]
            socket.default_value = value
            socket.keyframe_insert("default_value", frame=frame)
    for animated in (mat, mat.node_tree):
        animation = animated.animation_data
        slot = animation.action_slot
        for layer in animation.action.layers:
            for strip in layer.strips:
                for fcurve in strip.channelbag(slot).fcurves:
                    for point in fcurve.keyframe_points:
                        point.interpolation = "CONSTANT"


animate_indicator()
scene.frame_end = 310
scene.render.fps = 24
for frame, name in [(1, "Готовность"), (23, "Короткое нажатие"),
                    (27, "Запись"), (75, "Остановить запись"),
                    (98, "Начало удержания"), (218, "BLE · через 5 секунд"),
                    (260, "Поднять оболочку"), (310, "Компоновка компонентов")]:
    scene.timeline_markers.new(name, frame=frame)

studio = collection("11 · Съёмка")
plane = box(studio, "Студийная подложка", (700, 700, 2), (0, 0, -2.25), floor_mat)
plane.hide_set(True)
plane.hide_render = False


def point_at(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


def area(name, location, target, energy, size, color):
    data = bpy.data.lights.new(name, "AREA")
    data.energy, data.shape, data.size, data.color = energy, "DISK", size, color
    obj = bpy.data.objects.new(name, data)
    studio.objects.link(obj)
    obj.location = location
    point_at(obj, target)


area("Мягкий основной", (-65, -95, 155), (0, 0, 16), 290000, 130, (.89, .94, 1))
area("Заполнение", (100, -55, 95), (0, 0, 15), 170000, 100, (.8, .89, 1))
area("Контровой", (30, 85, 145), (0, 0, 25), 370000, 115, (1, .88, .76))
camera_data = bpy.data.cameras.new("Камера · настольная кнопка")
camera_data.type, camera_data.ortho_scale, camera_data.clip_end = "ORTHO", 174, 1500
camera = bpy.data.objects.new("Камера · настольная кнопка", camera_data)
studio.objects.link(camera)
for frame, position, target, scale in [
    (1, (-125, -155, 139), (0, 0, 15), 174),
    (230, (-125, -155, 139), (0, 0, 15), 174),
    (260, (-100, -153, 192), (0, 0, 33), 196),
    (310, (-51, -94, 272), (0, 51, 22), 312),
]:
    camera.location = position
    point_at(camera, target)
    camera.keyframe_insert(data_path="location", frame=frame)
    camera.keyframe_insert(data_path="rotation_euler", frame=frame)
    camera_data.ortho_scale = scale
    camera_data.keyframe_insert(data_path="ortho_scale", frame=frame)
scene.frame_set(1)
scene.camera = camera
scene.render.engine = "CYCLES"
scene.cycles.samples = 20
scene.cycles.use_denoising = True
scene.render.resolution_x, scene.render.resolution_y = 1100, 800
scene.render.resolution_percentage = 100
scene.world = bpy.data.worlds.new("Студия")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = .36
for screen in bpy.data.screens:
    for region in screen.areas:
        if region.type == "VIEW_3D":
            area_space = region.spaces.active
            area_space.clip_end = 1600
            area_space.region_3d.view_distance = 142
            area_space.region_3d.view_location = (0, 0, 21)
            area_space.region_3d.view_rotation = camera.rotation_euler.to_quaternion()
            area_space.region_3d.view_perspective = "CAMERA"
            area_space.shading.color_type = "MATERIAL"
            area_space.overlay.show_extras = False

# Polygon checks operate on the actual baked print parts. STL coordinates are
# millimeters and are written in their print orientation without object scale.
def audit_and_export(obj, filename, flip, z_shift):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.dissolve_degenerate(bm, dist=.0001, edges=list(bm.edges))
    bmesh.ops.triangulate(bm, faces=list(bm.faces))
    if any(not edge.is_manifold or not edge.is_contiguous for edge in bm.edges):
        raise ValueError(f"{obj.name}: open or inconsistent edge")
    remaining = set(bm.verts)
    frontier = [remaining.pop()]
    while frontier:
        vertex = frontier.pop()
        for edge in vertex.link_edges:
            neighbor = edge.other_vert(vertex)
            if neighbor in remaining:
                remaining.remove(neighbor)
                frontier.append(neighbor)
    if remaining or bm.calc_volume(signed=True) <= 0:
        raise ValueError(f"{obj.name}: disconnected or inverted solid")
    vertices = [obj.matrix_world @ vertex.co for vertex in bm.verts]
    extents = [round(max(v[i] for v in vertices) - min(v[i] for v in vertices), 3)
               for i in range(3)]
    volume = round(bm.calc_volume(signed=True), 2)
    triangles = len(bm.faces)
    rotation = Matrix.Rotation(math.pi if flip else 0, 4, "X")
    transform = Matrix.Translation((0, 0, z_shift)) @ rotation @ obj.matrix_world
    with (OUT / filename).open("wb") as file:
        file.write(b"WeeklyWins - millimeters".ljust(80, b" "))
        file.write(struct.pack("<I", triangles))
        for face in bm.faces:
            a, b, c = (transform @ vertex.co for vertex in face.verts)
            normal = (b-a).cross(c-a)
            if normal.length_squared < 1e-14:
                raise ValueError(f"{obj.name}: degenerate triangle")
            normal.normalize()
            file.write(struct.pack("<12fH", *normal, *a, *b, *c, 0))
    bm.free()
    return {"bounds_mm": extents, "volume_mm3": volume, "triangles": triangles,
            "closed_connected_oriented": True}


scene.frame_set(1)
bpy.context.view_layer.update()
report = {
    "base.stl": audit_and_export(base, "base.stl", False, 0),
    "shell.stl": audit_and_export(shell, "shell.stl", True, TOP),
    "key.stl": audit_and_export(key, "key.stl", True, KEY_TOP),
}

# The notch identifies the starting end of the separate fit sample.
sample_col = collection("Образец посадки вставок")
sample = rounded(sample_col, "Образец посадки", [(38, 13, 2, 0), (38, 13, 2, 2)])
cut(sample, box(sample_col, "Метка начала", (5, 4, 3), (-18, -6, 1)))
sample_top = relief_depth+2
sample_diameters = [4.3, hardware["insert_hole_diameter"], 4.6]
for x, diameter in zip((-12, 0, 12), sample_diameters):
    r = diameter/2
    add(sample, cylinder(sample_col, "Стойка образца", hardware["boss_diameter"], sample_top-1.7,
                         (x, 0, (sample_top+1.7)/2)))
    cut(sample, stepped_hole(sample_col, "Отверстие образца", x, 0, [
        (sample_top-relief_depth, relief), (sample_top-insert_depth, relief),
        (sample_top-insert_depth, r), (sample_top-.25, r), (sample_top+.25, r+.5),
    ]))
report["insert-fit-sample.stl"] = audit_and_export(sample, "insert-fit-sample.stl", False, 0)
report["insert-fit-sample.stl"]["hole_diameters_mm_from_notch"] = sample_diameters
bpy.data.objects.remove(sample, do_unlink=True)
bpy.data.collections.remove(sample_col)

minimum_gap = KEY_RIM - TRAVEL - TOP
hub_to_flange = HUB_LOW - TRAVEL - (TOP + 1.3)
assert minimum_gap > 0 and hub_to_flange > 0
report["key_travel_mm"] = TRAVEL
report["key_to_roof_pressed_mm"] = round(minimum_gap, 2)
report["hub_to_switch_flange_pressed_mm"] = round(hub_to_flange, 2)
report["guide_pin_diameter_mm"] = guide_pin_diameter
report["guide_bore_diameter_mm"] = guide_bore_diameter
report["guide_diametral_clearance_mm"] = round(guide_bore_diameter-guide_pin_diameter, 2)
report["minimum_guide_engagement_mm"] = round(TOP-max(guide_bottom, pin_bottom), 2)
report["switch_cut_thickness_mm"] = round(TOP - (TOP - 2.5 + 1), 2)
report["minimum_nominal_wall_mm"] = wall
tip_clearance = FLOOR + relief_depth - (head_seat + hardware["max_screw_length"])
engagement = min(insert_length, head_seat + screw_length - FLOOR)
boss_wall = round((hardware["boss_diameter"] - hardware["insert_diameter"])/2, 3)
assert tip_clearance >= 1 and engagement == insert_length and boss_wall >= 1.6
report["heat_set_fasteners"] = {
    "count": 4,
    "nominal_wall_at_insert_mm": round(boss_wall, 2),
    "screw_engagement_mm": engagement,
    "screw_tip_clearance_mm": round(tip_clearance, 2),
    "hole_diameter_mm": hardware["insert_hole_diameter"],
    "insert_seat_depth_mm": insert_depth,
    "blind_hole_depth_mm": relief_depth,
    "screw_length_range_mm": [screw_length, hardware["max_screw_length"]],
}
(OUT / "mesh-validation.json").write_text(json.dumps(report, indent=2) + "\n")

bpy.ops.object.select_all(action="DESELECT")
scene.frame_set(1)
notes = bpy.data.texts.new("Как пользоваться моделью")
notes.write(
    "WeeklyWins · настольная кнопка\n"
    "Единицы: миллиметры. Размеры деталей оценены по фотографиям.\n"
    "Коллекции 01–06 содержат независимые модели электроники.\n"
    "Коллекции 07–09 содержат дно, оболочку и круглую клавишу.\n"
    "Пробел запускает анимацию. Кадры 35, 225 и 310 показывают запись, сопряжение и компоновку.\n"
)
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "WeeklyWins-Recorder.blend"), compress=True)
if "--render" in sys.argv:
    for frame, filename in [(1, "assembled"), (35, "recording"), (225, "pairing"), (310, "internals")]:
        scene.frame_set(frame)
        scene.render.filepath = str(OUT / f"{filename}.png")
        bpy.ops.render.render(write_still=True)
