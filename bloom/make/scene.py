"""Bloom: builds the 3D scene and renders frames with Blender's Cycles path tracer.

Everything is a function of time, so any frame can be rendered on its own:
    python scene.py OUT_DIR FIRST LAST STEP [WIDTH] [SAMPLES] [THREADS]
LAST is not included; the whole film is 0 576 1. Frames already in OUT_DIR are kept, so use a new
folder after changing the scene or the settings.
"""
import math
import os
import random
import sys
import time

import bpy
from mathutils import Vector

FPS, SECONDS = 24, 24
FRAMES = FPS * SECONDS
HIT, RUN, OPEN, RELEASE = 3.6, 6.0, 12.0, 18.2  # drop lands, orb races off, flower opens, sparks fly
RINGS, SIZE = 30, 1.0
HORIZON = (.022, .055, .095, 1)
PETALS, SPARKS = 96, 170
GOLDEN = math.pi * (3 - math.sqrt(5))


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def smooth(a, b, x):
    t = clamp((x - a) / (b - a))
    return t * t * t * (t * (t * 6 - 15) + 10)


def mix(a, b, t):
    return a + (b - a) * t


def path(keys, t):
    """Smooth curve through (time, value...) keys (Catmull-Rom with real key times)."""
    if t <= keys[0][0]:
        return keys[0][1:]
    if t >= keys[-1][0]:
        return keys[-1][1:]
    i = next(n for n in range(len(keys) - 1) if t < keys[n + 1][0])
    p0, p1, p2, p3 = keys[max(i - 1, 0)], keys[i], keys[i + 1], keys[min(i + 2, len(keys) - 1)]
    h = p2[0] - p1[0]
    u = (t - p1[0]) / h
    out = []
    for k in range(1, len(p1)):
        m1 = (p2[k] - p0[k]) / (p2[0] - p0[0]) * h if i else 0.0
        m2 = (p3[k] - p1[k]) / (p3[0] - p1[0]) * h if i + 2 < len(keys) else 0.0
        out.append((2 * u**3 - 3 * u**2 + 1) * p1[k] + (u**3 - 2 * u**2 + u) * m1
                   + (-2 * u**3 + 3 * u**2) * p2[k] + (u**3 - u**2) * m2)
    return out


# ---------------------------------------------------------------- motion
ORB = [(0, 0, 0, 13.0), (1.2, 0, 0, 10.2), (2.6, 0, 0, 4.6), (HIT, 0, 0, .62), (4.3, 0, 0, 1.9), (5.2, 0, 0, 1.7),
       (RUN, 1.5, -1.0, 1.7), (7.2, 8.5, -5.5, 2.0), (8.4, 14.0, 1.5, 2.6), (9.6, 8.5, 9.0, 3.2), (10.8, -2.5, 8.0, 3.8),
       (11.8, -4.0, 1.5, 4.6), (12.8, 0, 0, 4.4), (14.5, 0, 0, 2.7), (18, 0, 0, 3.0), (20.5, 0, 0, 4.6), (SECONDS, 0, 0, 5.0)]
CAM = [(0, 7.5, -9.5, 2.3), (2.2, 6.6, -8.3, 1.7), (HIT, 6.0, -7.2, 1.45), (5.2, 4.6, -9.6, 2.6), (6.4, -3.0, -8.5, 3.9),
       (7.6, 3.2, -8.8, 3.7), (8.8, 9.0, -5.6, 4.6), (10.0, 14.5, 2.6, 5.4), (11.2, 8.5, 12.5, 6.6), (12.6, -4.5, 13.2, 7.0),
       (14.4, -11.5, 5.2, 7.6), (16.4, -10.2, -5.8, 8.0), (18.4, -2.8, -12.0, 7.6), (20.4, 6.0, -15.5, 9.4), (22.4, 11.0, -18.5, 15.0), (SECONDS, 13.0, -20.0, 18.0)]
