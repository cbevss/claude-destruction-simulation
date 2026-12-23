# Compatibility

Status words: `Tested` (run here, version given), `Documented, not tested` (from documentation or source), `Conceptual` (reasoned only).

| Item | Version or platform | Status | Notes |
|---|---|---|---|
| Pure Python scripts (voronoi, shot, events, debris, budget) | Python 3.13, Windows 11 | Tested | standard library only |
| `sheet.py` | Pillow 13.0.0 | Tested | |
| `blender_destroy.py`, `mesh_fracture.py`, `bake_driver.py` | Blender 5.3.1, Windows 11, background | Tested | Cycles on CPU |
| Breaking threshold as per substep impulse | Blender 5.3.1 | Tested | measured; matches the Bullet solver source |
| Keyed `kinematic`, `constraint.enabled`, `breaking_threshold`, `time_scale` | Blender 5.3.1 | Tested | |
| `bake_driver.py` on a scene built by another tool | Blender 5.3.1 | Documented, not tested | run only on files saved by `blender_destroy.py` |
| `grain` pattern and `force` bond mode in a Blender bake | Blender 5.3.1 | Tested | `templates/timber-plank.json`; the column template with force mode at 60000 N per m2 |
| Motion blur (`--motion-blur`) on baked bodies | Blender 5.3.1, Cycles CPU | Tested | timber plank at shutter 0.5 |
| Linux and macOS | any | Documented, not tested | scripts use pathlib and no shell features |
| CI on Ubuntu without Blender | Python 3.13 | Documented, not tested | Blender tests skip when it is not found |
| Blender 4.2 LTS to 4.5 | 4.x | Documented, not tested | the rigid body and constraint properties used here are in the 4.2 source; `Transmission Weight` is the 4.x name. No run was made |
| Blender 3.x and earlier | 3.x | Conceptual | shader input names differ; expect to edit the material code |
| GPU rendering | any | Conceptual | the scripts set CPU rendering on purpose |
| Cell Fracture add-on | extension | Documented, not tested | not among the modules bundled with 5.3.1 (probed). Bake its output with `bake_driver.py` |

## Version notes

- Blender's own documentation site and the source on `projects.blender.org` follow the main branch. Where they and the 5.3.1 run could differ, the run is what is stated.
- A baked cache is not guaranteed to repeat across Blender versions or machines. On one machine and version, two bakes of the same file gave identical positions.
- Scripts create animation with `keyframe_insert` only and never read F-curves, so the Blender 4.4 and 5.0 changes to animation data do not affect them.

- Blender 5.3.1 prints a deprecation warning for `Material.use_nodes` and `World.use_nodes` (removal expected in 6.0). It is harmless here; the lines are kept because older versions need them.

## Known edge

Plane bisection can leave a fragment open when planes graze many vertices of a finely tessellated curved source. Observed: an icosphere with 150 cells left 2 open fragments (volume error 0.0002). The report states the number; change `seed` or `count` until it is 0.
