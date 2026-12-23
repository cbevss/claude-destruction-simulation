# Advanced techniques

## Art-direct the crack, then simulate it

- Seed from the story: put the impact point where the eye already is, a third in from the frame edge, never dead centre.
- Hierarchy of sizes beats count. Sixty fragments with a 30:1 volume ratio read better than 400 equal ones. `voronoi.py` prints `size_ratio`; under 10 looks like gravel.
- Weaken bonds near the hit (`weak_radius`, `weak_factor`) so the hole is where the object was struck and the frame survives. A uniform strength either holds everywhere or collapses everywhere.
- Jitter thresholds 30 to 40 percent. With identical values whole rows fail on one substep.
- Anchor what should stay: bonds to a passive world body along the base or the frame, several times stronger than internal bonds. NVIDIA Blast calls these world bonds.

## Hide the fracture until it happens

A pre-fractured object has thousands of coincident faces. In an opaque material they shade as faint lines; in glass every internal face refracts and the crack pattern is fully visible before impact (seen here on `templates/glass-burst.json`). Render a single unbroken copy up to the trigger frame and the fragments from that frame on (`hide_render` keys). Check the two frames either side of the swap for a jump in shading.

## Activation on a chosen frame

| Method | How | Behaviour measured here | Use for |
|---|---|---|---|
| Kinematic keys | `rigid_body.kinematic` True until frame N-1, False at N | first visible free motion after N; a moving body keeps its keyed velocity | projectiles, explosions, holding an object dead still |
| Keyed constraint release | animate `rigid_body_constraint.enabled` or `breaking_threshold` | takes effect on the keyed frame during a bake | scripted collapse, charges, cutting supports |
| Start deactivated | `use_start_deactivated` | a body sleeps in mid air until something hits it | secondary props that must wait for a collision |

Kinematic fragments have infinite mass while keyed, so nothing creeps before the trigger. To throw fragments without a projectile, key two or three frames of outward motion and release: they inherit the velocity (the `burst` mode). Disable the bonds of the thrown fragments on the preceding frame, or the constraints yank them back.

## Speed ramps inside the simulation

`rigidbody_world.time_scale` can be keyframed, and velocity in metres per simulated second carries through the change (measured here). Two cautions: the cache must cover all the frames the slow section consumes, and breaking thresholds are compared per substep, so check the frames where the ramp returns to full speed. Retiming a finished render is the alternative and cannot invent new in-between poses; retiming itself belongs to speed-ramping.

A common commercial shape: full speed into contact, drop to 0.15 to 0.25 within two frames of first break, hold while the silhouette opens, return over 6 to 12 frames for the settle.

## Interior faces

The broken surface is where fakes are caught.

- Give it its own material slot: rougher, a different value, never the exterior paint or glaze.
- Drive its bump from object coordinates so the grain travels with the fragment.
- Keep displacement out of the collision mesh. Bullet uses the base mesh (`mesh_source = 'BASE'`); add detail in the shader or in a modifier that the hull ignores.
- Flat shade the cut faces; smooth normals across a fracture edge look like soap.

## Chips and dust from the bake

`scripts/events.py` finds the frame where each bond first opens by carrying the bond point with both fragments and watching the two copies part. Chips start exactly there with the parent fragment's velocity plus scatter, integrated with linear drag:

```text
v(t+dt) = vT + (v - vT) * exp(-k dt),   vT = g / k
```

so hundreds cost no solver time. Dust starts at the largest new openings, grows fast and stalls (`1 - exp(-3.5 t)`), thins as radius to the power -1.5, and outlasts every chip. For billowing dust with real flow, hand over to fluid-simulation.

## Splitting a heavy shot

Simulate hero pieces near the impact finely and the far field coarsely or not at all: pass `impact` seeding with a high `focus`, or fracture only the panel that breaks and leave the surrounding structure as one static mesh with matching boundary. Bake once, then treat the cache as footage: cameras, lights and materials can change without re-simulating.

## Sound and picture sync

The cue sheet lists, per frame, the area of bonds opened and the momentum removed by hard hits. Place the crack transient on the first break frame, not on the frame where motion becomes obvious. Give the sheet to cinematic-sound-design.
