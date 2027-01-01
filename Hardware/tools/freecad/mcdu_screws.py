"""The MCDU's screws against the whole model (project RULE 1: hardware too).

  "C:/Program Files/FreeCAD 1.1/bin/FreeCADCmd.exe" -c "exec(open('Hardware/tools/freecad/mcdu_screws.py').read())"
  (MCDU_FCSTD=<file> checks a trial copy instead of 3D Files/MCDU.FCStd)

Each screw is a cylinder a little under its hole (the shank must not touch the walls of
holes it passes through, and its tip must stop short of the hole's bottom), plus its head.
Every solid of the model and of the board STEP is measured against each one; the inserts
are not modelled, so a screw inside its insert hole shows as clear. Prints, per screw
type, the closest solid and the tip's margin to the bottom of its hole.
"""
import os
import sys

import FreeCAD as App
import Part

V = App.Vector
ROOT = "D:/MobiFlight/MCDU"
sys.path.insert(0, ROOT + "/Hardware/tools")
import front_layout as L  # noqa: E402

FILE = os.environ.get("MCDU_FCSTD") or ROOT + "/3D Files/MCDU.FCStd"
doc = App.openDocument(FILE)
g = doc.getObject("Params").get
pcb_top, pcb_t, back_out = g("pcb_top"), g("pcb_t"), g("back_out")
pcb_bot = pcb_top - pcb_t
BOSSES = [(25, 22), (121, 22), (20, 100), (126, 100), (8, 140), (131, 140), (55.5, 222.5), (112, 222.5)]
FS_LOW = [(5.4, 107.0), (140.6, 107.0), (8.6, 200.0), (136.5, 200.0)]
FS_TOP = [(6.0, 6.0), (140.0, 6.0)]
MOD = [(L.MOD_X + hx, L.MOD_Y + hy) for hx, hy in ((1.95, 5.55), (92.07, 5.55), (2.15, 53.62), (92.17, 53.72))]


def cyl(x, y, z0, length, d):
    return Part.makeCylinder(d / 2, length, V(x, -y, z0), V(0, 0, 1))


# name, positions, head bottom Z, length under the head, test diameter, head (d, k, below)
# "below": the head hangs under z0 (a cylinder head), or sinks into the part (countersunk)
SCREWS = [
    ("M2.5 x 12 board to panel insert", BOSSES, pcb_bot, 12.0, 2.5, (4.5, 1.7, True)),
    # from the face down: z0 is the tip; the countersunk head is the tapered hole's own shape
    ("M3 x 25 countersunk, front to tray insert (tip at Z -25)", FS_LOW, -25.0, 25.0, 2.9, None),
    ("M3 x 10 countersunk, front to tray insert, top (tip at Z -10)", FS_TOP, -10.0, 10.0, 2.9, None),
    ("M2.5 x 8 spacer, thread cut in PLA", MOD, pcb_bot, 8.0, 2.1, (4.5, 1.7, True)),
    ("M3 x 10 countersunk, stand to tray insert", L.HOLES, back_out - g("stand_flange_t"), 10.0, 2.9, None),
]

solids = {}
for o in doc.Objects:
    if o.TypeId == "App::Part" and o.Name.startswith("K_"):
        solids[o.Name] = Part.getShape(o)
for part in ("FrontPanel", "Display", "Case", "Plugs", "Stand", "PowerSwitch"):
    for b in (doc.getObject(part).Group if doc.getObject(part) else []):
        if b.TypeId in ("PartDesign::Body", "App::Link"):
            s = Part.getShape(b)
            if not s.isNull():
                solids[f"{part}.{b.Name}"] = s
step = doc.getObject("BoardSTEP").Shape.Solids
board = max(step, key=lambda x: x.BoundBox.XLength * x.BoundBox.YLength)
solids["board.pcb"] = board
for i, s in enumerate(x for x in step if x is not board):
    c = s.BoundBox.Center
    solids["board.p%03d@%.0f,%.0f" % (i, c.x, -c.y)] = s

bad = 0
for name, where, z0, length, d, head in SCREWS:
    worst = (99.0, "")
    for x, y in where:
        shank = cyl(x, y, z0, length, d)
        hd = None
        if head:
            hd_d, k, below = head
            hd = cyl(x, y, z0 - k, k, hd_d)
        for sn, s in solids.items():
            for piece, label in ((shank, "shank"), (hd, "head")):
                if piece is None or not piece.BoundBox.intersect(s.BoundBox):
                    continue
                dist = piece.distToShape(s)[0]
                if dist < 1e-6:
                    vol = piece.common(s).Volume
                    if vol > 1e-4:
                        # the head sits on its part's face: touching, never inside
                        print(f"  OVERLAP {name} {label} at ({x}, {y}) with {sn}: {vol:.3f} mm3")
                        bad += 1
                        continue
                if dist < worst[0]:
                    worst = (dist, f"{sn} ({label} at {x}, {y})")
    print(f"{name}: tip at Z {z0 + length:+.2f}; closest {worst[0]:.2f} to {worst[1]}")
print("OVERLAPS:", bad)
App.closeDocument(doc.Name)
