"""Build, bake, check and render a destruction shot in background Blender.

    blender -b -t 4 --factory-startup --python-exit-code 1 --python blender_destroy.py -- \
        --config concrete-wall.json --out out/wall --bake --render 1,11,13,18,28,48

Steps: fracture (voronoi.py), bond network and trigger keys (shot.py), rigid bodies and
constraints, headless bake, trajectory export, fault check (events.py), debris and dust
(debris.py), then optional stills. Writes into --out:
    report.json  trajectories.json  cues.csv  frame_####.png  shot.blend (--save-blend)

Exit code 3 when --strict and the fault check fails.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import bmesh  # noqa: E402
import bpy  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402

import debris  # noqa: E402
import events  # noqa: E402
import mesh_fracture  # noqa: E402
import shot  # noqa: E402
import voronoi  # noqa: E402


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(prog="blender_destroy.py", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True, help="output folder")
    p.add_argument("--bake", action="store_true", help="bake the rigid body cache and analyse it")
    p.add_argument("--render", default="", help="comma separated frames to render, or 'a:b:step'")
    p.add_argument("--resolution", default="640x360")
    p.add_argument("--samples", type=int, default=32)
    p.add_argument("--motion-blur", type=float, default=0.0, metavar="SHUTTER",
                   help="shutter in frames, 0.5 is a 180 degree shutter; 0 renders without blur")
    p.add_argument("--save-blend", action="store_true")
    p.add_argument("--no-debris", action="store_true")
    p.add_argument("--strict", action="store_true", help="exit 3 when the fault check fails")
    try:
        return p.parse_args(argv)
    finally:
        # Blender exits without flushing Python's buffers, which loses --help when piped
        sys.stdout.flush()


# ------------------------------------------------------------------ scene

def reset_scene(cfg):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = cfg["fps"]
    scene.frame_start, scene.frame_end = 1, cfg["frames"]
    bpy.ops.rigidbody.world_add()
    world = scene.rigidbody_world
    world.substeps_per_frame = cfg["substeps"]
    world.solver_iterations = cfg["solver_iterations"]
    world.use_split_impulse = False
    for attr, name in (("collection", "Bodies"), ("constraints", "Bonds")):
        coll = bpy.data.collections.new(name)
        scene.collection.children.link(coll)
        setattr(world, attr, coll)
    world.point_cache.frame_start, world.point_cache.frame_end = 1, cfg["frames"]
    keys = cfg["time_scale"]
    if len(keys) == 1:
        world.time_scale = keys[0][1]
    else:
        for frame in range(1, cfg["frames"] + 1):
            world.time_scale = shot.time_scale_at(keys, frame)
            world.keyframe_insert("time_scale", frame=frame)
    return scene, world


def material(name, colour, roughness, transmission=0.0, bump=0.0, bump_scale=30.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    tree = mat.node_tree
    bsdf = tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*colour, 1)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Transmission Weight"].default_value = transmission
    if bump:
        coords = tree.nodes.new("ShaderNodeTexCoord")
        noise = tree.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = bump_scale
        noise.inputs["Detail"].default_value = 6.0
        node = tree.nodes.new("ShaderNodeBump")
        node.inputs["Strength"].default_value = bump
        node.inputs["Distance"].default_value = 0.02
        # object coordinates travel with the fragment, so the grain never slides
        tree.links.new(coords.outputs["Object"], noise.inputs["Vector"])
        tree.links.new(noise.outputs["Fac"], node.inputs["Height"])
        tree.links.new(node.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def cell_mesh(name, cell, outer, inner):
    """Mesh in local space around the cell centroid. Slot 0 outer skin, slot 1 broken faces."""
    centre = cell["centroid"]
    points, welded = voronoi.weld(cell["faces"])
    verts = [[p[k] - centre[k] for k in range(3)] for p in points]
    faces = [face for _, face in welded]
    slots = [1 if tag >= 0 else 0 for tag, _ in welded]  # tags below zero are original surface
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.materials.append(outer)
    mesh.materials.append(inner)
    for polygon, slot in zip(mesh.polygons, slots):
        polygon.material_index = slot
    mesh.update()
    return mesh


def link_body(world, obj):
    """Linking into the world's collection gives the object rigid body settings."""
    world.collection.objects.link(obj)
    bpy.context.view_layer.update()
    return obj.rigid_body


