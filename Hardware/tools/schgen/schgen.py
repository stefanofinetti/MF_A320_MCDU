"""Generate Hub_Power.kicad_sch (KiCad 10) from a net description.

Every pin gets a short wire stub ending in a net label, a GND symbol or a
no-connect flag, so connectivity is explicit and ERC can check it.
"""
import math, re, sys, uuid, os

KSYM = r"C:\Program Files\KiCad\10.0\share\kicad\symbols"
PROJ = "X"  # set by the circuit script
LOCAL_LIBS = {}
ROOT_UUID = str(uuid.uuid4())
U = lambda: str(uuid.uuid4())
G = 1.27


# ---------------------------------------------------------------- library
def balanced(t, i):
    d = 0
    j = i
    while True:
        c = t[j]
        if c == '"':
            j += 1
            while t[j] != '"':
                if t[j] == '\\':
                    j += 1
                j += 1
        elif c == '(':
            d += 1
        elif c == ')':
            d -= 1
            if d == 0:
                return t[i:j + 1]
        j += 1


_files = {}


def libtext(lib):
    if lib not in _files:
        p = LOCAL_LIBS.get(lib) or os.path.join(KSYM, lib + ".kicad_sym")
        _files[lib] = open(p, encoding="utf-8").read()
    return _files[lib]


def raw_symbol(lib, name):
    t = libtext(lib)
    m = re.search(r'\(symbol "%s"\s' % re.escape(name), t)
    if not m:
        raise KeyError(f"{lib}:{name}")
    return balanced(t, m.start())


def flat_symbol(lib, name):
    """Symbol text with 'extends' resolved, top-level name lib:name."""
    s = raw_symbol(lib, name)
    m = re.search(r'\(extends "([^"]+)"\)', s)
    if m:
        parent = flat_symbol(lib, m.group(1))
        pname = m.group(1)
        # child properties replace the parent's
        child_props = re.findall(r'\(property "[^"]+".*?\n\t\t\)', s, re.S)
        body = parent
        body = re.sub(r'\(property "[^"]+".*?\n\t\t\)\n', '', body, flags=re.S)
        body = body.replace(f'(symbol "{lib}:{pname}"', f'(symbol "{lib}:{name}"', 1)
        body = body.replace(f'(symbol "{pname}_', f'(symbol "{name}_')
        insert = "\n\t\t".join(child_props)
        k = body.find('(symbol "%s_' % name)
        body = body[:k] + insert + "\n\t\t" + body[k:]
        return body
    return s.replace(f'(symbol "{name}"', f'(symbol "{lib}:{name}"', 1)


def pins_of(symtext):
    pins = {}
    for m in re.finditer(r'\(pin (\w+) \w+\s+\(at ([-\d.]+) ([-\d.]+) ([-\d.]+)\)\s+\(length ([\d.]+)\)(.*?)\(number "([^"]*)"', symtext, re.S):
        pins.setdefault(m.group(7), []).append((float(m.group(2)), float(m.group(3)), float(m.group(4)), m.group(1)))
    return pins


def prop(symtext, key):
    m = re.search(r'\(property "%s" "([^"]*)"' % key, symtext)
    return m.group(1) if m else ""


# ---------------------------------------------------------------- sheet
lib_cache = {}
items = []
refcount = {}
REPORT = []
PTS = []
CUR = {"path": None, "hier": set(), "used": set(), "sheets": []}


def eff(size=1.27, justify=None, hide=False):
    j = f"(justify {justify})" if justify else ""
    h = "(hide yes)" if hide else ""
    return f"{h}(effects (font (size {size} {size})) {j})"


def wire(x1, y1, x2, y2):
    items.append(f'(wire (pts (xy {x1:.2f} {y1:.2f}) (xy {x2:.2f} {y2:.2f})) (stroke (width 0) (type default)) (uuid "{U()}"))')


def label(net, x, y, d):
    ang, just = {0: (0, "left bottom"), 180: (180, "right bottom"), 90: (90, "left bottom"), 270: (270, "right bottom")}[d]
    if net in CUR["hier"]:
        hj = {0: "left", 180: "right", 90: "left", 270: "right"}[d]
        items.append(f'(hierarchical_label "{net}" (shape passive) (at {x:.2f} {y:.2f} {ang}) {eff(justify=hj)} (uuid "{U()}"))')
        return
    items.append(f'(label "{net}" (at {x:.2f} {y:.2f} {ang}) {eff(justify=just)} (uuid "{U()}"))')


