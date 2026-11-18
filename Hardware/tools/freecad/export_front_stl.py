"""Export the front panel with all keys placed as a binary STL (no Mesh module: it stops
FreeCADCmd here). Then: python ../stl_heightmap.py ../../front_with_keys.stl ../../front_relief.png z

  "C:\Program Files\FreeCAD 1.1\bin\freecadcmd.exe" Hardware\tools\freecad\export_front_stl.py
"""
import struct
import FreeCAD as App, Part
doc = App.openDocument(r"D:\MobiFlight\MCDU\3D Files\MCDU.FCStd")
doc.recompute()
print("opened", flush=True)
shapes = [Part.getShape(doc.getObject("PanelPlate"))]
for o in doc.Objects:
    if o.TypeId == "App::Link" and o.Name.startswith("K_"):
        shapes.append(Part.getShape(o))
tris_out = []
for s in shapes:
    pts, tris = s.tessellate(0.1)
    for a, b, c in tris:
        tris_out.append((pts[a], pts[b], pts[c]))
with open("D:/MobiFlight/MCDU/Hardware/front_with_keys.stl", "wb") as f:
ront_with_keys.stl", "wb") as f:
ront_with_keys.stl", "wb") as f:
    f.write(b"\0" * 80 + struct.pack("<I", len(tris_out)))
    for t in tris_out:
        f.write(struct.pack("<12fH", 0, 0, 0, *[c for v in t for c in (v.x, v.y, v.z)], 0))
print("ok", len(tris_out), flush=True)
