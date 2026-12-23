import json
import math
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import budget  # noqa: E402
import debris  # noqa: E402
import events  # noqa: E402
import shot  # noqa: E402

TEMPLATES = sorted((ROOT / "templates").glob("*-*.json"))
SHOTS = [p for p in TEMPLATES if p.name != "bake-calibration.json"]


@pytest.mark.parametrize("path", SHOTS, ids=lambda p: p.stem)
def test_templates_load(path):
    cfg = shot.load_config(json.loads(path.read_text(encoding="utf-8")))
    if cfg["target"]["mesh"] == "box":
        cells, bonds, plan = shot.prepare(cfg)
        info = shot.report(cfg, cells, bonds, plan)
        assert info["fragments"] == cfg["target"]["count"]
        assert info["fragments_too_weak_to_hang"] == 0


def test_mesh_targets_reject_anchors_they_cannot_have():
    with pytest.raises(ValueError, match="mesh target"):
        shot.load_config({"target": {"mesh": "vase"}, "bonds": {"anchor": "sides"}})
    shot.load_config({"target": {"mesh": "vase"}, "bonds": {"anchor": "bottom"}})


def test_configuration_reference_names_every_setting():
    text = (ROOT / "references" / "configuration.md").read_text(encoding="utf-8")
    for key, value in shot.DEFAULTS.items():
        for name in (value if isinstance(value, dict) else [key]):
            assert name == "name" or f"`{name}`" in text, f"{key}.{name}"


def test_solver_limit_inverts_the_cost_fit():
    cost = (2e-7, 1.5)
    limit = budget.solver_limit(cost, 48, 20, 30.0)
    bonds = limit * budget.BONDS_PER_FRAGMENT
    assert budget.bake_seconds(cost, limit, bonds, 48, 20) == pytest.approx(30.0, rel=0.02)


def test_unknown_setting_is_an_error():
    with pytest.raises(ValueError, match="unknown setting"):
        shot.load_config({"substep": 10})


def test_force_mode_threshold_is_force_times_substep():
    base = {"bonds": {"mode": "force", "strength": 1000, "jitter": 0, "weak_radius": 0, "anchor": "none",
                      "min_area": 0}, "target": {"count": 8}, "fps": 24, "substeps": 10}
    cfg = shot.load_config(base)
    cells = shot.build_cells(cfg)
    bond = shot.build_bonds(cfg, cells)[0]
    assert bond["threshold"] == pytest.approx(1000 * bond["area"] / 240)
    slow = shot.load_config({**base, "time_scale": [[1, 0.25]]})
    assert shot.build_bonds(slow, cells)[0]["threshold"] == pytest.approx(bond["threshold"] / 4)


def test_time_scale_interpolation():
    keys = [[1, 1.0], [11, 0.5]]
    assert shot.time_scale_at(keys, 0) == 1.0
    assert shot.time_scale_at(keys, 6) == pytest.approx(0.75)
    assert shot.time_scale_at(keys, 30) == 0.5


def test_projectile_keys_arrive_on_the_trigger_frame_and_scale_with_slow_motion():
    for scale in (1.0, 0.25):
        cfg = shot.load_config({"time_scale": [[1, scale]], "target": {"count": 6}})
        plan = shot.trigger_plan(cfg, shot.build_cells(cfg))
        keys = plan["projectile"]["keys"]
        step = keys[1][1][1] - keys[0][1][1]
        assert step == pytest.approx(cfg["trigger"]["speed"] * scale / cfg["fps"])
        frame, position = keys[-1]
        arrived = position[1] + step * (cfg["trigger"]["frame"] - frame)
        surface = shot.to_world(cfg, cfg["target"]["impact"])[1]
        assert arrived == pytest.approx(surface - cfg["trigger"]["radius"])
        assert plan["projectile"]["release"] == cfg["trigger"]["frame"] - 1


def test_burst_moves_only_fragments_inside_the_radius():
    cfg = shot.load_config({"trigger": {"mode": "burst", "burst_radius": 0.5}, "target": {"count": 60}})
    cells = shot.build_cells(cfg)
    plan = shot.trigger_plan(cfg, cells)
    for n, cell in enumerate(cells):
        inside = math.dist(cell["centroid"], cfg["target"]["impact"]) < 0.5
        assert bool(plan["fragments"][str(n)]["keys"]) == inside
    assert plan["disable_bonds"] == [n for n, f in enumerate(plan["fragments"].values()) if f["keys"]]


def test_limit_degree_keeps_every_fragment_attached():
    pairs = [{"a": 0, "b": n, "area": n} for n in range(1, 6)]
    assert len(shot.limit_degree(pairs, 2)) == 5  # each is the leaf's only bond
    ring = [{"a": a, "b": b, "area": 1 + a + b} for a in range(5) for b in range(a + 1, 5)]
    kept = shot.limit_degree(ring, 2)
    assert len(kept) < len(ring)
    assert {p["a"] for p in kept} | {p["b"] for p in kept} == set(range(5))


def falling_pair(split_frame=4, frames=8):
    """Two bodies bonded at x = 0.5; the second drops from split_frame."""
    identity = [1, 0, 0, 0]
    out = []
    for f in range(1, frames + 1):
        drop = 0.0 if f < split_frame else 0.1 * (f - split_frame + 1)
        out.append({"frame": f, "time_scale": 1.0,
                    "bodies": [[[0, 0, 5], identity], [[1, 0, 5 - drop], identity]]})
    return {"fps": 24, "trigger_frame": split_frame, "mass": [1.0, 2.0],
            "bonds": [{"a": 0, "b": 1, "area": 0.2, "point": [0.5, 0, 5]}], "frames": out}


