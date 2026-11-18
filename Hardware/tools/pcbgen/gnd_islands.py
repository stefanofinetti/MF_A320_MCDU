"""Join to the main GND whatever the pours and the router left cut off.

    "C:/Program Files/KiCad/10.0/bin/python.exe" gnd_islands.py board.kicad_pcb [REF.PAD ...] [w=0.25] [via=0.6] [win=12] [-v]

1. After the fill, the GND fragments of both layers form a graph, joined by GND vias and
   pads (a pad joins every fragment that reaches it) and GND tracks. Every fragment
   outside the largest group is cut off; so is every REF.PAD named on the command line
   (e.g. a THT pad the pour reaches with no spoke).
2. Each one gets a short path to the main group, found on a 0.1 mm grid over both layers
   at once: tracks, and vias where one fits on both layers (a via costs 2 mm), from
   inside the fragment (or the pad) to inside a main fragment.
   Every cell of the path keeps track width / 2 + clearance from all other-net copper,
   the hole clearance from every hole, the edge clearance from the outline, and stays
   out of rule areas that forbid tracks; a via keeps its own radius + clearance.
3. Save. Then refill and run the DRC (kicad-cli pcb drc --refill-zones --save-board).
"""
import heapq
import math
import sys
import pcbnew

PCB = sys.argv[1]
DEBUG = "-v" in sys.argv
PADS = [a.split(".") for a in sys.argv[2:] if a != "-v" and "=" not in a]
ARG = dict(a.split("=", 1) for a in sys.argv[2:] if "=" in a)
W = float(ARG.get("w", 0.25))                       # track (w=0.15 squeezes between tracks)
CLR, HCLR, ECLR = 0.25, 0.25, 0.5                   # clearance (GND is in the power class: 0.25), hole, edge
VIA = float(ARG.get("via", 0.6))                    # via 0.5 is the board minimum
DRILL = 0.3
G = 0.1                                             # grid
WIN = float(ARG.get("win", 12.0))                                           # search window half size
LAYERS = (pcbnew.F_Cu, pcbnew.B_Cu)
mm, MM = pcbnew.FromMM, pcbnew.ToMM
b = pcbnew.LoadBoard(PCB)
gnd = b.FindNet("GND").GetNetCode()
outl = pcbnew.SHAPE_POLY_SET()
b.GetBoardPolygonOutlines(outl, False)
edge = outl.Outline(0)


def rim(chain):
    """An open copy of a closed chain: Collide() on it measures distance to the outline
    only (on the closed chain every inside point collides)."""
    r = pcbnew.SHAPE_LINE_CHAIN(chain)
    r.Append(r.CPoint(0))
    r.SetClosed(False)
    return r


EDGE_RIM = rim(edge)


def fill():
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    fr = []
    for z in b.Zones():
        if not z.GetIsRuleArea() and z.GetNetCode() == gnd:
            ps = z.GetFilledPolysList(z.GetLayer())
            fr += [(z.GetLayer(), ps.Outline(i)) for i in range(ps.OutlineCount())]
    return fr


