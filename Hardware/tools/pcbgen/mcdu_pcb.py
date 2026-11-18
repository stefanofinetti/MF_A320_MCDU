"""MCDU main board: outline, holes and placement from the front layout and the FreeCAD model.

Run with KiCad's Python, from Hardware/tools/pcbgen:
  KPY mcdu_pcb.py ../../MCDU_Main/mcdu.net ../../MCDU_Main/MCDU_Main.kicad_pcb

Coordinates: the layout's (x right, y down from the unit's top-left corner) map to KiCad
x = 50 + x, y = 50 + y; in pcbkit's panel terms X = x, Y = -y. The top copper faces the
front panel, so the top view is the front view (as on the Glareshield boards).

* Front (F.Cu): the 74 tactiles under their keys, one warm white LED per key (above the
  switch; beside it, towards the screen, for the LSKs), the indicator LEDs under their
  windows, the display socket J1, the 12 V jack J2 and the fuse F1.
* Back (B.Cu): the Pico (USB at the top edge, in the board's notch), and the logic packed
  under the display, where no key pins come through.
* Holes: the board screws (M2.5) at the panel bosses, the four lower front mounting
  screws (M3), the display standoffs (M2.5); notches at the two top front screws and in
  front of the Pico's USB.
"""
import math
import os
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import pcbkit  # noqa: E402
import front_layout as L  # noqa: E402
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "schgen"))
from mcdu_keys import KEYS, INDICATORS  # noqa: E402

pcbkit.LIBS["MCDU"] = os.path.join(pcbkit.REPO, "Libraries", "MCDU.pretty")
NET, OUT = sys.argv[1], sys.argv[2]
k = pcbkit.Kit(NET, OUT, x0=50.0, y0=50.0)
mm = pcbnew.FromMM

# ---- board outline (layout coordinates) --------------------------------------------
BX0, BY0, BX1, BY1 = 2.5, 2.5, 143.5, 225.5          # 141 x 223, 0.5 inside the tray walls
TOP_NOTCH = [(0.4, 10.4), (135.6, 145.6)]             # round the two top front-screw columns
NOTCH_Y = 10.7
USB_NOTCH = (65.5, 80.5, 5.5)                         # x0, x1, depth to y (in front of the Pico USB)


def P(x, y):
    return (x, -y)


def outline():
    a, b = TOP_NOTCH
    u0, u1, ud = USB_NOTCH
    pts = [(a[1], BY0), (u0, BY0), (u0, ud), (u1, ud), (u1, BY0), (b[0], BY0), (b[0], NOTCH_Y),
           (BX1, NOTCH_Y), (BX1, BY1), (BX0, BY1), (BX0, NOTCH_Y), (a[1], NOTCH_Y)]
    k.poly([P(*q) for q in pts], pcbnew.Edge_Cuts, 0.1)


def hole(x, y, d):
    k.circle(x, -y, d / 2, pcbnew.Edge_Cuts, 0.1)


BOSSES = [(25, 22), (121, 22), (20, 100), (126, 100), (8, 140), (131, 140), (55.5, 222.5), (112, 222.5)]
FRONT_SCREWS_LOW = [(5.4, 107.0), (140.6, 107.0), (8.6, 200.0), (136.5, 200.0)]
MOD_HOLES = [(L.MOD_X + hx, L.MOD_Y + hy) for hx, hy in
             ((1.95, 5.55), (92.07, 5.55), (2.15, 53.62), (92.17, 53.72))]

outline()
for x, y in BOSSES:
    hole(x, y, 2.7)
for x, y in FRONT_SCREWS_LOW:
    hole(x, y, 3.4)
for x, y in MOD_HOLES:
    hole(x, y, 2.7)

# keep-out circles on both sides: panel bosses / tray tubes and columns are Ø6, display
# standoffs Ø4.5, WinCtrl mount bosses Ø10 under the board (back only)
KEEP_BOTH = [(x, y, 3.6) for x, y in BOSSES + FRONT_SCREWS_LOW] + [(x, y, 2.8) for x, y in MOD_HOLES]
KEEP_BACK = [(x, y, 5.5) for x, y in L.HOLES]
for x, y, r in KEEP_BOTH + KEEP_BACK:
    k.circle(x, -y, r, pcbnew.Dwgs_User, 0.1)


