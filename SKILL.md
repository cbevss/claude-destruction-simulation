---
name: destruction-simulation
description: "Stage breaking shots in Blender from Python: Voronoi fracture seeded at the impact, interior faces, breakable constraint thresholds, triggers on a chosen frame, debris, dust, slow motion. Use to shatter a wall, glass or vase, or when pieces explode early, never break, float or look like gravel. Not for general rigid bodies or cloth (blender-physics-simulation), smoke or liquid (fluid-simulation) or clean disassembly (exploded-view-animation)."
license: MIT
compatibility: "Python 3.10+ for planning and analysis scripts (standard library; Pillow for sheets). Blender 5.3 for building, baking and rendering; tested on 5.3.1."
metadata:
  author: cbevss
  version: "1.0.0"
  collection: cinematic-production-skills
  category: vfx
---

# Destruction Simulation

Stage a break that happens on the intended frame, in the intended place, and reads with weight. The principle: a destruction shot is directed, not discovered. Decide what breaks, what survives and when, encode that in seeds, bonds and keys, and use the solver only for the motion in between. Check numbers before spending render time.

## Settle first

Inspect the project: Blender version, existing rigid body world, object scale (apply it), whether the breakable object is closed, frame rate and shot length, camera distance and lens.

Ask only what changes the build:

1. What breaks, and what must stay standing or readable (logo, product, frame)?
2. What causes it: a visible object, an unseen charge, or collapse?
3. Which frame is contact, and does time slow down there?
4. Material, which sets density, fracture pattern and what the broken surface looks like.

## Choose the approach

| Need | Use | Avoid |
|---|---|---|
| Slab, wall, panel, block | `voronoi.py` cells through `blender_destroy.py` | cutting a box mesh with booleans |
| Vase, casing, ring, custom closed mesh | `mesh_fracture.py` (plane bisection), `target.mesh` | fracturing an open mesh |
| Object hits target | trigger `projectile` | animating the hit object by hand |
| Explosion, punch from inside | trigger `burst` | force fields you cannot predict |
| Collapse, cut supports | trigger `release`, bonds in `force` mode | a projectile hidden off frame |
| Glass | `radial` pattern, `frame` anchor | uniform cells |
| Wood | `grain` pattern with stretch 4 to 8 | impact pattern |
| Thousands of grains | chips from `debris.py`, or particle-simulation | more rigid bodies |
| Flowing dust, fire, water | fluid-simulation | scaling up the puff volumes |

## Workflow

1. **Plan.** Copy a file from `templates/`; set size, impact point, frame (keys and axes: `references/configuration.md`). Exit: `shot.py --config` reports `fragments_too_weak_to_hang` 0. For a mesh target read it from `report.json` after `blender_destroy.py` without `--bake`.
2. **Budget.** `budget.py` for the camera. Exit: `mean_fragment_px` at least 12 and a predicted bake short enough to repeat ten times.
3. **Fracture.** Box: automatic. Mesh: run `mesh_fracture.py` first with the shot's count, seed, impact, focus, falloff and seeding. Exit: `volume_error` under 0.005, `fragments_not_closed` 0.
4. **Bake without rendering.** `blender_destroy.py --bake --strict`. Exit: `faults` empty, `early_motion_m` under 0.002.
5. **Tune strength.** Halve or double `bonds.strength` until `broken_fraction` and the hole match intent. Change one value per bake; bakes take seconds at 100 fragments.
6. **Check three frames.** Contact, four frames later, the settle: `--render 13,17,48`. Exit: interior faces differ from the skin, nothing floats, dust does not hide the hero.
7. **Render and hand over.** Render the range with `--motion-blur 0.5` and `--save-blend`, give `cues.csv` to sound.

## Rules and reasons

- **A breaking threshold is an impulse per substep**, `J = F * time_scale / (fps * substeps)`. A block hangs from a bond only if `J` exceeds `m * g * dt` (measured, within 1 percent). Doubling substeps halves the static force a threshold holds.
- **Collision impulses do not scale with substeps** the way static loads do. Set impact shots in impulse per area (`bonds.mode: impulse`), load shots in force (`force`), and re-bake after changing substeps.
- **Leave the collision margin off on convex hull fragments.** Blender already embeds a margin where the hull allows. A user margin is added outside; measured, 0.04 m threw resting shards 3 m in 5 frames.
- **Hold fragments kinematic until the trigger.** Nothing sags or creeps early, and the break starts on a frame you chose.
- **Keyed projectiles move `v * time_scale / fps` per frame.** The released body inherits the keyed velocity; unscaled keys under 0.25 slow motion give four times the momentum.
- **Cells stay convex even from concave sources,** so hulls do not interpenetrate and the first frame stays quiet.
- **Size hierarchy sells scale.** Small near the hit, large at the edges, chips below that, dust last. Equal pieces read as gravel.
- **Anchor what survives** with stronger bonds to a passive world body.
- **Show one intact object until the trigger frame,** then swap to the pieces. Coincident cut faces shade as seams, and glass shows the whole crack pattern before anything has hit it. `blender_destroy.py` does the swap.
- **Keep speed ramps out of the launch.** Keyed bodies take their velocity from the last keyed step; `shot.py` rejects a ramp there.
- **Interior is a second material,** bump driven by object coordinates, flat shaded, no displacement in the collision mesh.
- **Fix seeds and archive the baked file.** The same file and Blender version bake identically.
- **Pass `--python-exit-code 1`.** Without it a failed script exits 0.

