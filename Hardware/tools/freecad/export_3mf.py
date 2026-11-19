"""Export the MCDU keys as a Bambu Studio 3MF: every key one object made of three parts
(black, clear, white) with the filament already set, laid out face up on the plate as
modelled (stem on the bed), so the slicer does not have to orient anything.

Filaments as loaded in the user's AMS (2026-11-18): black PLA slot 1, white PLA slot 3,
clear PLA slot 4.

  "C:/Program Files/FreeCAD 1.1/bin/FreeCADCmd.exe" -c "exec(open('Hardware/tools/freecad/export_3mf.py').read())"
  ... -c "SUBSET=['LSK1L','DIR','RADNAV','BRT','DIM','A','OVFY','8','PLUSMINUS']; exec(open(...).read())"

With SUBSET the file is MCDU_Keys-test.3mf and carries three pieces of the front panel
with the holes of those keys. COUPONS (layout boxes x0, y0, x1, y1) and NAME override the
pieces and the file name; a SUBSET that names no key gives a panel-only file. The fit test
of the two-part panel at 0.4 against keys at 0.2 (2026-11-19), two files, two prints:

  ... -c "SUBSET=['SLEW_LEFT','SLEW_UP','SLEW_RIGHT','SLEW_DOWN','BLANK1','MENU','BRT','DIM']; COUPONS=[]; NAME='MCDU_Keys-fit'; exec(open(...).read())"
  ... -c "SUBSET=['-']; COUPONS=[(10.0, 144.0, 49.0, 168.0), (97.0, 108.0, 129.0, 136.0), (3.0, 44.0, 34.0, 60.0)]; NAME='MCDU_Panel-fit'; exec(open(...).read())"

Reads MCDU.FCStd only; never saves it.
"""
import os
import zipfile

import FreeCAD as App
import MeshPart
import Part

V = App.Vector
OUT = "STL Files"
GAP = 4.0
PLATE = 250.0
ORDER = ["lsk", "func", "brtdim", "letter", "number"]
FILAMENT = {"black": 1, "white": 3, "clear": 4}
SUBSET = globals().get("SUBSET")
COUPONS = globals().get("COUPONS", [(3.0, 43.0, 17.0, 63.0), (96.0, 110.0, 128.0, 135.0), (40.0, 164.0, 71.0, 194.0)])
NAME = globals().get("NAME")      # output file name without .3mf (default MCDU_Keys[-test])


def local(obj):
    return Part.getShape(obj, "", needSubElement=False, transform=True)


def mesh_xml(shape):
    m = MeshPart.meshFromShape(Shape=shape, LinearDeflection=0.01, AngularDeflection=0.0873, Relative=False)
    pts, tris = m.Topology
    v = "".join('<vertex x="%.4f" y="%.4f" z="%.4f"/>' % (p.x, p.y, p.z) for p in pts)
    t = "".join('<triangle v1="%d" v2="%d" v3="%d"/>' % f for f in tris)
    return "<mesh><vertices>%s</vertices><triangles>%s</triangles></mesh>" % (v, t), len(tris)


doc = App.openDocument(os.path.abspath("3D Files/MCDU.FCStd"))
doc.recompute()

# objects to write: (name, [(part name, material, shape)])
objects = []
for o in doc.Objects:
    if o.TypeId == "App::Part" and o.Name.startswith("K_"):
        name = o.Name[2:]
        if SUBSET and name not in SUBSET:
            continue
        ch = {c.Name.split("_")[0]: c for c in o.Group}
        kind = ch["KC"].LinkedObject.Name.split("_", 1)[1]
        parts = [(name + " black", "black", Part.makeCompound([local(ch["KC"]), local(ch["KK"])])),
                 (name + " clear", "clear", Part.makeCompound([local(ch["KB"])] + ([local(ch["KT"])] if "KT" in ch else [])))]
        if "KW" in ch:
            parts.append((name + " white", "white", local(ch["KW"])))
        objects.append(dict(name=name, kind=kind, parts=parts))
