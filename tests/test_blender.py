"""Runs only where Blender is found (BLENDER environment variable or PATH).

Where Blender must be started by other means (a farm, a job queue), run blender_checks.py
there and point BLENDER_RESULTS at the JSON it wrote.
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

CHECKS = Path(__file__).resolve().parent / "blender_checks.py"
BLENDER = os.environ.get("BLENDER") or shutil.which("blender")
RESULTS = os.environ.get("BLENDER_RESULTS")
pytestmark = pytest.mark.skipif(not (BLENDER or RESULTS), reason="Blender not found; set BLENDER to run these")


@pytest.fixture(scope="module")
def results(tmp_path_factory):
    if RESULTS:
        return json.loads(Path(RESULTS).read_text(encoding="utf-8"))
    out = tmp_path_factory.mktemp("blender") / "results.json"
    command = [BLENDER, "-b", "-t", "4", "--factory-startup", "--python-exit-code", "1",
               "--python", str(CHECKS), "--", str(out)]
    done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=3600, stdin=subprocess.DEVNULL,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    assert done.returncode == 0 and out.is_file(), done.stdout[-3000:] + done.stderr[-3000:]
    return json.loads(out.read_text(encoding="utf-8"))


def section(results, name):
    assert "error" not in results[name], results[name]["error"]
    return results[name]


def test_script_help(results):
    for name, (code, has_usage) in section(results, "check_help").items():
        assert code == 0 and has_usage, name


@pytest.mark.parametrize("shape", ["vase", "torus", "lshape", "sphere"])
def test_mesh_fracture_conserves_volume_and_stays_closed(results, shape):
    report = section(results, "check_shapes")[shape]
    assert report["code"] == 0
    assert report["volume_error"] < 1e-5
    assert report["fragments_not_closed"] == 0
    assert report["bonds"] > report["fragments"] / 2


def test_build_and_bake_a_wall(results):
    wall = section(results, "check_wall")
    analysis = wall["report"]["analysis"]
    assert wall["code"] == 0 and analysis["faults"] == []
    assert analysis["early_motion_m"] < 0.002
    assert 0 < analysis["bonds_broken"] < analysis["bonds"]
    assert 7 <= analysis["first_break_frame"] <= 10
    assert wall["cues"].startswith("frame,seconds,kind")


def test_intact_object_is_swapped_for_fragments_on_the_trigger_frame(results):
    shown = section(results, "check_wall")["shown"]
    assert shown["7"] == [True, False]
    assert shown["8"] == [False, True]


def test_bake_driver_rebakes_the_saved_file(results):
    wall = section(results, "check_wall")
    assert wall["driver_code"] == 0 and wall["driver"]["faults"] == []
    assert wall["driver"]["bodies"] == 41  # fragments and the projectile


def test_object_from_a_blend_file_with_scale(results):
    drum = section(results, "check_custom_blend")
    assert drum["code"] == 0 and drum["report"]["analysis"]["faults"] == []
    assert drum["report"]["fragments"] >= 20
    assert drum["report"]["volume_error"] < 1e-5 and drum["report"]["fragments_not_closed"] == 0
    assert drum["bond_area"] > 0  # bake_driver.py reads it for cue strengths
    assert drum["height_span"] > 0.8  # the 1.5 object scale was applied: 0.8 m became 1.2 m
