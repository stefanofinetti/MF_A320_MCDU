"""The 0/1 switch's wires and the way the tray goes on (project RULE 1, 2026-12-30).

  "C:/Program Files/FreeCAD 26.3/bin/freecadcmd.exe" -c "exec(open('Hardware/tools/freecad/mcdu_switch_check.py').read())"
  (MCDU_FCSTD=<file> checks a trial copy instead of 3D Files/MCDU.FCStd)

1. Four wires along the routes in docs/assembly.md, against every solid near them.
2. The tray moved back in steps along its insertion path: what is already on the panel
   (board, switch hanging on its bushing with the nut loose, wires, tongue) must stay clear.
Never saves the model.
"""
import os

import FreeCAD as App
import Part

V = App.Vector
ROOT = "D:/MobiFlight/MCDU"
doc = App.openDocument(os.environ.get("MCDU_FCSTD") or ROOT + "/3D Files/MCDU.FCStd", True)
src = open(ROOT + "/Hardware/tools/freecad/mcdu_clearance.py", encoding="utf-8").read().rsplit("main()", 1)[0]
ns = {"__file__": ROOT + "/Hardware/tools/freecad/mcdu_clearance.py"}
exec(src, ns)
sh = ns["solids"](doc)

# x from the left, y from the top edge, Z; the first and last points are solder joints
WIRES = {
    "Pico 3V3_EN": (0.8, [(15.3, 14.4, -13.36), (15.3, 16.4, -13.4), (12.4, 15.2, -13.6), (9.8, 10.1, -15.5),
                          (9.8, 10.1, -20.6), (12.5, 8.6, -21.0), (59.0, 8.6, -21.0), (62.3, 12.49, -20.6)]),
    "Pico GND": (0.8, [(20.0, 14.4, -13.36), (20.0, 16.4, -15.6), (12.4, 15.2, -15.8), (8.7, 10.1, -16.6),
                       (8.7, 10.1, -20.6), (12.5, 7.4, -21.0), (60.0, 7.4, -21.0), (62.3, 9.95, -20.6)]),
    "12 V from the jack": (1.2, [(20.0, 14.4, -8.54), (20.0, 16.4, -9.6), (29.5, 16.4, -11.0), (109.5, 16.2, -14.0),
                                 (111.0, 16.55, -17.6)]),
    "12 V to the fuse": (1.2, [(24.7, 14.4, -8.54), (24.7, 16.4, -7.4), (29.5, 14.7, -7.4), (109.5, 14.7, -7.4)]),
}


def wire(d, pts):
    p = [V(x, -y, z) for x, y, z in pts]
    out = [Part.makeSphere(d / 2, q) for q in p[1:-1]]
    out += [Part.makeCylinder(d / 2, (b - a).Length, a, b - a) for a, b in zip(p, p[1:])]
    return out


def near(piece, names, reach=4.0):
    best = (reach, "nothing within %g" % reach)
    for n in names:
        s = sh[n]
        e = App.BoundBox(piece.BoundBox)
        e.enlarge(reach)
        if e.intersect(s.BoundBox):
            c = ns["crop"](s, piece.BoundBox)
            if c.Faces:
                best = min(best, (piece.distToShape(c)[0], n))
    return best


bad = 0
body = {}
for name, (d, pts) in WIRES.items():
    pieces = wire(d, pts)
    body[name] = pieces
    k = len(pts) - 2                                      # spheres first, then the straight runs
    runs = pieces[k:]
    ends = {id(runs[0]), id(runs[-1])}
    best = (99, "")
    for q in pieces:
        skip = {"PowerSwitch.SwitchBody"} if id(q) == id(runs[0]) or q is pieces[0] else set()
        if id(q) == id(runs[-1]):                         # soldered here: its own pad
            continue
        best = min(best, near(q, [n for n in sh if n not in skip]))
    bad += best[0] < 0.05
    print("wire %-20s d %.1f: closest %.2f  %s" % (name, d, *best))
names = list(body)
for i, a in enumerate(names):
    for b in names[i + 1:]:
        m = min(p.distToShape(q)[0] for p in body[a] for q in body[b])
        print("wire to wire  %-20s %-20s %.2f" % (a, b, m))

tray = sh["Case.CaseTray"]
region = Part.makeBox(150, 26, 34, V(-2, -24, -30))       # everything the switch changes
piece = tray.common(region)
fixed = {"SwitchBody": sh["PowerSwitch.SwitchBody"], "plate and tongue": sh["FrontPanel.PanelPlate"].common(region),
         "board": sh["board.pcb"].common(region),
         "nut 1 mm loose": sh["PowerSwitch.SwitchNut"].translated(V(0, 1.0, 0))}
for n, ps in body.items():
    fixed["wire " + n] = Part.makeCompound([p.common(region) for p in ps])
low = {}
for step in range(0, 31):
    t = piece.translated(V(0, 0, -step))
    for n, s in fixed.items():
        q = s.translated(V(0, -0.2, 0)) if n == "SwitchBody" else s       # 0.2 off the wall while sliding
        if not q.BoundBox.intersect(App.BoundBox(t.BoundBox)):
            continue
        d = q.distToShape(t)[0]
        if d < 1e-6 and q.common(t).Volume < 1e-4:
            d = 0.0005                                    # touching faces only
        if n not in low or d < low[n][0]:
            low[n] = (d, step)
for n, (d, step) in low.items():
    bad += d < 1e-6
    print("tray sliding on, against %-26s closest %.2f, tray %d mm back%s" % (n, d, step, "  COLLISION" if d < 1e-6 else ""))
print("PROBLEMS:", bad)
App.closeDocument(doc.Name)
