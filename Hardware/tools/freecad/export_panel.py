"""Export the MCDU front panel for printing (0.2 nozzle, 0.12 layers: the user, 2026-11-19, so the indicator letters get three lines), both parts face down:

  STL Files/MCDU_Panel.3mf       the plate as one object of four filaments: plate, bosses,
                                 screw columns and indicator light tubes grey-blue (slot 2,
                                 the user's structure colour); the frames round the
                                 indicator windows black (slot 1); the tick fill white on
                                 the face (slot 3, two 0.12 layers); the tick and window
                                 fill clear (slot 4)
  STL Files/MCDU_Island.stl      the raised island, one colour (grey-blue, slot 2), pins up
  STL Files/MCDU_NumFrame.stl    the number key frame (2026-12-14), one colour, flat: the
                                 face that is glued on the panel's back on the bed

The plate's face is on the bed (no support, checked 2026-11-19); the island too. Print the
plate with 0.12 layers (first layer 0.10 or 0.12: either way the white is two layers).
Run from the repository root:

  "C:/Program Files/FreeCAD 1.1/bin/FreeCADCmd.exe" -c "exec(open('Hardware/tools/freecad/export_panel.py').read())"

Reads MCDU.FCStd only; never saves it.
"""
import os
import zipfile

import FreeCAD as App
import Mesh
import MeshPart
import Part

V = App.Vector
OUT = "STL Files"
FILAMENT = {"black": 1, "grey": 2, "white": 3, "clear": 4}


def face_down(shape):
    s = shape.copy()
    s.rotate(V(0, 0, 0), V(1, 0, 0), 180)
    return s


def mesh(shape):
    return MeshPart.meshFromShape(Shape=shape, LinearDeflection=0.01, AngularDeflection=0.0873, Relative=False)


def mesh_xml(shape):
    pts, tris = mesh(shape).Topology
    v = "".join('<vertex x="%.4f" y="%.4f" z="%.4f"/>' % (p.x, p.y, p.z) for p in pts)
    t = "".join('<triangle v1="%d" v2="%d" v3="%d"/>' % f for f in tris)
    return "<mesh><vertices>%s</vertices><triangles>%s</triangles></mesh>" % (v, t), len(tris)


doc = App.openDocument(os.path.abspath("3D Files/MCDU.FCStd"))
doc.recompute()
os.makedirs(OUT, exist_ok=True)

# ---- plate: three parts in one frame, centred on the 256 plate, face on the bed
def shape(name):
    return Part.getShape(doc.getObject(name))


parts = [("Plate", "grey", face_down(shape("PanelPlate").fuse(shape("LightTubes")).removeSplitter())),
         ("Window frames", "black", face_down(shape("LightFrame"))),
         ("Tick white", "white", face_down(shape("TickWhite"))),
         ("Clear fill", "clear", face_down(Part.makeCompound([shape("TickClear"), shape("LightFill")])))]
bb = Part.makeCompound([p[2] for p in parts]).BoundBox
shift = V(-(bb.XMin + bb.XMax) / 2, -(bb.YMin + bb.YMax) / 2, -bb.ZMin)
res, cfg = [], []
facets = 0
for i, (name, mat, s) in enumerate(parts, start=1):
    s.translate(shift)
    xml, n = mesh_xml(s)
    facets += n
    res.append('<object id="%d" type="model">%s</object>' % (i, xml))
    cfg.append('<part id="%d" subtype="normal_part"><metadata key="name" value="%s"/>'
               '<metadata key="extruder" value="%d"/></part>' % (i, name, FILAMENT[mat]))
top = len(parts) + 1
res.append('<object id="%d" type="model"><components>%s</components></object>'
           % (top, "".join('<component objectid="%d" transform="1 0 0 0 1 0 0 0 1 0 0 0"/>' % i
                           for i in range(1, top))))
model = ('<?xml version="1.0" encoding="UTF-8"?>\n'
         '<model unit="millimeter" xml:lang="en-US" '
         'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" '
         'xmlns:BambuStudio="http://schemas.bambulab.com/package/2021">\n'
         '<metadata name="Application">BambuStudio-02.00.00.00</metadata>\n'
         '<metadata name="BambuStudio:3mfVersion">1</metadata>\n'
         '<metadata name="Title">MCDU front panel</metadata>\n'
         '<resources>\n%s\n</resources>\n<build>\n'
         '<item objectid="%d" transform="1 0 0 0 1 0 0 0 1 128 128 0" printable="1"/>\n'
         '</build>\n</model>\n') % ("\n".join(res), top)
config = ('<?xml version="1.0" encoding="UTF-8"?>\n<config>\n'
          '<object id="%d"><metadata key="name" value="MCDU front panel"/>'
          '<metadata key="extruder" value="1"/>%s</object>\n</config>\n') % (top, "".join(cfg))
content_types = ('<?xml version="1.0" encoding="UTF-8"?>\n'
                 '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                 '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                 '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
                 '<Default Extension="config" ContentType="text/xml"/>'
                 '</Types>\n')
rels = ('<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Target="/3D/3dmodel.model" Id="rel-1" '
        'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>\n')
path = os.path.join(OUT, "MCDU_Panel.3mf")
with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
    z.writestr("[Content_Types].xml", content_types)
    z.writestr("_rels/.rels", rels)
    z.writestr("3D/3dmodel.model", model)
    z.writestr("Metadata/model_settings.config", config)
print("OK %s: plate %.1f x %.1f x %.2f, %d facets" % (path, bb.XLength, bb.YLength, bb.ZLength, facets))

# ---- island: one STL, face down, on the bed
isl = face_down(Part.getShape(doc.getObject("PanelIsland")))
ib = isl.BoundBox
isl.translate(V(-ib.XMin, -ib.YMin, -ib.ZMin))
path = os.path.join(OUT, "MCDU_Island.stl")
mesh(isl).write(path)
print("OK %s: %.1f x %.1f x %.2f" % (path, ib.XLength, ib.YLength, ib.ZLength))

# ---- number key frame: one STL, glued face (the panel back side) on the bed
nf = face_down(Part.getShape(doc.getObject("NumFrame")))
nb = nf.BoundBox
nf.translate(V(-nb.XMin, -nb.YMin, -nb.ZMin))
path = os.path.join(OUT, "MCDU_NumFrame.stl")
mesh(nf).write(path)
print("OK %s: %.1f x %.1f x %.2f" % (path, nb.XLength, nb.YLength, nb.ZLength))
App.closeDocument(doc.Name)