def add_fragments(cfg, world, cells):
    m = cfg["material"]
    outer = material("skin", m["exterior"], m["roughness"], m["transmission"], 0.15)
    inner = material("interior", m["interior"], min(1.0, m["roughness"] + 0.1), m["transmission"], 0.6)
    mass = shot.masses(cells, m["density"])
    objects = []
    for n, cell in enumerate(cells):
        obj = bpy.data.objects.new(f"frag_{n:04d}", cell_mesh(f"frag_{n:04d}", cell, outer, inner))
        obj.location = shot.to_world(cfg, cell["centroid"])
        obj.rotation_mode = "QUATERNION"
        world.collection.objects.link(obj)
        objects.append(obj)
    bpy.context.view_layer.update()
    for obj, kg in zip(objects, mass):
        body = obj.rigid_body
        body.type = "ACTIVE"
        body.mass = kg
        body.collision_shape = "CONVEX_HULL"
        body.mesh_source = "BASE"
        # leave use_margin off: a user margin is added outside the hull and pushes neighbours apart
        body.use_margin = False
        body.friction = m["friction"]
        body.restitution = m["restitution"]
        body.linear_damping = 0.04
        body.angular_damping = 0.1
        body.use_deactivation = True
        body.deactivate_linear_velocity = 0.1
        body.deactivate_angular_velocity = 0.15
    return objects, mass


def box_mesh(name, size, mat):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat)
    return mesh


def add_floor(world):
    floor = bpy.data.objects.new("floor", box_mesh("floor", (40, 40, 1.0), material("floor", (0.09, 0.09, 0.095), 0.9)))
    floor.location = (0, 0, -0.5)
    body = link_body(world, floor)
    body.type = "PASSIVE"
    body.collision_shape = "BOX"
    body.friction = 0.8
    body.use_margin = True
    body.collision_margin = 0.0
    return floor


def add_anchor(world):
    """A tiny passive body far below the floor that world bonds attach to."""
    anchor = bpy.data.objects.new("anchor", box_mesh("anchor", (0.1, 0.1, 0.1), material("anchor", (0, 0, 0), 1)))
    anchor.location = (0, 0, -5)
    anchor.hide_render = True
    body = link_body(world, anchor)
    body.type = "PASSIVE"
    body.collision_shape = "BOX"
    return anchor


def add_bonds(cfg, world, bonds, fragments, anchor):
    empties = []
    for n, bond in enumerate(bonds):
        empty = bpy.data.objects.new(f"bond_{n:05d}", None)
        empty.location = shot.to_world(cfg, bond["centre"])
        empty.empty_display_size = 0.02
        world.constraints.objects.link(empty)
        empties.append(empty)
    bpy.context.view_layer.update()
    for empty, bond in zip(empties, bonds):
        c = empty.rigid_body_constraint
        c.type = "FIXED"
        c.object1 = anchor if bond["a"] < 0 else fragments[bond["a"]]
        c.object2 = fragments[bond["b"]]
        c.disable_collisions = True
        c.use_breaking = True
        c.breaking_threshold = bond["threshold"]
        empty["bond_area"] = bond["area"]  # lets bake_driver.py size cues and dust
    return empties


def key_kinematic(obj, release, keys=()):
    """Kinematic (follows keys, or holds still) until `release`, the first simulated frame."""
    body = obj.rigid_body
    for frame, position in keys:
        obj.location = position
        obj.keyframe_insert("location", frame=frame)
    body.kinematic = True
    body.keyframe_insert("kinematic", frame=1)
    body.keyframe_insert("kinematic", frame=release - 1)
    body.kinematic = False
    body.keyframe_insert("kinematic", frame=release)


