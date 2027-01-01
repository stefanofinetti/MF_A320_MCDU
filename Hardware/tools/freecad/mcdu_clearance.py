"""Clearance check of the whole MCDU model (project RULE 1).

  "C:\\Program Files\\FreeCAD 1.1\\bin\\freecadcmd.exe" Hardware\\tools\\freecad\\mcdu_clearance.py

Loads 3D Files/MCDU.FCStd, takes every placed solid (each key link, each switch link, the
front panel, the board, the display module parts, Pico, jack), measures every pair whose
boxes come within 3 mm with distToShape, and prints the closest pairs and a table by
category. Intended contacts are listed apart (key flange on the panel back, key stem on
its own switch, parts on the board, module on its socket and standoffs).
"""
import itertools
import os

import FreeCAD as App
import Part

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.environ.get("MCDU_FCSTD") or os.path.normpath(os.path.join(HERE, "..", "..", "..", "3D Files", "MCDU.FCStd"))
NEAR = 3.0
REPORT_BELOW = 1.0


def solids(doc):
    out = {}
    for o in doc.Objects:
        if o.TypeId == "App::Part" and o.Name[:2] == "K_":
            out[o.Name] = Part.getShape(o)
    for part in ("FrontPanel", "Display", "Case", "Plugs", "Stand", "PowerSwitch"):
        p = doc.getObject(part)
        if p is None:                                 # a model without the 0/1 switch
            continue
        for b in p.Group:
            if b.TypeId in ("PartDesign::Body", "App::Link"):
                sh = Part.getShape(b)
                if not sh.isNull():
                    out[f"{part}.{b.Name}"] = sh
    # the board STEP: the board itself, then every part on it
    step = doc.getObject("BoardSTEP").Shape.Solids
    board = max(step, key=lambda x: x.BoundBox.XLength * x.BoundBox.YLength)
    out["board.pcb"] = board
    for i, x in enumerate(s for s in step if s is not board):
        c = x.BoundBox.Center
        out["board.p%03d@%.0f,%.0f" % (i, c.x, -c.y)] = x
    return out


def category(name):
    if name.startswith("board."):
        return "board"
    if name.startswith("K_LSK"):
        return "LSK key"
    if name.startswith("K_"):
        return "key"
    if name.startswith("S_"):
        return "switch"
    return name.split(".")[0]


def intended(a, b, sh=None):
    na, nb = sorted((a, b))
    pair = {na, nb}
    ca, cb = category(na), category(nb)
    if ca == cb == "board":
        return "inside the board STEP"
    if "board" in (ca, cb):
        other = nb if ca == "board" else na
        brd = na if ca == "board" else nb
        if brd == "board.pcb" and (other in ("FrontPanel.PanelPlate", "Case.CaseTray")
                                   or other.startswith("Display.Spacer")):
            return "board on bosses, tubes, spacers"
        if category(other) in ("key", "LSK key"):
            return "stem on its switch (overlap must stay tiny)"
        if other in ("Plugs.UsbPlug", "Plugs.DcPlug"):
            return "plug in its socket (overlap must stay tiny)"
    # key flange rests on the panel's back face
    if "FrontPanel.PanelPlate" in pair and ({ca, cb} & {"key", "LSK key"}):
        return "flange on panel"
    if pair == {"FrontPanel.LightFrame", "FrontPanel.PanelIsland"}:
        return "island glued on the plate"            # its edge covers 0.9 of the FAIL / FM frame
    if pair == {"Case.CaseTray", "FrontPanel.LightFrame"}:
        return "tray on panel (walls, front screw columns)"
    if pair == {"FrontPanel.PanelPlate", "FrontPanel.PanelIsland"}:
        return "island glued on the plate"
    if pair <= {"FrontPanel.PanelPlate", "FrontPanel.TickWhite", "FrontPanel.TickClear",
                "FrontPanel.LightFill", "FrontPanel.LightFrame", "FrontPanel.LightTubes"}:
        return "plate, tick and light fill, light tubes (one print, four filaments)"
    if pair == {"FrontPanel.PanelPlate", "Display.ModGlass"}:
        return "glass on the panel round the window"
    if "Display.ModPcb" in pair and (na.startswith("Display.Spacer") or nb.startswith("Display.Spacer")):
        return "module on the spacers"
    # stem rests on its own switch
    if ca in ("key", "LSK key") and cb == "switch" and na[2:] == nb[2:]:
        return "stem on its switch"
    # board-mounted parts
    if "MainBoard.Board" in pair:
        other = nb if na == "MainBoard.Board" else na
        if category(other) in ("switch", "Pico", "Jack") or other in (
                "Display.SocketJ1", "FrontPanel.PanelPlate") or other.startswith("Display.Standoff"):
            return "on the board"
    if pair <= {"Display.SocketJ1", "Display.HeaderStrip", "Display.ModPcb"} or (
            "Display.ModPcb" in pair and (nb.startswith("Display.Standoff") or na.startswith("Display.Standoff"))):
        return "module mount"
    if pair == {"Display.ModPcb", "Display.ModGlass"} or pair == {"Display.ModPcb", "Display.ModBackParts"}:
        return "module itself"
    if pair <= {"Pico.PicoPcb", "Pico.PicoParts", "Pico.PicoUsb"}:
        return "Pico itself"
    if "Case.CaseTray" in pair and (na.startswith("Stand.") or nb.startswith("Stand.")):
        return "stand flange on the back"
    if ca == cb == "PowerSwitch":
        return "switch itself"
    if pair in ({"Case.CaseTray", "PowerSwitch.SwitchBody"}, {"Case.CaseTray", "PowerSwitch.SwitchNut"}):
        return "switch clamped on the tray's wall"
    if pair == {"Case.CaseTray", "FrontPanel.PanelPlate"}:
        return "tray on panel (walls, front screw columns)"
    if pair == {"Case.CaseTray", "MainBoard.Board"}:
        return "tubes on board"
    if pair == {"Pico.PicoUsb", "Plugs.UsbPlug"} or pair == {"Jack.JackBody", "Plugs.DcPlug"}:
        return "plug in its socket"
    return None