def test_break_is_reported_on_the_first_frame_the_bond_opens():
    broken = events.bond_breaks(falling_pair())
    assert [(b["frame"], b["a"], b["b"]) for b in broken] == [(4, 0, 1)]


def test_rotating_a_bonded_pair_together_is_not_a_break():
    half = math.sqrt(0.5)
    q = [half, 0, 0, half]
    data = falling_pair(split_frame=99, frames=2)
    data["frames"][1]["bodies"] = [[[0, 0, 5], q], [[0, 1, 5], q]]
    assert events.bond_breaks(data) == []


def test_resting_body_is_not_a_hit_and_a_stop_is():
    data = falling_pair(split_frame=99)
    assert events.hits(data, minimum_impulse=0.1) == []
    data = falling_pair(split_frame=2, frames=6)
    data["frames"][-1]["bodies"][1][0][2] = data["frames"][-2]["bodies"][1][0][2]  # stops dead
    found = events.hits(data, minimum_impulse=0.1)
    assert [h["frame"] for h in found] == [6]
    assert found[0]["impulse"] == pytest.approx(2.0 * (2.4 + 9.81 / 24), rel=1e-6)


def test_faults():
    data = falling_pair(split_frame=4)
    assert events.faults(data)[0] == []
    data["trigger_frame"] = 8
    assert any("before the trigger" in f for f in events.faults(data)[0])
    data["frames"][-1]["bodies"][0][0] = [500, 0, -3]
    found = events.faults(data)[0]
    assert any("explosion" in f for f in found) and any("floor" in f for f in found)


def test_cue_sheet_timing():
    data = falling_pair()
    rows = events.cue_sheet(data, events.bond_breaks(data), [])
    assert rows == [{"frame": 4, "seconds": 0.125, "kind": "break", "count": 1, "strength": 0.2,
                     "unit": "m2 opened", "x": rows[0]["x"], "height": rows[0]["height"]}]


def test_drag_step_matches_terminal_velocity_and_free_fall():
    p, v = (0, 0, 1000), (0, 0, 0)
    for _ in range(400):
        p, v = debris.step(p, v, 1 / 24, 2.0, 0.0, 0.01)
    assert v[2] == pytest.approx(-9.81 / 2.0, rel=1e-6)
    p, v = debris.step((0, 0, 10), (1, 0, 0), 0.5, 0.0, 0.0, 0.01)
    assert p == pytest.approx([0.5, 0, 10 - 0.5 * 9.81 * 0.25])


def test_chips_start_at_the_break_stay_above_floor_and_repeat():
    data = falling_pair()
    broken = events.bond_breaks(data)
    a = debris.chips(data, broken, per_break=5, seed=2)
    assert a == debris.chips(data, broken, per_break=5, seed=2)
    assert len(a) == 5
    for track in a:
        assert track["start"] == 4 and len(track["positions"]) == 5
        assert all(p[2] >= track["radius"] - 1e-4 for p in track["positions"])


def test_budget_optics_and_calibration():
    assert budget.pixels_per_metre(distance=2.0, lens=36.0, width=1000) == pytest.approx(500)
    # pixel size chosen so that exactly 100.5 spheres of it make up one cubic metre
    assert budget.visible_limit(1.0, 100.0, 100.0 * (6 / (100.5 * math.pi)) ** (1 / 3)) == 100
    samples = [{"fragments": 100, "bonds": 400, "frames": 50, "substeps": 20, "seconds": 1.0},
               {"fragments": 200, "bonds": 800, "frames": 50, "substeps": 20, "seconds": 2.0}]
    cost = budget.fit_cost(samples)
    assert cost[1] == pytest.approx(1.0)
    assert budget.bake_seconds(cost, 400, 1600, 50, 20) == pytest.approx(4.0)


@pytest.mark.parametrize("name", ["voronoi", "shot", "events", "debris", "budget", "sheet"])
def test_help(name):
    done = subprocess.run([sys.executable, "-B", str(ROOT / "scripts" / f"{name}.py"), "--help"],
                          capture_output=True, text=True)
    assert done.returncode == 0 and "usage" in done.stdout.lower()


def test_a_speed_ramp_through_the_launch_is_rejected():
    with pytest.raises(ValueError, match="constant"):
        shot.load_config({"time_scale": [[1, 1.0], [12, 0.2]], "trigger": {"frame": 12}})
    shot.load_config({"time_scale": [[1, 1.0], [13, 1.0], [20, 0.2]], "trigger": {"frame": 12}})
    shot.load_config({"time_scale": [[1, 1.0], [12, 0.2]], "trigger": {"frame": 12, "mode": "release"}})


def test_shipped_calibration_grows_faster_than_linearly():
    samples = json.loads((ROOT / "templates" / "bake-calibration.json").read_text(encoding="utf-8"))["samples"]
    cost = budget.fit_cost(samples)
    assert 1.2 < cost[1] < 2.0
    for s in samples:
        predicted = budget.bake_seconds(cost, s["fragments"], s["bonds"], s["frames"], s["substeps"])
        assert 0.5 < predicted / s["seconds"] < 2.0


def test_keyed_bodies_do_not_count_as_early_motion():
    data = falling_pair(split_frame=2)
    data["trigger_frame"] = 8
    assert any("before the trigger" in f for f in events.faults(data)[0])
    for frame in data["frames"]:
        frame["kinematic"] = [1]
    assert events.faults(data)[0] == []
