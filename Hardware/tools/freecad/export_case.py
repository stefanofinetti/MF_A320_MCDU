"""Export the MCDU case tray for printing: STL Files/MCDU_Case.stl, back face on the bed,
open side up, as modelled. No support: the only ceilings over air are the top openings
(a 12 mm bridge) and the Ø5 counterbores of the board screws (1.8 deep, from the back),
checked on the solid 2026-11-20.

  "C:/Program Files/FreeCAD 1.1/bin/FreeCADCmd.exe" -c "exec(open('Hardware/tools/freecad/export_case.py').read())"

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
tray = Part.getShape(doc.getObject("CaseTray")).copy()
bb = tray.BoundBox
tray.translate(V(-bb.XMin, -bb.YMin, -bb.ZMin))
path = os.path.join(OUT, "MCDU_Case.stl")
MeshPart.meshFromShape(Shape=tray, LinearDeflection=0.01, AngularDeflection=0.0873, Relative=False).write(path)
print("OK %s: %.1f x %.1f x %.1f, %.0f cm3" % (path, bb.XLength, bb.YLength, bb.ZLength, tray.Volume / 1000))
App.closeDocument(doc.Name)
