"""Bake the rigid body cache of an existing .blend headlessly and check the result.

    blender -b scene.blend -t 4 --python-exit-code 1 --python bake_driver.py -- \
        --end 96 --trigger-frame 20 --report bake.json --save

Frees any old bake, bakes, then reads every frame back: peak speed, movement before the
trigger, fragments below the floor, bonds opened. The file must be saved for the cache to
persist, so pass --save (writes the open .blend) or --save-as. Exit code 3 with --strict
when a check fails, 2 when the scene has no rigid body world.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import bpy  # noqa: E402

import events  # noqa: E402


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(prog="bake_driver.py", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--end", type=int, help="last cached frame; default keeps the cache setting")
    p.add_argument("--substeps", type=int, help="override substeps per frame")
    p.add_argument("--iterations", type=int, help="override solver iterations")
    p.add_argument("--trigger-frame", type=int, default=1, help="movement before this frame minus one is a fault")
    p.add_argument("--floor", type=float, default=0.0, help="floor height for the tunnelling check")
    p.add_argument("--max-speed", type=float, default=80.0)
    p.add_argument("--report", type=Path)
    p.add_argument("--trajectories", type=Path, help="write per-frame poses for events.py and debris.py")
    p.add_argument("--save", action="store_true")
    p.add_argument("--save-as", type=Path)
    p.add_argument("--strict", action="store_true")
    try:
        return p.parse_args(argv)
    finally:
        # Blender exits without flushing Python's buffers, which loses --help when piped
        sys.stdout.flush()


def collect(scene, world):
    bodies = [o for o in world.collection.objects
              if o.type == "MESH" and o.rigid_body and o.rigid_body.type == "ACTIVE"]
    bodies.sort(key=lambda o: o.name)
    index = {o.name: n for n, o in enumerate(bodies)}
    bonds = []
    scene.frame_set(world.point_cache.frame_start)
    for empty in sorted(world.constraints.objects if world.constraints else [], key=lambda o: o.name):
        c = empty.rigid_body_constraint
        if not c or not c.object1 or not c.object2:
            continue
        a, b = index.get(c.object1.name, -1), index.get(c.object2.name, -1)
        if b < 0:
            a, b = b, a
        if b < 0:
            continue
        bonds.append({"a": a, "b": b, "area": float(empty.get("bond_area", 0.0)), "point": list(empty.matrix_world.translation)})
    return bodies, bonds


def main():
    args = parse_args()
    scene = bpy.context.scene
    world = scene.rigidbody_world
    if not world or not world.collection:
        print("bake_driver: the scene has no rigid body world", file=sys.stderr)
        sys.exit(2)
    cache = world.point_cache
    if args.end:
        cache.frame_end = args.end
        scene.frame_end = max(scene.frame_end, args.end)
    if args.substeps:
        world.substeps_per_frame = args.substeps
    if args.iterations:
        world.solver_iterations = args.iterations

    bpy.ops.ptcache.free_bake_all()
    scene.frame_set(cache.frame_start)
    started = time.perf_counter()
    bpy.ops.ptcache.bake_all(bake=True)
    seconds = time.perf_counter() - started
    if not cache.is_baked:
        print("bake_driver: the cache did not bake", file=sys.stderr)
        sys.exit(1)

    bodies, bonds = collect(scene, world)
    fps = scene.render.fps / scene.render.fps_base
    frames = []
    for frame in range(cache.frame_start, cache.frame_end + 1):
        scene.frame_set(frame)
        poses = []
        for obj in bodies:
            location, rotation, _ = obj.matrix_world.decompose()
            poses.append([[round(v, 5) for v in location], [round(v, 6) for v in rotation]])
        frames.append({"frame": frame, "time_scale": world.time_scale, "bodies": poses,
                       "kinematic": [n for n, obj in enumerate(bodies) if obj.rigid_body.kinematic]})
    data = {"fps": fps, "trigger_frame": args.trigger_frame, "mass": [o.rigid_body.mass for o in bodies],
            "bonds": bonds, "frames": frames}
    problems, numbers = events.faults(data, max_speed=args.max_speed, floor=args.floor)
    if args.trigger_frame <= cache.frame_start:
        problems = [p for p in problems if "before the trigger" not in p]
    report = {"blender": bpy.app.version_string, "bodies": len(bodies), "bonds": len(bonds),
              "frames": len(frames), "substeps": world.substeps_per_frame,
              "iterations": world.solver_iterations, "bake_seconds": round(seconds, 2),
              "bonds_broken": len(events.bond_breaks(data)), "faults": problems, **numbers}
    if args.trajectories:
        args.trajectories.write_text(json.dumps(data), encoding="utf-8")
    if args.report:
        args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    scene.frame_set(cache.frame_start)
    if args.save_as:
        bpy.ops.wm.save_as_mainfile(filepath=str(args.save_as.resolve()))
    elif args.save:
        bpy.ops.wm.save_mainfile()
    print("BAKE " + json.dumps(report), flush=True)
    if args.strict and problems:
        sys.exit(3)


if __name__ == "__main__":
    main()