AIM = [(0, 0, 0, 6.4), (1.4, 0, 0, 6.0), (2.6, 0, 0, 3.4), (HIT, 0, 0, .9), (5.2, 0, 0, 1.5), (6.4, 3.6, -3.2, 1.7), (7.6, 9.8, -4.0, 2.0), (8.8, 13.4, 3.4, 2.5),
       (10.0, 6.4, 8.8, 3.1), (11.2, -2.6, 6.6, 3.5), (12.6, 0, 0, 3.0), (14.4, 0, 0, 2.3), (18.4, 0, 0, 2.4), (20.4, 0, 0, 3.6), (SECONDS, 0, 0, 2.6)]
LENS = [(0, 21), (1.6, 23), (HIT, 36), (6.4, 26), (10, 25), (12.6, 28), (16.4, 34), (20.4, 28), (SECONDS, 27)]


def orb_at(t):
    x, y, z = path(ORB, t)
    if t < HIT:  # fall like a drop: slow at the top, fast at the bottom
        z = .62 + 12.0 * (1 - (t / HIT) ** 2.2)
    return Vector((x, y, z))


def pillar(x, y, r, seed, t, trail):
    """Height and glow of one pillar."""
    h = .10 * math.sin(x * .55 + t * .7) * math.sin(y * .5 - t * .6)
    glow = 0.0
    if t > HIT:  # ring wave from the landing
        s = t - HIT
        front = s * 6.2
        d = r - front
        h += 1.5 * smooth(.5, 4.5, r) * math.exp(-d * d * .42) * math.exp(-s * .33) * math.cos(d * .9)
        h -= .9 * math.exp(-r * r * .5) * math.exp(-s * 3.2)
        glow += 1.3 * math.exp(-d * d * 1.3) * math.exp(-s * .42)
    city = smooth(5.2, 7.6, t - r * .035) * (1 - smooth(11.2, 13.6, t - (27 - r) * .02))
    if city > 0:
        blocks = (.5 + .5 * math.sin(x * .8 + 1.7 * math.sin(y * .45))) * (.35 + .65 * seed)
        h += city * (3.6 * blocks ** 1.7 + .5 * math.sin(r * .7 - t * 2.2) * seed)
    flower = smooth(11.4, 14.2, t)
    if flower > 0:  # a calm bowl of ripples around the flower
        bowl = .013 * max(r - 5.5, 0) ** 1.85
        h += flower * (bowl + .42 * math.sin(r * 1.05 - (t - 11.4) * 2.1) * smooth(3.5, 8, r) - 1.0 * (1 - smooth(1.5, 5.5, r)))
        glow += flower * .5 * smooth(.72, 1, math.sin(r * 1.05 - (t - 11.4) * 2.1)) * smooth(4, 8, r) * (1 - smooth(17, 26, r))
    if t > RELEASE:
        s = t - RELEASE
        d = r - s * 7.5
        glow += 2.2 * math.exp(-d * d * .7) * math.exp(-s * .3)
        h += 1.1 * math.exp(-d * d * .35) * math.exp(-s * .25)
    # Keep the road ahead of the orb open, and leave light where it has passed.
    for age, px, py in trail:
        q = (x - px) ** 2 + (y - py) ** 2
        if q < 14:
            k = math.exp(-q * .36)
            if age < .5:
                h = mix(h, min(h, .25), k * min(1, 2.4 * (1 - age / .5) + .3))
            glow += .55 * math.exp(-q * .9) * math.exp(-max(age, 0) * 1.5) if age >= 0 else 0
    return h, glow


# ---------------------------------------------------------------- building
def material(name, **inputs):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    for key, value in inputs.items():
        b.inputs[key.replace('_', ' ')].default_value = value
    return m, m.node_tree, b


def mesh_object(name, verts, faces, mat, smooth_shade=False):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.materials.append(mat)
    if smooth_shade:
        me.shade_smooth()
    me.update()
    return me


def link(data, name):
    o = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(o)
    return o