objects.sort(key=lambda k: (ORDER.index(k["kind"]), k["name"]))
if SUBSET:
    # plate and island pieces, each face down as the real parts print
    for body in ("PanelPlate", "PanelIsland"):
        panel = Part.getShape(doc.getObject(body))
        for i, (x0, y0, x1, y1) in enumerate(COUPONS):
            s = panel.common(Part.makeBox(x1 - x0, y1 - y0, 6.0, V(x0, -y1, -2.0)))
            if s.Volume < 1.0:
                continue
            s.translate(V(-(x0 + x1) / 2, (y0 + y1) / 2, 0))
            s.rotate(V(0, 0, 0), V(1, 0, 0), 180)
            nm = "%s piece %d" % ("Panel" if body == "PanelPlate" else "Island", i + 1)
            objects.append(dict(name=nm, kind="panel", parts=[(nm, "black", s)]))

# every object: shift so its own frame has the box centred on X/Y and the bottom at Z 0
for ob in objects:
    bb = Part.makeCompound([p[2] for p in ob["parts"]]).BoundBox
    shift = V(-(bb.XMin + bb.XMax) / 2, -(bb.YMin + bb.YMax) / 2, -bb.ZMin)
    ob["parts"] = [(n, m, s.copy()) for n, m, s in ob["parts"]]
    for _, _, s in ob["parts"]:
        s.translate(shift)
    ob["w"], ob["h"] = bb.XLength, bb.YLength

# shelf packing on the plate, centred
x = y = row_h = 0.0
for ob in objects:
    if x + ob["w"] > PLATE:
        x, y, row_h = 0.0, y + row_h + GAP, 0.0
    ob["pos"] = (x + ob["w"] / 2, y + ob["h"] / 2)
    x += ob["w"] + GAP
    row_h = max(row_h, ob["h"])
used_h = y + row_h
off_x, off_y = (256 - PLATE) / 2, (256 + used_h) / 2

res, build, cfg = [], [], []
oid = 1
facets = 0
for ob in objects:
    comp_ids = []
    cfg_parts = []
    for pname, mat, shape in ob["parts"]:
        xml, n = mesh_xml(shape)
        facets += n
        res.append('<object id="%d" type="model">%s</object>' % (oid, xml))
        comp_ids.append(oid)
        cfg_parts.append('<part id="%d" subtype="normal_part"><metadata key="name" value="%s"/>'
                         '<metadata key="extruder" value="%d"/></part>' % (oid, pname, FILAMENT[mat]))
        oid += 1
    comps = "".join('<component objectid="%d" transform="1 0 0 0 1 0 0 0 1 0 0 0"/>' % c for c in comp_ids)
    res.append('<object id="%d" type="model"><components>%s</components></object>' % (oid, comps))
    px, py = off_x + ob["pos"][0], off_y - ob["pos"][1]
    build.append('<item objectid="%d" transform="1 0 0 0 1 0 0 0 1 %.3f %.3f 0" printable="1"/>' % (oid, px, py))
    cfg.append('<object id="%d"><metadata key="name" value="%s"/><metadata key="extruder" value="%d"/>%s</object>'
               % (oid, ob["name"], FILAMENT[ob["parts"][0][1]], "".join(cfg_parts)))
    oid += 1

model = ('<?xml version="1.0" encoding="UTF-8"?>\n'
         '<model unit="millimeter" xml:lang="en-US" '
         'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" '
         'xmlns:BambuStudio="http://schemas.bambulab.com/package/2021">\n'
         '<metadata name="Application">BambuStudio-02.00.00.00</metadata>\n'
         '<metadata name="BambuStudio:3mfVersion">1</metadata>\n'
         '<metadata name="Title">MCDU keys</metadata>\n'
         '<resources>\n%s\n</resources>\n<build>\n%s\n</build>\n</model>\n') % ("\n".join(res), "\n".join(build))
config = ('<?xml version="1.0" encoding="UTF-8"?>\n<config>\n%s\n</config>\n') % "\n".join(cfg)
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

os.makedirs(OUT, exist_ok=True)
path = os.path.join(OUT, (NAME or "MCDU_Keys%s" % ("-test" if SUBSET else "")) + ".3mf")
with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
    z.writestr("[Content_Types].xml", content_types)
    z.writestr("_rels/.rels", rels)
    z.writestr("3D/3dmodel.model", model)
    z.writestr("Metadata/model_settings.config", config)
print("OK %s: %d objects, %d facets, plate %.0f x %.0f mm" % (path, len(objects), facets, PLATE, used_h))
App.closeDocument(doc.Name)