def apply_trigger(cfg, world, plan, fragments, bonds, bond_objects):
    projectile = None
    spec = plan["projectile"]
    if spec:
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=3, radius=spec["radius"])
        mesh = bpy.data.meshes.new("projectile")
        bm.to_mesh(mesh)
        bm.free()
        mesh.materials.append(material("projectile", (0.02, 0.022, 0.025), 0.35))
        projectile = bpy.data.objects.new("projectile", mesh)
        projectile.location = spec["keys"][0][1]
        body = link_body(world, projectile)
        body.type = "ACTIVE"
        body.mass = spec["mass"]
        body.collision_shape = "SPHERE"
        key_kinematic(projectile, spec["release"], spec["keys"])
    for index, item in plan["fragments"].items():
        obj = fragments[int(index)]
        if item["release"] > 1:
            keys = [(1, tuple(obj.location))] + list(item["keys"]) if item["keys"] else []
            key_kinematic(obj, item["release"], keys)
    disable = plan["disable_bonds"]
    if disable:
        moving = set(disable) if disable != "anchors" else set()
        for bond, empty in zip(bonds, bond_objects):
            if (disable == "anchors" and bond["a"] < 0) or bond["a"] in moving or bond["b"] in moving:
                c = empty.rigid_body_constraint
                c.enabled = True
                empty.keyframe_insert("rigid_body_constraint.enabled", frame=plan["frame"] - 2)
                c.enabled = False
                empty.keyframe_insert("rigid_body_constraint.enabled", frame=plan["frame"] - 1)
    return projectile


def add_intact_proxy(cfg, scene, fragments, intact_mesh, location):
    """Show one unbroken object until the trigger frame, then swap to the fragments.

    Coincident cut faces shade as seams, and show plainly in glass, so the pieces must
    not be rendered before the break. The proxy has no rigid body.
    """
    proxy = bpy.data.objects.new("intact", intact_mesh)
    proxy.location = location
    scene.collection.objects.link(proxy)
    frame = cfg["trigger"]["frame"]
    for obj, before in [(proxy, False)] + [(piece, True) for piece in fragments]:
        for at, hidden in ((1, before), (frame, not before)):
            obj.hide_render = hidden
            obj.keyframe_insert("hide_render", frame=at)
    return proxy


# ------------------------------------------------------------------- bake

def bake(scene, world):
    bpy.ops.ptcache.free_bake_all()
    scene.frame_set(1)
    started = time.perf_counter()
    bpy.ops.ptcache.bake_all(bake=True)
    seconds = time.perf_counter() - started
    if not world.point_cache.is_baked:
        raise RuntimeError("rigid body cache did not bake")
    return seconds


def trajectories(cfg, scene, objects, mass, bonds):
    frames = []
    for frame in range(1, cfg["frames"] + 1):
        scene.frame_set(frame)
        bodies = []
        for obj in objects:
            location, rotation, _ = obj.matrix_world.decompose()
            bodies.append([[round(v, 5) for v in location], [round(v, 6) for v in rotation]])
        frames.append({"frame": frame, "time_scale": shot.time_scale_at(cfg["time_scale"], frame),
                       "bodies": bodies})
    return {"fps": cfg["fps"], "trigger_frame": cfg["trigger"]["frame"], "mass": mass,
            "bonds": [{"a": b["a"], "b": b["b"], "area": b["area"], "point": shot.to_world(cfg, b["centre"])}
                      for b in bonds],
            "frames": frames}


# ------------------------------------------------------------ debris, dust

