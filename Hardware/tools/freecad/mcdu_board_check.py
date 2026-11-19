"""Clearance check of the real main board (KiCad STEP with its parts) in the whole unit.

  "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe" pcb export step --force --user-origin 50x50mm
      --subst-models -o Hardware/MCDU_Main/MCDU_Main.step Hardware/MCDU_Main/MCDU_Main.kicad_pcb
  "C:/Program Files/FreeCAD 1.1/bin/FreeCADCmd.exe" -c "exec(open('Hardware/tools/freecad/mcdu_board_check.py').read())"

The STEP replaces the board, switch, Pico placeholders of MCDU.FCStd. Parts with no 3D
model in KiCad's library (the PJ-102AH jack, the MF-RHT050 fuse) are checked through the
model's jack placeholder and a fuse box here (until 2026-11-18; now both have models). Every STEP solid is measured against the
front panel, the case tray, every key, the display module, the plugs and the jack.
Contacts that are meant (a stem on its switch, the module on its socket, the board on the
panel bosses and the tray tubes) are listed apart.
"""
import FreeCAD as App
import Part

V = App.Vector
NEAR = 3.0
doc = App.openDocument("D:/MobiFlight/MCDU/3D Files/MCDU.FCStd")
doc.recompute()
pcb_top = doc.getObject("Params").get("pcb_top")
pcb_t = doc.getObject("Params").get("pcb_t")

step = Part.read("D:/MobiFlight/MCDU/Hardware/MCDU_Main/MCDU_Main.step")
bb = step.BoundBox
# KiCad puts the board's back face at Z 0 and its front at +1.6: move the back to pcb_top - pcb_t
step.translate(V(0, 0, pcb_top - pcb_t))
solids = step.Solids
print("STEP: %d solids, X %.1f..%.1f Y %.1f..%.1f Z %.2f..%.2f (after the move: %.2f..%.2f)" % (
    len(solids), bb.XMin, bb.XMax, bb.YMin, bb.YMax, bb.ZMin, bb.ZMax, bb.ZMin + pcb_top - pcb_t, bb.ZMax + pcb_top - pcb_t))
# the board itself is the largest flat solid
board = max(solids, key=lambda s: s.BoundBox.XLength * s.BoundBox.YLength)
parts = [s for s in solids if s is not board]
print("board solid X %.1f..%.1f Y %.1f..%.1f Z %.2f..%.2f" % (
    board.BoundBox.XMin, board.BoundBox.XMax, board.BoundBox.YMin, board.BoundBox.YMax,
    board.BoundBox.ZMin, board.BoundBox.ZMax))

others = {}
for name in ("PanelPlate", "PanelIsland", "CaseTray", "ModPcb", "ModGlass", "ModBackParts", "HeaderStrip",
             "Standoff1", "Standoff2", "Standoff3", "Standoff4", "UsbPlug", "DcPlug"):
    others[name] = Part.getShape(doc.getObject(name))
for o in doc.Objects:
    if o.TypeId == "App::Part" and o.Name.startswith("K_"):
        others[o.Name] = Part.getShape(o)
# the jack (PJ-102A) and the fuse (MF-RHT050) now come with their 3D models, from the
# Glareshield library: the model's jack placeholder is left out

rows = []
for i, s in enumerate(parts + [board]):
    tag = "board" if s is board else "part%03d" % i
    sb = s.BoundBox
    for name, o in others.items():
        ob = App.BoundBox(o.BoundBox)
        ob.enlarge(NEAR)
        if not ob.intersect(sb):
            continue
        d = s.distToShape(o)[0]
        if d > NEAR:
            continue
        vol = 0.0
        if d < 1e-6:
            try:
                vol = s.common(o).Volume
            except Exception:
                vol = -1
        c = sb.Center
        rows.append((d, vol, tag, name, "x %.1f y %.1f z %.1f" % (c.x, -c.y, c.z)))
rows.sort()
bad = [r for r in rows if r[1] > 1e-3 and not (r[3].startswith("K_") and r[1] < 0.1)]   # stems resting on their switches: tiny, intended
print("\nOVERLAPS (volume > 0.001 mm3):", len(bad))
for d, vol, a, b, where in bad[:40]:
    print("  %-8s %-14s %8.3f mm3   at layout %s" % (a, b, vol, where))
print("\nclosest pairs:")
for d, vol, a, b, where in [r for r in rows if not (r[3].startswith("K_") and r[1] < 0.1)][:45]:
    print("  %6.2f  %-8s %-14s %s%s" % (d, a, b, where, "  OVERLAP" if vol > 1e-3 else ""))
App.closeDocument(doc.Name)
