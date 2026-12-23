# Advanced: a ceramic vessel in slow motion, with debris and cue sheet

Combines mesh fracture of a hollow source (surface seeding, plane bisection), a distinct interior material, a launch keyed under `time_scale` 0.2 so the momentum stays that of a 12 m/s hit, a ramp back to full speed for the settle, chips and dust taken from the bake, and a sound cue sheet.

From the repository root:

```bash
blender -b -t 4 --factory-startup --python-exit-code 1 --python scripts/mesh_fracture.py -- \
  --shape vase --count 90 --seed 5 --focus 0.6 --impact 0 -0.25 -0.05 --report out/vase-fracture.json
blender -b -t 4 --factory-startup --python-exit-code 1 --python scripts/blender_destroy.py -- \
  --config templates/ceramic-vase.json --out out/vase --bake --strict \
  --render 11,15,19,25,40,60 --resolution 640x360 --samples 32
python scripts/sheet.py strip --frames out/vase --out out/vase.jpg
```

![Six frames: sphere approaching a blue vessel, a hole opening with pale ceramic edges, shards peeling away, and the settled pile](../../assets/previews/vase-slow-motion.jpg)

Expected (Blender 5.3.1): see the table below; `cues.csv` in this folder is the cue sheet from that run. Columns are frame, seconds, kind (`break` or `hit`), count, strength (square metres opened, or N.s of momentum removed), unit, mean x and height in metres. Spot the first transient on the first `break` row.

| Value | Result |
|---|---|
| fragments | 90 |
| bonds | 232 |
| first break | frame 13 |
| bonds broken | 222 of 232 |
| early motion | 0.0 m |
| chips, dust puffs | 160, 2 |
| faults | none |

The ramp is why `time_scale` holds 0.2 from frame 1 to 44: a ramp through the launch would give the sphere the wrong speed, and `shot.py` rejects such a configuration.

Status: Tested with Blender 5.3.1, Cycles CPU, Windows 11. Sound was not produced; the cue sheet is the hand-off.
