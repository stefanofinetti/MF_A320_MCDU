"""Export the MCDU keys for printing: three STLs, one per filament, with all 74 keys laid
out on a 250 x 250 plate, face up as modelled (stem on the bed, top surface last).

  STL Files/MCDU_Keys-black.stl   casing + black top layer of every key
  STL Files/MCDU_Keys-clear.stl   clear block + clear fill under the legend
  STL Files/MCDU_Keys-white.stl   white legends (the top 0.24)

The three share one coordinate frame: in Bambu Studio import the black one, then add the
other two with "Add part" on that object (a thin white-only STL imported alone can be
taken for inches, 2026 glareshield). Run from the repository root:

  "C:/Program Files/FreeCAD 1.1/bin/FreeCADCmd.exe" -c "exec(open('Hardware/tools/freecad/export_print.py').read())"

Reads MCDU.FCStd only; never saves it.
"""
import os

import FreeCAD as App
import MeshPart
import Part

V = App.Vector
OUT = "STL Files"
GAP = 4.0          # between key flanges on the plate
PLATE = 250.0
ORDER = ["lsk", "func", "brtdim", "letter", "number"]

os.makedirs(OUT, exist_ok=True)
doc = App.openDocument(os.path.abspath("3D Files/MCDU.FCStd"))
doc.recompute()


def local(obj):
    """Shape of a child of a key part, in the key's own frame."""
    return Part.getShape(obj, "", needSubElement=False, transform=True)


keys = []
for o in doc.Objects:
    if o.TypeId == "App::Part" and o.Name.startswith("K_"):
        ch = {c.Name.split("_")[0]: c for c in o.Group}
        kind = ch["KC"].LinkedObject.Name.split("_", 1)[1]
        black = [local(ch["KC"]), local(ch["KK"])]
        clear = [local(ch["KB"])] + ([local(ch["KT"])] if "KT" in ch else [])
        white = [local(ch["KW"])] if "KW" in ch else []
        bb = Part.makeCompound(black + clear).BoundBox
        keys.append(dict(name=o.Name[2:], kind=kind, black=black, clear=clear, white=white, bb=bb))
keys.sort(key=lambda k: (ORDER.index(k["kind"]), k["name"]))

# shelf packing, rows of keys left to right
x = y = 0.0
row_h = 0.0
placed = {"black": [], "clear": [], "white": []}
for k in keys:
    w, h = k["bb"].XLength, k["bb"].YLength
    if x + w > PLATE:
        x, y, row_h = 0.0, y + row_h + GAP, 0.0
    move = V(x - k["bb"].XMin, -(y + h) - k["bb"].YMin, -k["bb"].ZMin)
    for mat in placed:
        for s in k[mat]:
            s = s.copy()
            s.translate(move)
            placed[mat].append(s)
    x += w + GAP
    row_h = max(row_h, h)
print("plate used %.0f x %.0f mm" % (PLATE, y + row_h))
if y + row_h > PLATE:
    print("WARNING: the keys do not fit one plate")

for mat, shapes in placed.items():
    comp = Part.makeCompound(shapes)
    m = MeshPart.meshFromShape(Shape=comp, LinearDeflection=0.01, AngularDeflection=0.0873, Relative=False)
    path = os.path.join(OUT, "MCDU_Keys-%s.stl" % mat)
    m.write(path)
    b = m.BoundBox
    print("OK %-28s facets %8d  x %.1f..%.1f y %.1f..%.1f z %.2f..%.2f" % (
        os.path.basename(path), m.CountFacets, b.XMin, b.XMax, b.YMin, b.YMax, b.ZMin, b.ZMax))
App.closeDocument(doc.Name)