def graph(fr):
    """Union-find over the GND fragments and every GND track, via and pad: tracks join at
    shared ends, and anything joins a fragment it lies in (a pad, one that reaches it).
    Returns root() over fragment indexes and, per pad, (pad, its fragments)."""
    tracks = [t for t in b.GetTracks() if t.GetNetCode() == gnd]
    gpads = [(fp, q) for fp in b.GetFootprints() for q in fp.Pads() if q.GetNetCode() == gnd]
    nf, nt = len(fr), len(tracks)
    par = list(range(nf + nt + len(gpads)))

    def root(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a

    def join(a, c):
        par[root(a)] = root(c)

    def where(pt, layer=None, reach=0):
        return [k for k, (l, o) in enumerate(fr) if (layer is None or l == layer)
                and (o.PointInside(pt) or reach and rim(o).Collide(pt, reach))]

    ends = {}
    for n, t in enumerate(tracks):
        node = nf + n
        if t.GetClass() == "PCB_VIA":
            pts, lay = [t.GetPosition()], None
        else:
            pts, lay = [t.GetStart(), t.GetEnd()], t.GetLayer()
        for p in pts:
            for k in where(p, lay):
                join(node, k)
            for other in ends.get((p.x, p.y), []):
                join(node, other)
            ends.setdefault((p.x, p.y), []).append(node)
    padfr = {}
    for n, (fp, q) in enumerate(gpads):
        node = nf + nt + n
        reach = int(min(q.GetSize().x, q.GetSize().y) / 2)
        ks = where(q.GetPosition(), None, reach) if q.HasHole() else             where(q.GetPosition(), pcbnew.B_Cu if fp.IsFlipped() else pcbnew.F_Cu, reach)
        for k in ks:
            join(node, k)
        for (x, y), nodes in ends.items():
            if q.HitTest(pcbnew.VECTOR2I(x, y), 0):
                for m in nodes:
                    if tracks[m - nf].GetClass() == "PCB_VIA" or q.IsOnLayer(tracks[m - nf].GetLayer()):
                        join(node, m)
        padfr[(fp.GetReference(), q.GetNumber(), q.GetPosition().x, q.GetPosition().y)] = (q, ks, node)
    return root, padfr


def route(start_kind, start_obj, start_layer, main_frs, cx, cy):
    """Shortest path from the start (a fragment outline or a pad) to main GND copper."""
    X0, Y0 = cx - WIN, cy - WIN
    N = int(2 * WIN / G) + 1
    P = lambda i, j: pcbnew.VECTOR2I(mm(X0 + i * G), mm(Y0 + j * G))
    lo = pcbnew.VECTOR2I(mm(X0 - 2), mm(Y0 - 2))
    box = pcbnew.BOX2I(lo, pcbnew.VECTOR2I(mm(2 * WIN + 4), mm(2 * WIN + 4)))
    items = [t for t in b.GetTracks() if box.Intersects(t.GetBoundingBox())]
    pads = [q for fp in b.GetFootprints() for q in fp.Pads() if box.Intersects(q.GetBoundingBox())]
    rules = [z for z in b.Zones() if z.GetIsRuleArea() and z.GetDoNotAllowTracks()]
    holes = [(t.GetPosition(), MM(t.GetDrillValue())) for t in items if t.GetClass() == "PCB_VIA"] + \
            [(q.GetPosition(), MM(q.GetDrillSize().x)) for q in pads if q.HasHole()]

    def blocked_grid(L, r, own=None):
        """Cells where copper of radius r on layer L would break a rule."""
        bl = bytearray(N * N)
        acc = r + CLR
        for it in [t for t in items if t.GetNetCode() != gnd and (t.GetClass() == "PCB_VIA" or t.GetLayer() == L)] + \
                  [q for q in pads if q.GetNetCode() != gnd and q.IsOnLayer(L)]:
            bb = it.GetBoundingBox()
            i0, i1 = max(0, int((MM(bb.GetLeft()) - acc - X0) / G)), min(N - 1, int((MM(bb.GetRight()) + acc - X0) / G) + 1)
            j0, j1 = max(0, int((MM(bb.GetTop()) - acc - Y0) / G)), min(N - 1, int((MM(bb.GetBottom()) + acc - Y0) / G) + 1)
            for i in range(i0, i1 + 1):
                for j in range(j0, j1 + 1):
                    if not bl[i * N + j] and it.HitTest(P(i, j), mm(acc)):
                        bl[i * N + j] = 1
        for h, d in holes:
            if own is not None and h == own:
                continue
            hx, hy, rr = MM(h.x), MM(h.y), d / 2 + HCLR + r
            for i in range(max(0, int((hx - rr - X0) / G)), min(N - 1, int((hx + rr - X0) / G) + 1) + 1):
                for j in range(max(0, int((hy - rr - Y0) / G)), min(N - 1, int((hy + rr - Y0) / G) + 1) + 1):
                    if math.hypot(X0 + i * G - hx, Y0 + j * G - hy) < rr:
                        bl[i * N + j] = 1
        for i in range(N):
            for j in range(N):
                if bl[i * N + j]:
                    continue
                p = P(i, j)
                if not edge.PointInside(p) or EDGE_RIM.Collide(p, mm(ECLR + r)) or \
                        any(z.IsOnLayer(L) and z.Outline().Contains(p) for z in rules):
                    bl[i * N + j] = 1
        return bl

    srim = rim(start_obj) if start_kind == "frag" else None
    own = start_obj.GetPosition() if start_kind == "pad" and start_obj.HasHole() else None
    bl, vb, goal, starts = {}, {}, {}, []
    for L in LAYERS:
        bl[L] = blocked_grid(L, W / 2, own)
        vb[L] = blocked_grid(L, VIA / 2, own)
        goal[L] = bytearray(N * N)
        mfr = [(o, rim(o)) for l, o in main_frs if l == L and box.Intersects(o.BBox())]
        for i in range(N):
            for j in range(N):
                if not bl[L][i * N + j]:
                    p = P(i, j)
                    if any(o.PointInside(p) and not ro.Collide(p, mm(W / 2)) for o, ro in mfr):
                        goal[L][i * N + j] = 1
        for i in range(N):
            for j in range(N):
                if bl[L][i * N + j]:
                    continue
                p = P(i, j)
                if start_kind == "pad" and start_obj.IsOnLayer(L) and start_obj.HitTest(p, 0) or \
                        start_kind == "frag" and start_layer == L and start_obj.PointInside(p) and not srim.Collide(p, mm(W / 2)):
                    starts.append((L, i, j))
        if DEBUG:
            print(f"  {b.GetLayerName(L)}: blocked {sum(bl[L])}/{N * N}, goal {sum(goal[L])}, starts {len([s for s in starts if s[0] == L])}")
    if DEBUG:
        from collections import deque
        seen = set(starts); dq = deque(starts)
        while dq:
            L, i, j = dq.popleft()
            for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                a2, e2 = i + di, j + dj
                if 0 <= a2 < N and 0 <= e2 < N and not bl[L][a2 * N + e2] and (L, a2, e2) not in seen:
                    seen.add((L, a2, e2)); dq.append((L, a2, e2))
        vias = sum(1 for L, i, j in seen if not vb[LAYERS[0]][i * N + j] and not vb[LAYERS[1]][i * N + j])
        print(f"  reachable on the start layer {len(seen)}, via-legal there {vias}")
    # one search over both layers: a step on a layer, or a via (2 mm) where a via fits on both
    other = {LAYERS[0]: LAYERS[1], LAYERS[1]: LAYERS[0]}
    dist, prev, pq = {}, {}, []
    for s in starts:
        dist[s] = 0.0
        heapq.heappush(pq, (0.0, s))
    end = None
    while pq:
        c, (L, i, j) = heapq.heappop(pq)
        if c > dist.get((L, i, j), 1e9):
            continue
        if goal[L][i * N + j]:
            end = (L, i, j)
            break
        nxt = []
        for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            a, e = i + di, j + dj
            if 0 <= a < N and 0 <= e < N and not bl[L][a * N + e]:
                nxt.append(((L, a, e), G * math.hypot(di, dj)))
        if not vb[LAYERS[0]][i * N + j] and not vb[LAYERS[1]][i * N + j]:
            nxt.append(((other[L], i, j), 2.0))
        for s, w in nxt:
            if c + w < dist.get(s, 1e9):
                dist[s] = c + w
                prev[s] = (L, i, j)
                heapq.heappush(pq, (c + w, s))
    if not end:
        return None
    path = [end]
    while path[-1] in prev:
        path.append(prev[path[-1]])
    path.reverse()
    runs, nv = [[path[0]]], 0
    for s in path[1:]:
        if s[0] != runs[-1][-1][0]:                      # layer change: a via
            v = pcbnew.PCB_VIA(b)
            v.SetPosition(P(s[1], s[2])); v.SetWidth(mm(VIA)); v.SetDrill(mm(DRILL)); v.SetNetCode(gnd)
            b.Add(v)
            nv += 1
            runs.append([s])
        else:
            runs[-1].append(s)
    length = 0.0
    for run in runs:
        L = run[0][0]
        pts = [P(i, j) for _, i, j in run]
        seg = [pts[0]]                                  # collinear steps -> one segment
        for k in range(1, len(pts) - 1):
            d1, d2 = pts[k] - pts[k - 1], pts[k + 1] - pts[k]
            if (d1.x, d1.y) != (d2.x, d2.y):
                seg.append(pts[k])
        seg.append(pts[-1])
        for a, e in zip(seg, seg[1:]):
            if a == e:
                continue
            t = pcbnew.PCB_TRACK(b)
            t.SetStart(a); t.SetEnd(e); t.SetWidth(mm(W)); t.SetLayer(L); t.SetNetCode(gnd)
            b.Add(t)
            length += MM((e - a).EuclideanNorm())
    return f"{length:.1f} mm of track, {nv} via(s)"


done, failed = 0, set()
for _ in range(20):
    fr = fill()
    root, padfr = graph(fr)
    area = {}
    for k in range(len(fr)):
        area[root(k)] = area.get(root(k), 0) + fr[k][1].Area()
    main = max(area, key=area.get)
    main_frs = [fr[k] for k in range(len(fr)) if root(k) == main]
    todo = []
    for ref, num in PADS:
        for key, (q, ks, node) in padfr.items():
            if key[0] == ref and key[1] == num and key not in failed and root(node) != main:
                todo.append(("pad", q, None, MM(key[2]), MM(key[3]), f"{ref}.{num}", key))
    for k in sorted([k for k in range(len(fr)) if root(k) != main], key=lambda k: -fr[k][1].Area()):
        c = fr[k][1].BBox().GetCenter()
        key = (b.GetLayerName(fr[k][0]), round(MM(c.x), 1), round(MM(c.y), 1))
        if key not in failed:
            todo.append(("frag", fr[k][1], fr[k][0], MM(c.x), MM(c.y),
                         f"fragment {key[0]} ({key[1]}, {key[2]}) {fr[k][1].Area() / 1e12:.1f} mm2", key))
    if not todo:
        break
    kind, obj, layer, x, y, name, key = todo[0]
    r = route(kind, obj, layer, main_frs, x, y)
    print(name + ":", r or "no path")
    if r:
        done += 1
    else:
        failed.add(key)
b.Save(PCB)
print("joined", done, "left", len(failed))
