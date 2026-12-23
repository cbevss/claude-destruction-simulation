# Shot configuration

Every key of the shot JSON read by `scripts/shot.py` and `scripts/blender_destroy.py`. Missing keys take the default; an unknown key is an error; keys starting with `_` are comments.

## Coordinates

Blender axes: x right, y away from a front camera, z up. The floor is always at z = 0. `target.impact` and `mesh_fracture.py --impact` are measured from the **centre of the object's bounding box**, so the front face of a slab 0.2 m thick is y = -0.1 and the top of a plank 0.04 m thick is z = 0.02. Camera positions are world coordinates. The object's underside rests at `target.base_height`.

## Top level

| Key | Default | Meaning |
|---|---|---|
| `fps` | 24 | whole numbers only. For 23.976 or 29.97 simulate at 24 or 30 and conform the frames |
| `frames` | 48 | last frame; the first is 1 |
| `substeps`, `solver_iterations` | 20, 20 | per frame. Changing `substeps` changes what a static threshold holds |
| `time_scale` | `[[1, 1.0]]` | `[frame, value]` pairs, linear between, held outside. Must be constant around the launch |

## `target`

| Key | Default | Meaning |
|---|---|---|
| `mesh` | `box` | `box`, `vase`, `torus`, `lshape`, `sphere`, or `file.blend:ObjectName` relative to the config |
| `size` | `[2, 0.2, 1.5]` | metres; box only, a mesh supplies its own |
| `count` | 100 | Voronoi cells. A concave mesh can give more fragments than cells |
| `pattern` | `impact` | `uniform`, `impact`, `radial`, `grain`; box only |
| `stretch` | `[1, 1, 1]` | cell elongation per axis; box only. With `grain` and no stretch, 6 along x. An upright plank needs `[1, 1, 6]` |
| `impact` | `[0, -0.1, 0.1]` | point the seeds, the weak zone and the projectile aim at |
| `focus`, `falloff` | 0.7, 2.0 | share of seeds near the impact, and how tightly they pack; no effect on `uniform` and `grain` |
| `seeding` | `surface` | meshes only: `surface` for shells, `volume` for solids |
| `seed`, `base_height` | 1, 0.0 | random seed; height of the underside |

## `material`

`density` kg per m3 (2400), `friction` (0.7), `restitution` (0.05), `exterior` and `interior` linear RGB, `roughness` (0.85), `transmission` 0 to 1 (0).

## `bonds`

| Key | Default | Meaning |
|---|---|---|
| `mode` | `impulse` | `impulse`: strength in N.s per m2 of shared face. `force`: N per m2, multiplied by the substep |
| `strength` | 600 | median strength away from the weak zone |
| `jitter` | 0.35 | random spread, plus or minus this fraction |
| `weak_radius`, `weak_factor` | 0.5, 0.35 | bonds nearer than the radius ramp down to the factor at the impact |
| `anchor` | `bottom` | box faces fixed to the world: `bottom`, `sides` (both x ends), `frame` (x ends, bottom, top), `none`. A mesh accepts `bottom` (faces on its lowest plane) or `none` |
| `anchor_scale` | 3.0 | anchor strength relative to `strength` |
| `min_area` | 0.0002 | contacts smaller than this (m2) get no bond; lower it for thin shells |
| `max_per_fragment` | 0 | cap on bonds per fragment, largest kept; 0 is no cap |

To convert a tuned impulse strength to force mode, divide by the substep in seconds (`substep_ms` in the report). Example: 120 N.s per m2 at 2.083 ms is about 58000 N per m2.

## `trigger`

| Key | Default | Meaning |
|---|---|---|
| `mode` | `projectile` | `projectile`, `burst` or `release` |
| `frame` | 12 | frame of contact, burst or release; 4 or later |
| `speed` | 16 | m/s: projectile speed, or fragment speed at the burst centre |
| `radius`, `mass` | 0.18, 40 | projectile sphere, metres and kilograms |
| `direction` | `[0, 1, 0]` | projectile: travel direction, `[0, 0, -1]` for a falling weight. Burst: added to each fragment's unit outward direction, so its length sets how one-sided the throw is; use `[0, 0, 0]` for an even burst |
| `burst_radius` | 0.8 | burst speed falls to zero here |

## `debris` and `camera`

`chips_per_break` (1), `max_chips` (250), `size` chip radius in metres (0.025), `speed` scatter in m/s (1.8), `drag` in 1/s (1.2), `dust_puffs` (6; use 0 for glass, clean timber and metal). Scale `size` to the object: 0.025 suits a wall, 0.006 a vase or plank.

`location` and `target` in world metres, `lens` in mm on a 36 mm sensor.
