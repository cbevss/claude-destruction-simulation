# Fundamentals

The model behind a staged destruction shot, with the numbers. "Measured here" means Blender 5.3.1, Windows 11, background mode.

## The five layers

A break reads as real when these arrive in order, each smaller and longer-lived than the one before.

| Layer | What it is | Built with | Typical share of attention |
|---|---|---|---|
| Primary | 20 to 200 rigid chunks that carry the silhouette | rigid bodies and bonds | 60 percent |
| Secondary | chunks near the impact, a tenth of primary size | smaller Voronoi cells | 20 percent |
| Chips | grain-sized pieces thrown off each new crack | ballistic instances, not rigid bodies | 10 percent |
| Dust | volume puffs at the largest openings, expanding then stalling | animated volumes or particles | 10 percent, more for masonry |
| Sound | a transient at first contact, breaks, then debris settling | cue sheet for the sound department | carries the sense of weight |

The percentages are a planning heuristic, not a measurement.

## Voronoi fracture

A cell is every point closer to its seed than to any other seed. Inside a box it is the box cut by one bisector plane per neighbour, so cells are convex, never overlap, and their volumes add up to the box. Plane towards neighbour j from seed i: unit normal `n = (pj - pi) / |pj - pi|`, offset `d = n . (pi + pj) / 2`; keep `n . x <= d`. A neighbour farther than twice the current cell radius cannot cut it, which is the early exit in `scripts/voronoi.py`.

The pattern is entirely the seed distribution.

| Material | Seeding | Numbers that work as a start |
|---|---|---|
| Concrete, stone | impact biased | 70 percent of seeds at radius `R * u**2` around the hit, the rest uniform |
| Glass, glazed plates | radial: rings times spokes, flat in the thin axis | 10 to 16 spokes, ring radius growing as `(k/rings)**1.8` |
| Wood | grain: build the diagram in a squashed space | stretch 4 to 8 along the fibre |
| Masonry | not Voronoi: model the units, bond them with weak mortar | break in the mortar first |
| Shells (vase, casing) | seeds on the surface, denser near the hit | surface seeding in `scripts/mesh_fracture.py` |

Elongating cells by scaling keeps them convex and space filling, because an affine map preserves both.

## Why convex cells matter for stability

Blender builds a convex hull for each fragment. A fragment cut from any source, concave or hollow, stays inside its convex Voronoi cell, so its hull stays inside the cell too. Neighbouring hulls can touch but not interpenetrate, and interpenetration at the first simulated frame is what makes a fracture "explode". The hull does fill the concave side of a shell fragment, which only matters for objects that must nest inside the broken vessel.

## Bonds and breaking

Bullet disables a constraint when the impulse it applies in one substep reaches its threshold. So the threshold is an impulse in N.s, not a force.

```text
substep    dt = time_scale / (fps * substeps_per_frame)         seconds
threshold  J  = F * dt        for a steady force F
```

Measured here with a block hanging from a fixed constraint: the smallest threshold that holds equals `m * g * dt` within 1 percent for 10, 20 and 40 substeps, 10 and 100 kg, 24 and 60 fps, time scale 0.25, and 10 or 50 solver iterations.

Consequences:

- Doubling substeps halves the force a given threshold withstands.
- Slow motion shrinks dt, so a bond withstands a larger static force. Ramping back to 1.0 can then snap bonds that held during the slow section.
- Impacts do not scale the same way: a collision delivers its momentum over very few substeps. Measured here (1 kg ball dropped 2 m on a bonded block), the critical threshold stayed between 1.5 and 2.2 N.s for 5 to 80 substeps, with no trend; in a second setup (1 kg dropped 2.1 m on a 5 kg cantilevered block) it was 7.2, 7.0 and 6.2 N.s at 5, 20 and 80 substeps. A static threshold would have changed sixteenfold. Impact-driven shots therefore specify strength as impulse per area and are re-checked after any change of substeps.

`scripts/shot.py` offers both: `"mode": "impulse"` (N.s per m2 of shared face, for impacts) and `"mode": "force"` (N per m2, converted with dt, for loads and collapses). These are art-direction values. Handbook tensile strengths are orders of magnitude too high for this solver and give an unbreakable object.

Starting points for impulse mode, taken from the shots in `templates/`: concrete slab 300, brick pier 120, glass pane 80, ceramic vessel 30, timber plank 100 N.s per m2. Tune by doubling or halving until the broken fraction matches the reference.

## Momentum sells weight

What a projectile can break follows `p = m * v`. Speed changes how the shot looks; mass changes how much gives way. A projectile much lighter than the fragments it meets stops dead or bounces.

Per frame travel of a keyed projectile: `v * time_scale / fps`. Under slow motion the on-screen travel must shrink by the same factor, because Bullet derives the velocity of a kinematic body from its keyed displacement over simulated time. Measured here: a body keyed at 0.1 m per frame keeps 0.1 m per frame after release at time scale 1.0 and 0.25 alike, so at 0.25 it carries four times the velocity and four times the momentum.

## Size, scale and time

- Metres, kilograms, seconds. A 2 m wall modelled 20 m tall falls in slow motion and reads as a building.
- Fall time `t = sqrt(2 h / g)`: 1.4 m takes 0.53 s, 13 frames at 24 fps. If that reads too quick, use slow motion; do not lower gravity.
- Density, kg per m3, textbook values: concrete 2400, glass 2500, fired ceramic 2300, common brick 1900, softwood 500. Mass is `density * cell volume`; Blender's minimum mass is 0.001 kg.
- The Blender manual advises objects of at least 20 cm for stability. Fragments below that are usable when bonded or slow, and belong in the chip layer when free and fast.

## Fragment budget

Pinhole camera: `pixels per metre = width_px * focal_mm / (sensor_mm * distance_m)`. A fragment below about 12 px reads as noise. That limit is loose for solid objects (tens of thousands for a wall in close-up), so the bake time normally decides. Cost grows with `(fragments + bonds) * frames * substeps`; box targets here gave 3.4 to 6.9 bonds per fragment. `scripts/budget.py` computes both; `--bake-budget` sets the seconds you accept per bake.

Measured bakes of the concrete slab (48 frames, 20 substeps, four threads, below-normal priority, shared desktop; `templates/bake-calibration.json`):

| Fragments | Bonds | Bake seconds |
|---|---|---|
| 100 | 398 | 0.45 |
| 250 | 1067 | 1.54 |
| 500 | 2154 | 5.03 |
| 1000 | 4261 | 16.43 |

Time grows as roughly work to the power 1.5, not linearly. At the same strength per area the broken fraction fell from 0.63 to 0.48 between 100 and 1000 fragments, and 56 fragments of the 1000 could no longer hang from their bonds: re-tune after changing the count.
