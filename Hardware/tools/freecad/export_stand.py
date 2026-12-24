"""Export the two desk stand brackets for printing: STL Files/MCDU_StandL.stl and
MCDU_StandR.stl (mirror images, print one of each), foot flat on the bed: the largest bed
face and the least overhang of the orientations tried (2026-12-24). Supports are needed
under the flange, 10 mm out of the cheek, and at the top of the cheek's window.

  "C:/Program Files/FreeCAD 26.3/bin/freecadcmd.exe" -c "exec(open('Hardware/tools/freecad/export_stand.py').read())"

Reads MCDU.FCStd only; never saves it.
"""
import math
import os

import FreeCAD as App
import MeshPart
import Part

V = App.Vector
OUT = "STL Files"

doc = App.openDocument(os.environ.get("MCDU_FCSTD") or os.path.abspath("3D Files/MCDU.FCStd"))
doc.recompute()
os.makedirs(OUT, exist_ok=True)
angle = math.radians(float(doc.getObject("Params").get("stand_angle")))
turn = App.Rotation(V(0, -math.sin(angle), -math.cos(angle)), V(0, 0, -1))      # the desk's plane level
for side in "LR":
    s = Part.getShape(doc.getObject("Stand" + side)).copy()
    s.rotate(V(0, 0, 0), turn.Axis, math.degrees(turn.Angle))
    s = s.copy()
    bb = s.optimalBoundingBox(False)
    s.translate(V(-bb.XMin, -bb.YMin, -bb.ZMin))
    m = MeshPart.meshFromShape(Shape=s, LinearDeflection=0.01, AngularDeflection=0.0873, Relative=False)
    path = os.path.join(OUT, "MCDU_Stand%s.stl" % side)
    m.write(path)
    bed = sum(f.Area for f in m.Facets if f.Normal.z < -0.999 and max(p[2] for p in f.Points) < 0.01)
    print("OK %s: %.1f x %.1f x %.1f, %.0f cm3, %.0f mm2 on the bed, closed %s"
          % (path, bb.XLength, bb.YLength, bb.ZLength, s.Volume / 1000, bed, m.isSolid()))
App.closeDocument(doc.Name)
