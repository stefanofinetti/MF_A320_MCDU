"""GND stitching vias on a grid, so the GND pours on both layers become one net.

    python.exe tools/pcbgen/stitch.py Hub_Power/Hub_Power.kicad_pcb [pitch_mm]

A via goes on every grid point inside the board outline (1 mm off the edge) that keeps
the via ring plus 0.25 mm clear of every non-GND pad, track and via, of every
hole and board cut-out, and of every courtyard (no via under a part). Run after
routing and before pour.py, or refill the zones afterwards.
"""
import math, sys
import pcbnew

f = sys.argv[1]
PITCH = float(sys.argv[2]) if len(sys.argv) > 2 else 4.0
VIA, DR, CLR = 0.6, 0.3, 0.25
b = pcbnew.LoadBoard(f)
gnd = b.FindNet("GND")
mm = pcbnew.ToMM

obst = []                                    # (kind, geometry, radius)
copper = []                                  # the same without courtyards: for island vias
for t in b.GetTracks():
    if t.GetNetCode() == gnd.GetNetCode():
        if t.GetClass() != "PCB_TRACK":            # existing GND vias: keep one via apart
            obst.append(("pt", [mm(t.GetPosition().x), mm(t.GetPosition().y)], VIA / 2 + 0.3))
        continue
    if t.GetClass() == "PCB_TRACK":
        obst.append(("seg", [mm(v) for v in (t.GetStart().x, t.GetStart().y, t.GetEnd().x, t.GetEnd().y)], mm(t.GetWidth()) / 2))
    else:
        obst.append(("pt", [mm(t.GetPosition().x), mm(t.GetPosition().y)], mm(t.GetWidth(pcbnew.F_Cu)) / 2))
copper[:] = obst[:]
for fp in b.GetFootprints():
    for side in (pcbnew.F_CrtYd, pcbnew.B_CrtYd):
        cy = fp.GetCourtyard(side)
        if cy.OutlineCount():
            bb = cy.BBox()
            obst.append(("box", [mm(bb.GetLeft()), mm(bb.GetTop()), mm(bb.GetRight()), mm(bb.GetBottom())], 0))
    for p in fp.Pads():
        bb = p.GetBoundingBox()
        box = ("box", [mm(bb.GetLeft()), mm(bb.GetTop()), mm(bb.GetRight()), mm(bb.GetBottom())], 0)
        obst.append(box); copper.append(box)
for d in b.GetDrawings():
    if d.GetLayer() == pcbnew.Edge_Cuts and d.GetShape() == pcbnew.SHAPE_T_CIRCLE:
        c = d.GetCenter()
        hole = ("pt", [mm(c.x), mm(c.y)], mm(d.GetRadius()) + 0.7 - CLR)     # keepouts.py ring: 0.7
        obst.append(hole); copper.append(hole)


def dist(o, x, y):
    k, g, r = o
    if k == "seg":
        ax, ay, bx, by = g; dx, dy = bx - ax, by - ay; L = dx * dx + dy * dy
        t = 0 if L == 0 else max(0, min(1, ((x - ax) * dx + (y - ay) * dy) / L))
        return math.hypot(x - (ax + t * dx), y - (ay + t * dy)) - r
    if k == "pt":
        return math.hypot(x - g[0], y - g[1]) - r
    x0, y0, x1, y1 = g
    return math.hypot(max(x0 - x, 0, x - x1), max(y0 - y, 0, y - y1))


# the board outline, not its bounding box (the EFIS top edge slopes): inside it, and the
# edge segments as obstacles that keep the via centre 1 mm away
outl = pcbnew.SHAPE_POLY_SET()
b.GetBoardPolygonOutlines(outl, False)
for d in b.GetDrawings():
    if d.GetLayer() == pcbnew.Edge_Cuts and d.GetShape() == pcbnew.SHAPE_T_SEGMENT:
        obst.append(("seg", [mm(v) for v in (d.GetStart().x, d.GetStart().y, d.GetEnd().x, d.GetEnd().y)],
                     1.0 - VIA / 2 - CLR))
