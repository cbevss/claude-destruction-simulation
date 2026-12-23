import json
import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import voronoi  # noqa: E402

SIZE = (2.0, 0.25, 1.5)
IMPACT = (0.3, -0.125, 0.2)


@pytest.mark.parametrize("pattern", voronoi.PATTERNS)
@pytest.mark.parametrize("seed", [0, 5])
def test_cells_fill_the_box_exactly(pattern, seed):
    cells = voronoi.fracture(SIZE, 90, pattern, IMPACT, seed)
    assert len(cells) == 90
    assert math.fsum(c["volume"] for c in cells) == pytest.approx(2.0 * 0.25 * 1.5, rel=1e-9)
    assert all(c["volume"] > 0 for c in cells)


def test_every_point_of_a_cell_is_nearest_to_its_own_seed():
    cells = voronoi.fracture(SIZE, 40, "impact", IMPACT, 2)
    seeds = [c["seed"] for c in cells]
    for cell in cells:
        own = math.dist(cell["centroid"], cell["seed"])
        assert own <= min(math.dist(cell["centroid"], s) for s in seeds) + 1e-9
        for _, points in cell["faces"]:
            for p in points:
                assert math.dist(p, cell["seed"]) <= min(math.dist(p, s) for s in seeds) + 1e-6


def test_each_cell_is_a_closed_polyhedron():
    for cell in voronoi.fracture(SIZE, 30, "uniform", seed=1):
        edges = {}
        for _, points in cell["faces"]:
            for i, p in enumerate(points):
                q = points[(i + 1) % len(points)]
                key = (tuple(round(v, 6) for v in p), tuple(round(v, 6) for v in q))
                edges[key] = edges.get(key, 0) + 1
        for (a, b), count in edges.items():
            assert count == 1 and edges.get((b, a)) == 1


def test_two_seeds_split_a_cube_in_half():
    cells = voronoi.voronoi_cells([(-0.25, 0, 0), (0.25, 0, 0)], (-0.5,) * 3, (0.5,) * 3)
    assert [c["volume"] for c in cells] == pytest.approx([0.5, 0.5])
    assert cells[0]["centroid"][0] == pytest.approx(-0.25)
    bond = voronoi.adjacency(cells)[0]
    assert bond["area"] == pytest.approx(1.0)
    assert bond["normal"] == pytest.approx((1.0, 0.0, 0.0))


def test_volume_and_centroid_of_a_box():
    volume, centroid = voronoi.volume_centroid(voronoi.box_faces((1, 2, 3), (3, 3, 7)))
    assert volume == pytest.approx(8.0)
    assert centroid == pytest.approx((2.0, 2.5, 5.0))


def test_same_seed_same_result_other_seed_differs():
    a = voronoi.fracture(SIZE, 30, "impact", IMPACT, 9)
    b = voronoi.fracture(SIZE, 30, "impact", IMPACT, 9)
    c = voronoi.fracture(SIZE, 30, "impact", IMPACT, 10)
    assert [x["seed"] for x in a] == [x["seed"] for x in b]
    assert [x["seed"] for x in a] != [x["seed"] for x in c]


def test_impact_pattern_puts_small_fragments_at_the_impact():
    cells = voronoi.fracture(SIZE, 150, "impact", IMPACT, 3)
    near = [c["volume"] for c in cells if math.dist(c["centroid"], IMPACT) < 0.3]
    far = [c["volume"] for c in cells if math.dist(c["centroid"], IMPACT) > 0.8]
    assert near and far
    assert sum(near) / len(near) < 0.3 * sum(far) / len(far)


def test_grain_cells_are_elongated():
    cells = voronoi.fracture(SIZE, 80, "grain", seed=4, stretch=(1, 1, 6))
    ratios = []
    for c in cells:
        points = [p for _, pts in c["faces"] for p in pts]
        ext = [max(p[k] for p in points) - min(p[k] for p in points) for k in (0, 2)]
        ratios.append(ext[1] / ext[0])
    assert sorted(ratios)[len(ratios) // 2] > 2.0


def test_stretched_planes_still_bound_their_cells():
    for cell in voronoi.fracture(SIZE, 30, "grain", seed=4):
        for tag, points in cell["faces"]:
            if tag >= 0:
                normal, offset = cell["planes"][tag]
                for p in points:
                    assert voronoi.dot(normal, p) == pytest.approx(offset, abs=1e-6)


@pytest.mark.parametrize("bad", [dict(count=1), dict(size=(1, 0, 1)), dict(pattern="nope")])
def test_bad_input_is_rejected(bad):
    args = {"size": (1, 1, 1), "count": 10, "pattern": "uniform", **bad}
    with pytest.raises(ValueError):
        voronoi.fracture(**args)


def test_cli_writes_cells(tmp_path, capsys):
    out = tmp_path / "cells.json"
    assert voronoi.main(["--size", "1", "1", "1", "--count", "12", "--out", str(out)]) == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["schema"] == "destruction-cells/1" and len(data["cells"]) == 12 and data["bonds"]
    assert json.loads(capsys.readouterr().out)["volume_error"] < 1e-9


def test_weld_joins_values_that_rounding_would_separate():
    a = (0.0000004999999, 0.0, 0.0)
    b = (0.0000005000001, 0.0, 0.0)
    verts, faces = voronoi.weld([(0, [a, (1, 0, 0), (0, 1, 0)]), (1, [b, (0, 1, 0), (0, 0, 1)])])
    assert len(verts) == 4
    assert faces[0][1][0] == faces[1][1][0]
