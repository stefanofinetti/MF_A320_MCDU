#!/usr/bin/env python3
"""MCDU front layout: every key, light, window and hole position in one place.

Front view, origin at the unit's top-left corner, x to the right, y down, mm.
The same numbers will drive the FreeCAD parts and the PCB placement; this script
also draws a preview so the layout can be checked before any model is written.

  python front_layout.py out.png          preview, 6 px/mm
  python front_layout.py out.png --csv keys.csv

Sources (docs/architecture.md): outline and holes from the WinCtrl MCDU-32 manual
(146 x 228, 6 x 5.1 at 136 x (105 + 95), read on page 7); keyboard from the manual's
front view (Hardware/mcdu_keys.csv via mcdu_layout.py), pitches checked on the
simpit.de photos; screen section rebuilt round the 3.5" module measured 2026-11-18.
"""
import argparse
import csv
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
W, H = 146.0, 228.0
CX = W / 2

# ---- mounting holes (WinCtrl manual page 7, measured on the back view at 110 dpi)
HOLE_D = 5.1
HOLES = [(x, y) for y in (14.2, 119.2, 214.2) for x in (4.9, 141.1)]

# ---- display module (caliper, 2026-11-18): PCB 94.82 x 59.17; lit area from its
# top-left at x 8.21..81.97, y 4.57..54.60; LSK data row k at y 13.29 + 7.04 k
MOD_W, MOD_H = 94.82, 59.17
LIT = (8.21, 4.57, 81.97, 54.60)
LSK_PITCH = 7.04
ROW0 = 13.29
# LSK block centred where the real MCDU has its LSKs (LSK1 37.5 ... LSK6 94.4)
LSK_Y0 = (37.5 + 94.4) / 2 - 2.5 * LSK_PITCH
MOD_X = CX - (LIT[0] + LIT[2]) / 2          # lit area centred on the unit
MOD_Y = LSK_Y0 - ROW0
WINDOW_MARGIN = 0.8
WINDOW = (MOD_X + LIT[0] - WINDOW_MARGIN, MOD_Y + LIT[1] - WINDOW_MARGIN,
          MOD_X + LIT[2] + WINDOW_MARGIN, MOD_Y + LIT[3] + WINDOW_MARGIN)

# ---- line select keys: columns as the real MCDU (about +-63 from the centre)
LSK_X = (CX - 63.0, CX + 63.0)
LSK_SIZE = (8.0, 5.0)

# ---- key sizes (manual front view, architecture.md)
FUNC_SIZE = (14.3, 9.0)   # manual 14.3 x 10; 9 tall leaves a 1.9 mm web at the 10.9 pitch (user, 2026-11-18)
LETTER_SIZE = (9.7, 10.0)
NUMBER_D = 9.5
BRTDIM_SIZE = (9.0, 15.5)   # the whole split key (manual)
BRTDIM_WEB = 1.9            # panel web between the BRT and DIM halves, as the function rows
BRTDIM_HALF_H = (BRTDIM_SIZE[1] - BRTDIM_WEB) / 2

# ---- indicator lights, read on the manual's front view (page 4, 130 dpi): FM1 IND RDY
# (blank) FM2 in the top bezel, FAIL and FM upright on the left edge, MCDU MENU upright
# on the right edge, beside the keypad
LIGHT_SIZE = (10.0, 3.6)
TOP_LIGHTS = ["FM1", "IND", "RDY", "", "FM2"]
TOP_LIGHT_X0, TOP_LIGHT_PITCH, TOP_LIGHT_Y = 40.8, 16.0, 5.4
SIDE_LIGHTS = [("FAIL", 8.6, 159.5, 4.0, 19.0), ("FM", 8.6, 176.5, 4.0, 11.0),
               ("MCDU_MENU", 135.1, 167.0, 4.0, 34.0)]


def load_manual_keys():
    keys = {}
    with open(HERE.parent / "mcdu_keys.csv", newline="") as f:
        for r in csv.DictReader(f):
            keys[r["name"]] = (float(r["x_mm"]), float(r["y_mm"]))
    return keys


def layout():
    """Returns a list of dicts: name, kind, x, y (centre), w, h (or d for round)."""
    m = load_manual_keys()
    items = []
    for side, x in zip("LR", LSK_X):
        for k in range(6):
            items.append(dict(name=f"LSK{k + 1}{side}", kind="lsk", x=x,
                              y=LSK_Y0 + k * LSK_PITCH, w=LSK_SIZE[0], h=LSK_SIZE[1]))
    for name in ("DIR", "PROG", "PERF", "INIT", "DATA", "BLANK1", "FPLN", "RADNAV",
                 "FUELPRED", "SECFPLN", "ATCCOMM", "MENU", "AIRPORT", "BLANK2",
                 "SLEW_LEFT", "SLEW_UP", "SLEW_RIGHT", "SLEW_DOWN"):
        x, y = m[name]
        items.append(dict(name=name, kind="func", x=x, y=y, w=FUNC_SIZE[0], h=FUNC_SIZE[1]))
    bx = m["BRT"][0]
    by = (m["BRT"][1] + m["DIM"][1]) / 2
    for name, sign in (("BRT", -1), ("DIM", 1)):
        items.append(dict(name=name, kind="brtdim", x=bx, y=by + sign * (BRTDIM_HALF_H + BRTDIM_WEB) / 2,
                          w=BRTDIM_SIZE[0], h=BRTDIM_HALF_H))
    for name in ("1", "2", "3", "4", "5", "6", "7", "8", "9", "DOT", "0", "PLUSMINUS"):
        x, y = m[name]
        items.append(dict(name=name, kind="number", x=x, y=y, d=NUMBER_D))
    for name in [chr(c) for c in range(ord("A"), ord("Z") + 1)] + ["SLASH", "SP", "OVFY", "CLR"]:
        x, y = m[name]
        items.append(dict(name=name, kind="letter", x=x, y=y, w=LETTER_SIZE[0], h=LETTER_SIZE[1]))
    for i, label in enumerate(TOP_LIGHTS):
        items.append(dict(name=label or "LIGHT_BLANK", kind="light", x=TOP_LIGHT_X0 + i * TOP_LIGHT_PITCH,
                          y=TOP_LIGHT_Y, w=LIGHT_SIZE[0], h=LIGHT_SIZE[1]))
    for name, x, y, w, h in SIDE_LIGHTS:
        items.append(dict(name=name, kind="light", x=x, y=y, w=w, h=h))
    return items


