"""Move parts out of the way (e.g. of the USB-C slot from usb_slot.py) to the nearest free spot.

    python.exe tools/pcbgen/clear_part.py board.kicad_pcb [--radius MM] [--avoid sec.json] REF [REF ...]

For any part, either side (usb_slot.py moves only front backlight LEDs, with their own
light rules). Run it on an unrouted board (strip_routing.py): tracks are not looked at.
The new spot, on a 0.25 mm grid within 15 mm (--radius), keeps the courtyard
  * 1.0 mm from every other courtyard on the same side (hand soldering),
  * 0.5 mm from every plated or plain hole (THT pads of the other side included),
  * 1.0 mm from every Edge.Cuts line (outline, slot, the Zero window),
  * inside the board,
and, with --avoid, every hole of the part (the lead tails on the other side) 0.5 mm plus
the pad radius away from the material of the printed parts resting on the board: sec.json
holds closed outlines in case coordinates ({name: [[x0, y0, x1, y1], ...]}, a FreeCAD slice
just off the board face), case X = board x - 150, Y = 110 - board y.
Silkscreen texts move with the part; run silk_values.py / slot_silk.py after.
"""
import math, sys
import pcbnew

PCB = sys.argv[1]
REFS = sys.argv[2:]
RADIUS = 15.0
if REFS[:1] == ["--radius"]:
    RADIUS = float(REFS[1])
    REFS = REFS[2:]
AVOID = []
if REFS[:1] == ["--avoid"]:
    import json
    for segs in json.load(open(REFS[1])).values():
        AVOID.append([(a + 150, 110 - b, c + 150, 110 - d) for a, b, c, d in segs])
    REFS = REFS[2:]


def in_loops(segs, x, y):
    """even-odd ray cast over closed outlines"""
    n = 0
    for ax, ay, bx, by in segs:
        if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay):
            n += 1
    return n % 2 == 1
b = pcbnew.LoadBoard(PCB)
M, T = pcbnew.FromMM, pcbnew.ToMM
V = lambda x, y: pcbnew.VECTOR2I(M(x), M(y))
outline = pcbnew.SHAPE_POLY_SET()
b.GetBoardPolygonOutlines(outline, False)

edges = []
for dr in list(b.GetDrawings()) + [g for f in b.GetFootprints() for g in f.GraphicalItems()]:
    if dr.GetLayer() != pcbnew.Edge_Cuts:
        continue
    poly = pcbnew.SHAPE_POLY_SET()
    dr.TransformShapeToPolygon(poly, pcbnew.Edge_Cuts, 0, M(0.005), pcbnew.ERROR_INSIDE)
    for k in range(poly.OutlineCount()):
        ol = poly.Outline(k)
        pts = [(T(ol.CPoint(i).x), T(ol.CPoint(i).y)) for i in range(ol.PointCount())]
        edges += [(p[0], p[1], q[0], q[1]) for p, q in zip(pts, pts[1:] + pts[:1])]


def segd(ax, ay, bx, by, x, y):
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((x - ax) * dx + (y - ay) * dy) / L))
    return math.hypot(x - ax - t * dx, y - ay - t * dy)


def seg_seg_box(e, r):
    """distance from an edge segment to a box (0 if it crosses)"""
    x0, y0, x1, y1 = r
    ax, ay, bx, by = e
    n = max(2, int(math.hypot(bx - ax, by - ay) / 0.1))
    best = 99.0
    for i in range(n + 1):
        x, y = ax + (bx - ax) * i / n, ay + (by - ay) * i / n
        dx = max(x0 - x, 0, x - x1)
        dy = max(y0 - y, 0, y - y1)
        best = min(best, math.hypot(dx, dy))
    return best


def crt(f):
    bb = f.GetCourtyard(pcbnew.B_CrtYd if f.IsFlipped() else pcbnew.F_CrtYd).BBox()
    return (T(bb.GetLeft()), T(bb.GetTop()), T(bb.GetRight()), T(bb.GetBottom()))


def gap(a, c):
    dx = max(c[0] - a[2], a[0] - c[2], 0)
    dy = max(c[1] - a[3], a[1] - c[3], 0)
    return math.hypot(dx, dy)


holes = []
for g in b.GetFootprints():
    for p in g.Pads():
        if p.HasHole():
            q = p.GetPosition()
            holes.append((T(q.x), T(q.y), T(max(p.GetSize().x, p.GetSize().y)) / 2))

for ref in REFS:
    f = b.FindFootprintByReference(ref)
    side = f.IsFlipped()
    ox, oy = T(f.GetPosition().x), T(f.GetPosition().y)
    c0 = crt(f)
    rel = (c0[0] - ox, c0[1] - oy, c0[2] - ox, c0[3] - oy)
    others = [crt(g) for g in b.GetFootprints() if g.GetReference() != ref and g.IsFlipped() == side]
    tails = [(T(p.GetPosition().x) - ox, T(p.GetPosition().y) - oy, T(max(p.GetSize().x, p.GetSize().y)) / 2 + 0.5)
             for p in f.Pads() if p.HasHole()]
    own = set((round(T(p.GetPosition().x), 3), round(T(p.GetPosition().y), 3)) for p in f.Pads() if p.HasHole())
    holes_o = [h for h in holes if (round(h[0], 3), round(h[1], 3)) not in own]
    best = None
    n = int(RADIUS / 0.25)
    for i in range(-n, n + 1):
        for j in range(-n, n + 1):
            d = math.hypot(i, j) * 0.25
            if d > RADIUS or (best and d >= best[0]):
                continue
            x, y = ox + i * 0.25, oy + j * 0.25
            r = (rel[0] + x, rel[1] + y, rel[2] + x, rel[3] + y)
            if not all(outline.Contains(V(px, py)) for px, py in ((r[0], r[1]), (r[2], r[1]), (r[2], r[3]), (r[0], r[3]))):
                continue
            if any(gap(r, o) < 1.0 for o in others):
                continue
            if any(gap(r, (hx - hr, hy - hr, hx + hr, hy + hr)) < 0.5 for hx, hy, hr in holes_o):
                continue
            if AVOID and any(in_loops(segs, x + tx, y + ty) or min(segd(*e, x + tx, y + ty) for e in segs) < tr
                             for segs in AVOID for tx, ty, tr in tails):
                continue
            near_e = [e for e in edges if min(e[0], e[2]) < r[2] + 2 and max(e[0], e[2]) > r[0] - 2
                      and min(e[1], e[3]) < r[3] + 2 and max(e[1], e[3]) > r[1] - 2]
            if any(seg_seg_box(e, r) < 1.0 for e in near_e):
                continue
            best = (d, x, y)
    if best is None:
        raise SystemExit("no spot for %s within %.0f mm" % (ref, RADIUS))
    f.SetPosition(V(best[1], best[2]))
    print("%s moved %.2f mm: (%.2f, %.2f) -> (%.2f, %.2f) board, case X %.2f Y %.2f"
          % (ref, best[0], ox, oy, best[1], best[2], best[1] - 150, 110 - best[2]))
b.Save(PCB)