def text(s, x, y, size=2.0):
    s = s.replace('"', '\\"')
    items.append(f'(text "{s}" (exclude_from_sim no) (at {x:.2f} {y:.2f} 0) {eff(size, "left bottom")} (uuid "{U()}"))')


def symbol_instance(libid, ref, value, fp, x, y, pins, hide_ref=False, hide_val=False, desc="", rot=0, rp=None, vp=None, rj="left"):
    rp = rp or (x + 3, y - 1)
    vp = vp or (x + 3, y + 1.5)
    lib, name = libid.split(":")
    if libid not in lib_cache:
        lib_cache[libid] = flat_symbol(lib, name)
    pin_s = "".join(f'(pin "{n}" (uuid "{U()}"))' for n in pins)
    CUR["used"].add(libid)
    path = CUR["path"] or f"/{ROOT_UUID}"
    items.append(f'''(symbol (lib_id "{libid}") (at {x:.2f} {y:.2f} {rot}) (unit 1) (body_style 1)
  (exclude_from_sim no) (in_bom {"no" if ref.startswith("#") or libid == "Mechanical:MountingHole" else "yes"}) (on_board {"no" if ref.startswith("#") else "yes"}) (in_pos_files yes) (dnp no)
  (uuid "{U()}")
  (property "Reference" "{ref}" (at {rp[0]:.2f} {rp[1]:.2f} 0) {eff(justify=rj, hide=hide_ref)})
  (property "Value" "{value}" (at {vp[0]:.2f} {vp[1]:.2f} 0) {eff(justify=rj, hide=hide_val)})
  (property "Footprint" "{fp}" (at {x:.2f} {y:.2f} 0) {eff(hide=True)})
  (property "Datasheet" "" (at {x:.2f} {y:.2f} 0) {eff(hide=True)})
  (property "Description" "{desc}" (at {x:.2f} {y:.2f} 0) {eff(hide=True)})
  {pin_s}
  (instances (project "{PROJ}" (path "{path}" (reference "{ref}") (unit 1))))
)''')


pwr_n = [0]

def snap(v):
    return round(v / 2.54) * 2.54



def gnd_at(x, y, rot=0):
    pwr_n[0] += 1
    symbol_instance("power:GND", f"#PWR{pwr_n[0]:03d}", "GND", "", x, y, ["1"], hide_ref=True, hide_val=True, rot=rot)


PASSIVE = ("R", "C", "C_Polarized", "L", "Polyfuse", "PWR_FLAG", "MountingHole")
LABEL_W = 1.15            # mm per character of a 1.27 mm label, near enough


def place(libid, ref, value, fp, x, y, nets, desc="", stub=5.08):
    """nets: {pin_number: netname | 'GND' | 'NC'}; every pin must be listed.

    Each pin gets a 5.08 mm wire, then a label, a GND symbol or a no-connect.
    On symbols with three pins or fewer, labels on vertical pins are written
    horizontally so they read normally and stay clear of the body; the
    reference and value of passives then go on the other side.
    """
    x, y = snap(x), snap(y)
    lib, name = libid.split(":")
    if libid not in lib_cache:
        lib_cache[libid] = flat_symbol(lib, name)
    st = lib_cache[libid]
    pins = pins_of(st)
    missing = set(pins) - set(nets)
    if missing:
        raise SystemExit(f"{ref}: pins not assigned {sorted(missing)}")
    small = len(pins) <= 3
    geo = []
    for num, lst in pins.items():
        for (px, py, ang, typ) in lst:
            out = (ang + 180) % 360
            dx, dy = round(math.cos(math.radians(out))), -round(math.sin(math.radians(out)))
            geo.append((num, x + px, y - py, dx, dy))
    rp = vp = None
    rj = "left"
    if name in PASSIVE:
        rp, vp, rj = (x - 2.0, y - 0.6), (x - 2.0, y + 1.9), "right"
    elif pins:
        tops = []
        for num, ex, ey, dx, dy in geo:
            net = nets[num]
            if dy == -1:
                if net == "NC":
                    tops.append(ey - 1)
                elif net == "GND":
                    tops.append(ey - stub - 4)
                elif small:
                    tops.append(ey - stub - 1.5)
                else:
                    tops.append(ey - stub - len(net) * LABEL_W)
            else:
                tops.append(ey)
        top = min(tops + [y - 4.5])
        left = min(ex for _, ex, _, _, _ in geo)
        rp, vp = (left, top - 4.5), (left, top - 2)
    symbol_instance(libid, ref, value, fp, x, y, list(pins), desc=desc, rp=rp, vp=vp, rj=rj)
    if not ref.startswith("#"):
        names = dict((m.group(2), m.group(1)) for m in re.finditer(r'\(name "([^"]*)".*?\(number "([^"]*)"', st, re.S))
        REPORT.append(f"{ref:5s} {value:14s} " + "  ".join(f"{n}:{names.get(n,'?')}={nets[n]}" for n in sorted(nets, key=lambda s: (len(s), s))))
    for num, ex, ey, dx, dy in geo:
        net = nets[num]
        PTS.append((round(ex, 2), round(ey, 2), ref, num, "pin"))
        if net == "NC":
            items.append(f'(no_connect (at {ex:.2f} {ey:.2f}) (uuid "{U()}"))')
            continue
        sx, sy = ex + dx * stub, ey + dy * stub
        PTS.append((round(sx, 2), round(sy, 2), ref, num, net))
        wire(ex, ey, sx, sy)
        if net == "GND":
            rot = {(0, 1): 0, (1, 0): 90, (0, -1): 180, (-1, 0): 270}[(dx, dy)]
            gnd_at(sx, sy, rot)
        elif dx == 0 and small:
            label(net, sx, sy, 0)
        else:
            label(net, sx, sy, {(1, 0): 0, (-1, 0): 180, (0, -1): 90, (0, 1): 270}[(dx, dy)])


