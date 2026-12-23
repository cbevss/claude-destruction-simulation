#!/usr/bin/env python3
"""Fragment budget: how many pieces a shot can show, and roughly what they cost to bake.

Two limits decide the count. The camera: a fragment narrower than a few pixels reads as
noise and is cheaper as a particle chip. This limit is generous, because it counts pieces
buried inside the object. The solver, which decides most shots: cost grows with bodies plus bonds,
times frames, times substeps.

    python budget.py --size 2 0.2 1.4 --distance 4.5 --lens 45 --width 1920 --frames 72
    python budget.py --size 2 0.2 1.4 --distance 4.5 --lens 45 --width 1920 --count 400 \
        --calibration bake-calibration.json

Bake times are only predicted from measurements. Make your own with blender_destroy.py
(report.json holds fragments, bonds and bake_seconds) and pass them with --calibration.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

BONDS_PER_FRAGMENT = 4.5  # box targets measured 3.4 to 6.9; raise for large uniform fractures


def pixels_per_metre(distance, lens, width, sensor=36.0):
    """Pinhole projection, horizontal sensor fit."""
    if min(distance, lens, width, sensor) <= 0:
        raise ValueError("distance, lens, width and sensor must be positive")
    return width * lens / (sensor * distance)


def equivalent_diameter(volume):
    return (6.0 * volume / math.pi) ** (1.0 / 3.0)


def visible_limit(volume, ppm, min_pixels=12.0):
    """Most fragments whose average equivalent diameter still spans min_pixels."""
    diameter = min_pixels / ppm
    return max(2, int(volume / (math.pi / 6.0 * diameter ** 3)))


def fit_cost(samples):
    """Fit seconds = a * work ** b to measured bakes; work = (bodies + bonds) * frames * substeps.

    Bake time grows faster than the work, because contacts multiply with fragment count.
    With one distinct work size the exponent is taken as 1.
    """
    points = [(math.log((s["fragments"] + s["bonds"]) * s["frames"] * s["substeps"]), math.log(s["seconds"]))
              for s in samples if s["seconds"] > 0 and s["fragments"] + s["bonds"] > 0]
    if not points:
        raise ValueError("calibration needs at least one sample with non-zero work and time")
    mean_x = sum(x for x, _ in points) / len(points)
    mean_y = sum(y for _, y in points) / len(points)
    spread = sum((x - mean_x) ** 2 for x, _ in points)
    exponent = sum((x - mean_x) * (y - mean_y) for x, y in points) / spread if spread > 1e-12 else 1.0
    return math.exp(mean_y - exponent * mean_x), exponent


def bake_seconds(cost, fragments, bonds, frames, substeps):
    scale, exponent = cost
    return scale * ((fragments + bonds) * frames * substeps) ** exponent


def solver_limit(cost, frames, substeps, seconds):
    """Most fragments whose predicted bake stays within `seconds`."""
    scale, exponent = cost
    work = (seconds / scale) ** (1.0 / exponent)
    return max(2, int(work / (frames * substeps * (1 + BONDS_PER_FRAGMENT))))


def estimate(size, distance, lens, width, frames=48, substeps=20, count=None, min_pixels=12.0,
             sensor=36.0, samples=None, bake_budget=60.0):
    volume = size[0] * size[1] * size[2]
    ppm = pixels_per_metre(distance, lens, width, sensor)
    limit = visible_limit(volume, ppm, min_pixels)
    affordable = None
    if samples:
        affordable = solver_limit(fit_cost(samples), frames, substeps, bake_budget)
    count = count or min(limit, affordable or 250, 250)
    bonds = round(count * BONDS_PER_FRAGMENT)
    mean = equivalent_diameter(volume / count)
    out = {
        "pixels_per_metre": round(ppm, 1),
        "visible_fragment_limit": limit,
        "fragments": count,
        "bonds_estimate": bonds,
        "mean_fragment_m": round(mean, 4),
        "mean_fragment_px": round(mean * ppm, 1),
        "constraint_objects_and_bodies": count + bonds,
        "trajectory_floats": count * frames * 7,
        "advice": [],
    }
    if count > limit:
        out["advice"].append(f"fragments average under {min_pixels:g} px; use {limit} or fewer and add chips")
    if count > 1500:
        out["advice"].append("split the shot: a hero simulation near the impact and a static or coarse remainder")
    if mean < 0.05:
        out["advice"].append("pieces under 5 cm jitter in Bullet; raise substeps or move them to particle chips")
    if samples:
        cost = fit_cost(samples)
        out["bake_seconds_estimate"] = round(bake_seconds(cost, count, bonds, frames, substeps), 1)
        out["solver_fragment_limit"] = affordable
        out["calibration_samples"] = len(samples)
        out["cost_exponent"] = round(cost[1], 2)
        largest = max(s["fragments"] for s in samples)
        if max(count, affordable) > largest:
            out["advice"].append(f"estimates above {largest} fragments extrapolate beyond the calibration")
        if count > affordable:
            out["advice"].append(f"predicted bake exceeds {bake_budget:g} s; use {affordable} or fewer")
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--size", type=float, nargs=3, required=True, metavar=("X", "Y", "Z"))
    parser.add_argument("--distance", type=float, required=True, help="camera to target, metres")
    parser.add_argument("--lens", type=float, default=50.0, help="focal length, mm")
    parser.add_argument("--sensor", type=float, default=36.0, help="sensor width, mm")
    parser.add_argument("--width", type=int, default=1920, help="render width, px")
    parser.add_argument("--frames", type=int, default=48)
    parser.add_argument("--substeps", type=int, default=20)
    parser.add_argument("--count", type=int, help="fragment count to test; default is the recommendation")
    parser.add_argument("--min-pixels", type=float, default=12.0, help="smallest average fragment, px")
    parser.add_argument("--calibration", type=Path, help="JSON with a 'samples' list of measured bakes")
    parser.add_argument("--bake-budget", type=float, default=60.0, help="longest acceptable bake in seconds")
    args = parser.parse_args(argv)
    try:
        samples = None
        if args.calibration:
            samples = json.loads(args.calibration.read_text(encoding="utf-8"))["samples"]
        result = estimate(args.size, args.distance, args.lens, args.width, args.frames, args.substeps,
                          args.count, args.min_pixels, args.sensor, samples, args.bake_budget)
    except (OSError, KeyError, ValueError) as problem:
        print(f"budget: {problem}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
