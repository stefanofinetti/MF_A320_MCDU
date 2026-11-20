"""Export the display spacer for printing: STL Files/MCDU_DisplaySpacer.stl, one piece
(print 4), board end on the bed, peg up: the pilot hole for the M2.5 screw is vertical
and the peg prints on top. No support.

  "C:/Program Files/FreeCAD 1.1/bin/FreeCADCmd.exe" -c "exec(open('Hardware/tools/freecad/export_spacer.py').read())"

Reads MCDU.FCStd only; never saves it.
"""
import os

import FreeCAD as App
import MeshPart
import Part

V = App.Vector
OUT = "STL Files"

doc = App.openDocument(os.path.abspath("3D Files/MCDU.FCStd"))
doc.recompute()
os.makedirs(OUT, exist_ok=True)
sp = Part.getShape(doc.getObject("Spacer")).copy()
bb = sp.BoundBox
# the peg end has the small face: put the other end on the bed
top = [f for f in sp.Faces if abs(f.BoundBox.ZMax - bb.ZMax) < 1e-6 and f.BoundBox.ZLength < 1e-6]
if sum(f.Area for f in top) > 10.0:
    sp.rotate(V(0, 0, 0), V(1, 0, 0), 180)
    bb = sp.BoundBox
sp.translate(V(-bb.XMin, -bb.YMin, -bb.ZMin))
bb = sp.BoundBox
path = os.path.join(OUT, "MCDU_DisplaySpacer.stl")
MeshPart.meshFromShape(Shape=sp, LinearDeflection=0.01, AngularDeflection=0.0873, Relative=False).write(path)
print("OK %s: %.2f x %.2f x %.2f" % (path, bb.XLength, bb.YLength, bb.ZLength))
for z in (0.05, bb.ZMax - 0.05):
    print("  z %.2f section area %.2f mm2" % (z, sum(Part.Face(w).Area for w in sp.slice(V(0, 0, 1), z))))
App.closeDocument(doc.Name)
