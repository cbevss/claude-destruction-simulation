# Workflows

## 1. A projectile through a wall

1. Write the shot in one sentence: what breaks, what survives, where the eye is, on which frame.
2. Copy `templates/concrete-wall.json`. Every key, with units and axes, is in `references/configuration.md`. Set `target.size` in metres and `target.impact` in object-centred coordinates.
3. Run `shot.py --config` and read the report. `fragments_too_weak_to_hang` must be 0.
4. Run `budget.py` for the camera distance. Reduce `count` if fragments average under 12 px or the predicted bake is too long to iterate on.
5. Bake without rendering: `blender_destroy.py --bake`. Read `analysis`.
6. Tune one thing at a time, in this order:
   | Observation | Change |
   |---|---|
   | nothing breaks | halve `bonds.strength` |
   | everything collapses | double it, or raise `anchor_scale` |
   | hole too small | raise `weak_radius`, projectile `radius`, or `mass` |
   | projectile bounces | raise `mass` |
   | projectile passes through without contact response | raise `substeps` (`projectile_travel_per_substep_m` must be under its radius and under half the target thickness) |
7. Render three frames: contact, 4 frames later, the settle.
8. Render the range, hand `cues.csv` to sound.

## 2. A burst (no visible projectile)

Use `templates/glass-burst.json`. `trigger.speed` is the velocity at the charge point, falling to zero at `burst_radius`; `trigger.direction` biases the throw, for instance towards camera. Keep fragments from flying into the lens: at 7 m/s and 2 m distance they arrive in under 0.3 s of simulated time.

## 3. A controlled collapse

Use `templates/column-collapse.json`. `release` mode holds everything kinematic, then on the trigger frame removes the anchor bonds and lets gravity work. The template breaks on landing, which is an impact, so it uses impulse mode. For a structure that must fail under its own weight, use `"mode": "force"`; the same pier at 60000 N per m2 also collapsed fully (measured here).

## 4. A custom or hollow object

1. The source must be closed: `mesh_fracture.py` rejects open edges. Apply scale and modifiers first.
2. Fracture alone, with the same `--count`, `--seed`, `--impact`, `--focus`, `--falloff` and `--seeding` as the shot JSON, or you will check a different fracture. Read the report: `volume_error` below 0.005, `fragments_not_closed` 0.
3. In the shot JSON set `"mesh": "vase"` (or `torus`, `lshape`, `sphere`) or `"props.blend:ObjectName"`, a path relative to the config file.
4. Surface seeding is the default and suits shells; use `"seeding": "volume"` for solids.
5. `shot.py` cannot check a mesh target, because the cut happens in Blender. Run `blender_destroy.py` without `--bake`: `report.json` then holds the bond numbers, `fragments_too_weak_to_hang`, `volume_error` and `fragments_not_closed`.
6. Loose islands become separate fragments; bonds are made only where two pieces share a cut face.

## 5. A scene built by hand

Fracture with any tool, set up rigid bodies and constraints, save, then:

```bash
blender -b scene.blend -t 4 --python-exit-code 1 --python bake_driver.py -- \
  --trigger-frame 20 --trajectories traj.json --report bake.json --save --strict
python events.py --trajectories traj.json --cues cues.csv
python debris.py --trajectories traj.json --out debris.json
```

The Cell Fracture add-on is not among the modules bundled with Blender 5.3.1 (probed here); it is distributed through the extensions platform and was not installed or tested. Its output can be baked with the driver.

In a scene built elsewhere, the shared face area is unknown, so `break` rows carry a count but strength 0. Store the area in square metres as a custom property `bond_area` on each constraint object to fill it in.

## 6. Timber struck from above

`templates/timber-plank.json`: `grain` cells stretched six times along the fibre, both ends anchored with `sides`, and `direction` `[0, 0, -1]`. For an upright post swap the size and stretch axes. Keep the weak zone well short of the anchors so the stubs survive.

## Delivering

Keep the shot JSON, the seed and the Blender version with the render. A bake with the same file and version repeats exactly (measured: zero difference between two bakes); a different Blender version or edited geometry may not, so archive the baked `.blend` (`--save-blend`) for approved takes.
