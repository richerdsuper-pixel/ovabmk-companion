"""Рендерит текстуры досок и подставки под фигуры для «Шахмат царств».

Запуск: <venv с bpy>/bin/python tools/blender_boards.py <папка вывода>
Выход:  board_wood.png, board_marble.png, board_relief.png (серый рельеф для цветных досок царств),
        stand_w.png, stand_b.png (подставки белых и чёрных).
"""
import math
import os
import sys

import bpy

OUT = [a for a in sys.argv[1:] if not a.startswith('--')][-1]
os.makedirs(OUT, exist_ok=True)


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = 96
    sc.cycles.use_denoising = True
    sc.view_settings.view_transform = 'Standard'
    sc.render.film_transparent = True
    sc.render.image_settings.file_format = 'PNG'
    sc.render.image_settings.color_mode = 'RGBA'
    w = bpy.data.worlds.new('w')
    w.use_nodes = True
    w.node_tree.nodes['Background'].inputs[0].default_value = (0.9, 0.9, 0.92, 1)
    w.node_tree.nodes['Background'].inputs[1].default_value = 0.35
    sc.world = w
    return sc


def mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    return m, m.node_tree.nodes, m.node_tree.links


def bsdf(nodes):
    return nodes['Principled BSDF']


def wood_mat(name, c1, c2, rough=0.32, scale=2.2):
    m, n, l = mat(name)
    b = bsdf(n)
    tc = n.new('ShaderNodeTexCoord')
    oi = n.new('ShaderNodeObjectInfo')
    # every square gets its own piece of wood: shift the texture by the object's random value
    vadd = n.new('ShaderNodeVectorMath'); vadd.operation = 'ADD'
    mulr = n.new('ShaderNodeCombineXYZ')
    mr = n.new('ShaderNodeMath'); mr.operation = 'MULTIPLY'; mr.inputs[1].default_value = 37.0
    l.new(oi.outputs['Random'], mr.inputs[0])
    l.new(mr.outputs[0], mulr.inputs[0]); l.new(mr.outputs[0], mulr.inputs[2])
    l.new(tc.outputs['Object'], vadd.inputs[0]); l.new(mulr.outputs[0], vadd.inputs[1])
    mp = n.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (0.25, 4.0, 1.0)
    l.new(vadd.outputs[0], mp.inputs[0])
    wave = n.new('ShaderNodeTexWave'); wave.wave_type = 'RINGS'
    wave.inputs['Scale'].default_value = scale; wave.inputs['Distortion'].default_value = 7.0
    wave.inputs['Detail'].default_value = 3.0; wave.inputs['Detail Scale'].default_value = 1.6
    l.new(mp.outputs[0], wave.inputs['Vector'])
    noise = n.new('ShaderNodeTexNoise'); noise.inputs['Scale'].default_value = 60.0; noise.inputs['Detail'].default_value = 8.0
    l.new(mp.outputs[0], noise.inputs['Vector'])
    mix = n.new('ShaderNodeMath'); mix.operation = 'MULTIPLY_ADD'
    mix.inputs[1].default_value = 0.8
    l.new(wave.outputs['Fac'], mix.inputs[0]); l.new(noise.outputs['Fac'], mix.inputs[2])
    ramp = n.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.25; ramp.color_ramp.elements[0].color = (*c2, 1)
    ramp.color_ramp.elements[1].position = 0.95; ramp.color_ramp.elements[1].color = (*c1, 1)
    l.new(mix.outputs[0], ramp.inputs[0])
    l.new(ramp.outputs[0], b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = rough
    b.inputs['Coat Weight'].default_value = 0.6
    b.inputs['Coat Roughness'].default_value = 0.12
    bump = n.new('ShaderNodeBump'); bump.inputs['Strength'].default_value = 0.08
    l.new(wave.outputs['Fac'], bump.inputs['Height'])
    l.new(bump.outputs['Normal'], b.inputs['Normal'])
    return m


def marble_mat(name, base, vein, rough=0.18):
    m, n, l = mat(name)
    b = bsdf(n)
    tc = n.new('ShaderNodeTexCoord')
    oi = n.new('ShaderNodeObjectInfo')
    comb = n.new('ShaderNodeCombineXYZ')
    mr = n.new('ShaderNodeMath'); mr.operation = 'MULTIPLY'; mr.inputs[1].default_value = 53.0
    l.new(oi.outputs['Random'], mr.inputs[0]); l.new(mr.outputs[0], comb.inputs[0]); l.new(mr.outputs[0], comb.inputs[1])
    va = n.new('ShaderNodeVectorMath'); va.operation = 'ADD'
    l.new(tc.outputs['Object'], va.inputs[0]); l.new(comb.outputs[0], va.inputs[1])
    noise = n.new('ShaderNodeTexNoise'); noise.inputs['Scale'].default_value = 1.4; noise.inputs['Detail'].default_value = 12.0
    noise.inputs['Distortion'].default_value = 2.5
    l.new(va.outputs[0], noise.inputs['Vector'])
    # veins: thin lines where the noise crosses 0.5
    vn = n.new('ShaderNodeTexNoise'); vn.inputs['Scale'].default_value = 0.7; vn.inputs['Detail'].default_value = 7.0
    vn.inputs['Distortion'].default_value = 1.6; vn.inputs['Roughness'].default_value = 0.55
    l.new(va.outputs[0], vn.inputs['Vector'])
    ramp = n.new('ShaderNodeValToRGB')
    e = ramp.color_ramp.elements
    e[0].position = 0.488; e[0].color = (*base, 1)
    e[1].position = 0.512; e[1].color = (*base, 1)
    mid = e.new(0.5); mid.color = (*vein, 1)
    l.new(vn.outputs['Fac'], ramp.inputs[0])
    tint = n.new('ShaderNodeMix'); tint.data_type = 'RGBA'; tint.blend_type = 'MULTIPLY'; tint.inputs['Factor'].default_value = 0.25
    l.new(ramp.outputs[0], tint.inputs['A']); l.new(noise.outputs['Color'], tint.inputs['B'])
    l.new(tint.outputs['Result'], b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = rough
    b.inputs['Coat Weight'].default_value = 0.5
    b.inputs['Coat Roughness'].default_value = 0.05
    return m


def relief_mat(name, v):
    m, n, l = mat(name)
    b = bsdf(n)
    b.inputs['Base Color'].default_value = (v, v, v, 1)
    b.inputs['Roughness'].default_value = 0.55
    noise = n.new('ShaderNodeTexNoise'); noise.inputs['Scale'].default_value = 26.0; noise.inputs['Detail'].default_value = 10.0
    bump = n.new('ShaderNodeBump'); bump.inputs['Strength'].default_value = 0.12
    l.new(noise.outputs['Fac'], bump.inputs['Height']); l.new(bump.outputs['Normal'], b.inputs['Normal'])
    return m


def board(mlight, mdark, gap=0.02, bevel=0.035, dark_drop=0.0):
    for r in range(8):
        for c in range(8):
            dark = (r + c) % 2 == 1
            bpy.ops.mesh.primitive_cube_add(size=1, location=(c - 3.5, 3.5 - r, -0.1 - (dark_drop if dark else 0)))
            o = bpy.context.object
            o.scale = (1 - gap, 1 - gap, 0.2)
            bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
            if (r * 8 + c) % 3 == 1:
                o.rotation_euler.z = math.pi / 2   # cross the grain like a real inlaid board
            bv = o.modifiers.new('b', 'BEVEL'); bv.width = bevel; bv.segments = 3
            o.data.materials.append(mdark if dark else mlight)
            bpy.ops.object.shade_smooth()
    # the groove under the squares
    bpy.ops.mesh.primitive_plane_add(size=8.4, location=(0, 0, -0.25))
    g = bpy.context.object
    mg, n, l = mat('groove'); bsdf(n).inputs['Base Color'].default_value = (0.04, 0.03, 0.02, 1)
    g.data.materials.append(mg)


def top_camera(sc, res=1024):
    cam = bpy.data.cameras.new('c'); cam.type = 'ORTHO'; cam.ortho_scale = 8.0
    co = bpy.data.objects.new('c', cam); co.location = (0, 0, 10)
    sc.collection.objects.link(co); sc.camera = co
    sc.render.resolution_x = sc.render.resolution_y = res


def lights(sc, key=900, fill=250):
    for name, loc, en, size in (('key', (-6, 7, 9), key, 6), ('fill', (7, -4, 6), fill, 9)):
        ld = bpy.data.lights.new(name, 'AREA'); ld.energy = en; ld.size = size
        lo = bpy.data.objects.new(name, ld); lo.location = loc
        sc.collection.objects.link(lo)
        d = lo.location
        lo.rotation_euler = (math.atan2(math.hypot(d.x, d.y), d.z), 0, math.atan2(d.x, -d.y) + math.pi)


def render(sc, name):
    sc.render.filepath = os.path.join(OUT, name)
    bpy.ops.render.render(write_still=True)
    print('rendered', name)


def boards():
    sc = reset(); top_camera(sc); lights(sc)
    board(wood_mat('maple', (0.86, 0.66, 0.40), (0.70, 0.47, 0.24)), wood_mat('walnut', (0.36, 0.19, 0.08), (0.20, 0.10, 0.04), scale=2.8))
    render(sc, 'board_wood.png')
    sc = reset(); top_camera(sc); lights(sc)
    board(marble_mat('carrara', (0.92, 0.91, 0.88), (0.45, 0.46, 0.50)), marble_mat('nero', (0.13, 0.14, 0.17), (0.75, 0.74, 0.70)))
    render(sc, 'board_marble.png')
    sc = reset(); top_camera(sc); lights(sc, key=700, fill=300)
    sc.render.film_transparent = False
    board(relief_mat('rl', 0.5), relief_mat('rd', 0.5), gap=0.012, bevel=0.06, dark_drop=0.03)
    render(sc, 'board_relief.png')


def stand(side):
    sc = reset()
    sc.cycles.samples = 128
    sc.render.resolution_x, sc.render.resolution_y = 420, 170
    cam = bpy.data.cameras.new('c'); cam.type = 'ORTHO'; cam.ortho_scale = 2.5
    co = bpy.data.objects.new('c', cam); co.location = (0, -6, 2.0); co.rotation_euler = (math.radians(73), 0, 0)
    sc.collection.objects.link(co); sc.camera = co
    lights(sc, key=500, fill=160)
    if side == 'w':
        body, n, l = mat('ivory'); b = bsdf(n)
        b.inputs['Base Color'].default_value = (0.93, 0.88, 0.78, 1); b.inputs['Roughness'].default_value = 0.25
        b.inputs['Subsurface Weight'].default_value = 0.25; b.inputs['Coat Weight'].default_value = 0.6
    else:
        body, n, l = mat('ebony'); b = bsdf(n)
        b.inputs['Base Color'].default_value = (0.035, 0.035, 0.04, 1); b.inputs['Roughness'].default_value = 0.22
        b.inputs['Coat Weight'].default_value = 1.0; b.inputs['Coat Roughness'].default_value = 0.05
    gold, n, l = mat('gold'); g = bsdf(n)
    g.inputs['Base Color'].default_value = (0.95, 0.70, 0.30, 1); g.inputs['Metallic'].default_value = 1.0; g.inputs['Roughness'].default_value = 0.25
    # a turned plinth: wide foot, gold ring, rounded top
    for (r, h, z, m) in ((1.0, 0.16, 0.08, body), (1.02, 0.05, 0.185, gold), (0.92, 0.12, 0.27, body)):
        bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=r, depth=h, location=(0, 0, z))
        o = bpy.context.object
        bv = o.modifiers.new('b', 'BEVEL'); bv.width = 0.03; bv.segments = 4
        o.data.materials.append(m); bpy.ops.object.shade_smooth()
    # shadow catcher so the stand sits on the board
    bpy.ops.mesh.primitive_plane_add(size=6, location=(0, 0, 0))
    bpy.context.object.is_shadow_catcher = True
    render(sc, f'stand_{side}.png')


if __name__ == '__main__':
    boards()
    if '--boards-only' not in sys.argv:
        stand('w')
        stand('b')
