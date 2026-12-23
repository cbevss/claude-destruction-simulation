#!/usr/bin/env python3
"""Read a baked trajectory file: check stability, list bond breaks and hard hits.

The trajectory JSON is written by blender_destroy.py (or bake_driver.py) and holds, per
frame, the position and rotation of every fragment. From it this tool reports

    - faults: movement before the trigger, runaway speed, fragments under the floor
    - breaks: the frame at which each bond first opens
    - hits:   sudden velocity changes, as impulse in N.s, for sound and dust
    - a cue sheet (CSV) with frame, time and strength for the sound department

    python events.py --trajectories traj.json --cues cues.csv --strict

Exit code 1 with --strict when a fault is found.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path

GRAVITY = 9.81


def rotate(q, v):
    """Rotate vector v by unit quaternion q = (w, x, y, z)."""
    w, x, y, z = q
    tx = 2 * (y * v[2] - z * v[1])
    ty = 2 * (z * v[0] - x * v[2])
    tz = 2 * (x * v[1] - y * v[0])
    return (v[0] + w * tx + y * tz - z * ty,
            v[1] + w * ty + z * tx - x * tz,
            v[2] + w * tz + x * ty - y * tx)


def conjugate(q):
    return (q[0], -q[1], -q[2], -q[3])


def carried(point, rest, pose):
    """Where a point fixed to a body ends up when the body moves from rest to pose."""
    local = rotate(conjugate(rest[1]), [point[k] - rest[0][k] for k in range(3)])
    moved = rotate(pose[1], local)
    return [pose[0][k] + moved[k] for k in range(3)]


def bond_breaks(data, tolerance=0.01):
    """First frame at which the two sides of each bond separate by more than tolerance."""
    frames = data["frames"]
    rest = frames[0]["bodies"]
    open_bonds = dict(enumerate(data.get("bonds", [])))
    breaks = []
    for frame in frames[1:]:
        bodies = frame["bodies"]
        for key, bond in list(open_bonds.items()):
            point = bond["point"]
            b = carried(point, rest[bond["b"]], bodies[bond["b"]])
            a = point if bond["a"] < 0 else carried(point, rest[bond["a"]], bodies[bond["a"]])
            if math.dist(a, b) > tolerance:
                breaks.append({"frame": frame["frame"], "bond": key, "point": b, "area": bond["area"],
                               "a": bond["a"], "b": bond["b"]})
                del open_bonds[key]
    return breaks


def velocities(data):
    """Per frame, per body velocity in metres per simulated second."""
    frames = data["frames"]
    out = [[(0.0, 0.0, 0.0)] * len(frames[0]["bodies"])]
    for previous, frame in zip(frames, frames[1:]):
        dt = frame["time_scale"] / data["fps"]
        out.append([tuple((b[0][k] - a[0][k]) / dt for k in range(3))
                    for a, b in zip(previous["bodies"], frame["bodies"])])
    return out


def hits(data, minimum_impulse=1.0, after=0, minimum_speed_change=1.5):
    """Sudden decelerations, as impulse = mass * delta v.

    Gravity is removed first. The speed-change floor matters: a body at rest also
    "resists gravity" by one frame of g (0.41 m/s at 24 fps), which is not a hit.
    """
    v = velocities(data)
    frames = data["frames"]
    mass = data["mass"]
    out = []
    for i in range(2, len(frames)):
        frame = frames[i]
        if frame["frame"] <= after:
            continue
        dt = frame["time_scale"] / data["fps"]
        for n, m in enumerate(mass):
            dv = [v[i][n][k] - v[i - 1][n][k] for k in range(3)]
            dv[2] += GRAVITY * dt
            change = math.hypot(*dv)
            # only deceleration counts; being launched by the trigger does not
            if change < minimum_speed_change or math.hypot(*v[i][n]) >= math.hypot(*v[i - 1][n]):
                continue
            impulse = m * change
            if impulse >= minimum_impulse:
                out.append({"frame": frame["frame"], "body": n, "impulse": impulse,
                            "point": list(frame["bodies"][n][0])})
    return out


def faults(data, max_speed=80.0, floor=0.0, floor_tolerance=0.05, quiet_tolerance=0.002):
    v = velocities(data)
    frames = data["frames"]
    trigger = data["trigger_frame"]
    rest = frames[0]["bodies"]
    found = []
    # bodies listed as kinematic in a frame follow keys, so their motion is intended
    early = max((math.dist(rest[n][0], body[0]) for f in frames if f["frame"] < trigger - 1
                 for n, body in enumerate(f["bodies"]) if n not in f.get("kinematic", ())), default=0.0)
    if early > quiet_tolerance:
        found.append(f"fragments moved {early:.3f} m before the trigger frame")
    speeds = [math.hypot(*vec) for row in v for vec in row]
    top = max(speeds, default=0.0)
    if not all(math.isfinite(s) for s in speeds):
        found.append("non-finite positions")
    elif top > max_speed:
        found.append(f"peak speed {top:.1f} m/s exceeds {max_speed} m/s (explosion)")
    sunk = sum(1 for body in frames[-1]["bodies"] if body[0][2] < floor - floor_tolerance)
    if sunk:
        found.append(f"{sunk} fragments ended below the floor (tunnelling)")
    return found, {"peak_speed_ms": round(top, 2), "early_motion_m": round(early, 4),
                   "below_floor": sunk}


def analyse(data, max_speed=80.0, minimum_impulse=None):
    if minimum_impulse is None:  # scale the floor with the object: 0.2 percent of its mass, N.s
        minimum_impulse = max(0.02, 0.002 * sum(data["mass"]))
    problems, numbers = faults(data, max_speed=max_speed)
    broken = bond_breaks(data)
    impacts = hits(data, minimum_impulse, after=data["trigger_frame"])
    total = len(data.get("bonds", []))
    final = velocities(data)[-1]
    moving = sum(1 for vec in final if math.hypot(*vec) > 0.5)
    summary = dict(numbers, bonds=total, bonds_broken=len(broken),
                   broken_fraction=round(len(broken) / total, 3) if total else 0.0,
                   first_break_frame=min((b["frame"] for b in broken), default=None),
                   hits=len(impacts), still_moving_at_end=moving, faults=problems)
    return summary, broken, impacts


def cue_sheet(data, broken, impacts):
    """One row per frame and kind, strongest first within a frame."""
    rows = {}
    for item in broken:
        row = rows.setdefault((item["frame"], "break"), {"count": 0, "strength": 0.0, "x": 0.0, "z": 0.0})
        row["count"] += 1
        row["strength"] += item["area"]
        row["x"] += item["point"][0]
        row["z"] += item["point"][2]
    for item in impacts:
        row = rows.setdefault((item["frame"], "hit"), {"count": 0, "strength": 0.0, "x": 0.0, "z": 0.0})
        row["count"] += 1
        row["strength"] += item["impulse"]
        row["x"] += item["point"][0]
        row["z"] += item["point"][2]
    out = []
    for (frame, kind), row in sorted(rows.items()):
        out.append({"frame": frame, "seconds": round((frame - 1) / data["fps"], 3), "kind": kind,
                    "count": row["count"], "strength": round(row["strength"], 3),
                    "unit": "m2 opened" if kind == "break" else "N.s",
                    "x": round(row["x"] / row["count"], 2), "height": round(row["z"] / row["count"], 2)})
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--trajectories", type=Path, required=True)
    parser.add_argument("--cues", type=Path, help="write the sound cue sheet CSV here")
    parser.add_argument("--max-speed", type=float, default=80.0, help="metres per simulated second")
    parser.add_argument("--min-impulse", type=float, help="smallest hit to list, N.s; default scales with total mass")
    parser.add_argument("--strict", action="store_true", help="exit 1 when a fault is found")
    args = parser.parse_args(argv)
    try:
        data = json.loads(args.trajectories.read_text(encoding="utf-8"))
        summary, broken, impacts = analyse(data, args.max_speed, args.min_impulse)
    except (OSError, ValueError, KeyError) as problem:
        print(f"events: cannot read trajectories: {problem!r}", file=sys.stderr)
        return 2
    if args.cues:
        args.cues.parent.mkdir(parents=True, exist_ok=True)
        rows = cue_sheet(data, broken, impacts)
        with args.cues.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, ["frame", "seconds", "kind", "count", "strength", "unit", "x", "height"])
            writer.writeheader()
            writer.writerows(rows)
    print(json.dumps(summary, indent=2))
    return 1 if args.strict and summary["faults"] else 0


if __name__ == "__main__":
    sys.exit(main())
