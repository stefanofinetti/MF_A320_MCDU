"""Export the front panel with all keys placed as a binary STL, for a relief view.

  "C:/Program Files/FreeCAD 1.1/bin/freecadcmd.exe" Hardware/tools/freecad/export_front_stl.py
  python Hardware/tools/stl_heightmap.py Hardware/front_with_keys.stl Hardware/front_relief.png z

The STL is written by hand: importing the Mesh module stops FreeCADCmd here (2026-11-18).
"""
import struct

import FreeCAD as App
import Part

SRC = "D:/MobiFlight/MCDU/3D Files/MCDU.FCStd"
OUT = "D:/MobiFlight/MCDU/Hardware/front_with_keys.stl"

doc = App.openDocument(SRC)
doc.recompute()
shapes = [Part.getShape(doc.getObject("PanelPlate"))]
for o in doc.Objects:
    if o.TypeId == "App::Link" and o.Name.startswith("K_"):
        shapes.append(Part.getShape(o))
tris_out = []
for s in shapes:
    pts, tris = s.tessellate(0.1)
    for a, b, c in tris:
        tris_out.append((pts[a], pts[b], pts[c]))
with open(OUT, "wb") as f:
    f.write(b"\0" * 80 + struct.pack("<I", len(tris_out)))
    for t in tris_out:
        f.write(struct.pack("<12fH", 0, 0, 0, *[c for v in t for c in (v.x, v.y, v.z)], 0))
print("ok", len(tris_out), flush=True)
