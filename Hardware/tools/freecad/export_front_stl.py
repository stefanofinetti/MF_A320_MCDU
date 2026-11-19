"""Export the front panel with all keys placed as a binary STL, for a relief view, and
the white legends alone, so the view can paint them.

  "C:/Program Files/FreeCAD 1.1/bin/freecadcmd.exe" Hardware/tools/freecad/export_front_stl.py
  python Hardware/tools/stl_heightmap.py Hardware/front_with_keys.stl Hardware/front_relief.png z
      --overlay Hardware/front_with_keys_white.stl

The STL is written by hand: importing the Mesh module stops FreeCADCmd here (2026-11-18).
"""
import struct

import FreeCAD as App
import Part

SRC = "D:/MobiFlight/MCDU/3D Files/MCDU.FCStd"
OUT = "D:/MobiFlight/MCDU/Hardware/front_with_keys.stl"


def write_stl(path, shapes):
    tris_out = []
    for s in shapes:
        pts, tris = s.tessellate(0.05)
        for a, b, c in tris:
            tris_out.append((pts[a], pts[b], pts[c]))
    with open(path, "wb") as f:
        f.write(b"\0" * 80 + struct.pack("<I", len(tris_out)))
        for t in tris_out:
            f.write(struct.pack("<12fH", 0, 0, 0, *[c for v in t for c in (v.x, v.y, v.z)], 0))
    print("ok", path, len(tris_out), flush=True)


doc = App.openDocument(SRC)
doc.recompute()
shapes = [Part.getShape(doc.getObject(n)) for n in ("PanelPlate", "PanelIsland", "TickWhite", "TickClear")]
whites = []
for o in doc.Objects:
    if o.TypeId == "App::Part" and o.Name.startswith("K_"):
        shapes.append(Part.getShape(o))
        for b in o.Group:
            if b.Name.startswith("KW_"):
                s = b.Shape.copy()
                s.Placement = o.Placement.multiply(s.Placement)
                whites.append(s)
write_stl(OUT, shapes)
write_stl(OUT.replace(".stl", "_white.stl"), whites)
