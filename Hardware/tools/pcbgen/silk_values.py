"""Put every part's value on the silkscreen of its own side, readable with the part fitted.

    python.exe tools/pcbgen/silk_values.py FCU/FCU.kicad_pcb

The user's standing rule: values, polarity and pin 1 must be on the silkscreen,
outside the body, so the board can be soldered without the schematic.
For each footprint (mounting holes excepted) the Value field moves to F.SilkS
or B.SilkS and goes to the first spot round the courtyard, at 0 or 90 degrees,
that keeps clear of: every pad and hole (both sides for THT), every courtyard
on that side, every silk item already there, and the board edges.
LED values become the colour only: G (green), WW (warm white).
Rerunnable: it starts again from the courtyard each time.
"""
import sys
import pcbnew

f = sys.argv[1]
b = pcbnew.LoadBoard(f)
H, T = pcbnew.FromMM(0.9), pcbnew.FromMM(0.135)
GAP = pcbnew.FromMM(0.25)

def box(bb, m=0):
    return (bb.GetLeft() - m, bb.GetTop() - m, bb.GetRight() + m, bb.GetBottom() + m)

def hit(a, c):
    return a[0] < c[2] and c[0] < a[2] and a[1] < c[3] and c[1] < a[3]

fps = [fp for fp in b.GetFootprints() if not fp.GetReference().startswith("H")]
obst = {pcbnew.F_SilkS: [], pcbnew.B_SilkS: []}
for fp in b.GetFootprints():
    side = pcbnew.B_SilkS if fp.IsFlipped() else pcbnew.F_SilkS
    cy = fp.GetCourtyard(pcbnew.B_CrtYd if fp.IsFlipped() else pcbnew.F_CrtYd)
    if cy.OutlineCount():
        obst[side].append(box(cy.BBox()))
    for p in fp.Pads():
        bb = box(p.GetBoundingBox(), pcbnew.FromMM(0.2))
        if p.HasHole():
            obst[pcbnew.F_SilkS].append(bb); obst[pcbnew.B_SilkS].append(bb)
        else:
            obst[side].append(bb)
    for g in fp.GraphicalItems():
        if g.GetLayer() in obst:
            obst[g.GetLayer()].append(box(g.GetBoundingBox()))
        if g.GetLayer() == pcbnew.Edge_Cuts:
            for L in obst:
                obst[L].append(box(g.GetBoundingBox(), pcbnew.FromMM(0.5)))
    r = fp.Reference()
    if r.IsVisible() and r.GetLayer() in obst:
        obst[r.GetLayer()].append(box(r.GetBoundingBox(), pcbnew.FromMM(0.1)))
for d in b.GetDrawings():
    if d.GetLayer() in obst:
        obst[d.GetLayer()].append(box(d.GetBoundingBox()))
edge = b.GetBoardEdgesBoundingBox()
outline = pcbnew.SHAPE_POLY_SET()
b.GetBoardPolygonOutlines(outline, True)
holes = [box(d.GetBoundingBox(), pcbnew.FromMM(0.5)) for d in b.GetDrawings()
         if d.GetLayer() == pcbnew.Edge_Cuts and d.GetShape() == pcbnew.SHAPE_T_CIRCLE]

def on_board(bb):
    m = pcbnew.FromMM(0.5)
    for x in (bb[0] - m, bb[2] + m):
        for y in (bb[1] - m, bb[3] + m):
            if not outline.Contains(pcbnew.VECTOR2I(int(x), int(y))):
                return False
    return not any(hit(bb, h) for h in holes)

def colour(fp):
    """LEDs: the silk shows the colour code; the Value field keeps the schematic value (parity)."""
    v = fp.GetValue()
    if fp.GetReference().startswith("D") and ("white" in v or "green" in v):
        return "WW" if "white" in v else "G"
    return None

