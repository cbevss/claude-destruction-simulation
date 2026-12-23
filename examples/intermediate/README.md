# Intermediate: a concrete slab struck on frame 12

Demonstrates the whole path for an impact shot: impact-biased fracture, weakened bonds near the hit, a base anchor, a projectile that is keyed until it is launched, bake, fault check, chips, dust and frames.

From the repository root:

```bash
blender -b -t 4 --factory-startup --python-exit-code 1 --python scripts/blender_destroy.py -- \
  --config templates/concrete-wall.json --out out/wall --bake --strict \
  --render 1:47:2 --resolution 480x270 --samples 16
python scripts/sheet.py gif --frames out/wall --out out/wall.gif --width 480 --fps 12
```

Expected from `out/wall/report.json` (Blender 5.3.1):

| Value | Result |
|---|---|
| fragments, bonds, anchor bonds | 110, 431, 8 |
| mass | 1344 kg |
| early motion before the trigger | 0.0 m |
| first break | frame 13 |
| bonds broken | 276 of 439 |
| faults | none |

![A grey slab is punched through by a dark sphere; rubble flies out behind and dust rolls off the hole](../../assets/previews/wall-impact.gif)

![Frames 9, 13, 17, 23, 31 and 47 of the same render](../../assets/previews/wall-impact-strip.jpg)

Try next: set `trigger.speed` to 7, or `bonds.strength` to 600, bake without `--render`, and compare `bonds_broken`.

Status: Tested with Blender 5.3.1, Cycles CPU, Windows 11.