bb = b.GetBoardEdgesBoundingBox()
x0, y0, x1, y1 = mm(bb.GetLeft()) + 1.0, mm(bb.GetTop()) + 1.0, mm(bb.GetRight()) - 1.0, mm(bb.GetBottom()) - 1.0
n = 0
y = y0
while y <= y1:
    x = x0
    while x <= x1:
        pt = pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))
        if outl.Contains(pt) and min(dist(o, x, y) for o in obst) >= VIA / 2 + CLR:
            v = pcbnew.PCB_VIA(b); v.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
            v.SetWidth(pcbnew.FromMM(VIA)); v.SetDrill(pcbnew.FromMM(DR)); v.SetNet(gnd); b.Add(v)
            obst.append(("pt", [x, y], VIA / 2)); n += 1
        x += PITCH
    y += PITCH
# second pass: tie every group of GND pour fragments cut off from the main one
# (often under a part body, where the grid skips), allowed under courtyards
zones = [b.GetArea(i) for i in range(b.GetAreaCount())]
gz = [z for z in zones if not z.GetIsRuleArea() and z.GetNetCode() == gnd.GetNetCode()]
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
anchors = [t.GetPosition() for t in b.GetTracks() if t.GetNetCode() == gnd.GetNetCode() and t.GetClass() != "PCB_TRACK"]
anchors += [p.GetPosition() for fp in b.GetFootprints() for p in fp.Pads()      # only what joins the layers:
            if p.GetNetCode() == gnd.GetNetCode() and p.HasHole()]               # an SMD pad does not
copper += [("pt", [mm(a.x), mm(a.y)], VIA / 2 + 0.3) for a in anchors]
isl = 0
# Fragments of the two GND pours form a graph: an edge where a GND via or THT pad sits in a
# fragment of each layer, or where a GND track joins two fragments of one layer. Every group
# cut off from the biggest one gets a via at a point inside one of its fragments that also
# lies inside a fragment of the main group on the other layer.
frags = []                                           # (layer index, outline)
for li, z in enumerate(gz):
    polys = z.GetFilledPolysList(z.GetLayer())
    frags += [(li, polys.Outline(i)) for i in range(polys.OutlineCount())]
parent = list(range(len(frags)))


def root(a):
    while parent[a] != a:
        parent[a] = parent[parent[a]]; a = parent[a]
    return a


def join(a, b2):
    parent[root(a)] = root(b2)


def where(pt, li=None):
    return [k for k, (l, o) in enumerate(frags) if (li is None or l == li) and o.PointInside(pt)]


for a in anchors:                                    # vias and THT pads join both layers
    ks = where(a)
    for k in ks[1:]:
        join(ks[0], k)
for t in b.GetTracks():                              # tracks join fragments on their own layer
    if t.GetNetCode() == gnd.GetNetCode() and t.GetClass() == "PCB_TRACK":
        li = [z.GetLayer() for z in gz].index(t.GetLayer()) if t.GetLayer() in [z.GetLayer() for z in gz] else None
        if li is not None:
            ks = where(t.GetStart(), li) + where(t.GetEnd(), li)
            for k in ks[1:]:
                join(ks[0], k)
if frags:
    main = root(max(range(len(frags)), key=lambda k: frags[k][1].Area()))
    for k, (li, o) in enumerate(frags):
        if root(k) == main:
            continue
        ob = o.BBox(); done = False
        yy = mm(ob.GetTop())
        while yy <= mm(ob.GetBottom()) and not done:
            xx = mm(ob.GetLeft())
            while xx <= mm(ob.GetRight()) and not done:
                pt = pcbnew.VECTOR2I(pcbnew.FromMM(xx), pcbnew.FromMM(yy))
                other = [m for m in where(pt) if frags[m][0] != li and root(m) == main]
                if o.PointInside(pt) and other and min(dist(c, xx, yy) for c in copper) >= VIA / 2 + CLR:
                    v = pcbnew.PCB_VIA(b); v.SetPosition(pt)
                    v.SetWidth(pcbnew.FromMM(VIA)); v.SetDrill(pcbnew.FromMM(DR)); v.SetNet(gnd); b.Add(v)
                    copper.append(("pt", [xx, yy], VIA / 2 + 0.3)); isl += 1; done = True
                    join(k, other[0])
                xx += 0.25
            yy += 0.25
b.Save(f)
print("stitching vias", n, "+ island vias", isl)
