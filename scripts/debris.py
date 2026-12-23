#!/usr/bin/env python3
"""Secondary debris: ballistic chips and dust puffs placed where bonds actually broke.

Chips are not rigid bodies. Each one is integrated with gravity and linear drag, stops
on the floor, and is keyframed by blender_destroy.py, so hundreds cost almost nothing
and never disturb the main simulation.

    python debris.py --trajectories traj.json --out debris.json --max-chips 300 --seed 3
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
from pathlib import Path

try:
    from . import events
except ImportError:
    import events

GRAVITY = 9.81


def step(position, velocity, dt, drag, floor, radius):
    """One exact linear-drag step: dv/dt = g - drag * v."""
    gravity = (0.0, 0.0, -GRAVITY)
    if drag > 0:
        decay = math.exp(-drag * dt)
        terminal = [g / drag for g in gravity]
        new_v = [terminal[k] + (velocity[k] - terminal[k]) * decay for k in range(3)]
        new_p = [position[k] + terminal[k] * dt + (velocity[k] - terminal[k]) * (1 - decay) / drag
                 for k in range(3)]
    else:
        new_v = [velocity[k] + gravity[k] * dt for k in range(3)]
        new_p = [position[k] + velocity[k] * dt + 0.5 * gravity[k] * dt * dt for k in range(3)]
    if new_p[2] <= floor + radius:
        new_p[2] = floor + radius
        new_v = [new_v[0] * 0.3, new_v[1] * 0.3, abs(new_v[2]) * 0.2 if abs(new_v[2]) > 1.0 else 0.0]
    return new_p, new_v


def chips(data, broken, per_break=1, maximum=250, size=0.025, speed=1.8, drag=1.2, seed=0, floor=0.0):
    """Chip tracks: {"start": frame, "radius": r, "positions": [...one per frame...]}."""
    rng = random.Random(seed)
    if per_break <= 0 or maximum <= 0 or not broken:
        return []
    velocity = events.velocities(data)
    frames = data["frames"]
    first = frames[0]["frame"]
    wanted = []
    for item in broken:
        wanted.extend([item] * per_break)
    if len(wanted) > maximum:
        wanted = rng.sample(wanted, maximum)
        wanted.sort(key=lambda item: (item["frame"], item["bond"]))
    out = []
    for item in wanted:
        i = item["frame"] - first
        parent = velocity[i][item["b"]]
        direction = [rng.gauss(0, 1) for _ in range(3)]
        length = math.hypot(*direction) or 1.0
        v = [parent[k] * rng.uniform(0.6, 1.2) + direction[k] / length * speed * rng.random() for k in range(3)]
        v[2] += speed * 0.4 * rng.random()
        # skewed towards small: many fine chips, few large ones
        radius = size * (0.35 + 1.3 * rng.random() ** 3)
        p = list(item["point"])
        track = [[round(c, 4) for c in p]]
        for frame in frames[i + 1:]:
            p, v = step(p, v, frame["time_scale"] / data["fps"], drag * rng.uniform(0.95, 1.05), floor, radius)
            track.append([round(c, 4) for c in p])
        out.append({"start": item["frame"], "radius": radius, "spin": [rng.uniform(-9, 9) for _ in range(3)],
                    "positions": track})
    return out


def puffs(broken, count=6, seed=0, spacing=0.3):
    """Dust sources: the largest new openings, kept apart so puffs do not stack."""
    rng = random.Random(seed + 17)
    chosen = []
    for item in sorted(broken, key=lambda b: (b["frame"], -b["area"], b["bond"])):
        if len(chosen) >= count:
            break
        if all(math.dist(item["point"], other["point"]) >= spacing for other in chosen):
            chosen.append({"frame": item["frame"], "point": [round(c, 4) for c in item["point"]],
                           "radius": 0.08 + math.sqrt(item["area"]) * rng.uniform(0.8, 1.4)})
    return chosen


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--trajectories", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--per-break", type=int, default=1)
    parser.add_argument("--max-chips", type=int, default=250)
    parser.add_argument("--size", type=float, default=0.025, help="typical chip radius in metres")
    parser.add_argument("--speed", type=float, default=1.8, help="scatter speed, m/s")
    parser.add_argument("--drag", type=float, default=1.2, help="linear drag, 1/s")
    parser.add_argument("--puffs", type=int, default=6)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args(argv)
    try:
        data = json.loads(args.trajectories.read_text(encoding="utf-8"))
        broken = events.bond_breaks(data)
        result = {"chips": chips(data, broken, args.per_break, args.max_chips, args.size, args.speed,
                                 args.drag, args.seed),
                  "puffs": puffs(broken, args.puffs, args.seed)}
    except (OSError, ValueError, KeyError) as problem:
        print(f"debris: cannot read trajectories: {problem!r}", file=sys.stderr)
        return 2
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result), encoding="utf-8")
    print(json.dumps({"chips": len(result["chips"]), "puffs": len(result["puffs"])}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