def flag(net, x, y):
    pwr_n[0] += 1
    place("power:PWR_FLAG", f"#FLG{pwr_n[0]:03d}", "PWR_FLAG", "", x, y, {"1": net})


# footprints
R1206 = "Resistor_SMD:R_1206_3216Metric_Pad1.30x1.75mm_HandSolder"
C1206 = "Capacitor_SMD:C_1206_3216Metric_Pad1.33x1.80mm_HandSolder"
CP63 = "Capacitor_THT:CP_Radial_D6.3mm_P2.50mm"
CP8 = "Capacitor_THT:CP_Radial_D8.0mm_P3.50mm"
LED1206 = "LED_SMD:LED_1206_3216Metric_Pad1.42x1.75mm_HandSolder"
DIODE = "Diode_THT:D_DO-201AD_P12.70mm_Horizontal"
DIODE_V = "Diode_THT:D_DO-201AD_P5.08mm_Vertical_CathodeUp"


def R(ref, val, x, y, a, b):
    place("Device:R", ref, val, R1206, x, y, {"1": a, "2": b})


def C(ref, val, x, y, a, b="GND", fp=C1206):
    place("Device:C", ref, val, fp, x, y, {"1": a, "2": b})


def CP(ref, val, x, y, a, b="GND", fp=CP63):
    place("Device:C_Polarized", ref, val, fp, x, y, {"1": a, "2": b})


def PF(ref, val, fp, x, y, a, b):
    place("Device:Polyfuse", ref, val, fp, x, y, {"1": a, "2": b})


def LEDR(rref, lref, rv, x, y, net, colour):
    R(rref, rv, x, y, net, f"{lref}_A")
    place("Device:LED", lref, colour, LED1206, x, y + 20.32, {"2": f"{lref}_A", "1": "GND"})



# ================================================================ sheets
def sheet(name, fname, x, y, w, h, pins, page=2):
    """Sheet symbol with its pins on the left edge, each wired to a local label."""
    x, y = snap(x), snap(y)
    su = U()
    ps = []
    for i, net in enumerate(pins):
        py = y + 5.08 * (i + 1)
        ps.append(f'(pin "{net}" passive (at {x:.2f} {py:.2f} 180) (uuid "{U()}") {eff(justify="left")})')
        wire(x, py, x - 5.08, py)
        label(net, x - 5.08, py, 180)
    items.append(f'''(sheet (at {x:.2f} {y:.2f}) (size {w:.2f} {h:.2f}) (exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no)
  (stroke (width 0.1524) (type solid)) (fill (color 0 0 0 0)) (uuid "{su}")
  (property "Sheetname" "{name}" (at {x:.2f} {y - 0.7:.2f} 0) {eff(justify="left bottom")})
  (property "Sheetfile" "{fname}" (at {x:.2f} {y + h + 0.6:.2f} 0) {eff(justify="left top")})
  {" ".join(ps)}
  (instances (project "{PROJ}" (path "/{ROOT_UUID}" (page "{page}"))))
)''')
    return su


