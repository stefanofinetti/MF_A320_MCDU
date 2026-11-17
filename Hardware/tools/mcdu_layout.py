#!/usr/bin/env python3
"""Key layout of the A320 MCDU from the WinCtrl MCDU-32 manual's vector drawings.

The front views of the manual (pages 4 and 10) are drawn with an aspect of about 1.49
instead of 228 / 146 = 1.56; the back view (page 7) is to scale (holes 136 x 105 + 95
mm check out). So each front view is scaled per axis to the 146 x 228 mm outline:
positions come out right to within the drawing's own accuracy, which still needs a
check against a measurement of a real unit.

* Page 10 gives each key's number (1..74) at the key's centre.
* Page 4 gives the key outlines; each outline is matched to the nearest numbered centre.

Output: Hardware/mcdu_keys.csv (key, name, centre x/y and size in mm from the top-left
corner of the front plate, x right, y down) and Hardware/mcdu_keys.png (a drawing of
it, for a visual check).

  python mcdu_layout.py "path\\to\\MCDU-32-User Manual.pdf"
"""
import csv
import sys
from pathlib import Path

import pymupdf

W, H = 146.0, 228.0
ROOT = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(ROOT / "tools" / "schgen"))
from mcdu_keys import KEYS  # noqa: E402  (names in manual order)


def front_frame(page, region):
    """Bounding box of the drawing inside region, and the per-axis mm/pt scale."""
    outer = pymupdf.Rect()
    for dr in page.get_drawings():
        if region.contains(dr["rect"]):
            outer |= dr["rect"]
    return outer, W / outer.width, H / outer.height


def centres_page10(doc):
    page = doc[9]
    outer, sx, sy = front_frame(page, pymupdf.Rect(30, 250, 240, 560))
    centres = {}
    for x0, y0, x1, y1, w, *_ in page.get_text("words"):
        if (w.isdigit() and 1 <= int(w) <= 74 and outer.contains(pymupdf.Point(x0, y0))
                and int(w) not in centres):
            centres[int(w)] = (((x0 + x1) / 2 - outer.x0) * sx, ((y0 + y1) / 2 - outer.y0) * sy)
    return centres


def outlines_page4(doc):
    page = doc[3]
    outer, sx, sy = front_frame(page, pymupdf.Rect(30, 150, 230, 445))
    rects = []
    for dr in page.get_drawings():
        r = dr["rect"]
        if not outer.contains(r):
            continue
        w, h = r.width * sx, r.height * sy
        if 4 < w < 14 and 3.5 < h < 12:
            rects.append(((r.x0 - outer.x0) * sx, (r.y0 - outer.y0) * sy, w, h))
    return rects


def main():
    doc = pymupdf.open(sys.argv[1])
    centres = centres_page10(doc)
    rects = outlines_page4(doc)
    rows = []
    for n in range(1, 75):
        cx, cy = centres[n]
        # The outline whose centre is nearest the number (within 6 mm); of the outlines
        # sharing that centre (cap, bezel, legend), the largest is the key.
        def dist(r):
            return ((r[0] + r[2] / 2 - cx) ** 2 + (r[1] + r[3] / 2 - cy) ** 2) ** 0.5
        near = [r for r in rects if dist(r) < 6]
        best = None
        if near:
            nearest = min(near, key=dist)
            ncx, ncy = nearest[0] + nearest[2] / 2, nearest[1] + nearest[3] / 2
            same = [r for r in near if abs(r[0] + r[2] / 2 - ncx) < 1 and abs(r[1] + r[3] / 2 - ncy) < 1]
            best = max(same, key=lambda r: r[2] * r[3])
        if best:
            kx, ky, kw, kh = best[0] + best[2] / 2, best[1] + best[3] / 2, best[2], best[3]
        else:
            kx, ky, kw, kh = cx, cy, 0, 0
        rows.append((n, KEYS[n - 1], round(kx, 1), round(ky, 1), round(kw, 1), round(kh, 1)))

    out = ROOT / "mcdu_keys.csv"
    with out.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["key", "name", "x_mm", "y_mm", "w_mm", "h_mm"])
        w.writerows(rows)

    from PIL import Image, ImageDraw
    s = 4
    img = Image.new("RGB", (int(W * s), int(H * s)), (40, 40, 40))
    dr = ImageDraw.Draw(img)
    dr.rectangle([0, 0, W * s - 1, H * s - 1], outline=(200, 200, 200))
    for n, name, x, y, kw, kh in rows:
        if kw:
            dr.rectangle([(x - kw / 2) * s, (y - kh / 2) * s, (x + kw / 2) * s, (y + kh / 2) * s], outline=(255, 190, 80))
        dr.text((x * s - 8, y * s - 5), str(n), fill=(255, 255, 255))
    img.save(ROOT / "mcdu_keys.png")
    missing = [r[0] for r in rows if not r[4]]
    print(f"{len(rows)} keys -> {out}; no outline found for: {missing or 'none'}")


if __name__ == "__main__":
    main()
