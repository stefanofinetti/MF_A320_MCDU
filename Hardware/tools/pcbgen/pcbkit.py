"""Shared helpers for the board scripts: run with KiCad's own Python (it has pcbnew).

A Kit reads a `kicad-cli sch export netlist --format kicadsexpr` netlist, loads each
footprint with its nets and its link to the schematic symbol, and places parts in
panel coordinates (origin and Y up as in FreeCAD), mapped to KiCad as
x = X0 + X, y = Y0 - Y.
"""
import os, re
import pcbnew

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
KFP = r"C:\Program Files\KiCad\10.0\share\kicad\footprints"
LIBS = {"GSV2": os.path.join(REPO, "Libraries", "GSV2.pretty")}
mm = pcbnew.FromMM
V = lambda x, y: pcbnew.VECTOR2I(mm(x), mm(y))
EDGE, LEG, KOR, OLED, STK = pcbnew.Edge_Cuts, pcbnew.Dwgs_User, pcbnew.Cmts_User, pcbnew.Eco1_User, pcbnew.Eco2_User


def sexpr(t):
    tok = re.findall(r'\(|\)|"(?:\\.|[^"\\])*"|[^\s()]+', t)
    st = [[]]
    for k in tok:
        if k == "(":
            st.append([])
        elif k == ")":
            x = st.pop()
            st[-1].append(x)
        else:
            st[-1].append(k[1:-1] if k.startswith('"') else k)
    return st[0][0]


def find(node, key):
    return [n for n in node if isinstance(n, list) and n and n[0] == key]


def val(node, key):
    f = find(node, key)
    return f[0][1] if f and len(f[0]) > 1 else ""


def refkey(s):
    return re.sub(r"\d", "", s), int(re.sub(r"\D", "", s) or 0)


_OFFS = {}


def _offsets(reach, step=0.5):
    """Grid offsets within reach, nearest first (cached)."""
    if reach not in _OFFS:
        n = int(reach / step)
        _OFFS[reach] = sorted(((i * step, j * step) for i in range(-n, n + 1) for j in range(-n, n + 1)
                               if i * i + j * j <= n * n), key=lambda q: q[0] ** 2 + q[1] ** 2)
    return _OFFS[reach]