def keepout(x, y, r, layers):
    """No tracks or vias within r of a hole (the panel boss / tray tube presses there);
    the GND pour may still fill it."""
    z = pcbnew.ZONE(k.board)
    z.SetIsRuleArea(True)
    z.SetDoNotAllowTracks(True)
    z.SetDoNotAllowVias(True)
    z.SetDoNotAllowPads(False)
    z.SetDoNotAllowZoneFills(False)
    z.SetDoNotAllowFootprints(False)
    ls = pcbnew.LSET()
    for l in layers:
        ls.AddLayer(l)
    z.SetLayerSet(ls)
    o = z.Outline()
    o.NewOutline()
    for i in range(32):
        a = 2 * math.pi * i / 32
        o.Append(mm(50 + x + r * math.cos(a)), mm(50 + y + r * math.sin(a)))
    k.board.Add(z)


for x, y, r in KEEP_BOTH:
    keepout(x, y, r, (pcbnew.F_Cu, pcbnew.B_Cu))

# ---- keys: switches and their LEDs --------------------------------------------------
items = {it["name"]: it for it in L.layout()}
ref_of = {name: f"SW{i + 1}" for i, name in enumerate(KEYS)}
for name in KEYS:
    it = items[name]
    k.put(ref_of[name], it["x"], -it["y"], rot=0)

# backlight LEDs D201..: keys taken row by row, snaking, so each string of 3 stays local
LIT = [n for n in KEYS if n not in ("BLANK1", "BLANK2")]   # the blank keys have no legend to light
keys_sorted = sorted((items[n] for n in LIT), key=lambda it: (round(it["y"] / 6), it["x"]))
rows, row, last = [], [], None
for it in keys_sorted:
    if last is not None and abs(it["y"] - last) > 3:
        rows.append(row)
        row = []
    row.append(it)
    last = it["y"]
rows.append(row)
order = []
for i, r in enumerate(rows):
    order += r if i % 2 == 0 else r[::-1]
leds = sorted((r for r in k.comps if r.startswith("D") and int(r[1:]) >= 201), key=lambda r: int(r[1:]))
# LED courtyard (+-1.18) just clear of the switch courtyards: 6 x 6 +-3.54, MJTP1243 +-4.67
for ref, it in zip(leds, order):
    if it["kind"] == "lsk":                      # beside the switch, towards the screen
        dx = 6.1 if it["x"] < L.CX else -6.1
        k.put(ref, it["x"] + dx, -it["y"], rot=90)
    elif it["kind"] == "brtdim":                 # the two halves are 8.7 apart: LED on the right
        k.put(ref, it["x"] + 6.0, -it["y"], rot=90)
    else:                                         # above the switch body
        k.put(ref, it["x"], -(it["y"] - 5.0), rot=0)
extra = leds[len(order):]
for ref in extra:                                 # the spare 75th LED: left of BRT / DIM
    b, d = items["BRT"], items["DIM"]
    k.put(ref, b["x"] - 6.0, -(b["y"] + d["y"]) / 2, rot=90)

# ---- indicator lights ----------------------------------------------------------------
light = {it["name"]: it for it in L.layout() if it["kind"] == "light"}
names = {"FM1": "FM1", "IND": "IND", "RDY": "RDY", "FM2": "FM2", "FAIL": "FAIL", "FM": "FM", "MENU": "MCDU_MENU"}
for i, n in enumerate(INDICATORS):
    it = light[names[n]]
    y = it["y"]
    if n == "RDY":
        y = 10.5                                  # clear of the USB notch and the Pico's USB peg holes
    k.put(f"D{101 + i}", it["x"], -y, rot=90 if it["h"] > it["w"] else 0)