placed = failed = 0
for fp in sorted(fps, key=lambda q: q.GetReference()):
    side = pcbnew.B_SilkS if fp.IsFlipped() else pcbnew.F_SilkS
    code = colour(fp)
    if code:
        fp.Value().SetLayer(pcbnew.B_Fab if fp.IsFlipped() else pcbnew.F_Fab)
        v = next((g for g in fp.GraphicalItems() if g.GetClass() == "PCB_TEXT" and g.GetText() in ("WW", "G")), None)
        if v is None:
            v = pcbnew.PCB_TEXT(fp); fp.Add(v)
        v.SetText(code)
    else:
        v = fp.Value()
    v.SetLayer(side)
    v.SetVisible(True)
    v.SetMirrored(fp.IsFlipped())
    v.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_CENTER); v.SetVertJustify(pcbnew.GR_TEXT_V_ALIGN_CENTER)
    cy = fp.GetCourtyard(pcbnew.B_CrtYd if fp.IsFlipped() else pcbnew.F_CrtYd)
    c = box(cy.BBox()) if cy.OutlineCount() else box(fp.GetBoundingBox(False))
    cx, cyy = (c[0] + c[2]) // 2, (c[1] + c[3]) // 2
    best = None
    # first 0.9 mm text close by; failing that 0.8 mm text (KiCad's minimum) further out
    for h, t, rings in ((H, T, 12), (pcbnew.FromMM(0.8), pcbnew.FromMM(0.12), 24)):
        v.SetTextSize(pcbnew.VECTOR2I(h, h)); v.SetTextThickness(t)
        for step in range(0, rings):                 # widen the ring if the first ring is full
            d = GAP + step * pcbnew.FromMM(0.5)
            for ang in (0, 90):
                v.SetTextAngleDegrees(ang)
                v.SetPosition(pcbnew.VECTOR2I(0, 0))
                tb = box(v.GetBoundingBox())
                hw, hh = (tb[2] - tb[0]) // 2, (tb[3] - tb[1]) // 2
                top, bot, lft, rgt = c[1] - d - hh, c[3] + d + hh, c[0] - d - hw, c[2] + d + hw
                spots = [(cx, top), (cx, bot), (lft, cyy), (rgt, cyy),           # centred on a side first,
                         (c[0] + hw, top), (c[2] - hw, top), (c[0] + hw, bot), (c[2] - hw, bot),   # then its ends
                         (lft, c[1] + hh), (lft, c[3] - hh), (rgt, c[1] + hh), (rgt, c[3] - hh)]
                for px, py in spots:
                    cand = (px - hw, py - hh, px + hw, py + hh)
                    if on_board(cand) and not any(hit(cand, o) for o in obst[side]):
                        best = (ang, px, py, cand); break
                if best:
                    break
            if best:
                break
        if best:
            break
    fpname = str(fp.GetFPID().GetLibItemName())
    self_marked = fp.GetReference().startswith("U") or fpname.startswith(("CP_Radial", "Fuse_Bourns_MF-RHT"))
    if best is None and self_marked:
        # ICs, electrolytics and PTC fuses carry their own marking: the value may sit inside the outline
        v.SetTextAngleDegrees(0); v.SetPosition(pcbnew.VECTOR2I(int(cx), int(cyy)))
        cand = box(v.GetBoundingBox())
        if not any(hit(cand, o) for o in obst[side] if not hit(o, c)):
            best = (0, cx, cyy, cand)
    if best is None:
        v.SetLayer(pcbnew.B_Fab if fp.IsFlipped() else pcbnew.F_Fab)
        print("NO ROOM", fp.GetReference(), v.GetText()); failed += 1
        continue
    ang, px, py, cand = best
    v.SetTextAngleDegrees(ang); v.SetPosition(pcbnew.VECTOR2I(int(px), int(py)))
    obst[side].append(cand)
    placed += 1
b.Save(f)
print(f"values on silkscreen: {placed}, no room: {failed}")
