"""Run inside one background Blender session by test_blender.py; writes the results as JSON.

    blender -b -t 4 --factory-startup --python-exit-code 1 --python blender_checks.py -- results.json

One session for every check keeps the suite quick to start.
"""
import contextlib
import io
import json
import sys
import tempfile
import traceback
from pathlib import Path

sys.dont_write_bytecode = True
SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import bpy  # noqa: E402

import bake_driver  # noqa: E402
import blender_destroy  # noqa: E402
import mesh_fracture  # noqa: E402


def call(module, *args):
    """Run a script's main() as the command line would; return (exit code, printed text)."""
    sys.argv = ["blender", "--", *args]
    text = io.StringIO()
    code = 0
    with contextlib.redirect_stdout(text), contextlib.redirect_stderr(text):
        try:
            module.main()
        except SystemExit as done:
            code = done.code or 0
    return code, text.getvalue()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def check_help(folder):
    out = {}
    for module in (blender_destroy, mesh_fracture, bake_driver):
        code, text = call(module, "--help")
        out[module.__name__] = [code, "usage" in text.lower()]
    return out


def check_wall(folder):
    config = folder / "small.json"
    config.write_text(json.dumps({"frames": 30, "target": {"count": 40}, "trigger": {"frame": 8},
                                  "bonds": {"strength": 250}}), encoding="utf-8")
    out = folder / "wall"
    code, _ = call(blender_destroy, "--config", str(config), "--out", str(out), "--bake", "--save-blend", "--strict")
    scene = bpy.context.scene
    proxy = bpy.data.objects["intact"]
    piece = bpy.data.objects["frag_0000"]
    shown = {}
    for frame in (7, 8):
        scene.frame_set(frame)
        shown[frame] = [not proxy.hide_render, not piece.hide_render]
    result = {"code": code, "report": read(out / "report.json"), "shown": shown,
              "cues": (out / "cues.csv").read_text(encoding="utf-8").splitlines()[0]}
    # re-bake the saved file with the generic driver
    bpy.ops.wm.open_mainfile(filepath=str(out / "shot.blend"))
    second = folder / "bake.json"
    result["driver_code"], _ = call(bake_driver, "--trigger-frame", "8", "--report", str(second), "--strict")
    result["driver"] = read(second)
    return result


def check_shapes(folder):
    out = {}
    for shape in mesh_fracture.SHAPES:
        report = folder / f"{shape}.json"
        code, _ = call(mesh_fracture, "--shape", shape, "--count", "40", "--seed", "5", "--report", str(report))
        out[shape] = dict(read(report), code=code)
    return out


def check_custom_blend(folder):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.mesh.primitive_cylinder_add(radius=0.3, depth=0.8, vertices=24)
    bpy.context.object.name = "Drum"
    bpy.context.object.scale = (1.0, 1.0, 1.5)
    bpy.ops.wm.save_as_mainfile(filepath=str(folder / "props.blend"))
    config = folder / "drum.json"
    config.write_text(json.dumps({"frames": 24, "target": {"mesh": "props.blend:Drum", "count": 30,
                                                          "impact": [0, -0.3, 0], "seeding": "volume"},
                                  "trigger": {"frame": 8, "radius": 0.1}, "bonds": {"strength": 100}}),
                      encoding="utf-8")
    out = folder / "drum"
    code, _ = call(blender_destroy, "--config", str(config), "--out", str(out), "--bake", "--strict", "--no-debris")
    first = read(out / "trajectories.json")["frames"][0]["bodies"]
    heights = [body[0][2] for body in first]
    return {"code": code, "report": read(out / "report.json"), "height_span": max(heights) - min(heights),
            "bond_area": min(e.get("bond_area", 0.0) for e in bpy.context.scene.rigidbody_world.constraints.objects)}


def main():
    target = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
    results = {}
    with tempfile.TemporaryDirectory() as temp:
        for check in (check_help, check_shapes, check_wall, check_custom_blend):
            try:
                results[check.__name__] = check(Path(temp))
            except Exception:
                results[check.__name__] = {"error": traceback.format_exc()}
            target.write_text(json.dumps(results, indent=1), encoding="utf-8")


main()
