# Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| Fragments fly apart on frame 1 | hulls overlap: collision margin switched on with its 0.04 m default, or scaled or non-convex source pieces | leave `use_margin` off for convex hull fragments; apply scale. Measured here: margin 0.04 moved resting shards 3 m in 5 frames, the default under 0.2 m |
| Object sags or crumbles before the hit | bonds too weak for self weight at this substep, or bodies dynamic too early | hold fragments kinematic until the trigger; check `fragments_too_weak_to_hang` |
| Nothing breaks | threshold is per substep impulse and too high; `use_breaking` off | lower `bonds.strength`; confirm Breakable is on |
| Breaks differently after changing substeps or fps | thresholds are impulses per substep | use force mode for loads; re-tune impulse mode |
| Slow motion projectile hits far harder | keys not scaled by time scale | travel per frame = v * time_scale / fps |
| Bonds snap as the speed ramp returns | dt grows, static impulses grow with it | raise strength of the structural bonds or ramp more slowly |
| Projectile tunnels through | travel per substep larger than the target thickness or its radius | raise substeps until `projectile_travel_per_substep_m` is under half the thickness |
| Fragments sink into the floor | thin floor or mesh collision shape | thick passive box floor, zero margin on it |
| Constraint keys ignored | the cache was baked before the keys were added | free the bake and bake again |
| Simulation stops part way | cache `frame_end` shorter than the animation | set the point cache range, not only the scene range |
| Render shows the old motion | bake not saved | save the .blend after baking |
| Fill fails on a custom mesh, open fragments | open or self-intersecting source, duplicate vertices | merge by distance, make manifold, then fracture |
| Wall keeps trembling | many redundant bonds and too few iterations | raise solver iterations to 30, cap `max_per_fragment` |
| Crack pattern visible before the hit | fragments rendered before the break | swap from an intact proxy at the trigger frame |
| Projectile arrives at the wrong speed | `time_scale` ramp running through the keyed frames | hold it constant until after contact |
| Python error but exit code 0 | Blender default | pass `--python-exit-code 1` |