def start_sub(sheet_uuid, hier):
    """Begin a sub-sheet: fresh item list, symbols instanced under the sheet."""
    items.clear(); PTS.clear(); REPORT.clear()
    CUR["path"] = f"/{ROOT_UUID}/{sheet_uuid}"
    CUR["hier"] = set(hier)
    CUR["used"] = set()


# ================================================================ write
def write(OUT, title, rev="0.1", paper="A3", sub=False):
    libs = chr(10).join(lib_cache[k] for k in sorted(CUR["used"]))
    body = chr(10).join(items)
    file_uuid = U() if sub else ROOT_UUID
    tail = "" if sub else '(sheet_instances (path "/" (page "1")))'
    doc = f'''(kicad_sch
(version 20260306)
(generator "eeschema")
(generator_version "10.0")
(uuid "{file_uuid}")
(paper "{paper}")
(title_block (title "{title}") (rev "{rev}") (company "Stefano Finetti"))
(lib_symbols
{libs}
)
{body}
{tail}
(embedded_fonts no)
)
'''
    open(OUT, "w", encoding="utf-8", newline=chr(10)).write(doc)
    print("written", OUT, len(items), "items")
    print(chr(10).join(REPORT))
    check()


def check():
    from collections import defaultdict
    d = defaultdict(list)
    for x, y, r, n, k in PTS:
        d[(x, y)].append(f"{r}.{n}:{k}")
    for k, v in d.items():
        nets = {s.split(":")[1] for s in v if not s.endswith(":pin")}
        if len({s.split(".")[0] for s in v}) > 1 and len(nets) > 1:
            print("COINCIDE", k, v)
    txt = "\n".join(items)
    WS = [tuple(map(float, m.groups())) for m in re.finditer(r'\(wire \(pts \(xy ([-\d.]+) ([-\d.]+)\) \(xy ([-\d.]+) ([-\d.]+)\)', txt)]
    GS = [tuple(map(float, m.groups())) for m in re.finditer(r'\(lib_id "power:GND"\) \(at ([-\d.]+) ([-\d.]+)', txt)]
    def inside(x, y, w):
        x1, y1, x2, y2 = w
        if (abs(w[0]-x) < .01 and abs(w[1]-y) < .01) or (abs(w[2]-x) < .01 and abs(w[3]-y) < .01): return False
        if abs(x1 - x2) < .01 and abs(x - x1) < .01 and min(y1, y2) - .01 <= y <= max(y1, y2) + .01: return True
        if abs(y1 - y2) < .01 and abs(y - y1) < .01 and min(x1, x2) - .01 <= x <= max(x1, x2) + .01: return True
        return False
    for x, y, r, n, k in PTS:
        for w in WS:
            if inside(x, y, w):
                print("ON WIRE", r, n, k, (x, y), w)
    for gx, gy in GS:
        for x, y, r, n, k in PTS:
            if abs(gx-x) < .01 and abs(gy-y) < .01 and k != "GND":
                print("GND AT", r, n, k, (x, y))


LEDBL = "LED_SMD:LED_1206_3216Metric_Pad1.42x1.75mm_HandSolder"


def led_string(n, x, y, leds, first_d, rref, rval, top="+12V_SEC", ret="BL_RET", colour="warm white", names=None, tag=None):
    """leds LEDs in series, anode end on the right to `top`, cathode end through rref to `ret`."""
    x, y = snap(x), snap(y)
    step = 15.24 if names else 10.16
    for i in range(leds):
        cx = x + i * step
        val = f"{colour} {names[i]}" if names else colour
        symbol_instance("Device:LED", f"D{first_d + i}", val, LEDBL, cx, y, ["1", "2"],
                        rp=(cx, y - 3.5), vp=(cx, y + 4.2), rj="left")
        if i > 0:
            wire(cx - 3.81, y, cx - step + 3.81, y)
    ax = x + (leds - 1) * step + 3.81
    wire(ax, y, ax + 5.08, y)
    label(top, ax + 5.08, y, 0)
    kx = x - 3.81
    rx = kx - 5.08
    wire(kx, y, rx, y)
    symbol_instance("Device:R", rref, rval, R1206, rx, y + 3.81, ["1", "2"],
                    rp=(rx - 2.0, y + 3.2), vp=(rx - 2.0, y + 5.7), rj="right")
    wire(rx, y + 7.62, rx, y + 12.7)
    label(ret, rx, y + 12.7, 0)
    text(tag or f"S{n}", x - 14, y - 2, 1.5)
