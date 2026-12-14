#!/usr/bin/env python3
"""Ukur keterisian area pada frame hasil render Remotion.

Kenapa: typecheck tidak membuktikan elemen tergambar. Bug koordinat (glyph
tergambar di pojok kanvas) lolos compile dan baru ketahuan dari piksel.

Contoh:
    # ringkasan per kotak
    python3 probe.py out/frames/f255.png \
        --box camera:130,452,402,668 --box backend:656,152,996,452

    # peta kerapatan ASCII untuk melacak elemen yang hilang
    python3 probe.py out/frames/f255.png --map machine:1520,176,1860,900:12

    # cek bahwa area memang kosong
    python3 probe.py out/frames/f255.png --box header:300,20,1600,110

Keluaran: kolom `light%` = persen piksel dengan jumlah kanal > threshold
(default 260, kira-kira lebih terang dari #383838). Kotak yang seharusnya
berisi tapi ~0 = elemen tidak tergambar.
"""

from __future__ import annotations

import argparse
import sys

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    sys.exit("butuh Pillow: pip install pillow")


def parse_box(spec: str) -> tuple[str, tuple[int, int, int, int]]:
    try:
        name, coords = spec.split(":", 1)
        x0, y0, x1, y1 = (int(v) for v in coords.split(","))
    except ValueError:
        raise SystemExit(f"format kotak salah: {spec!r} (pakai name:x0,y0,x1,y1)")
    return name, (x0, y0, x1, y1)


def parse_map(spec: str) -> tuple[str, tuple[int, int, int, int], int]:
    try:
        name, coords, step = spec.split(":")
        x0, y0, x1, y1 = (int(v) for v in coords.split(","))
        return name, (x0, y0, x1, y1), max(1, int(step))
    except ValueError:
        raise SystemExit(f"format map salah: {spec!r} (pakai name:x0,y0,x1,y1:step)")


def summarise(im: Image.Image, box, threshold: int) -> str:
    x0, y0, x1, y1 = box
    x1 = min(x1, im.width)
    y1 = min(y1, im.height)
    total = light = 0
    colours: set[tuple[int, int, int]] = set()
    for y in range(y0, y1):
        for x in range(x0, x1):
            p = im.getpixel((x, y))
            total += 1
            colours.add(p)
            if sum(p) > threshold:
                light += 1
    if total == 0:
        return "kotak kosong (di luar kanvas?)"
    return f"uniq={len(colours):5d}  light%={100 * light / total:6.2f}"


def density_map(im: Image.Image, box, step: int, threshold: int) -> str:
    x0, y0, x1, y1 = box
    x1 = min(x1, im.width)
    y1 = min(y1, im.height)
    rows = []
    for y in range(y0, y1, step):
        line = []
        for x in range(x0, x1, step):
            s = sum(im.getpixel((x, y)))
            if s > threshold * 2:
                line.append("@")
            elif s > threshold:
                line.append("+")
            elif s > threshold * 0.45:
                line.append("-")
            else:
                line.append(".")
        rows.append(f"{y:5d} {''.join(line)}")
    return "\n".join(rows)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("png")
    ap.add_argument("--box", action="append", default=[], metavar="NAME:X0,Y0,X1,Y1")
    ap.add_argument("--map", action="append", default=[], metavar="NAME:X0,Y0,X1,Y1:STEP")
    ap.add_argument("--threshold", type=int, default=260)
    args = ap.parse_args()

    im = Image.open(args.png).convert("RGB")
    print(f"{args.png}  {im.width}x{im.height}")

    if not args.box and not args.map:
        ap.error("beri minimal satu --box atau --map")

    for spec in args.box:
        name, box = parse_box(spec)
        print(f"  {name:18s} {summarise(im, box, args.threshold)}")

    for spec in args.map:
        name, box, step = parse_map(spec)
        print(f"\n== {name} == (step {step})")
        print(density_map(im, box, step, args.threshold))


if __name__ == "__main__":
    main()
