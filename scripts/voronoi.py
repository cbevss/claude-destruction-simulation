#!/usr/bin/env python3
"""Bounded 3D Voronoi fracture cells, seeded around an impact point.

Pure Python (standard library only). Each cell is the intersection of a box with the
half-spaces nearer to its own seed than to any other, so cells are convex, do not
overlap and fill the box exactly. The output lists, per cell, the faces, the
bisector planes and the neighbour that produced each face, which is what a
constraint network needs (neighbour pairs and shared areas).

Patterns
    uniform   evenly spread chunks
    impact    small fragments at the impact point, large ones far from it
    radial    spokes and rings around the impact point (glass, ceramic plates)
    grain     stretched along one axis (wood splinters, extruded stone)

    python voronoi.py --size 2 0.25 1.5 --count 120 --pattern impact \
        --impact 0 -0.125 0.2 --seed 7 --out cells.json
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
from pathlib import Path

EPS = 1e-9
PATTERNS = ("uniform", "impact", "radial", "grain")


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def mul(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def length(a):
    return math.sqrt(dot(a, a))


def unit(a):
    size = length(a)
    return mul(a, 1.0 / size) if size > 0 else (0.0, 0.0, 0.0)


# ---------------------------------------------------------------- polyhedra

def box_faces(lo, hi):
    """Faces of an axis-aligned box as (tag, [points]) wound counter-clockwise from outside."""
    x0, y0, z0 = lo
    x1, y1, z1 = hi
    return [
        (-1, [(x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0)]),
        (-2, [(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)]),
        (-3, [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)]),
        (-4, [(x0, y1, z0), (x0, y1, z1), (x1, y1, z1), (x1, y1, z0)]),
        (-5, [(x0, y0, z0), (x0, y1, z0), (x1, y1, z0), (x1, y0, z0)]),
        (-6, [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]),
    ]


def clip(faces, normal, offset, tag, tol):
    """Keep the part of a convex polyhedron where dot(normal, p) <= offset.

    normal must be unit length. Returns the new face list (empty when nothing survives).
    """
    out = []
    cut_points = []
    touched = False
    for face_tag, points in faces:
        distances = [dot(normal, p) - offset for p in points]
        if all(d <= tol for d in distances):
            out.append((face_tag, points))
            cut_points.extend(p for p, d in zip(points, distances) if abs(d) <= tol)
            continue
        touched = True
        kept = []
        for i, p in enumerate(points):
            q = points[(i + 1) % len(points)]
            dp, dq = distances[i], distances[(i + 1) % len(points)]
            if dp <= tol:
                kept.append(p)
                if abs(dp) <= tol:
                    cut_points.append(p)
            if (dp < -tol and dq > tol) or (dp > tol and dq < -tol):
                t = dp / (dp - dq)
                hit = add(p, mul(sub(q, p), t))
                kept.append(hit)
                cut_points.append(hit)
        kept = dedupe(kept, tol)
        if len(kept) >= 3:
            out.append((face_tag, kept))
    if not touched:
        return faces
    if not out:
        return []
    cap = dedupe_all(cut_points, tol * 10)
    if len(cap) >= 3:
        centre = mul(tuple(map(sum, zip(*cap))), 1.0 / len(cap))
        u = unit(sub(cap[0], centre))
        v = cross(normal, u)
        cap.sort(key=lambda p: math.atan2(dot(sub(p, centre), v), dot(sub(p, centre), u)))
        out.append((tag, cap))
    return out


def weld(faces, tolerance=1e-6):
    """Shared vertex list and index faces from (tag, points) faces.

    Vertices closer than tolerance become one. Rounding coordinates is not enough:
    two nearly equal values can round apart and leave a hole in the mesh.
    """
    verts, grid, out = [], {}, []
    for tag, points in faces:
        face = []
        for p in points:
            cell = tuple(math.floor(v / tolerance) for v in p)
            found = None
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for dz in (-1, 0, 1):
                        for index in grid.get((cell[0] + dx, cell[1] + dy, cell[2] + dz), ()):
                            if found is None and math.dist(verts[index], p) <= tolerance:
                                found = index
            if found is None:
                found = len(verts)
                verts.append(tuple(p))
                grid.setdefault(cell, []).append(found)
            if not face or (face[-1] != found and face[0] != found):
                face.append(found)
        if len(face) >= 3:
            out.append((tag, face))
    return verts, out


def dedupe(points, tol):
    out = []
    for p in points:
        if not out or length(sub(p, out[-1])) > tol:
            out.append(p)
    if len(out) > 1 and length(sub(out[0], out[-1])) <= tol:
        out.pop()
    return out


def dedupe_all(points, tol):
    out = []
    for p in points:
        if all(length(sub(p, q)) > tol for q in out):
            out.append(p)
    return out


def polygon_area(points):
    total = (0.0, 0.0, 0.0)
    for i in range(1, len(points) - 1):
        total = add(total, cross(sub(points[i], points[0]), sub(points[i + 1], points[0])))
    return 0.5 * length(total)


def volume_centroid(faces):
    """Volume and centre of mass of a closed convex polyhedron (uniform density)."""
    if not faces:
        return 0.0, (0.0, 0.0, 0.0)
    ref = faces[0][1][0]
    volume = 0.0
    weighted = (0.0, 0.0, 0.0)
    for _, points in faces:
        a = sub(points[0], ref)
        for i in range(1, len(points) - 1):
            b, c = sub(points[i], ref), sub(points[i + 1], ref)
            tet = dot(a, cross(b, c)) / 6.0
            volume += tet
            weighted = add(weighted, mul(add(add(a, b), c), tet / 4.0))
    if abs(volume) < EPS:
        return 0.0, ref
    return volume, add(ref, mul(weighted, 1.0 / volume))


# ------------------------------------------------------------------ seeding

def inside(p, lo, hi):
    return all(lo[k] <= p[k] <= hi[k] for k in range(3))


def clamp_point(p, lo, hi):
    return tuple(min(max(p[k], lo[k]), hi[k]) for k in range(3))


def random_direction(rng):
    z = rng.uniform(-1.0, 1.0)
    phi = rng.uniform(0.0, 2.0 * math.pi)
    r = math.sqrt(1.0 - z * z)
    return (r * math.cos(phi), r * math.sin(phi), z)


def thin_axis(lo, hi):
    extents = [hi[k] - lo[k] for k in range(3)]
    return extents.index(min(extents))


def seed_points(lo, hi, count, pattern="impact", impact=None, seed=0, focus=0.7,
                falloff=2.0, radius=None, min_spacing=None, spokes=14, jitter=0.25):
    """Deterministic fracture seeds inside the box.

    focus    fraction of seeds drawn around the impact point (impact pattern)
    falloff  exponent of r = radius * u**falloff; larger packs seeds tighter
    radius   reach of the focused seeds, default half the largest extent
    """
    if count < 2:
        raise ValueError("count must be at least 2")
    if any(hi[k] - lo[k] <= 0 for k in range(3)):
        raise ValueError("every box extent must be positive")
    if pattern not in PATTERNS:
        raise ValueError(f"pattern must be one of {PATTERNS}")
    rng = random.Random(seed)
    extents = [hi[k] - lo[k] for k in range(3)]
    volume = extents[0] * extents[1] * extents[2]
    if impact is None:
        impact = tuple((lo[k] + hi[k]) / 2 for k in range(3))
    impact = clamp_point(impact, lo, hi)
    radius = radius or max(extents) / 2
    if min_spacing is None:
        min_spacing = 0.25 * (volume / count) ** (1.0 / 3.0)
        if pattern in ("impact", "radial"):
            min_spacing *= 0.3

    points = []

    def accept(p, spacing):
        if inside(p, lo, hi) and all(length(sub(p, q)) >= spacing for q in points):
            points.append(p)
            return True
        return False

    def uniform_point():
        return tuple(rng.uniform(lo[k], hi[k]) for k in range(3))

    if pattern == "radial":
        axis = thin_axis(lo, hi)
        u_axis, v_axis = [k for k in range(3) if k != axis]
        rings = max(1, round((count * focus) / spokes))
        for ring in range(1, rings + 1):
            # ring radius grows geometrically outwards: tight crazing at the centre
            r = radius * (ring / rings) ** falloff + min_spacing
            phase = rng.uniform(0, 2 * math.pi / spokes)
            for spoke in range(spokes):
                angle = phase + 2 * math.pi * spoke / spokes + rng.uniform(-jitter, jitter) * math.pi / spokes
                rr = r * (1 + rng.uniform(-jitter, jitter) * 0.5)
                p = [0.0, 0.0, 0.0]
                p[u_axis] = impact[u_axis] + rr * math.cos(angle)
                p[v_axis] = impact[v_axis] + rr * math.sin(angle)
                p[axis] = (lo[axis] + hi[axis]) / 2 + rng.uniform(-0.05, 0.05) * extents[axis]
                if len(points) < count:
                    accept(tuple(p), min_spacing)
    elif pattern == "impact":
        wanted = round(count * focus)
        tries = 0
        while len(points) < wanted and tries < wanted * 60:
            tries += 1
            r = radius * rng.random() ** falloff
            accept(add(impact, mul(random_direction(rng), r)), min_spacing)

    tries = 0
    spacing = min_spacing
    while len(points) < count:
        tries += 1
        if tries > 200:
            spacing *= 0.7
            tries = 0
        p = uniform_point()
        if pattern == "radial":
            axis = thin_axis(lo, hi)
            p = tuple((lo[k] + hi[k]) / 2 if k == axis else p[k] for k in range(3))
        accept(p, spacing)
    return points[:count]


# -------------------------------------------------------------------- cells

def voronoi_cells(seeds, lo, hi):
    """One convex cell per seed, clipped to the box. Cell ids match seed indices."""
    size = max(hi[k] - lo[k] for k in range(3))
    tol = size * 1e-9
    cells = []
    for i, p in enumerate(seeds):
        faces = box_faces(lo, hi)
        planes = {}
        order = sorted((j for j in range(len(seeds)) if j != i), key=lambda j: length(sub(seeds[j], p)))
        reach = max(length(sub(v, p)) for _, pts in faces for v in pts)
        for j in order:
            delta = sub(seeds[j], p)
            gap = length(delta)
            if gap <= tol:
                raise ValueError(f"seeds {i} and {j} coincide")
            if gap / 2 > reach:
                break  # no farther seed can cut this cell
            normal = mul(delta, 1.0 / gap)
            offset = dot(normal, mul(add(p, seeds[j]), 0.5))
            clipped = clip(faces, normal, offset, j, tol)
            if clipped is not faces:
                faces = clipped
                planes[j] = (normal, offset)
                if not faces:
                    break
                reach = max(length(sub(v, p)) for _, pts in faces for v in pts)
        volume, centroid = volume_centroid(faces)
        cells.append({"id": i, "seed": p, "faces": faces, "planes": planes,
                      "volume": volume, "centroid": centroid})
    return cells


def adjacency(cells, min_area=0.0):
    """Unique neighbour pairs with shared face area, face centre and normal (from a to b)."""
    pairs = {}
    for cell in cells:
        for tag, points in cell["faces"]:
            if tag < 0:
                continue
            a, b = sorted((cell["id"], tag))
            area = polygon_area(points)
            centre = mul(tuple(map(sum, zip(*points))), 1.0 / len(points))
            if (a, b) not in pairs or area > pairs[(a, b)]["area"]:
                delta = unit(sub(cells[b]["seed"], cells[a]["seed"]))
                pairs[(a, b)] = {"a": a, "b": b, "area": area, "centre": centre, "normal": delta}
    return [pairs[key] for key in sorted(pairs) if pairs[key]["area"] > min_area]


def fracture(size, count, pattern="impact", impact=None, seed=0, stretch=(1.0, 1.0, 1.0), **options):
    """Fracture a box of the given size, centred on the origin.

    stretch elongates cells: the diagram is built in a space divided by stretch and
    mapped back, which keeps cells convex and space-filling (used by 'grain').
    """
    if any(s <= 0 for s in size) or any(s <= 0 for s in stretch):
        raise ValueError("size and stretch values must be positive")
    if pattern == "grain" and tuple(stretch) == (1.0, 1.0, 1.0):
        stretch = (6.0, 1.0, 1.0)
    lo = tuple(-size[k] / 2 / stretch[k] for k in range(3))
    hi = tuple(size[k] / 2 / stretch[k] for k in range(3))
    local_impact = None if impact is None else tuple(impact[k] / stretch[k] for k in range(3))
    seeds = seed_points(lo, hi, count, pattern, local_impact, seed, **options)
    cells = voronoi_cells(seeds, lo, hi)
    if tuple(stretch) != (1.0, 1.0, 1.0):
        cells = [stretch_cell(c, stretch) for c in cells]
    return [c for c in cells if c["faces"]]


def stretch_cell(cell, s):
    def scale(p):
        return (p[0] * s[0], p[1] * s[1], p[2] * s[2])

    faces = [(tag, [scale(p) for p in pts]) for tag, pts in cell["faces"]]
    planes = {}
    for j, (n, d) in cell["planes"].items():
        m = (n[0] / s[0], n[1] / s[1], n[2] / s[2])  # planes transform by the inverse
        size = length(m)
        planes[j] = (mul(m, 1.0 / size), d / size)
    volume, centroid = volume_centroid(faces)
    return {"id": cell["id"], "seed": scale(cell["seed"]), "faces": faces, "planes": planes,
            "volume": volume, "centroid": centroid}


# ---------------------------------------------------------------------- I/O

def to_json(cells, size, params):
    return {
        "schema": "destruction-cells/1",
        "size": list(size),
        "params": params,
        "cells": [{
            "id": c["id"],
            "seed": [round(v, 9) for v in c["seed"]],
            "volume": c["volume"],
            "centroid": [round(v, 9) for v in c["centroid"]],
            "planes": [{"neighbour": j, "normal": list(n), "offset": d} for j, (n, d) in sorted(c["planes"].items())],
            "faces": [{"neighbour": tag, "points": [[round(v, 9) for v in p] for p in pts]} for tag, pts in c["faces"]],
        } for c in cells],
        "bonds": adjacency(cells),
    }


def summary(cells, size):
    volumes = sorted(c["volume"] for c in cells)
    total = size[0] * size[1] * size[2]
    return {
        "cells": len(cells),
        "bonds": len(adjacency(cells)),
        "volume_error": abs(sum(volumes) - total) / total,
        "smallest_volume": volumes[0],
        "largest_volume": volumes[-1],
        "size_ratio": volumes[-1] / volumes[0] if volumes[0] > 0 else None,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--size", type=float, nargs=3, required=True, metavar=("X", "Y", "Z"), help="box size in metres")
    parser.add_argument("--count", type=int, default=80, help="number of fragments")
    parser.add_argument("--pattern", choices=PATTERNS, default="impact")
    parser.add_argument("--impact", type=float, nargs=3, metavar=("X", "Y", "Z"), help="impact point, box centred at origin")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--focus", type=float, default=0.7, help="share of seeds around the impact point")
    parser.add_argument("--falloff", type=float, default=2.0, help="higher packs fragments tighter at the impact")
    parser.add_argument("--radius", type=float, help="reach of the focused seeds in metres")
    parser.add_argument("--spokes", type=int, default=14, help="radial pattern only")
    parser.add_argument("--stretch", type=float, nargs=3, default=(1.0, 1.0, 1.0), help="elongation per axis")
    parser.add_argument("--out", type=Path, help="write the cell JSON here")
    args = parser.parse_args(argv)
    try:
        cells = fracture(args.size, args.count, args.pattern, args.impact, args.seed, tuple(args.stretch),
                         focus=args.focus, falloff=args.falloff, radius=args.radius, spokes=args.spokes)
    except ValueError as problem:
        print(f"voronoi: {problem}", file=sys.stderr)
        return 2
    report = summary(cells, args.size)
    if args.out:
        params = {"count": args.count, "pattern": args.pattern, "impact": args.impact, "seed": args.seed,
                  "focus": args.focus, "falloff": args.falloff, "radius": args.radius,
                  "spokes": args.spokes, "stretch": list(args.stretch)}
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(to_json(cells, args.size, params)), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if report["volume_error"] < 1e-6 else 1


if __name__ == "__main__":
    sys.exit(main())