def hex_mesh(mat):
    """Hexagonal pillar with a bevelled top and a shallow dish in it."""
    rings = [(.470, -9), (.470, -.055), (.462, -.022), (.432, 0), (.360, 0), (.335, -.03)]
    verts, faces = [], []
    for r, z in rings:
        verts += [(r * SIZE * math.cos(math.pi / 3 * k + math.pi / 6), r * SIZE * math.sin(math.pi / 3 * k + math.pi / 6), z) for k in range(6)]
    for i in range(len(rings) - 1):
        faces += [(i * 6 + k, i * 6 + (k + 1) % 6, i * 6 + 6 + (k + 1) % 6, i * 6 + 6 + k) for k in range(6)]
    faces.append(tuple((len(rings) - 1) * 6 + k for k in range(6)))
    return mesh_object('pillar', verts, faces, mat)


def petal_mesh(mat):
    """A cupped petal, one unit long, growing along +Y with its face up."""
    nu, nv = 14, 24
    verts, faces = [], []
    for j in range(nv + 1):
        v = j / nv
        w = .52 * (v * .97 + .03) ** .75 * max(1 - v ** 2.6, 0) ** .8
        for i in range(nu + 1):
            u = i / nu * 2 - 1
            edge = 1 - .10 * u * u * v
            verts.append((u * w, v * edge, .30 * u * u * w * 2.1 + .34 * v * v * v - .05 * math.sin(math.pi * v) + .012 * math.sin(v * 22 + abs(u) * 3) * v * abs(u)))
    for j in range(nv):
        for i in range(nu):
            a = j * (nu + 1) + i
            faces.append((a, a + 1, a + nu + 2, a + nu + 1))
    return mesh_object('petal', verts, faces, mat, True)


