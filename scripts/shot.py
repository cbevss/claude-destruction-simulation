#!/usr/bin/env python3
"""Shot configuration, bond network and trigger keyframe plan for a destruction shot.

Pure Python. blender_destroy.py turns these results into Blender objects; you can run
this file on its own to check a configuration and read the plan before opening Blender.

    python shot.py --config concrete-wall.json
    python shot.py --config concrete-wall.json --out plan.json

Units: metres, kilograms, seconds, frames. Bond strengths are per square metre of
shared face, either an impulse (N.s/m2, "impulse" mode) or a force (N/m2, "force" mode).
Bullet compares the constraint impulse of one substep with the threshold, so a force
is converted with impulse = force * substep, substep = time_scale / (fps * substeps).
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import random
import sys
from pathlib import Path

try:
    from . import voronoi
except ImportError:  # run as a script or imported from the scripts folder
    import voronoi

GRAVITY = 9.81

DEFAULTS = {
    "name": "shot",
    "fps": 24,
    "frames": 48,
    "substeps": 20,
    "solver_iterations": 20,
    "time_scale": [[1, 1.0]],
    "target": {"size": [2.0, 0.2, 1.5], "count": 100, "pattern": "impact", "impact": [0, -0.1, 0.1],
               "seed": 1, "focus": 0.7, "falloff": 2.0, "stretch": [1, 1, 1], "base_height": 0.0,
               "mesh": "box", "seeding": "surface"},
    "material": {"density": 2400, "friction": 0.7, "restitution": 0.05,
                 "exterior": [0.42, 0.40, 0.37], "interior": [0.23, 0.20, 0.17], "roughness": 0.85,
                 "transmission": 0.0},
    "bonds": {"mode": "impulse", "strength": 600.0, "jitter": 0.35, "weak_radius": 0.5,
              "weak_factor": 0.35, "anchor": "bottom", "anchor_scale": 3.0, "min_area": 0.0002,
              "max_per_fragment": 0},
    "trigger": {"mode": "projectile", "frame": 12, "speed": 16.0, "radius": 0.18, "mass": 40.0,
                "direction": [0, 1, 0], "burst_radius": 0.8},
    "debris": {"chips_per_break": 1, "max_chips": 250, "size": 0.025, "speed": 1.8, "drag": 1.2,
               "dust_puffs": 6},
    "camera": {"location": [2.9, -3.6, 1.7], "target": [0, 0, 0.7], "lens": 50},
}

MODES = ("projectile", "burst", "release")


def merge(base, override):
    out = copy.deepcopy(base)
    for key, value in override.items():
        if key.startswith("_"):
            continue
        if key not in out:
            raise ValueError(f"unknown setting {key!r}; known: {', '.join(sorted(out))}")
        out[key] = merge(out[key], value) if isinstance(out[key], dict) else value
    return out


def load_config(data):
    """Merge a partial configuration with the defaults and validate it."""
    cfg = merge(DEFAULTS, data)
    for key in ("fps", "frames", "substeps", "solver_iterations"):
        if not isinstance(cfg[key], int) or cfg[key] < 1:
            raise ValueError(f"{key} must be a positive integer")
    trigger, bonds = cfg["trigger"], cfg["bonds"]
    if trigger["mode"] not in MODES:
        raise ValueError(f"trigger.mode must be one of {MODES}")
    if not 4 <= trigger["frame"] < cfg["frames"]:
        raise ValueError("trigger.frame must be at least 4 and before the last frame")
    if bonds["mode"] not in ("impulse", "force"):
        raise ValueError("bonds.mode must be 'impulse' or 'force'")
    if bonds["strength"] <= 0 or not 0 <= bonds["jitter"] < 1:
        raise ValueError("bonds.strength must be positive and bonds.jitter in [0, 1)")
    if bonds["anchor"] not in ("bottom", "sides", "frame", "none"):
        raise ValueError("bonds.anchor must be bottom, sides, frame or none")
    if cfg["target"]["mesh"] != "box" and bonds["anchor"] not in ("bottom", "none"):
        raise ValueError("bonds.anchor for a mesh target must be bottom or none; sides and frame need a box")
    if cfg["material"]["density"] <= 0:
        raise ValueError("material.density must be positive")
    keys = cfg["time_scale"]
    if not keys or any(v <= 0 for _, v in keys) or [f for f, _ in keys] != sorted({f for f, _ in keys}):
        raise ValueError("time_scale must be [[frame, value > 0], ...] with increasing frames")
    if trigger["mode"] != "release":
        # keyed bodies take their release velocity from displacement over simulated time,
        # so a ramp running through the launch gives the wrong speed
        first = trigger["frame"] - 3
        last = trigger["frame"] + (2 if trigger["mode"] == "burst" else 0)
        values = {round(time_scale_at(keys, f), 6) for f in range(max(1, first), last + 1)}
        if len(values) > 1:
            raise ValueError(f"time_scale must be constant from frame {max(1, first)} to {last}; "
                             "start or end the ramp outside that window")
    return cfg


def time_scale_at(keys, frame):
    """Linear interpolation between keys, held before the first and after the last."""
    if frame <= keys[0][0]:
        return float(keys[0][1])
    for (f0, v0), (f1, v1) in zip(keys, keys[1:]):
        if frame <= f1:
            return v0 + (v1 - v0) * (frame - f0) / (f1 - f0)
    return float(keys[-1][1])


def substep_seconds(cfg, frame):
    return time_scale_at(cfg["time_scale"], frame) / (cfg["fps"] * cfg["substeps"])


def simulated_seconds(cfg):
    return sum(time_scale_at(cfg["time_scale"], f) / cfg["fps"] for f in range(2, cfg["frames"] + 1))


def to_world(cfg, local):
    """Fracture coordinates are centred on the object; the object stands at base_height."""
    lift = cfg["target"]["base_height"] + cfg["target"]["size"][2] / 2
    return [local[0], local[1], local[2] + lift]


def build_cells(cfg):
    t = cfg["target"]
    return voronoi.fracture(t["size"], t["count"], t["pattern"], t["impact"], t["seed"],
                            tuple(t["stretch"]), focus=t["focus"], falloff=t["falloff"])


def masses(cells, density):
    return [max(c["volume"] * density, 0.001) for c in cells]  # 0.001 kg is Blender's minimum


ANCHOR_FACES = {"bottom": (-5,), "sides": (-1, -2), "frame": (-1, -2, -5, -6), "none": ()}


def build_bonds(cfg, cells, pairs=None):
    """Bond list with impulse thresholds. Fragment id -1 is the fixed world anchor."""
    b = cfg["bonds"]
    rng = random.Random(cfg["target"]["seed"] * 7919 + 1)
    impact = cfg["target"]["impact"]
    dt = substep_seconds(cfg, cfg["trigger"]["frame"])

    def threshold(area, centre, scale=1.0):
        distance = math.dist(centre, impact)
        weak = 1.0
        if b["weak_radius"] > 0 and distance < b["weak_radius"]:
            weak = b["weak_factor"] + (1 - b["weak_factor"]) * distance / b["weak_radius"]
        value = b["strength"] * area * weak * scale * (1 + rng.uniform(-b["jitter"], b["jitter"]))
        return value * dt if b["mode"] == "force" else value

    pairs = voronoi.adjacency(cells) if pairs is None else pairs
    pairs = [p for p in pairs if p["area"] >= b["min_area"]]
    if b["max_per_fragment"]:
        pairs = limit_degree(pairs, b["max_per_fragment"])
    index = {c.get("id", n): n for n, c in enumerate(cells)}
    out = [{"a": index[p["a"]], "b": index[p["b"]], "area": p["area"], "centre": list(p["centre"]),
            "threshold": threshold(p["area"], p["centre"])} for p in pairs]
    faces = ANCHOR_FACES[b["anchor"]]
    for n, cell in enumerate(cells):
        for tag, points in cell["faces"]:
            if tag in faces:
                area = voronoi.polygon_area(points)
                if area >= b["min_area"]:
                    centre = [sum(p[k] for p in points) / len(points) for k in range(3)]
                    out.append({"a": -1, "b": n, "area": area, "centre": centre,
                                "threshold": threshold(area, centre, b["anchor_scale"])})
    return out


def limit_degree(pairs, limit):
    """Keep the largest contacts so that no fragment has more than `limit` bonds.

    Bonds that are the only remaining link of a fragment are never dropped.
    """
    degree = {}
    for p in pairs:
        for end in (p["a"], p["b"]):
            degree[end] = degree.get(end, 0) + 1
    keep = list(pairs)
    for p in sorted(pairs, key=lambda item: item["area"]):
        if (degree[p["a"]] > limit or degree[p["b"]] > limit) and degree[p["a"]] > 1 and degree[p["b"]] > 1:
            keep.remove(p)
            degree[p["a"]] -= 1
            degree[p["b"]] -= 1
    return keep


def static_load_warnings(cfg, cells, bonds):
    """Fragments whose bonds cannot even carry their own weight for one substep."""
    dt = substep_seconds(cfg, cfg["trigger"]["frame"])
    total = {}
    for bond in bonds:
        for end in (bond["a"], bond["b"]):
            if end >= 0:
                total[end] = total.get(end, 0.0) + bond["threshold"]
    weight = masses(cells, cfg["material"]["density"])
    weak = [n for n in range(len(cells)) if total.get(n, 0.0) < 2.0 * weight[n] * GRAVITY * dt]
    return weak


def trigger_plan(cfg, cells):
    """Frame-by-frame keys. Returns projectile, fragment and bond-release instructions."""
    t = cfg["trigger"]
    frame = t["frame"]
    seconds_per_frame = time_scale_at(cfg["time_scale"], frame) / cfg["fps"]
    plan = {"mode": t["mode"], "frame": frame, "projectile": None, "fragments": {}, "disable_bonds": []}
    if t["mode"] == "projectile":
        size = math.sqrt(sum(v * v for v in t["direction"]))
        if size == 0:
            raise ValueError("trigger.direction must not be zero")
        d = [v / size for v in t["direction"]]
        contact = to_world(cfg, cfg["target"]["impact"])
        centre = [contact[k] - d[k] * t["radius"] for k in range(3)]
        step = [d[k] * t["speed"] * seconds_per_frame for k in range(3)]
        release = frame - 1  # first dynamic frame; it keeps the keyed velocity
        keys = [[f, [centre[k] - step[k] * (frame - f) for k in range(3)]] for f in range(1, release)]
        plan["projectile"] = {"keys": keys, "release": release, "radius": t["radius"], "mass": t["mass"],
                              "travel_per_frame": math.sqrt(sum(s * s for s in step))}
        plan["fragments"] = {str(n): {"release": release, "keys": []} for n in range(len(cells))}
    elif t["mode"] == "release":
        plan["fragments"] = {str(n): {"release": frame, "keys": []} for n in range(len(cells))}
        plan["disable_bonds"] = "anchors"
    else:  # burst
        origin = cfg["target"]["impact"]
        rng = random.Random(cfg["target"]["seed"] * 104729 + 3)
        moving = set()
        for n, cell in enumerate(cells):
            offset = [cell["centroid"][k] - origin[k] for k in range(3)]
            distance = math.sqrt(sum(v * v for v in offset))
            item = {"release": frame, "keys": []}
            if distance < t["burst_radius"]:
                moving.add(n)
                push = t["speed"] * (1 - distance / t["burst_radius"]) ** 0.7
                push *= 1 + rng.uniform(-0.25, 0.25)
                direction = [offset[k] / (distance or 1) + t["direction"][k] for k in range(3)]
                size = math.sqrt(sum(v * v for v in direction)) or 1
                velocity = [direction[k] / size * push for k in range(3)]
                start = to_world(cfg, cell["centroid"])
                item["keys"] = [[frame + i - 1, [start[k] + velocity[k] * seconds_per_frame * i for k in range(3)]]
                                for i in (0, 1, 2)]
                item["release"] = frame + 2
                item["velocity"] = velocity
            plan["fragments"][str(n)] = item
        plan["disable_bonds"] = sorted(moving)
    return plan


def prepare(cfg, cells=None, pairs=None):
    """Cells and pairs come from mesh_fracture.py when the target is not a box."""
    if cells is None:
        if cfg["target"]["mesh"] != "box":
            raise ValueError("a mesh target is fractured in Blender; run blender_destroy.py without --bake "
                             "and read the same numbers from its report.json")
        cells = build_cells(cfg)
    bonds = build_bonds(cfg, cells, pairs)
    return cells, bonds, trigger_plan(cfg, cells)


def report(cfg, cells, bonds, plan):
    volumes = [c["volume"] for c in cells]
    dt = substep_seconds(cfg, cfg["trigger"]["frame"])
    thresholds = sorted(b["threshold"] for b in bonds) or [0.0]
    weak = static_load_warnings(cfg, cells, bonds)
    out = {
        "name": cfg["name"],
        "fragments": len(cells),
        "bonds": sum(1 for b in bonds if b["a"] >= 0),
        "anchor_bonds": sum(1 for b in bonds if b["a"] < 0),
        "total_mass_kg": round(sum(masses(cells, cfg["material"]["density"])), 1),
        "smallest_fragment_m": round(min(volumes) ** (1 / 3), 4),
        "substep_ms": round(dt * 1000, 3),
        "threshold_impulse_median_ns": round(thresholds[len(thresholds) // 2], 3),
        "threshold_force_median_n": round(thresholds[len(thresholds) // 2] / dt, 1),
        "simulated_seconds": round(simulated_seconds(cfg), 3),
        "fragments_too_weak_to_hang": len(weak),
    }
    if plan["projectile"]:
        travel = plan["projectile"]["travel_per_frame"]
        out["projectile_travel_per_frame_m"] = round(travel, 3)
        out["projectile_travel_per_substep_m"] = round(travel / cfg["substeps"], 4)
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", type=Path, required=True, help="shot JSON; missing keys take defaults")
    parser.add_argument("--out", type=Path, help="write config, bonds and keyframe plan as JSON")
    args = parser.parse_args(argv)
    try:
        cfg = load_config(json.loads(args.config.read_text(encoding="utf-8")))
        cells, bonds, plan = prepare(cfg)
    except (OSError, ValueError) as problem:
        print(f"shot: {problem}", file=sys.stderr)
        return 2
    print(json.dumps(report(cfg, cells, bonds, plan), indent=2))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps({"config": cfg, "bonds": bonds, "plan": plan}), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
