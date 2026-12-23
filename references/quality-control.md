# Quality control

## Numeric gate (from report.json)

| Check | Pass |
|---|---|
| `analysis.faults` | empty |
| `early_motion_m` | under 0.002 |
| `peak_speed_ms` | under 1.5 times the trigger speed; for `release`, under `1.5 * sqrt(2 * 9.81 * height)`; anything near 80 is an explosion |
| `below_floor` | 0 |
| `broken_fraction` | inside the range agreed for the shot: a panel with a hole commonly 0.15 to 0.7, a full shatter or collapse near 1 |
| `first_break_frame` | within 2 frames of the trigger or contact |
| mesh fracture `volume_error` | under 0.005 |
| mesh fracture `fragments_not_closed` | 0 |

## Picture review

- [ ] Before the trigger no crack, seam or shading step shows. If seams show, the cells were shrunk or normals differ.
- [ ] Contact happens on the intended frame and the eye is already there.
- [ ] Large, medium and fine pieces are all visible; no row of equal cubes.
- [ ] Interior surfaces differ from the exterior and catch the rim light.
- [ ] Nothing floats. Check the last frame for pieces hanging from a single invisible bond.
- [ ] Nothing intersects the floor, the camera or the hero product.
- [ ] Debris lands and stays; no jitter in the settle.
- [ ] Dust starts where things break, never precedes them, and does not hide the hero.
- [ ] Motion blur on for delivery (`--motion-blur 0.5` is a 180 degree shutter); fast chips without it strobe.
- [ ] Scale reads correctly: fall times match the object's real size.

## Delivery

- [ ] Shot JSON, seed and Blender version stored with the render.
- [ ] Approved take archived as a baked .blend.
- [ ] Cue sheet frames match the edit's frame numbers.
- [ ] Flashing and strobing reviewed if debris crosses the whole frame repeatedly.