def build(width, samples, threads):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    c = sc.cycles
    c.device, c.samples, c.use_adaptive_sampling, c.adaptive_threshold = 'CPU', samples, True, .03
    c.use_denoising, c.denoiser = True, 'OPENIMAGEDENOISE'
    c.denoising_input_passes, c.denoising_prefilter, c.denoising_quality = 'RGB_ALBEDO_NORMAL', 'FAST', 'BALANCED'
    c.max_bounces, c.diffuse_bounces, c.glossy_bounces, c.transmission_bounces, c.transparent_max_bounces = 5, 2, 4, 2, 4
    c.caustics_reflective = c.caustics_refractive = False
    c.sample_clamp_indirect, c.sample_clamp_direct = 4.0, 0.0
    c.blur_glossy = .6
    r = sc.render
    r.threads_mode, r.threads = 'FIXED', threads
    r.resolution_x, r.resolution_y, r.resolution_percentage = width, round(width * 9 / 16), 100
    r.use_persistent_data = True
    r.image_settings.file_format, r.image_settings.color_mode, r.image_settings.color_depth = 'OPEN_EXR', 'RGB', '16'
    sc.view_settings.view_transform = 'Standard'

    # Sky: near black, with a cold band at the horizon for the metal to reflect.
    w = bpy.data.worlds.new('sky')
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    bg = next(n for n in nt.nodes if n.type == 'BACKGROUND')
    tc, sep, ramp = nt.nodes.new('ShaderNodeTexCoord'), nt.nodes.new('ShaderNodeSeparateXYZ'), nt.nodes.new('ShaderNodeValToRGB')
    nt.links.new(tc.outputs['Generated'], sep.inputs[0])
    nt.links.new(sep.outputs[2], ramp.inputs[0])
    nt.links.new(ramp.outputs[0], bg.inputs[0])
    e = ramp.color_ramp.elements
    ramp.color_ramp.interpolation = 'EASE'
    e[0].position, e[0].color = 0, HORIZON
    e[1].position, e[1].color = 1, (.0012, .0022, .006, 1)
    for pos, col in ((.10, (.012, .032, .064, 1)), (.28, (.004, .012, .030, 1)), (.60, (.0018, .004, .012, 1))):
        n = e.new(pos)
        n.color = col
    bg.inputs[1].default_value = 1.0

    # Pillars: dark blue steel. Each object's colour value carries its glow.
    steel, nt, b = material('steel', Metallic=1.0, Roughness=.27)
    info, sepc = nt.nodes.new('ShaderNodeObjectInfo'), nt.nodes.new('ShaderNodeSeparateColor')
    tint = nt.nodes.new('ShaderNodeValToRGB')
    tint.color_ramp.elements[0].color, tint.color_ramp.elements[1].color = (.035, .062, .095, 1), (.20, .25, .31, 1)
    rough = nt.nodes.new('ShaderNodeMapRange')
    rough.inputs['To Min'].default_value, rough.inputs['To Max'].default_value = .16, .40
    geo, sepp, tops = nt.nodes.new('ShaderNodeTexCoord'), nt.nodes.new('ShaderNodeSeparateXYZ'), nt.nodes.new('ShaderNodeMapRange')
    tops.inputs['From Min'].default_value, tops.inputs['From Max'].default_value = -.9, 0
    power, gain = nt.nodes.new('ShaderNodeMath'), nt.nodes.new('ShaderNodeMath')
    power.operation = gain.operation = 'MULTIPLY'
    gain.inputs[1].default_value = 1.5
    nt.links.new(info.outputs['Random'], tint.inputs[0])
    nt.links.new(tint.outputs[0], b.inputs['Base Color'])
    nt.links.new(info.outputs['Random'], rough.inputs['Value'])
    nt.links.new(rough.outputs[0], b.inputs['Roughness'])
    nt.links.new(info.outputs['Color'], sepc.inputs[0])
    nt.links.new(geo.outputs['Object'], sepp.inputs[0])
    nt.links.new(sepp.outputs[2], tops.inputs['Value'])
    nt.links.new(sepc.outputs[0], power.inputs[0])
    nt.links.new(tops.outputs[0], power.inputs[1])
    nt.links.new(power.outputs[0], gain.inputs[0])
    nt.links.new(gain.outputs[0], b.inputs['Emission Strength'])
    b.inputs['Emission Color'].default_value = (1.0, .24, .035, 1)

    # Distant pillars melt into the horizon, so the edge of the field never shows.
    out = next(n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL')
    dist, haze, fog, blend = (nt.nodes.new(k) for k in ('ShaderNodeCameraData', 'ShaderNodeMapRange', 'ShaderNodeEmission', 'ShaderNodeMixShader'))
    haze.interpolation_type = 'SMOOTHSTEP'
    haze.inputs['From Min'].default_value, haze.inputs['From Max'].default_value = 16, 40
    fog.inputs[0].default_value = HORIZON
    nt.links.new(dist.outputs['View Distance'], haze.inputs['Value'])
    nt.links.new(haze.outputs[0], blend.inputs[0])
    nt.links.new(b.outputs[0], blend.inputs[1])
    nt.links.new(fog.outputs[0], blend.inputs[2])
    nt.links.new(blend.outputs[0], out.inputs[0])

    rnd = random.Random(7)
    me, pillars = hex_mesh(steel), []
    for q in range(-RINGS, RINGS + 1):
        for s in range(max(-RINGS, -q - RINGS), min(RINGS, -q + RINGS) + 1):
            x, y = SIZE * .8315 * (q + s / 2), SIZE * .72 * s
            o = link(me, 'pillar')
            pillars.append((o, x, y, math.hypot(x, y), rnd.random()))

    # Orb and the light it gives off.
    glow, nt, b = material('orb', Base_Color=(0, 0, 0, 1), Emission_Color=(1, .52, .20, 1), Emission_Strength=10)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=.40)
    orb = bpy.context.object
    orb.data.materials.append(glow)
    orb.data.shade_smooth()
    orb.visible_shadow = False
    lamp = link(bpy.data.lights.new('lamp', 'POINT'), 'lamp')
    lamp.data.shadow_soft_size, lamp.data.color = .40, (1, .50, .20)
    lamp.visible_glossy = False

    # Flower: pearl with a thin oil-like film that shifts colour with the angle.
    pearl, nt, b = material('pearl', Metallic=.55, Roughness=.20, Coat_Weight=.6, Coat_Roughness=.05)
    b.inputs['Thin Film Thickness'].default_value, b.inputs['Thin Film IOR'].default_value = 420, 1.45
    info, ramp = nt.nodes.new('ShaderNodeObjectInfo'), nt.nodes.new('ShaderNodeValToRGB')
    e = ramp.color_ramp.elements
    e[0].color, e[1].color = (.95, .50, .20, 1), (.30, .10, .55, 1)
    n = e.new(.38)
    n.color = (.92, .22, .30, 1)
    sepc = nt.nodes.new('ShaderNodeSeparateColor')
    nt.links.new(info.outputs['Color'], sepc.inputs[0])
    nt.links.new(sepc.outputs[0], ramp.inputs[0])
    nt.links.new(ramp.outputs[0], b.inputs['Base Color'])
    nt.links.new(ramp.outputs[0], b.inputs['Emission Color'])
    nt.links.new(sepc.outputs[1], b.inputs['Emission Strength'])
    pm = petal_mesh(pearl)
    petals = [link(pm, 'petal') for _ in range(PETALS)]

    spark, _, _ = material('spark', Base_Color=(0, 0, 0, 1), Emission_Color=(1, .58, .26, 1), Emission_Strength=16)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1)
    seed = bpy.context.object
    seed.data.materials.append(spark)
    sparks = [seed] + [link(seed.data, 'spark') for _ in range(SPARKS - 1)]
    for o in sparks:
        o.visible_diffuse = o.visible_shadow = False
    spark_seed = [(rnd.random() * math.tau, rnd.random(), rnd.random(), rnd.random()) for _ in range(SPARKS)]

    # Two big soft lights: cold from behind, violet from the side.
    for loc, col, power_w, size in (((-16, 24, 17), (.35, .62, 1), 5200, 16), ((26, -4, 12), (.62, .36, 1), 1900, 12)):
        a = link(bpy.data.lights.new('soft', 'AREA'), 'soft')
        a.data.energy, a.data.color, a.data.size = power_w, col, size
        a.location = loc
        a.rotation_euler = (-Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
        a.visible_camera = False

    cam = link(bpy.data.cameras.new('cam'), 'cam')
    cam.data.dof.use_dof, cam.data.sensor_width = True, 36
    sc.camera = cam
    return dict(sc=sc, pillars=pillars, orb=orb, lamp=lamp, petals=petals, sparks=sparks, spark_seed=spark_seed, cam=cam, glow=glow)


# ---------------------------------------------------------------- one moment in time
def pose(s, t):
    orb = orb_at(t)
    trail = []
    if RUN - .8 < t < 14:
        for i in range(-4, 26):
            when = t - i * .09
            if RUN - .8 < when < 13:
                p = orb_at(when)
                trail.append((i * .09, p.x, p.y))
    eye = Vector(path(CAM, t))
    sight = orb - eye
    flat2 = sight.x ** 2 + sight.y ** 2
    for o, x, y, r, seed in s['pillars']:
        h, g = pillar(x, y, r, seed, t, trail)
        # Nothing may block the view of the orb: duck under the line of sight.
        along = clamp(((x - eye.x) * sight.x + (y - eye.y) * sight.y) / flat2, 0, .93)
        off = math.hypot(x - eye.x - sight.x * along, y - eye.y - sight.y * along)
        top = eye.z + sight.z * along - 1.0 + max(off - 1.3, 0) * 1.1
        if h > top - .6:
            h = top - .6 * math.exp(-(h - top + .6) / .6)
        o.location = (x, y, h)
        o.color = (min(g, 2.5), 0, 0, 1)

    pulse = 1 + .10 * math.sin(t * 5.2) + 1.3 * math.exp(-max(t - HIT, 0) * 3.0) * (t >= HIT) + 1.6 * math.exp(-abs(t - RELEASE) * 2.4)
    s['orb'].location = s['lamp'].location = orb
    squash = 1 - .45 * math.exp(-((t - HIT) * 9) ** 2)
    fall = 1 + .35 * smooth(1.5, HIT, t) * (t < HIT)
    grow = 1 + .5 * smooth(13, 16, t)
    s['orb'].scale = (grow / squash ** .5, grow / squash ** .5, grow * squash * fall)
    s['lamp'].data.energy = 520 * pulse * (1 + .7 * smooth(12, 15, t))
    s['glow'].node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].default_value = 9 * pulse ** .6

    base = mix(-6.0, .75, smooth(11.7, 14.2, t))
    for i, p in enumerate(s['petals']):
        k = i / PETALS  # 0 at the heart, 1 at the rim
        opened = smooth(12.6 + (1 - k) * 2.0, 15.6 + (1 - k) * 2.4, t)
        lift = mix(1.50, mix(1.12, .16, k ** .7), opened) + .025 * math.sin(t * 1.5 + i * .7)
        length = mix(1.1, 5.0, k ** .85) * mix(.62, 1, opened)
        turn = i * GOLDEN + .10 * (t - 12) + (1 - opened) * 1.1
        ring = mix(.35, .95, k)
        p.location = (math.cos(turn) * ring, math.sin(turn) * ring, base + (1 - k) * .35)
        p.rotation_mode = 'XYZ'
        p.rotation_euler = (lift, 0, turn - math.pi / 2)
        p.scale = (length * mix(.75, 1, opened), length, length)
        p.color = (k, .05 + .55 * (1 - k) ** 2 * opened * pulse, 0, 1)
        p.hide_render = t < 11.7

    for o, (a, u, v, w) in zip(s['sparks'], s['spark_seed']):
        age = t - RELEASE - u * 1.5
        o.hide_render = age <= 0
        if age > 0:
            rise = 1 - math.exp(-age * .75)
            d = .6 + rise * (3 + 11 * v) + .3 * age
            ang = a + rise * 2.2 + .12 * age
            o.location = (math.cos(ang) * d, math.sin(ang) * d, 3.2 + rise * (2 + 8.5 * w) + .25 * math.sin(age * 2 + a * 5))
            o.scale = [(.018 + .034 * w) * smooth(0, .3, age)] * 3

    cam = s['cam']
    shake = .10 * math.exp(-max(t - HIT, 0) * 4) * (t >= HIT)
    pos = Vector(path(CAM, t)) + Vector((math.sin(t * 61), math.cos(t * 53), math.sin(t * 47))) * shake
    aim = Vector(path(AIM, t))
    if t < HIT:  # keep the falling drop in frame
        aim.z = .62 * orb.z + .52
    cam.location = pos
    cam.rotation_euler = (aim - pos).to_track_quat('-Z', 'Y').to_euler()
    cam.data.lens = path(LENS, t)[0]
    cam.data.dof.focus_distance = (Vector((orb.x, orb.y, max(orb.z, .5))) - pos).length if t < 12 else (Vector((0, 0, 2.6)) - pos).length * .93
    cam.data.dof.aperture_fstop = mix(1.1, 2.4, smooth(11, 19, t)) * .55


def main():
    if len(sys.argv) < 5:
        sys.exit(__doc__)
    out, first, last, step = sys.argv[1], *map(int, sys.argv[2:5])
    width, samples, threads = (list(map(int, sys.argv[5:8])) + [1280, 24, 4][len(sys.argv) - 5:])[:3]
    os.makedirs(out, exist_ok=True)
    s = build(width, samples, threads)
    for f in range(first, last, step):
        name = os.path.join(out, f'{f:04d}.exr')
        if os.path.exists(name):
            continue
        began = time.time()
        pose(s, f / FPS)
        s['sc'].render.filepath = name[:-4] + '.part.exr'
        s['sc'].cycles.seed = f
        bpy.ops.render.render(write_still=True)
        os.replace(name[:-4] + '.part.exr', name)
        print(f'FRAME {f} {time.time() - began:.1f}s', flush=True)


if __name__ == '__main__':
    main()
