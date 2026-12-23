#!/usr/bin/env python3
"""Contact sheet, animated GIF and fracture-pattern figure from rendered frames or seeds.

    python sheet.py strip --frames out/wall --out wall.jpg --columns 3 --width 960
    python sheet.py gif --frames out/wall --out wall.gif --width 480 --fps 12
    python sheet.py patterns --out patterns.png --count 90 --seed 4

Needs Pillow.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

try:
    from . import voronoi
except ImportError:
    import voronoi


def pillow():
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        sys.exit("sheet: Pillow is needed (python -m pip install pillow)")
    return Image, ImageDraw


def frame_files(folder):
    files = sorted(Path(folder).glob("frame_*.png"))
    if not files:
        raise ValueError(f"no frame_####.png files in {folder}")
    return files


def number(path):
    return int(re.search(r"(\d+)$", path.stem).group(1))


def strip(files, out, columns=3, width=960):
    Image, ImageDraw = pillow()
    first = Image.open(files[0])
    cell_w = width // columns
    cell_h = round(cell_w * first.height / first.width)
    rows = -(-len(files) // columns)
    sheet = Image.new("RGB", (cell_w * columns, cell_h * rows), (12, 14, 18))
    for i, path in enumerate(files):
        tile = Image.open(path).convert("RGB").resize((cell_w, cell_h), Image.LANCZOS)
        draw = ImageDraw.Draw(tile)
        label = f"frame {number(path)}"
        draw.rectangle((4, 4, 10 + draw.textlength(label), 20), fill=(0, 0, 0))
        draw.text((7, 6), label, fill=(235, 235, 235))
        sheet.paste(tile, ((i % columns) * cell_w, (i // columns) * cell_h))
    sheet.save(out, quality=86, optimize=True)


def gif(files, out, width=480, fps=12, hold=8):
    Image, _ = pillow()
    frames = []
    for path in files:
        image = Image.open(path).convert("RGB")
        image = image.resize((width, round(width * image.height / image.width)), Image.LANCZOS)
        frames.append(image.quantize(colors=96, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE))
    duration = [round(1000 / fps)] * len(frames)
    duration[-1] *= hold
    frames[0].save(out, save_all=True, append_images=frames[1:], duration=duration, loop=0, optimize=True)


def section(cells, axis_value=0.0):
    """Polygons (x, z) where the plane y = axis_value slices the cells."""
    polygons = []
    for cell in cells:
        faces = voronoi.clip(cell["faces"], (0.0, 1.0, 0.0), axis_value, -99, 1e-9)
        for tag, points in faces:
            if tag == -99:
                polygons.append(([(p[0], p[2]) for p in points], cell["volume"]))
    return polygons


def patterns(out, count=90, seed=4, width=960):
    """Front-face section of the four patterns on a 2 x 0.1 x 1.5 m slab."""
    Image, ImageDraw = pillow()
    size = (2.0, 0.1, 1.5)
    panel = width // 4
    height = round(panel * 0.75) + 26
    image = Image.new("RGB", (panel * 4, height), (12, 14, 18))
    draw = ImageDraw.Draw(image)
    for i, pattern in enumerate(voronoi.PATTERNS):
        impact = (0.25, -0.05, 0.15)
        stretch = (1.0, 1.0, 6.0) if pattern == "grain" else (1.0, 1.0, 1.0)
        cells = voronoi.fracture(size, count, pattern, impact, seed, stretch)
        polygons = section(cells)
        largest = max(v for _, v in polygons)
        scale = (panel - 12) / size[0]
        ox, oy = i * panel + panel / 2, 26 + (height - 26) / 2
        for points, volume in polygons:
            shade = int(60 + 170 * (volume / largest) ** 0.33)
            draw.polygon([(ox + x * scale, oy - z * scale) for x, z in points],
                         fill=(shade // 2, shade * 3 // 4, shade), outline=(8, 10, 14))
        if pattern in ("impact", "radial"):
            x, y = ox + impact[0] * scale, oy - impact[2] * scale
            draw.ellipse((x - 3, y - 3, x + 3, y + 3), fill=(255, 120, 60))
        draw.text((i * panel + 8, 8), f"{pattern}, {len(cells)} cells", fill=(235, 235, 235))
    image.save(out, optimize=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("kind", choices=("strip", "gif", "patterns"))
    parser.add_argument("--frames", type=Path, help="folder of frame_####.png")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--columns", type=int, default=3)
    parser.add_argument("--width", type=int)
    parser.add_argument("--fps", type=int, default=12)
    parser.add_argument("--count", type=int, default=90)
    parser.add_argument("--seed", type=int, default=4)
    args = parser.parse_args(argv)
    try:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        if args.kind == "patterns":
            patterns(args.out, args.count, args.seed, args.width or 960)
        elif args.frames is None:
            raise ValueError("--frames is required")
        elif args.kind == "strip":
            strip(frame_files(args.frames), args.out, args.columns, args.width or 960)
        else:
            gif(frame_files(args.frames), args.out, args.width or 480, args.fps)
    except (OSError, ValueError) as problem:
        print(f"sheet: {problem}", file=sys.stderr)
        return 2
    print(f"wrote {args.out.name} ({args.out.stat().st_size // 1024} kB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