class Kit:
    def __init__(self, netlist, out, x0=150.0, y0=110.0):
        self.X0, self.Y0, self.out = x0, y0, out
        root = sexpr(open(netlist, encoding="utf-8").read())
        self.comps = {}
        for c in find(find(root, "components")[0], "comp"):
            sp = find(c, "sheetpath")[0]
            self.comps[val(c, "ref")] = dict(value=val(c, "value"), fp=val(c, "footprint"),
                                             desc=val(c, "description"), ds=val(c, "datasheet"),
                                             path=val(sp, "tstamps") + val(c, "tstamps"))
        self.pinnet = {}
        for n in find(find(root, "nets")[0], "net"):
            for nd in find(n, "node"):
                self.pinnet[(val(nd, "ref"), val(nd, "pin"))] = val(n, "name")
        # NewBoard ties the board to the existing .kicad_pro, so saving keeps its design rules
        self.board = pcbnew.NewBoard(os.path.abspath(out))
        self.nets = {}
        for name in sorted(set(self.pinnet.values())):
            ni = pcbnew.NETINFO_ITEM(self.board, name)
            self.board.Add(ni)
            self.nets[name] = ni
        self.placed = {}
        self.by_value = {}
        for r, c in self.comps.items():
            self.by_value.setdefault(c["value"], []).append(r)
        self.park_at = None
        self.packed = []

    def P(self, X, Y):
        return self.X0 + X, self.Y0 - Y

    def one(self, value):
        return self.by_value[value][0]

    # -------------------------------------------------------- drawings
    def seg(self, a, b, layer, w=0.1):
        s = pcbnew.PCB_SHAPE(self.board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(V(*a)); s.SetEnd(V(*b))
        s.SetLayer(layer); s.SetWidth(mm(w))
        self.board.Add(s)

    def poly(self, pts, layer, w=0.1, closed=True):
        q = [self.P(*p) for p in pts]
        for a, b in zip(q, q[1:] + ([q[0]] if closed else [])):
            if a != b:
                self.seg(a, b, layer, w)

    def rect(self, x1, y1, x2, y2, layer, w=0.1):
        self.poly([(x1, y1), (x2, y1), (x2, y2), (x1, y2)], layer, w)

    def circle(self, X, Y, r, layer, w=0.1):
        s = pcbnew.PCB_SHAPE(self.board)
        s.SetShape(pcbnew.SHAPE_T_CIRCLE)
        s.SetCenter(V(*self.P(X, Y))); s.SetEnd(V(*self.P(X + r, Y)))
        s.SetLayer(layer); s.SetWidth(mm(w))
        self.board.Add(s)

    def note(self, s, X, Y, layer, size=1.5):
        t = pcbnew.PCB_TEXT(self.board)
        t.SetText(s); t.SetPosition(V(*self.P(X, Y))); t.SetLayer(layer)
        t.SetTextSize(V(size, size)); t.SetTextThickness(mm(size * 0.15))
        self.board.Add(t)

    # -------------------------------------------------------- footprints
    def load(self, ref):
        c = self.comps[ref]
        lib, name = c["fp"].split(":")
        fp = pcbnew.FootprintLoad(LIBS.get(lib, os.path.join(KFP, lib + ".pretty")), name)
        if fp is None:
            raise SystemExit(f"{ref}: footprint {c['fp']} not found")
        fp.SetFPID(pcbnew.LIB_ID(lib, name))
        fp.SetReference(ref); fp.SetValue(c["value"])
        fp.SetPath(pcbnew.KIID_PATH(c["path"]))
        for f in fp.GetFields():                         # keep schematic parity
            if f.GetName() == "Description":
                f.SetText(c["desc"])
            elif f.GetName() == "Datasheet":
                f.SetText(c["ds"])
        for pad in fp.Pads():
            n = self.pinnet.get((ref, pad.GetNumber()))
            if n:
                pad.SetNet(self.nets[n])
        self.board.Add(fp)
        self.placed[ref] = fp
        return fp

    def put(self, ref, X, Y, rot=0, back=False):
        """Place so the centre of the pads lands on panel point (X, Y)."""
        fp = self.placed.get(ref) or self.load(ref)
        fp.SetOrientationDegrees(rot)
        if back and not fp.IsFlipped():
            fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        xs = [p.GetPosition().x for p in fp.Pads()] or [fp.GetPosition().x]
        ys = [p.GetPosition().y for p in fp.Pads()] or [fp.GetPosition().y]
        tx, ty = self.P(X, Y)
        fp.Move(pcbnew.VECTOR2I(int(mm(tx) - (min(xs) + max(xs)) / 2), int(mm(ty) - (min(ys) + max(ys)) / 2)))
        return fp

    def park(self, ref, x_from, x_to, y_top, back=True):
        """Rows of waiting parts off the board, spaced by their courtyards."""
        if self.park_at is None or self.park_at[3] != (x_from, x_to):
            self.park_at = [x_from, y_top, 0.0, (x_from, x_to)]
        fp = self.load(ref)
        if back:
            fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        cy = fp.GetCourtyard(pcbnew.B_CrtYd if back else pcbnew.F_CrtYd)
        bb = cy.BBox() if cy.OutlineCount() else fp.GetBoundingBox(False)
        w, h = pcbnew.ToMM(bb.GetWidth()) + 3, pcbnew.ToMM(bb.GetHeight()) + 3
        x, y, rh, _ = self.park_at
        if x + w > x_to:
            x, y, rh = x_from, y - rh, 0.0
        self.put(ref, x + w / 2, y - h / 2, back=back)
        self.park_at = [x + w, y, max(rh, h), (x_from, x_to)]

    # -------------------------------------------------------- packing on one side
    def rect_of(self, fp, side_layer):
        """Courtyard bounding box in panel coordinates (x1, y1, x2, y2)."""
        cy = fp.GetCourtyard(side_layer)
        bb = cy.BBox() if cy.OutlineCount() else fp.GetBoundingBox(False)
        x1, x2 = bb.GetX() / 1e6 - self.X0, (bb.GetX() + bb.GetWidth()) / 1e6 - self.X0
        y2, y1 = self.Y0 - bb.GetY() / 1e6, self.Y0 - (bb.GetY() + bb.GetHeight()) / 1e6
        return x1, y1, x2, y2

    def pack(self, ref, X, Y, occupied, inside, rots=(0, 90), back=True, margin=1.5, reach=60.0, tht_extra=()):
        """Put ref at the free spot nearest (X, Y): its courtyard plus margin must not touch
        any rect in `occupied`, and inside(x1, y1, x2, y2) must hold. Adds its rect."""
        layer = pcbnew.B_CrtYd if back else pcbnew.F_CrtYd
        best = None
        for rot in rots:
            fp = self.put(ref, 0.0, 0.0, rot=rot, back=back)
            x1, y1, x2, y2 = self.rect_of(fp, layer)       # relative to the pad centre at (0, 0)
            holes = []                                     # THT pins also come out on the other side
            for p in fp.Pads():
                if p.HasHole():
                    bb = p.GetBoundingBox()
                    holes.append((bb.GetX() / 1e6 - self.X0, self.Y0 - (bb.GetY() + bb.GetHeight()) / 1e6,
                                  (bb.GetX() + bb.GetWidth()) / 1e6 - self.X0, self.Y0 - bb.GetY() / 1e6))
            for dx, dy in _offsets(reach):
                d = dx * dx + dy * dy
                if best and d >= best[0]:
                    break
                r = (X + dx + x1 - margin, Y + dy + y1 - margin, X + dx + x2 + margin, Y + dy + y2 + margin)
                if any(r[0] < o[2] and o[0] < r[2] and r[1] < o[3] and o[1] < r[3] for o in occupied):
                    continue
                if tht_extra and any(h[0] + X + dx < o[2] and o[0] < h[2] + X + dx and
                                     h[1] + Y + dy < o[3] and o[1] < h[3] + Y + dy
                                     for h in holes for o in tht_extra):
                    continue
                if not inside(*r):
                    continue
                best = (d, rot, X + dx, Y + dy)
                break
        if best is None:
            raise SystemExit(f"{ref}: no room within {reach} mm of ({X:.1f}, {Y:.1f})")
        _, rot, x, y = best
        fp = self.put(ref, x, y, rot=rot, back=back)
        self.packed.append(self.rect_of(fp, layer))
        return fp

    def save(self):
        out = os.path.abspath(self.out)
        missing = set(self.comps) - set(self.placed)
        if missing:
            raise SystemExit(f"not placed: {sorted(missing)}")
        self.board.SetFileName(out)
        self.board.Save(out)
        print(f"saved {out}: {len(self.placed)} footprints, {len(self.nets)} nets")