def add_chips(cfg, scene, tracks):
    mat = material("chips", cfg["material"]["interior"], cfg["material"]["roughness"],
                   cfg["material"]["transmission"])
    rng = random.Random(cfg["target"]["seed"])
    shapes = []
    for n in range(4):
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0)
        for v in bm.verts:
            v.co *= rng.uniform(0.45, 1.3)
        mesh = bpy.data.meshes.new(f"chip_shape_{n}")
        bm.to_mesh(mesh)
        bm.free()
        mesh.materials.append(mat)
        shapes.append(mesh)
    for n, track in enumerate(tracks):
        obj = bpy.data.objects.new(f"chip_{n:04d}", shapes[n % 4])
        obj.scale = (track["radius"],) * 3
        scene.collection.objects.link(obj)
        start = track["start"]
        obj.hide_render = True
        obj.keyframe_insert("hide_render", frame=1)
        obj.hide_render = False
        obj.keyframe_insert("hide_render", frame=start)
        previous = None
        angle = [0.0, 0.0, 0.0]
        for offset, position in enumerate(track["positions"]):
            frame = start + offset
            obj.location = position
            obj.keyframe_insert("location", frame=frame)
            if previous is not None and math.dist(previous, position) > 0.005:
                angle = [a + s * shot.time_scale_at(cfg["time_scale"], frame) / cfg["fps"]
                         for a, s in zip(angle, track["spin"])]
            obj.rotation_euler = angle
            obj.keyframe_insert("rotation_euler", frame=frame)
            previous = position


def dust_material(index):
    mat = bpy.data.materials.new(f"dust_{index}")
    mat.use_nodes = True
    tree = mat.node_tree
    tree.nodes.remove(tree.nodes["Principled BSDF"])
    coords = tree.nodes.new("ShaderNodeTexCoord")
    offset = tree.nodes.new("ShaderNodeMapping")
    offset.inputs["Location"].default_value = (index * 3.1, index * 1.7, 0)
    noise = tree.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 3.0
    noise.inputs["Detail"].default_value = 4.0
    length = tree.nodes.new("ShaderNodeVectorMath")
    length.operation = "LENGTH"
    falloff = tree.nodes.new("ShaderNodeMapRange")
    falloff.inputs["From Min"].default_value = 1.0
    falloff.inputs["From Max"].default_value = 0.35
    contrast = tree.nodes.new("ShaderNodeMapRange")
    contrast.inputs["From Min"].default_value = 0.47
    contrast.inputs["From Max"].default_value = 0.66
    mix = tree.nodes.new("ShaderNodeMath")
    mix.operation = "MULTIPLY"
    density = tree.nodes.new("ShaderNodeMath")
    density.operation = "MULTIPLY"
    density.name = "amount"
    volume = tree.nodes.new("ShaderNodeVolumePrincipled")
    volume.inputs["Color"].default_value = (0.55, 0.50, 0.43, 1)
    link = tree.links.new
    link(coords.outputs["Object"], offset.inputs["Vector"])
    link(offset.outputs["Vector"], noise.inputs["Vector"])
    link(coords.outputs["Object"], length.inputs[0])
    link(length.outputs["Value"], falloff.inputs["Value"])
    link(noise.outputs["Fac"], contrast.inputs["Value"])
    link(falloff.outputs["Result"], mix.inputs[0])
    link(contrast.outputs["Result"], mix.inputs[1])
    link(mix.outputs[0], density.inputs[0])
    link(density.outputs[0], volume.inputs["Density"])
    link(volume.outputs["Volume"], tree.nodes["Material Output"].inputs["Volume"])
    return mat


