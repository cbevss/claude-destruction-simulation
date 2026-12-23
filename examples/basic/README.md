# Basic: fracture a slab without Blender

Demonstrates seeding around an impact point and the two checks that matter before anything is simulated: the cells fill the object, and the sizes form a hierarchy.

From the repository root:

```bash
python scripts/voronoi.py --size 2 0.2 1.4 --count 110 --pattern impact --impact 0.15 -0.1 0.1 --seed 7 --out out/cells.json
python scripts/sheet.py patterns --out out/patterns.png
```

The second command needs Pillow. Expected output of the first command:

```json
{
  "cells": 110,
  "bonds": 492,
  "volume_error": 0.0,
  "smallest_volume": 2.577421101020378e-06,
  "largest_volume": 0.029350896799707177,
  "size_ratio": 11387.69942873806
}
```

`out/cells.json` holds each cell's faces, bisector planes and volume, and the bond list with shared areas. The second command draws the front section of the four seeding patterns:

![Front section of uniform, impact, radial and grain seeding](../../assets/previews/patterns.png)

Status: Tested with Python 3.13 and Pillow 13.0.0 on Windows 11.