# ---- display socket, jack, fuse (front) ---------------------------------------------
pin9, pin1 = L.MOD_Y + 19.43, L.MOD_Y + 39.75
k.put("J1", L.MOD_X + 1.15, -(pin9 + pin1) / 2, rot=180)


def place_by_courtyard(ref, x0, y0, x1, y1, rot, back=False):
    """Rotate, then move so the courtyard box is centred in (x0, y0)-(x1, y1) (layout)."""
    fp = k.put(ref, 0, 0, rot=rot, back=back)
    cx1, cy1, cx2, cy2 = k.rect_of(fp, pcbnew.B_CrtYd if back else pcbnew.F_CrtYd)
    mx, my = (cx1 + cx2) / 2, (cy1 + cy2) / 2
    tx, ty = (x0 + x1) / 2, -(y0 + y1) / 2
    fp.Move(pcbnew.VECTOR2I(mm(tx - mx), mm(-(ty - my))))
    return fp


# jack (PJ-102A, the Glareshield footprint): at 0 deg its mouth faces up (-y), body from
# local y -10.75 (mouth) to 3.75, x +-4.55. Mouth on the board's top edge, centred on the
# tray's 12 V opening.
j2 = k.put("J2", 0, 0, rot=0)
j2.SetPosition(pcbnew.VECTOR2I(mm(50 + 124.5), mm(50 + BY0 + 10.75)))
k.put("F1", 113.0, -14.0, rot=90)

# ---- Pico on the back, USB up into the notch --------------------------------------------
k.put("U1", L.CX, -29.0, rot=0, back=True)

# ---- logic on the back, packed under the display -------------------------------------
occ = []


def add_rect(fp, layer):
    occ.append(k.rect_of(fp, layer))


for ref in k.placed:
    fp = k.placed[ref]
    add_rect(fp, pcbnew.B_CrtYd if fp.IsFlipped() else pcbnew.F_CrtYd)  # THT pins too
THT = []
for ref, fp in k.placed.items():
    for p in fp.Pads():
        if p.HasHole():
            bb = p.GetBoundingBox()
            THT.append((pcbnew.ToMM(bb.GetX()) - 50 - 1.0, -(pcbnew.ToMM(bb.GetBottom()) - 50) - 1.0,
                        pcbnew.ToMM(bb.GetRight()) - 50 + 1.0, -(pcbnew.ToMM(bb.GetY()) - 50) + 1.0))
for x, y, r in KEEP_BOTH + KEEP_BACK:
    THT.append((x - r, -y - r, x + r, -y + r))
pico = k.rect_of(k.placed["U1"], pcbnew.B_CrtYd)


def inside_back(x1, y1, x2, y2):
    if x1 < BX0 + 1 or x2 > BX1 - 1 or y2 > -(NOTCH_Y + 1) or y1 < -(BY1 - 1):
        return False
    for o in THT + [pico]:
        if x1 < o[2] and o[0] < x2 and y1 < o[3] and o[1] < y2:
            return False
    return True


def pack(ref, x, y, rots=(0, 90)):
    k.pack(ref, x, -y, k.packed, inside_back, rots=rots, back=True, margin=1.0, reach=70.0)


# shift-register chain and indicator driver left of the Pico, column resistors beside them
pack("U2", 45, 45, rots=(90,))
pack("U3", 45, 62, rots=(90,))
pack("U4", 45, 80, rots=(90,))
for ref in ("C5", "C6", "C7", "R1", "R2"):
    pack(ref, 38, 70)
for i in range(10):
    pack(f"R{301 + i}", 56, 45 + i * 4)
# Pico supply caps next to it
for ref in ("C1", "C2", "C3", "C4"):
    pack(ref, 90, 30)
# backlight power right of the Pico: reverse protection, bulk caps, low-side MOSFET
for ref in ("Q2", "R5", "R6", "C8", "C9", "Q1", "R3", "R4"):
    pack(ref, 105, 45)
# string resistors under the display, right half
for i in range(24):
    pack(f"R{201 + i}", 95 + (i % 5) * 5, 60 + (i // 5) * 6)

k.save()