def crop(shape, bb):
    """The part of a many-faced solid within NEAR of the other one's box: same distance up
    to NEAR, far fewer faces to measure (2026-12-23: the panel has over 500)."""
    if len(shape.Faces) < 100:
        return shape
    m = NEAR + 0.5
    box = Part.makeBox(bb.XLength + 2 * m, bb.YLength + 2 * m, bb.ZLength + 2 * m,
                       App.Vector(bb.XMin - m, bb.YMin - m, bb.ZMin - m))
    return shape.common(box)


def main():
    doc = App.openDocument(FILE)
    doc.recompute()
    sh = solids(doc)
    names = sorted(sh)
    boxes = {n: sh[n].BoundBox for n in names}
    rows, contacts = [], []
    # MCDU_SHARD=i/n measures every n-th pair only: run n copies side by side
    i, n = map(int, os.environ.get("MCDU_SHARD", "0/1").split("/"))
    for a, b in itertools.islice(itertools.combinations(names, 2), i, None, n):
        if a.startswith("board.") and b.startswith("board."):
            continue          # the board and its own parts: KiCad's DRC covers them
        ba, bb = boxes[a], boxes[b]
        bae = App.BoundBox(ba)
        bae.enlarge(NEAR)
        if not bae.intersect(bb):
            continue
        ca, cb = crop(sh[a], bb), crop(sh[b], ba)
        if not ca.Faces or not cb.Faces:
            continue                                  # nothing within NEAR
        d = ca.distToShape(cb)[0]
        why = intended(a, b)
        if why:
            contacts.append((d, a, b, why))
            continue
        if d <= NEAR:
            # overlap check: a common volume means interference, not just touching
            vol = 0.0
            if d < 1e-6:
                try:
                    vol = crop(sh[a], boxes[b]).common(crop(sh[b], boxes[a])).Volume
                except Exception:
                    vol = -1
            rows.append((d, vol, a, b))
    rows.sort()
    print("\n=== closest pairs (not intended contacts) ===")
    for d, vol, a, b in rows[:40]:
        flag = "OVERLAP %.2f mm3" % vol if vol > 1e-6 else ("TOUCH" if d < 1e-6 else "")
        print(f"{d:7.2f}  {a:28s} {b:28s} {flag}")
    print("\n=== minimum by category pair ===")
    best = {}
    for d, vol, a, b in rows:
        key = tuple(sorted((category(a), category(b))))
        if key not in best or d < best[key][0]:
            best[key] = (d, a, b, vol)
    for key, (d, a, b, vol) in sorted(best.items(), key=lambda kv: kv[1][0]):
        print(f"{d:7.2f}  {key[0]:12s} - {key[1]:12s}  ({a} / {b}){'  OVERLAP' if vol > 1e-6 else ''}")
    print("\n=== intended contacts: checked for overlap ===")
    worst = {}
    for d, a, b, why in contacts:
        vol = 0.0
        if d < 1e-6:
            try:
                vol = crop(sh[a], boxes[b]).common(crop(sh[b], boxes[a])).Volume
            except Exception:
                vol = -1
        if why not in worst or vol > worst[why][0]:
            worst[why] = (vol, d, a, b)
    for why, (vol, d, a, b) in sorted(worst.items()):
        print(f"{why:20s} worst overlap {vol:8.3f} mm3, distance {d:.2f}  ({a} / {b})")
    n_bad = sum(1 for d, vol, a, b in rows if d < REPORT_BELOW)
    print(f"\n{len(names)} solids, {len(rows)} near pairs, {n_bad} under {REPORT_BELOW} mm")


main()