def draw(path, items, scale=6):
    S = scale
    img = Image.new("RGB", (int(W * S) + 2 * 30, int(H * S) + 2 * 30), (245, 245, 240))
    d = ImageDraw.Draw(img)
    o = 30
    try:
        font = ImageFont.truetype("arial.ttf", int(2.4 * S))
        small = ImageFont.truetype("arial.ttf", int(1.8 * S))
    except OSError:
        font = small = ImageFont.load_default()

    def P(x, y):
        return (o + x * S, o + y * S)

    def rect(x0, y0, x1, y1, **kw):
        d.rectangle([P(x0, y0), P(x1, y1)], **kw)

    d.rounded_rectangle([P(0, 0), P(W, H)], radius=3 * S, fill=(60, 66, 72), outline=(20, 20, 20), width=2)
    # module behind the panel (dashed outline drawn as a thin box)
    rect(MOD_X, MOD_Y, MOD_X + MOD_W, MOD_Y + MOD_H, outline=(240, 200, 80), width=1)
    rect(*WINDOW, fill=(10, 10, 10), outline=(0, 0, 0))
    # text rows inside the window, to show the LSK alignment
    for k in range(6):
        y = LSK_Y0 + k * LSK_PITCH
        d.line([P(WINDOW[0] + 2, y), P(WINDOW[2] - 2, y)], fill=(40, 160, 60), width=1)
    for it in items:
        k = it["kind"]
        if k == "number":
            r = it["d"] / 2
            d.ellipse([P(it["x"] - r, it["y"] - r), P(it["x"] + r, it["y"] + r)], fill=(15, 15, 15), outline=(200, 200, 200))
        else:
            fill = {"light": (90, 70, 30)}.get(k, (15, 15, 15))
            rect(it["x"] - it["w"] / 2, it["y"] - it["h"] / 2, it["x"] + it["w"] / 2, it["y"] + it["h"] / 2,
                 fill=fill, outline=(200, 200, 200))
        if k == "lsk":
            # tick bar towards the screen
            x0 = it["x"] + (it["w"] / 2 + 1.5) * (1 if it["x"] < CX else -1)
            x1 = WINDOW[0] - 1.5 if it["x"] < CX else WINDOW[2] + 1.5
            d.line([P(x0, it["y"]), P(x1, it["y"])], fill=(230, 230, 230), width=2)
            continue
        label = {"PLUSMINUS": "+/-", "DOT": ".", "SLASH": "/", "SLEW_LEFT": "<-", "SLEW_RIGHT": "->",
                 "SLEW_UP": "UP", "SLEW_DOWN": "DN", "LIGHT_BLANK": "", "MCDU_MENU": "MENU",
                 "BLANK1": "", "BLANK2": ""}.get(it["name"], it["name"])
        f = small if (k in ("func", "light", "brtdim") or len(label) > 2) else font
        if k == "light" and it["h"] > it["w"]:
            label = "\n".join(it["name"].replace("MCDU_MENU", "MENU"))
            d.multiline_text(P(it["x"], it["y"]), label, font=small, fill=(255, 255, 255), anchor="mm", spacing=0)
            continue
        tw = d.textlength(label, font=f)
        d.text((P(it["x"], it["y"])[0] - tw / 2, P(it["x"], it["y"])[1] - f.size / 2 - 1), label, font=f, fill=(255, 255, 255))
    for x, y in HOLES:
        r = HOLE_D / 2
        d.ellipse([P(x - r, y - r), P(x + r, y + r)], outline=(255, 90, 90), width=2)
    img.save(path)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("png")
    ap.add_argument("--csv", help="also write the layout table")
    args = ap.parse_args()
    items = layout()
    draw(args.png, items)
    if args.csv:
        with open(args.csv, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["name", "kind", "x", "y", "w", "h", "d"])
            for it in items:
                w.writerow([it["name"], it["kind"], f"{it['x']:.2f}", f"{it['y']:.2f}",
                            it.get("w", ""), it.get("h", ""), it.get("d", "")])
    print(f"module PCB at x {MOD_X:.2f}..{MOD_X + MOD_W:.2f}, y {MOD_Y:.2f}..{MOD_Y + MOD_H:.2f}")
    print(f"window x {WINDOW[0]:.2f}..{WINDOW[2]:.2f}, y {WINDOW[1]:.2f}..{WINDOW[3]:.2f} "
          f"({WINDOW[2] - WINDOW[0]:.2f} x {WINDOW[3] - WINDOW[1]:.2f})")
    print(f"LSK rows y {LSK_Y0:.2f} .. {LSK_Y0 + 5 * LSK_PITCH:.2f}, columns x {LSK_X[0]:.1f} / {LSK_X[1]:.1f}")


if __name__ == "__main__":
    main()