def add_dust(cfg, scene, puffs):
    for n, puff in enumerate(puffs):
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
        mesh = bpy.data.meshes.new(f"dust_{n}")
        bm.to_mesh(mesh)
        bm.free()
        mat = dust_material(n)
        mesh.materials.append(mat)
        obj = bpy.data.objects.new(f"dust_{n}", mesh)
        scene.collection.objects.link(obj)
        obj.hide_render = True
        obj.keyframe_insert("hide_render", frame=1)
        obj.hide_render = False
        obj.keyframe_insert("hide_render", frame=puff["frame"])
        amount = mat.node_tree.nodes["amount"].inputs[1]
        age = 0.0
        for frame in range(puff["frame"], cfg["frames"] + 1):
            # fast initial expansion that stalls (air drag), then slow drift and thinning
            radius = puff["radius"] * (1.0 + 2.0 * (1.0 - math.exp(-age * 3.5)) + 0.25 * age)
            obj.scale = (radius, radius, radius * 0.75)
            obj.location = (puff["point"][0], puff["point"][1],
                            max(puff["point"][2] + 0.12 * age, radius * 0.5))
            obj.keyframe_insert("scale", frame=frame)
            obj.keyframe_insert("location", frame=frame)
            amount.default_value = (14.0 * min(1.0, 0.35 + age * 8) * (puff["radius"] / radius) ** 1.5
                                    * math.exp(-0.9 * age))
            amount.keyframe_insert("default_value", frame=frame)
            age += shot.time_scale_at(cfg["time_scale"], frame) / cfg["fps"]


# ----------------------------------------------------------------- render

def add_camera_and_lights(cfg, scene):
    spec = cfg["camera"]
    camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    camera.data.lens = spec["lens"]
    camera.location = spec["location"]
    camera.rotation_euler = (Vector(spec["target"]) - Vector(spec["location"])).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(camera)
    scene.camera = camera
    world = bpy.data.worlds.new("world")
    world.use_nodes = True
    background = world.node_tree.nodes["Background"]
    background.inputs["Color"].default_value = (0.045, 0.055, 0.075, 1)
    background.inputs["Strength"].default_value = 1.0
    scene.world = world
    for name, position, energy, size, colour in (
            ("key", (-3.0, -2.5, 3.5), 260, 1.2, (1.0, 0.93, 0.85)),
            ("rim", (2.5, 2.8, 2.6), 320, 0.8, (0.75, 0.85, 1.0)),
            ("fill", (3.5, -2.0, 0.8), 40, 2.0, (0.9, 0.92, 1.0))):
        light = bpy.data.objects.new(name, bpy.data.lights.new(name, "AREA"))
        light.data.energy, light.data.size, light.data.color = energy, size, colour
        light.location = position
        light.rotation_euler = (Vector(spec["target"]) - Vector(position)).to_track_quat("-Z", "Y").to_euler()
        scene.collection.objects.link(light)


def parse_frames(text, last):
    if not text:
        return []
    if ":" in text:
        parts = [int(v) for v in text.split(":")]
        step = parts[2] if len(parts) > 2 else 1
        return [f for f in range(parts[0], parts[1] + 1, step) if 1 <= f <= last]
    return [int(v) for v in text.split(",") if 1 <= int(v) <= last]


def render(scene, frames, out, resolution, samples, shutter=0.0):
    width, height = (int(v) for v in resolution.lower().split("x"))
    r = scene.render
    r.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.cycles.seed = 1
    scene.cycles.volume_step_rate = 4.0
    r.resolution_x, r.resolution_y, r.resolution_percentage = width, height, 100
    r.threads_mode, r.threads = "FIXED", 4
    r.use_persistent_data = False
    r.use_motion_blur = shutter > 0
    if shutter > 0:
        r.motion_blur_shutter = shutter
    r.image_settings.file_format = "PNG"
    times = []
    for frame in frames:
        scene.frame_set(frame)
        r.filepath = str(out / f"frame_{frame:04d}.png")
        started = time.perf_counter()
        bpy.ops.render.render(write_still=True)
        times.append(round(time.perf_counter() - started, 1))
        print(f"DESTROY rendered frame {frame} in {times[-1]} s", flush=True)
    return times


# ------------------------------------------------------------------- main