## Failure, cause, fix

| Failure | Cause | Fix |
|---|---|---|
| Explodes on frame 1 | margin on, unapplied scale, overlapping pieces | margin off, apply scale, fracture with convex cells |
| Never breaks | threshold too high for this substep | halve strength until it does |
| Everything falls apart | bonds below self weight or no anchor | raise strength, set `anchor` |
| Ball bounces off | too little mass | raise `mass`, not only `speed` |
| Ball passes through without effect | travel per substep exceeds thickness | raise `substeps`, re-tune bonds |
| Shard hangs in the air | one strong bond or sleeping body | lower `anchor_scale`, check the last frame |
| Edit ignored after bake | stale cache | free and bake again, then save |

## Acceptance criteria

- `faults` empty; `early_motion_m` < 0.002; `below_floor` 0; `peak_speed_ms` under 1.5 times the trigger speed (for `release`, 1.5 times `sqrt(2 g h)`).
- First break within 2 frames of contact.
- Broken fraction within the agreed range; the protected element is intact on the last frame.
- At least three size tiers visible; interior faces distinct from the skin.
- Seed, config, Blender version and cue sheet delivered with the frames.

## Scripts

Blender scripts run as `blender -b -t 4 --factory-startup --python-exit-code 1 --python SCRIPT -- ARGS`.

| Script | Does | Command |
|---|---|---|
| `scripts/voronoi.py` | bounded cells, four seeding patterns | `python "${CLAUDE_SKILL_DIR}/scripts/voronoi.py" --size 2 0.2 1.4 --count 110 --pattern impact --impact 0 -0.1 0.1 --out cells.json` |
| `scripts/shot.py` | validate config, bond network, trigger keys | `python "${CLAUDE_SKILL_DIR}/scripts/shot.py" --config shot.json` |
| `scripts/blender_destroy.py` | build, bake, check, debris, dust, render | `blender -b -t 4 --factory-startup --python-exit-code 1 --python "${CLAUDE_SKILL_DIR}/scripts/blender_destroy.py" -- --config shot.json --out out --bake --strict --render 13,17,48` |
| `scripts/mesh_fracture.py` | fracture closed meshes by bisection | `blender -b -t 4 --factory-startup --python-exit-code 1 --python "${CLAUDE_SKILL_DIR}/scripts/mesh_fracture.py" -- --shape vase --count 80 --report r.json` |
| `scripts/bake_driver.py` | headless bake and check of any .blend | `blender -b scene.blend -t 4 --python-exit-code 1 --python "${CLAUDE_SKILL_DIR}/scripts/bake_driver.py" -- --trigger-frame 20 --report bake.json --save` |
| `scripts/events.py` | faults, break frames, hits, cue sheet | `python "${CLAUDE_SKILL_DIR}/scripts/events.py" --trajectories out/trajectories.json --cues cues.csv --strict` |
| `scripts/debris.py` | chip tracks and dust sources | `python "${CLAUDE_SKILL_DIR}/scripts/debris.py" --trajectories out/trajectories.json --out debris.json` |
| `scripts/budget.py` | visible fragment limit, bake estimate | `python "${CLAUDE_SKILL_DIR}/scripts/budget.py" --size 2 0.2 1.4 --distance 4.5 --lens 45 --calibration "${CLAUDE_SKILL_DIR}/templates/bake-calibration.json"` |
| `scripts/sheet.py` | contact sheet, GIF, pattern figure | `python "${CLAUDE_SKILL_DIR}/scripts/sheet.py" strip --frames out --out sheet.jpg` |

## Read when

| File | Open it when |
|---|---|
| `references/fundamentals.md` | choosing seeding, strengths, masses, substeps or fragment count |
| `references/configuration.md` | writing or editing a shot JSON |
| `references/workflows.md` | building a specific shot type or using your own mesh or scene |
| `references/advanced-techniques.md` | art-directing cracks, speed ramps, chips and dust, heavy shots |
| `references/troubleshooting.md` | a bake misbehaves |
| `references/quality-control.md` | before showing or delivering |
| `references/compatibility.md` | on another Blender version or platform |
| `references/sources.md` | checking a claim |
| `templates/concrete-wall.json`, `templates/glass-burst.json`, `templates/ceramic-vase.json`, `templates/column-collapse.json`, `templates/timber-plank.json` | starting a shot: impact, burst, hollow object in slow motion, collapse, wood |
| `templates/bake-calibration.json` | estimating bake time |
| `examples/basic/README.md` | fracture only, without Blender |
| `examples/intermediate/README.md` | a wall struck on a chosen frame |
| `examples/advanced/README.md` | vase in slow motion with chips, dust and cue sheet |

## Related skills

- blender-physics-simulation: general rigid body, cloth, collision and cache setup.
- particle-simulation: large particle counts, forces, GPU particles.
- fluid-simulation: smoke, fire and liquid.
- speed-ramping: retiming finished footage.
- cinematic-sound-design: turning the cue sheet into sound.
- exploded-view-animation: parts separating cleanly.

If a neighbour is not installed, say where the boundary is, do the basic version with the tools here, and continue.
