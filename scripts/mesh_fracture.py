"""Voronoi-fracture any closed mesh in background Blender by bisecting it cell by cell.

Each fragment is a copy of the source cut by the bisector planes of one Voronoi cell,
with the openings triangulated as interior faces (material slot 1). Because a fragment
never leaves its convex cell, the convex hulls Bullet builds cannot overlap each other,
even when the source is concave or hollow. Loose islands become separate fragments.

    blender -b -t 4 --factory-startup --python-exit-code 1 --python mesh_fracture.py -- \
        --shape vase --count 80 --impact 0 -0.2 0.3 --seed 5 --report vase.json

The source must be closed (manifold); open meshes are rejected. Coordinates are local to
the centre of the source's bounding box. Exit code 1 when volume is not conserved.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import bmesh  # noqa: E402
import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402

import voronoi  # noqa: E402

SHAPES = ("vase", "torus", "lshape", "sphere")
WELD = 5e-5  # metres; vertices closer than this are one point


def lathe(profile, segments=48):
    """Closed solid of revolution from a closed (radius, height) profile with radius > 0."""
    bm = bmesh.new()
    rings = [[bm.verts.new((r * math.cos(2 * math.pi * s / segments), r * math.sin(2 * math.pi * s / segments), z))
              for r, z in profile] for s in range(segments)]
    n = len(profile)
    for s in range(segments):
        a, b = rings[s], rings[(s + 1) % segments]
        for i in range(n):
            bm.faces.new((a[i], b[i], b[(i + 1) % n], a[(i + 1) % n]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def primitive(shape):
    if shape == "vase":  # hollow wall with a solid foot; the axis is a 4 mm pinhole
        outer = [(0.16, 0.0), (0.24, 0.10), (0.27, 0.24), (0.22, 0.40), (0.12, 0.52), (0.11, 0.62), (0.15, 0.68)]
        inner = [(0.135, 0.68), (0.095, 0.62), (0.105, 0.52), (0.205, 0.40), (0.255, 0.24), (0.225, 0.11),
                 (0.15, 0.03)]
        return lathe([(0.002, 0.0)] + outer + inner + [(0.002, 0.03)])
    if shape == "torus":
        profile = [(0.5 + 0.15 * math.cos(a), 0.15 * math.sin(a)) for a in
                   (2 * math.pi * i / 20 for i in range(20))]
        return lathe(profile)
    if shape == "sphere":
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=4, radius=0.4)
        return bm
    if shape == "lshape":
        bm = bmesh.new()
        outline = [(0, 0), (1.2, 0), (1.2, 0.4), (0.4, 0.4), (0.4, 1.2), (0, 1.2)]
        face = bm.faces.new([bm.verts.new((x, 0.0, z)) for x, z in outline])
        out = bmesh.ops.extrude_face_region(bm, geom=[face])
        bmesh.ops.translate(bm, vec=(0, 0.25, 0),
                            verts=[v for v in out["geom"] if isinstance(v, bmesh.types.BMVert)])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        return bm
    raise ValueError(f"shape must be one of {SHAPES}")


def load_source(shape=None, blend=None, name=None):
    """Return (bmesh centred on its bounding box, size). From a primitive or a .blend object."""
    if blend:
        path = Path(blend).resolve()
        if bpy.data.filepath and Path(bpy.data.filepath).resolve() == path:
            obj = bpy.data.objects.get(name)  # Blender cannot append from the open file
            if obj is None:
                raise ValueError(f"object {name!r} not in the file; found {sorted(o.name for o in bpy.data.objects)}")
        else:
            with bpy.data.libraries.load(str(path)) as (src, dst):
                if name not in src.objects:
                    raise ValueError(f"object {name!r} not in the file; found {sorted(src.objects)}")
                dst.objects = [name]
            obj = dst.objects[0]
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bm.transform(obj.matrix_basis)  # bake object scale and rotation into the vertices
    else:
        bm = primitive(shape)
    open_edges = sum(1 for e in bm.edges if len(e.link_faces) != 2)
    if open_edges:
        raise ValueError(f"source is not closed: {open_edges} edges without exactly two faces")
    lo = [min(v.co[k] for v in bm.verts) for k in range(3)]
    hi = [max(v.co[k] for v in bm.verts) for k in range(3)]
    middle = Vector([(lo[k] + hi[k]) / 2 for k in range(3)])
    for v in bm.verts:
        v.co -= middle
    return bm, [hi[k] - lo[k] for k in range(3)]


def surface_seeds(bm, count, impact, seed, focus=0.6, falloff=2.0):
    """Seeds on the surface, denser near the impact. Right for shells, where volume seeds miss."""
    rng = random.Random(seed)
    work = bm.copy()
    bmesh.ops.triangulate(work, faces=work.faces)
    triangles = [[v.co.copy() for v in f.verts] for f in work.faces]
    areas = [f.calc_area() for f in work.faces]
    work.free()

    def sample():
        a, b, c = rng.choices(triangles, weights=areas)[0]
        u, v = rng.random(), rng.random()
        if u + v > 1:
            u, v = 1 - u, 1 - v
        return a + (b - a) * u + (c - a) * v

    reach = max((p - Vector(impact)).length for tri in triangles for p in tri)
    spacing = 0.45 * math.sqrt(sum(areas) / 2 / count)
    points, tries = [], 0
    while len(points) < count:
        p = sample()
        tries += 1
        near = len(points) < count * focus
        if near and rng.random() > (1 - (p - Vector(impact)).length / reach) ** (falloff * 2):
            if tries < count * 400:
                continue
        if all((p - q).length >= spacing * (0.35 if near else 1.0) for q in points):
            points.append(p)
        elif tries > count * 100:
            spacing *= 0.9
    return [tuple(p) for p in points]


def cut(source, cell):
    """Source mesh restricted to one cell; face layer 'tag' holds the neighbour id or -1."""
    bm = source.copy()
    layer = bm.faces.layers.int.new("tag")
    for f in bm.faces:
        f[layer] = -1
        f.material_index = 0
    for neighbour, (normal, offset) in cell["planes"].items():
        no = Vector(normal)
        geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
        bmesh.ops.bisect_plane(bm, geom=geom, dist=1e-6, plane_co=no * offset, plane_no=no, clear_outer=True)
        if not bm.faces:
            break
        # vertices almost on the plane leave zero-length edges that make the fill fail
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=WELD)
        # slivers left by a plane grazing a vertex become edges shared by four faces
        bmesh.ops.dissolve_degenerate(bm, dist=WELD, edges=bm.edges)
        rim = [e for e in bm.edges if e.is_boundary]
        if rim:
            # scanfill keeps holes open, so a ring-shaped section (hollow object) caps correctly
            filled = bmesh.ops.triangle_fill(bm, edges=rim, use_beauty=True, use_dissolve=False, normal=no)
            for f in (g for g in filled["geom"] if isinstance(g, bmesh.types.BMFace)):
                f[layer] = neighbour
                f.material_index = 1
                f.smooth = False
    if bm.faces:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def islands(bm):
    seen, groups = set(), []
    for start in bm.faces:
        if start in seen:
            continue
        stack, group = [start], []
        seen.add(start)
        while stack:
            face = stack.pop()
            group.append(face)
            for edge in face.edges:
                for other in edge.link_faces:
                    if other not in seen:
                        seen.add(other)
                        stack.append(other)
        groups.append(group)
    return groups


def fragments(source, cells, min_volume=1e-7):
    """Cut every cell and return pieces in the same structure voronoi.py uses."""
    layer_name = "tag"
    pieces = []
    for cell in cells:
        bm = cut(source, cell)
        layer = bm.faces.layers.int.get(layer_name)
        for group in islands(bm):
            faces = [(f[layer], [tuple(v.co) for v in f.verts]) for f in group]
            volume, centroid = voronoi.volume_centroid(faces)
            if volume < min_volume:
                continue
            pieces.append({"cell": cell["id"], "faces": faces, "volume": volume, "centroid": centroid,
                           "planes": cell["planes"]})
        bm.free()
    return pieces


def bonds_from_pieces(pieces, tolerance=1e-3):
    """Bonds only where two pieces really share a cut face: matching area centroids."""
    caps = {}
    for n, piece in enumerate(pieces):
        for tag, points in piece["faces"]:
            if tag < 0:
                continue
            area = voronoi.polygon_area(points)
            entry = caps.setdefault((n, tag), [0.0, [0.0, 0.0, 0.0]])
            entry[0] += area
            for k in range(3):
                entry[1][k] += area * sum(p[k] for p in points) / len(points)
    by_cell = {}
    for (n, tag), (area, weighted) in caps.items():
        if area > 0:
            by_cell.setdefault((pieces[n]["cell"], tag), []).append((n, area, [w / area for w in weighted]))
    bonds = []
    for (cell, other), side in sorted(by_cell.items()):
        if cell > other:
            continue
        for a, area, centre in side:
            for b, area_b, centre_b in by_cell.get((other, cell), []):
                if math.dist(centre, centre_b) < tolerance + 0.02 * math.sqrt(area):
                    bonds.append({"a": a, "b": b, "area": min(area, area_b), "centre": centre})
    return bonds


def open_fragments(pieces):
    """Number of pieces whose welded mesh has an edge without exactly two faces."""
    leaks = 0
    for piece in pieces:
        uses = {}
        for _, face in voronoi.weld(piece["faces"])[1]:
            for a, b in zip(face, face[1:] + face[:1]):
                key = (min(a, b), max(a, b))
                uses[key] = uses.get(key, 0) + 1
        leaks += any(count != 2 for count in uses.values())
    return leaks


def fracture_mesh(bm, size, count, impact, seed, focus=0.7, falloff=2.0, seeding="surface"):
    if seeding == "surface":
        seeds = surface_seeds(bm, count, impact, seed, focus, falloff)
    else:
        seeds = voronoi.seed_points([-s / 2 for s in size], [s / 2 for s in size], count, "impact",
                                    tuple(impact), seed, focus=focus, falloff=falloff)
    pad = [s / 2 * 1.01 for s in size]
    cells = voronoi.voronoi_cells(seeds, [-p for p in pad], pad)
    return fragments(bm, cells)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(prog="mesh_fracture.py", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--shape", choices=SHAPES, default="vase")
    p.add_argument("--blend", type=Path, help="take the source from this .blend instead")
    p.add_argument("--object", help="object name inside --blend")
    p.add_argument("--count", type=int, default=60)
    p.add_argument("--impact", type=float, nargs=3, default=(0.0, 0.0, 0.0))
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--focus", type=float, default=0.7, help="share of seeds near the impact; match target.focus")
    p.add_argument("--falloff", type=float, default=2.0, help="how tightly they pack; match target.falloff")
    p.add_argument("--seeding", choices=("surface", "volume"), default="surface")
    p.add_argument("--report", type=Path, help="write the JSON report here")
    p.add_argument("--save", type=Path, help="save a .blend holding the fragments")
    try:
        args = p.parse_args(argv)
    finally:
        # Blender exits without flushing Python's buffers, which loses --help when piped
        sys.stdout.flush()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    try:
        source, size = load_source(args.shape, args.blend, args.object)
    except (ValueError, OSError) as problem:
        print(f"mesh_fracture: {problem}", file=sys.stderr)
        sys.exit(2)
    total = source.calc_volume(signed=False)
    pieces = fracture_mesh(source, size, args.count, args.impact, args.seed, args.focus, args.falloff,
                           args.seeding)
    got = sum(piece["volume"] for piece in pieces)
    for n, piece in enumerate(pieces):
        verts, welded = voronoi.weld(piece["faces"])
        faces = [face for _, face in welded]
        mesh = bpy.data.meshes.new(f"piece_{n:04d}")
        mesh.from_pydata(verts, [], faces)
        bpy.context.scene.collection.objects.link(bpy.data.objects.new(mesh.name, mesh))
    report = {"source": str(args.object or args.shape), "size": [round(s, 4) for s in size],
              "cells_requested": args.count, "fragments": len(pieces), "bonds": len(bonds_from_pieces(pieces)),
              "source_volume_m3": round(total, 6), "volume_error": abs(got - total) / total,
              "fragments_not_closed": open_fragments(pieces), "blender": bpy.app.version_string}
    if args.report:
        args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("MESHFRACTURE " + json.dumps(report), flush=True)
    if args.save:
        bpy.ops.wm.save_as_mainfile(filepath=str(args.save.resolve()))
    if report["volume_error"] > 0.005:
        sys.exit(1)


if __name__ == "__main__":
    main()