def main():
    args = parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    cfg = shot.load_config(json.loads(args.config.read_text(encoding="utf-8")))
    cells, pairs, outline, fracture = None, None, None, {}
    target = cfg["target"]
    if target["mesh"] != "box":
        # a procedural shape name, or "file.blend:ObjectName" relative to the config
        kind = target["mesh"]
        if ".blend:" in kind:
            blend, name = kind.rsplit(":", 1)
            source, size = mesh_fracture.load_source(blend=args.config.parent / blend, name=name)
        else:
            source, size = mesh_fracture.load_source(shape=kind)
        target["size"] = size
        cells = mesh_fracture.fracture_mesh(source, size, target["count"], target["impact"], target["seed"],
                                            target["focus"], target["falloff"], target["seeding"])
        outline = ([tuple(v.co) for v in source.verts], [[v.index for v in face.verts] for face in source.faces])
        solid = source.calc_volume(signed=False)
        fracture = {"volume_error": abs(sum(c["volume"] for c in cells) - solid) / solid,
                    "fragments_not_closed": mesh_fracture.open_fragments(cells)}
        source.free()
        pairs = mesh_fracture.bonds_from_pieces(cells)
        floor_z = -size[2] / 2
        for piece in cells:  # faces resting on the lowest plane can be anchored like a box bottom
            piece["faces"] = [(-5 if tag == -1 and all(p[2] < floor_z + 1e-4 for p in pts) else tag, pts)
                              for tag, pts in piece["faces"]]
    cells, bonds, plan = shot.prepare(cfg, cells, pairs)
    report = shot.report(cfg, cells, bonds, plan)
    report.update(fracture)
    report["blender"] = bpy.app.version_string

    scene, world = reset_scene(cfg)
    intact = None
    if outline:  # created after the scene reset, which discards all data
        intact = bpy.data.meshes.new("intact")
        intact.from_pydata(outline[0], [], outline[1])
    started = time.perf_counter()
    fragments, mass = add_fragments(cfg, world, cells)
    add_floor(world)
    anchor = add_anchor(world)
    bond_objects = add_bonds(cfg, world, bonds, fragments, anchor)
    projectile = apply_trigger(cfg, world, plan, fragments, bonds, bond_objects)
    add_camera_and_lights(cfg, scene)
    skin = fragments[0].data.materials[0]
    if intact is None:
        intact = box_mesh("intact", cfg["target"]["size"], skin)
    else:
        intact.materials.clear()
        intact.materials.append(skin)
    add_intact_proxy(cfg, scene, fragments, intact, shot.to_world(cfg, (0.0, 0.0, 0.0)))
    report["build_seconds"] = round(time.perf_counter() - started, 2)

    failed = False
    if args.bake:
        report["bake_seconds"] = round(bake(scene, world), 2)
        data = trajectories(cfg, scene, fragments, mass, bonds)
        (out / "trajectories.json").write_text(json.dumps(data), encoding="utf-8")
        summary, broken, impacts = events.analyse(data)
        report["analysis"] = summary
        failed = bool(summary["faults"])
        rows = events.cue_sheet(data, broken, impacts)
        lines = ["frame,seconds,kind,count,strength,unit,x,height"]
        lines += [",".join(str(row[k]) for k in lines[0].split(",")) for row in rows]
        (out / "cues.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
        if not args.no_debris:
            d = cfg["debris"]
            chips = debris.chips(data, broken, d["chips_per_break"], d["max_chips"], d["size"],
                                 d["speed"], d["drag"], cfg["target"]["seed"])
            puffs = debris.puffs(broken, d["dust_puffs"], cfg["target"]["seed"])
            add_chips(cfg, scene, chips)
            add_dust(cfg, scene, puffs)
            report["chips"], report["dust_puffs"] = len(chips), len(puffs)
        if projectile:
            scene.frame_set(cfg["frames"])
            report["projectile_end"] = [round(v, 2) for v in projectile.matrix_world.translation]

    if args.save_blend:
        bpy.ops.wm.save_as_mainfile(filepath=str(out / "shot.blend"))
    frames = parse_frames(args.render, cfg["frames"])
    if frames:
        report["render_seconds"] = render(scene, frames, out, args.resolution, args.samples,
                                          args.motion_blur)
    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("DESTROY " + json.dumps(report), flush=True)
    if args.strict and failed:
        sys.exit(3)


if __name__ == "__main__":
    main()
