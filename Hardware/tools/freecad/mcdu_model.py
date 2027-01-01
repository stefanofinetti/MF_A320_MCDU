"""Generate 3D Files/MCDU.FCStd: front panel, keys, PCB and the parts behind it.

Run with FreeCADCmd (no GUI, no Save As dialog):
  "C:\\Program Files\\FreeCAD 1.1\\bin\\freecadcmd.exe" Hardware\\tools\\freecad\\mcdu_model.py

Project rules (CLAUDE.md): parts used more than once are driven by the Params spreadsheet;
every solid is a PartDesign Body built from sketches inside an App::Part; only each
Body's Tip is visible. The positions come from ../front_layout.py, the same table the PCB
will use. Re-running rewrites the file; keep_gui keeps the user's colours.

Axes: X to the right, Y up (layout y down becomes -Y), Z out of the panel towards the
user. Z = 0 is the front face of the front panel. The unit spans X 0..146, Y -228..0.
"""
import math
import os
import sys

import FreeCAD as App
import Part
import Sketcher

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import front_layout as L  # noqa: E402
import keep_gui  # noqa: E402

OUT = os.path.join(HERE, "..", "..", "..", "3D Files", "MCDU.FCStd")
OUT = os.environ.get("MCDU_FCSTD") or os.path.normpath(OUT)   # override: a trial copy
V = App.Vector

# ---------------------------------------------------------------- parameters
# name, value (number or "=formula"), unit note
PARAMS = [
    ("unit_w", L.W, "outline width (WinCtrl MCDU-32)"),
    ("unit_h", L.H, "outline height"),
    ("unit_r", 3.0, "outline corner radius"),
    ("pan_t", 2.0, "front panel thickness"),
    ("pan_back", 1.5, "more plate behind pan_t, round the keys, lights and glass (light bleeding, 2026-12-23): 3.5 in all; keys and glass still stop at pan_t"),
    ("pkt_clr", 0.4, "pocket in pan_back round each key flange, per side"),
    ("pkt_glass", 0.5, "pocket in pan_back round the display glass, per side"),
    ("pkt_tick", 2.4, "open channel in pan_back behind each LSK tick: width"),
    ("pan_in", 2.3, "pan_back edge from the unit's side: 0.3 inside the tray walls"),
    ("hole_clr", 0.3, "gap round each key in its panel hole, per side (holes print about 0.15 small)"),
    ("isl_clr", 0.4, "gap round each key in the glued island's hole, per side: 0.1 more than the plate for the gluing offset"),
    ("wall", 0.5, "key casing wall (black, stops light leaking sideways)"),
    ("flange_ext", 0.5, "key flange / lip beyond the casing, per side (stop under the panel)"),
    ("flange_t", 0.5, "thickness of the casing lip and of the clear flange"),
    ("cap_let", 1.8, "letter key top above the panel face (real: 1.5 to 2)"),
    ("cap_num", 1.8, "number key top above the panel face"),
    ("cap_lsk", 1.5, "LSK top above the panel face"),
    ("isl_h", 2.0, "raised island under the rectangular function keys (real: about 2)"),
    ("cap_func", "=isl_h + 1", "function key top: 1 above the island"),
    ("cap_bd", "=isl_h + 1", "BRT / DIM top: on the island too"),
    ("legend_gap", 0.2, "flat keys: legend surface below the casing top (RMP: 0.2)"),
    ("dish_d", 0.5, "concave top of the square and round keys: depth at the centre (sphere)"),
    ("white_t", 0.24, "white legend: the top two 0.12 layers, following the surface"),
    ("layer_t", 1.6, "black top layer, legends cut through it (RMP: 1.6)"),
    ("stem_d", 6.0, "upper stem diameter (RMP: 6)"),
    ("stem_len", 5.0, "upper stem length below the flange (RMP: 5)"),
    ("stem2_d", 4.5, "lower stem diameter, presses the switch (RMP: 4.5)"),
    ("lsk_stem_d", 3.5, "LSK stem diameter (the LSK is only 5 tall)"),
    ("tab_w", 2.0, "number key anti-rotation tab, on the lip and flange: width (2026-12-14)"),
    ("tab_l", 1.5, "tab length beyond the flange (1.5: the FM light tube is 1.2 from the frame's edge)"),
    ("tab_ang", 225.0, "tab direction in the front view, degrees from +X: down-left, into the 8.7 diagonal gap"),
    ("nf_t", 2.5, "number key cage below pan_t, printed with the plate since 2026-12-23: depth (the tab stays in it when pressed)"),
    ("nf_clr", 0.3, "frame hole round the key flange, per side"),
    ("nf_hole_add", 0.45, "round holes print small (2.2 prints 1.8): added to the frame hole diameter"),
    ("nf_slot_clr", 0.2, "slot for the tab: gap each side (slots print true)"),
    ("nf_slot_end", 0.3, "slot for the tab: gap beyond the tab's tip"),
    ("nf_margin", 1.5, "frame edge beyond the holes"),
    ("nf_gap", 0.3, "frame edge to the FM light tube"),
    ("nf_boss_gap", 0.6, "frame corner to the board boss at (55.5, 222.5): the frame may sit 0.3 off when glued"),
    ("glass_gap", 0.3, "board placement: the glass 0.3 under the panel with the header fully in the socket"),
    ("mod_lift", "=glass_gap", "the spacers lift the module this much off the socket: the glass rests on the panel"),
    ("stand_angle", 16.0, "desk stand: panel face tilted from the desk (WinCtrl desktop position 1, recommended)"),
    ("stand_h0", 5.0, "desk stand: lowest point of the unit's back above the desk"),
    ("stand_t", 5.0, "desk stand: side cheek thickness"),
    ("stand_flange_w", 15.0, "desk stand: flange under the unit's back, from the unit's side"),
    ("stand_flange_t", 4.0, "desk stand: flange thickness"),
    ("stand_cheek_x", 10.0, "desk stand: cheek from the unit's side, clear of the M3 screw column"),
    ("stand_foot_w", 15.0, "desk stand: foot on the desk, inwards from the cheek"),
    ("stand_foot_t", 3.0, "desk stand: foot thickness"),
    ("stand_web", 10.0, "desk stand: frame width round the cheek's lightening window"),
    ("m3_csk_d", 6.5, "M3 countersunk head (DIN 7991), in the flange's underside: as the Glareshield joint plates"),
    ("spacer_d", 5.0, "display spacer, board to module back, one under each module hole"),
    ("spacer_peg_d", 2.5, "peg into the module's 2.9 hole"),
    ("spacer_peg_h", 1.0, "peg height (module PCB 1.2)"),
    ("spacer_pilot_d", 2.2, "M2.5 machine screw from the board's back cuts its own thread (Glareshield hub bosses: prints about 2.05)"),
    ("spacer_pilot_l", 8.0, "pilot hole depth: an M2.5 x 8 gets 6.4 of thread"),
    ("mod_pcb_w", L.MOD_W, "display module PCB (caliper 2026-11-18)"),
    ("mod_pcb_h", L.MOD_H, ""),
    ("mod_pcb_t", 1.2, "module PCB thickness (seller)"),
    ("mod_n", 5.3, "module: PCB back to glass face (caliper)"),
    ("mod_back", 2.5, "module: tallest part on the back (caliper)"),
    ("glass_w", 85.46, "glass (caliper)"),
    ("glass_h", 56.63, ""),
    ("hdr_strip", 2.3, "module header plastic strip (caliper)"),
    ("sock_h", 8.5, "1x9 2.54 female socket on the main board"),
    ("mod_stack", "=sock_h + hdr_strip + mod_n", "main board top to glass face"),
    ("pcb_t", 1.6, "main board"),
    ("pcb_top", "=-(pan_t + glass_gap + mod_stack)", "main board top face Z"),
    ("pcb_w", 141.0, "main board outline (case inside 142 x 224 with 2 mm walls)"),
    ("pcb_h", 223.0, ""),
    ("sw_h", 5.0, "MJTP1230 actuator top above the board (measured by the user 2026-11-18)"),
    ("sw_body", 6.0, "MJTP1230 body"),
    ("sw_body_h", 3.5, "MJTP1230 body height"),
    ("sw_act_d", 3.5, "MJTP1230 actuator diameter"),
    ("lsk_sw_h", 4.3, "MJTP1243 actuator top above the board (KiCad model)"),
    ("lsk_sw_w", 6.0, "MJTP1243 body along the key width"),
    ("lsk_sw_d", 3.5, "MJTP1243 body across"),
    ("lsk_act_d", 2.5, "MJTP1243 actuator"),
    ("lsk_w", L.LSK_SIZE[0], "LSK casing outside"),
    ("lsk_h", L.LSK_SIZE[1], ""),
    ("func_w", L.FUNC_SIZE[0], "function key casing outside"),
    ("func_h", L.FUNC_SIZE[1], ""),
    ("let_w", L.LETTER_SIZE[0], "letter key casing outside"),
    ("let_h", L.LETTER_SIZE[1], ""),
    ("num_d", L.NUMBER_D, "number key casing outside (round)"),
    ("bd_w", L.BRTDIM_SIZE[0], "BRT or DIM half key"),
    ("bd_h", L.BRTDIM_HALF_H, "BRT and DIM halves, 1.9 mm web between them"),
    ("boss_d", 6.0, "front panel boss for the main board screws (M2.5 insert)"),
    ("m25_ins_d", 3.35, "M2.5 heat-set insert (3.5 x 3.0) hole: Glareshield, Ø3.35 prints about 3.2"),
    ("m25_ins_l", 11.2, "M2.5 insert hole depth from the boss end: M2.5 x 12 from the board's back, tip 0.8 short of the bottom"),
    ("isl_margin", 1.5, "island edge beyond the key holes"),
    ("pin_d", 2.0, "island locating pin, on its underside (printed face down, pins up)"),
    ("pin_h", 1.2, "locating pin height"),
    ("pin_hole_d", 2.35, "pin hole in the plate's face (Glareshield: Ø2.35 prints about 2.2)"),
    ("pin_hole_l", 1.5, "pin hole depth into the 2 mm plate"),
    ("bevel", 1.5, "45 degree chamfer round the screen window, in the 2 mm plate"),
    ("tick_w", 1.0, "LSK tick: slot through the plate, lit from behind (1.0: two and a half 0.4 lines)"),
    ("tick_white_t", 0.24, "LSK tick: white on the face, two 0.12 layers (0.2 nozzle; the plate prints face down)"),
    ("tick_dp", 0.5, "sensor ring groove depth"),
    ("light_mask_t", 0.48, "indicator legend: black mask on the face, four 0.12 layers (stops the LED round the letters)"),
    ("light_cap", 3.0, "indicator legend letter height (B612 Bold: about 0.48 strokes, three lines of a 0.2 nozzle)"),
    ("light_frame", 2.5, "black frame round each indicator window in the grey face, through the plate"),
    ("tube_t", 2.0, "indicator light tube wall (grey, slot 2): thick enough to print solid"),
    ("tube_gap", 0.3, "indicator light tube end to the board's top face"),
    ("tube_led_m", 0.5, "indicator light tube inside: margin round the LED's pads"),
    ("fs_hole_d", 3.4, "front mounting screw (M3) through the whole unit"),
    ("fs_col_d", 6.0, "panel boss round each low front screw; 0.4 clear of the side walls"),
    ("fs_csk_d", 6.5, "M3 countersunk head (DIN 7991) in the panel face, 45 degrees: no support face down"),
    ("fs_tcol_d", 8.5, "tray column under each low front screw, round its M3 insert"),
    ("fs_tcol_top_d", 7.0, "tray column under each top front screw, joined to the corner"),
    ("fs_tcol_gap", 0.3, "tray column to the board's back: the walls seat first"),
    ("fs_top_gap", 0.2, "top tray column to the panel's back"),
    ("fs_top_ins_l", 8.0, "top insert hole depth: M3 x 10, insert 5.7"),
    ("pico_w", 21.0, "Raspberry Pi Pico"),
    ("pico_l", 51.0, ""),
    ("pico_t", 1.0, ""),
    ("pico_parts", 1.4, "tallest part on the Pico (RP2040, crystal); the USB jack is 2.6"),
    ("jack_w", 9.0, "PJ-102AH barrel jack"),
    ("jack_l", 14.4, ""),
    ("jack_h", 11.0, ""),
    ("jack_pin_z", 6.5, "barrel centre above the board (PJ-102A model)"),
    ("case_wall", 2.0, "case tray side walls"),
    ("back_t", 2.0, "case tray back"),
    ("back_gap", 6.5, "board back face to the tray's inner back face (Pico USB plug, pins)"),
    ("back_in", "=pcb_top - pcb_t - back_gap", "tray inner back face Z"),
    ("back_out", "=back_in - back_t", "tray outer back face Z: unit depth 28.5 as the WinCtrl"),
    ("mnt_boss_d", 10.0, "boss round each WinCtrl mounting hole, inside the tray"),
    ("m3_ins_d", 4.2, "M3 heat-set insert (OD 4.6 x 5.7) hole, pressed in from inside the tray: Glareshield FCU bottom bosses, fitted as drawn"),
    ("m3_ins_l", 5.7, "M3 insert hole depth: the insert's length, 0.3 of the back below it"),
    ("m3_clear", 3.4, "M3 screw clearance through the back"),
    ("usb_open_w", 12.5, "top wall opening for the micro-USB plug (overmold 10.5 x 7.5), 1 mm round it"),
    ("usb_open_h", 9.5, "runs 0.55 into the back at the wall"),
    ("dc_open_d", 12.0, "top wall opening for the 12 V plug (body about 10)"),
    ("usb_notch_w", 15.0, "board edge notch in front of the Pico USB: the plug clears the board"),
    ("usb_notch_d", 3.0, ""),
    ("sw0_x", 20.0, "0/1 power switch (E-Switch 100 series DPDT toggle, 2026-12-30): centre in the top wall, from the left side"),
    ("sw0_z", "=(pcb_top - pan_t - pan_back) / 2", "its axis: midway between the panel's back and the board"),
    ("sw0_w", 12.7, "body along the wall (datasheet .500; the lever moves this way)"),
    ("sw0_t", 11.43, "body from panel to board (datasheet .450)"),
    ("sw0_d", 8.89, "body depth behind the wall (datasheet .350)"),
    ("sw0_lug", 3.94, "solder lugs behind the body (datasheet .505 - .350)"),
    ("sw0_bush_d", 6.35, "bushing 1/4-40 (B1)"),
    ("sw0_bush_l", 8.89, "bushing length (datasheet .350)"),
    ("sw0_ring_d", 11.89, "locking ring under the nut (HDW15)"),
    ("sw0_tab_x", 6.1, "the ring's bent tab stops the switch turning: its hole from the axis (datasheet .240)"),
    ("sw0_tab_d", 2.83, "tab hole: datasheet 2.38, + 0.45 because small holes print small"),
    ("sw0_nut_t", 2.9, "ring 0.74, lock washer about 0.6, nut 1.57, on the wall's outer face"),
    ("sw0_slot_w", 6.8, "slot in the tray's top wall, open towards the panel: the tray slides over the bushing"),
    ("sw0_tng_clr", 0.3, "panel tongue that closes the slot: gap per side and to the bushing"),
    ("sw0_tng_in", 0.2, "tongue inside both faces of the wall: the nut clamps the wall, never the tongue"),
    ("sw0_mark_t", 0.5, "0 and I marks cut in the wall's outer face"),
]

# The 0/1 switch (panel tongue, tray slot and marks, the switch itself). MCDU_POWER_SWITCH=0
# gives the parts without it, as the user's own unit was printed on 2026-12-24.
POWER_SWITCH = os.environ.get("MCDU_POWER_SWITCH", "1") != "0"

# key types: name, casing size expressions (w, h) or diameter, stem
KEY_TYPES = {
    "lsk": dict(w="lsk_w", h="lsk_h", stem="lsk", cap="cap_lsk"),
    "func": dict(w="func_w", h="func_h", stem="std", cap="cap_func"),
    "letter": dict(w="let_w", h="let_h", stem="std", cap="cap_let", dish=True),
    "number": dict(d="num_d", stem="std", cap="cap_num", dish=True, tab=True),
    "brtdim": dict(w="bd_w", h="bd_h", stem="std", cap="cap_bd"),
}

# main board screws into front panel bosses (layout coordinates, y down)
BEVEL_TAPER = -45.0  # negative: the pocket narrows towards the glass (checked with bevel_probe 2026-11-18)
JACK_X = 124.3   # the PJ-102A model on the board (2026-11-18)
# Front screws (M3 countersunk, from the face): they hold the tray, in blind inserts. The low
# four go through the board's holes; the top two pass the board's corner notches, moved in
# from the WinCtrl's (5.4, 3.6) to leave 2.75 round the head (2026-12-23). y down.
FRONT_SCREWS = [(6.0, 6.0), (140.0, 6.0), (5.4, 107.0), (140.6, 107.0), (8.6, 200.0), (136.5, 200.0)]
# raised frame: outline minus the keyboard field (layout coordinates)
# the two top screws sit in the tray's corner: their column is all tray, up to the panel
FRONT_SCREWS_TOP = [s for s in FRONT_SCREWS if s[1] < 10]
FRONT_SCREWS_LOW = [s for s in FRONT_SCREWS if s[1] >= 10]
# island locating pins: the only spots under the island with room (free radius 1.9, above
# and below BRT / DIM, between the BLANK1 / MENU column and BRT / DIM)
ISLAND_PINS = [(115.5, 112.3), (115.5, 131.9)]
FUNC_LOW = ("AIRPORT", "BLANK2", "SLEW_LEFT", "SLEW_UP", "SLEW_RIGHT", "SLEW_DOWN")
SENSORS = [(17.2, 5.9), (128.8, 5.9)]  # decorative light sensor rings (WinCtrl)
# indicator LEDs on the board (mcdu_pcb.py): x, y, rotated 90; the blank light has none
LIGHT_LED = {"FM1": (40.8, 5.4, False), "IND": (56.8, 5.4, False), "RDY": (72.8, 10.5, False),
             "FM2": (104.8, 5.4, False), "FAIL": (8.6, 159.5, True), "FM": (8.6, 176.5, True),
             "MCDU_MENU": (135.1, 167.0, True)}
LED_PADS = (2.2, 0.9)   # 1206 hand-solder footprint: half extent of the pads
PICO_Y_TOP = 3.5
BOSSES = [(25, 22), (121, 22), (20, 100), (126, 100), (8, 140), (131, 140),
          (55.5, 222.5), (112, 222.5)]


def P(name):
    return "Params." + name


# ---------------------------------------------------------------- helpers
def xy_plane(body):
    return [f for f in body.Origin.OriginFeatures if f.Role == "XY_Plane"][0]


def new_sketch(body, name, z_expr=None, z=0.0):
    sk = body.newObject("Sketcher::SketchObject", name)
    sk.AttachmentSupport = [(xy_plane(body), "")]
    sk.MapMode = "FlatFace"
    sk.AttachmentOffset = App.Placement(V(0, 0, z), App.Rotation())
    if z_expr:
        sk.setExpression(".AttachmentOffset.Base.z", z_expr)
    sk.Visibility = False
    return sk


def add_rect(sk, tag, w_expr, h_expr, w0=10.0, h0=10.0):
    """Centred rectangle with its width / height bound to expressions."""
    p = [V(-w0 / 2, -h0 / 2, 0), V(w0 / 2, -h0 / 2, 0), V(w0 / 2, h0 / 2, 0), V(-w0 / 2, h0 / 2, 0)]
    i = [sk.addGeometry(Part.LineSegment(p[k], p[(k + 1) % 4]), False) for k in range(4)]
    for k in range(4):
        sk.addConstraint(Sketcher.Constraint("Coincident", i[k], 2, i[(k + 1) % 4], 1))
    sk.addConstraint(Sketcher.Constraint("Horizontal", i[0]))
    sk.addConstraint(Sketcher.Constraint("Horizontal", i[2]))
    sk.addConstraint(Sketcher.Constraint("Vertical", i[1]))
    sk.addConstraint(Sketcher.Constraint("Vertical", i[3]))
    sk.addConstraint(Sketcher.Constraint("Symmetric", i[0], 1, i[1], 2, -1, 1))
    cw = sk.addConstraint(Sketcher.Constraint("DistanceX", i[0], 1, i[0], 2, w0))
    ch = sk.addConstraint(Sketcher.Constraint("DistanceY", i[1], 1, i[1], 2, h0))
    sk.renameConstraint(cw, tag + "_w")
    sk.renameConstraint(ch, tag + "_h")
    sk.setExpression(".Constraints." + tag + "_w", w_expr)
    sk.setExpression(".Constraints." + tag + "_h", h_expr)


def add_circle(sk, tag, d_expr, d0=5.0):
    c = sk.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), d0 / 2), False)
    sk.addConstraint(Sketcher.Constraint("Coincident", c, 3, -1, 1))
    cd = sk.addConstraint(Sketcher.Constraint("Diameter", c, d0))
    sk.renameConstraint(cd, tag + "_d")
    sk.setExpression(".Constraints." + tag + "_d", d_expr)


def add_outline(sk, d_expr=None, w_expr=None, h_expr=None, tag="o"):
    if d_expr:
        add_circle(sk, tag, d_expr)
    else:
        add_rect(sk, tag, w_expr, h_expr)


def pad(body, name, sketch, length_expr):
    f = body.newObject("PartDesign::Pad", name)
    f.Profile = sketch
    f.setExpression("Length", length_expr)
    return f


def finish(body):
    """Only the Tip visible (project rule 3)."""
    for o in body.Group:
        if o.TypeId.startswith("PartDesign::") or o.TypeId.startswith("Sketcher::"):
            o.Visibility = o is body.Tip
    body.Visibility = True


def new_part(doc, name, label=None):
    part = doc.addObject("App::Part", name)
    part.Label = label or name
    return part


def new_body(doc, part, name, label=None):
    body = doc.addObject("PartDesign::Body", name)
    body.Label = label or name
    part.addObject(body)
    return body


# ---------------------------------------------------------------- params sheet
def make_sheet(doc):
    sh = doc.addObject("Spreadsheet::Sheet", "Params")
    sh.set("A1", "name")
    sh.set("B1", "value (mm)")
    sh.set("C1", "note")
    for r, (name, value, note) in enumerate(PARAMS, start=2):
        sh.set(f"A{r}", name)
        sh.set(f"B{r}", value if isinstance(value, str) else f"{value:g}")
        sh.set(f"C{r}", note)
        sh.setAlias(f"B{r}", name)
    doc.recompute()
    return sh


# ---------------------------------------------------------------- keys
def rot_rect(sk, cx, cy, ang, r0, r1, w):
    """Rectangle along the direction ang (degrees) from radius r0 to r1, width w, round
    (cx, cy): plain geometry, regenerated by script."""
    ux, uy = math.cos(math.radians(ang)), math.sin(math.radians(ang))
    px, py = -uy * w / 2, ux * w / 2
    p = [V(cx + ux * r + s * px, cy + uy * r + s * py, 0) for r, s in ((r0, -1), (r1, -1), (r1, 1), (r0, 1))]
    for k in range(4):
        sk.addGeometry(Part.LineSegment(p[k], p[(k + 1) % 4]), False)


def key_tab(sk, sh, d):
    """Anti-rotation tab of the round keys (the user, 2026-12-14: round keys turned in
    their holes): from inside the casing wall out tab_l beyond the flange, into the slot
    of the glued number key frame."""
    g = sh.get
    r = g(d) / 2
    rot_rect(sk, 0.0, 0.0, g("tab_ang"), r - g("wall") / 2, r + g("flange_ext") + g("tab_l"), g("tab_w"))


# ---------------------------------------------------------------- keys
def make_key(doc, sh, kind, spec):
    """One key type as the RMP V5 button: black casing and clear block. The top layers
    (black, white legend, clear under the legend) are per key: make_key_instance."""
    part = new_part(doc, "Key_" + kind, "Key " + kind)
    d = spec.get("d")
    w, h = spec.get("w"), spec.get("h")
    cap = P(spec["cap"])
    if spec.get("dish"):
        block_top = f"({cap} - {P('layer_t')})"   # edge height; the dish groove follows
    else:
        block_top = f"({cap} - {P('legend_gap')} - {P('layer_t')})"

    def outline(sk, tag, grow_expr):
        if d:
            add_circle(sk, tag, f"{P(d)} + {grow_expr}")
        else:
            add_rect(sk, tag, f"{P(w)} + {grow_expr}", f"{P(h)} + {grow_expr}")

    # black casing: wall from the panel back face to the key top (cap_*), lip under the panel
    casing = new_body(doc, part, f"Casing_{kind}", f"Casing {kind} (black)")
    sk = new_sketch(casing, f"CasingSk_{kind}", f"-{P('pan_t')}")
    outline(sk, "out", "0")
    outline(sk, "in", f"-2 * {P('wall')}")
    pad(casing, f"CasingPad_{kind}", sk, f"{P('pan_t')} + {cap}")
    sk = new_sketch(casing, f"LipSk_{kind}", f"-{P('pan_t')} - {P('flange_t')}")
    outline(sk, "out", f"2 * {P('flange_ext')}")
    outline(sk, "in", f"-2 * {P('wall')}")
    casing.Tip = pad(casing, f"LipPad_{kind}", sk, P("flange_t"))
    if spec.get("tab"):
        sk = new_sketch(casing, f"TabSk_{kind}", f"-{P('pan_t')} - {P('flange_t')}")
        key_tab(sk, sh, d)
        casing.Tip = pad(casing, f"TabPad_{kind}", sk, P("flange_t"))
    finish(casing)

    # clear block: cap, flange under the lip, stem down to the switch actuator
    block = new_body(doc, part, f"Block_{kind}", f"Block {kind} (clear)")
    z_fl = f"-{P('pan_t')} - 2 * {P('flange_t')}"
    sk = new_sketch(block, f"CapSk_{kind}", f"-{P('pan_t')} - {P('flange_t')}")
    outline(sk, "cap", f"-2 * {P('wall')}")
    pad(block, f"CapPad_{kind}", sk, f"{P('pan_t')} + {P('flange_t')} + {block_top}")
    sk = new_sketch(block, f"FlangeSk_{kind}", z_fl)
    outline(sk, "fl", f"2 * {P('flange_ext')}")
    last = pad(block, f"FlangePad_{kind}", sk, P("flange_t"))
    if spec.get("tab"):
        sk = new_sketch(block, f"TabSk_{kind}", z_fl)
        key_tab(sk, sh, d)
        last = pad(block, f"TabPad_{kind}", sk, P("flange_t"))
    sw_top = P("lsk_sw_h") if spec["stem"] == "lsk" else P("sw_h")
    z_act = f"{P('pcb_top')} + {sw_top}"
    if spec["stem"] == "lsk":
        sk = new_sketch(block, f"StemSk_{kind}", z_act)
        add_circle(sk, "stem", P("lsk_stem_d"))
        last = pad(block, f"StemPad_{kind}", sk, f"({z_fl}) - ({z_act})")
    else:
        z_s1 = f"{z_fl} - {P('stem_len')}"
        sk = new_sketch(block, f"Stem1Sk_{kind}", z_s1)
        add_circle(sk, "stem1", P("stem_d"))
        pad(block, f"Stem1Pad_{kind}", sk, P("stem_len"))
        sk = new_sketch(block, f"Stem2Sk_{kind}", z_act)
        add_circle(sk, "stem2", P("stem2_d"))
        last = pad(block, f"Stem2Pad_{kind}", sk, f"({z_s1}) - ({z_act})")
    if spec.get("dish"):
        d = dish(sh, kind)
        last = sphere_groove(block, f"BlockDish_{kind}", d, sh.get("layer_t"), above=True)
    block.Tip = last
    finish(block)
    return part, casing, block


# ---------------------------------------------------------------- legends and dish
FONT = os.path.normpath(os.path.join(HERE, "..", "..", "..", "3D Files", "fonts", "B612-Bold.ttf"))

# key name -> legend lines (the WinCtrl / Fenix MCDU); [] = blank key
LEGENDS = {
    "DIR": ["DIR"], "PROG": ["PROG"], "PERF": ["PERF"], "INIT": ["INIT"], "DATA": ["DATA"],
    "BLANK1": [], "FPLN": ["F-PLN"], "RADNAV": ["RAD", "NAV"], "FUELPRED": ["FUEL", "PRED"],
    "SECFPLN": ["SEC", "F-PLN"], "ATCCOMM": ["ATC", "COMM"], "MENU": ["MCDU", "MENU"],
    "AIRPORT": ["AIR", "PORT"], "BLANK2": [], "SLEW_LEFT": ["\u2190"], "SLEW_UP": ["\u2191"],
    "SLEW_RIGHT": ["\u2192"], "SLEW_DOWN": ["\u2193"], "BRT": ["BRT"], "DIM": ["DIM"],
    "DOT": ["."], "PLUSMINUS": ["+/-"], "SLASH": ["/"], "SP": ["SP"], "OVFY": ["OVFY", "\u0394"],
    "CLR": ["CLR"],
}
# cap height of the text (mm) by key type and line count; fitted to the key if wider
TEXT_SIZE = {("func", 1): 2.6, ("func", 2): 2.1, ("brtdim", 1): 2.2, ("letter", 1): 4.5,
             ("number", 1): 4.5, ("letter", 2): 2.2}
ARROW_SIZE = 5.0
BOXED = {"E", "N", "S", "W"}   # the Fenix MCDU frames the compass letters (the user's screenshot)
_tmp = {}


def legend_lines(it):
    name = it["name"]
    if it["kind"] == "lsk":
        return "bar"
    if name in LEGENDS:
        return LEGENDS[name]
    return [name]          # letters and digits


# indicator legends (the user's photo, 2026-11-18): lit letters only; the side lights stack
# their letters upright, one under the other ("" = the gap between MCDU and MENU)
LIGHT_TEXT = {"FM1": ["FM1"], "IND": ["IND"], "RDY": ["RDY"], "FM2": ["FM2"],
              "FAIL": list("FAIL"), "FM": list("FM"), "MCDU_MENU": list("MCDU") + [""] + list("MENU")}


def light_legend_geometry(sh, it):
    """Sketch geometry of an indicator's letters at the window (layout x, y), or []."""
    import Draft
    lines = LIGHT_TEXT.get(it["name"], [])
    if not lines:
        return []
    if "doc" not in _tmp:
        _tmp["doc"] = App.newDocument("LegendTmp")
    tmp = _tmp["doc"]
    cap = sh.get("light_cap")
    ref = Draft.make_shapestring(String="M", FontFile=FONT, Size=cap)
    tmp.recompute()
    size = cap * cap / ref.Shape.BoundBox.YLength            # font size giving that cap height
    tmp.removeObject(ref.Name)
    gap, word = 0.9, 1.8            # between stacked letters; between MCDU and MENU
    real = [ln for ln in lines if ln]
    # spacing after each real line: word gap where a "" follows, else the letter gap
    after = []
    for k, ln in enumerate(lines):
        if ln:
            after.append(word if k + 1 < len(lines) and lines[k + 1] == "" else gap)
    after[-1] = 0.0
    avail_w, avail_h = it["w"] - 0.6, it["h"] - 0.6
    for _ in range(6):
        strings = [Draft.make_shapestring(String=ln, FontFile=FONT, Size=size) for ln in real]
        tmp.recompute()
        boxes = [st.Shape.BoundBox for st in strings]
        tot = sum(bx.YLength for bx in boxes) + sum(after)
        wid = max(bx.XLength for bx in boxes)
        scale = min(1.0, avail_w / wid, avail_h / tot)
        if scale > 0.98:
            break
        for st in strings:
            tmp.removeObject(st.Name)
        size *= scale * 0.98
    geo = []
    y = tot / 2
    for st, bx, sp in zip(strings, boxes, after):
        dx, dy = it["x"] - (bx.XMin + bx.XMax) / 2, -it["y"] + y - bx.YMax
        y -= bx.YLength + sp
        sk = Draft.make_sketch(st, autoconstraints=False)
        tmp.recompute()
        for gm in sk.Geometry:
            gm = gm.copy()
            gm.translate(V(dx, dy, 0))
            geo.append(gm)
    return geo


def legend_geometry(sh, it):
    """Centred sketch geometry of the key's legend, or [] for a blank key."""
    import Draft
    lines = legend_lines(it)
    if lines == "bar":     # the LSK's white bar
        w, h = 4.0, 0.7
        p = [V(-w / 2, -h / 2, 0), V(w / 2, -h / 2, 0), V(w / 2, h / 2, 0), V(-w / 2, h / 2, 0)]
        return [Part.LineSegment(p[k], p[(k + 1) % 4]) for k in range(4)]
    if not lines:
        return []
    if "doc" not in _tmp:
        _tmp["doc"] = App.newDocument("LegendTmp")
    tmp = _tmp["doc"]
    wall = sh.get("wall")
    if it["kind"] == "number":
        avail_w = avail_h = (it["d"] - 2 * wall) * 0.72
    else:
        avail_w, avail_h = it["w"] - 2 * wall - 1.2, it["h"] - 2 * wall - 1.2
    arrows = all(ch in "\u2190\u2191\u2192\u2193" for ch in "".join(lines))
    size = ARROW_SIZE if arrows else TEXT_SIZE.get((it["kind"], len(lines)), 2.2)
    if it["name"] in ("SP", "CLR", "PLUSMINUS"):
        size = 3.0
    if it["name"] == "OVFY":
        size = 2.0
    if it["name"] in BOXED:
        size = 3.6            # room for the ring inside the dish
    for _ in range(6):
        strings, shapes, gap = [], [], size * 0.45
        for ln in lines:
            s = Draft.make_shapestring(String=ln, FontFile=FONT, Size=size)
            strings.append(s)
        tmp.recompute()
        boxes = [s.Shape.BoundBox for s in strings]
        tot_h = sum(b.YLength for b in boxes) + gap * (len(lines) - 1)
        max_w = max(b.XLength for b in boxes)
        scale = min(1.0, avail_w / max_w, avail_h / tot_h)
        if scale > 0.98:
            break
        for s in strings:
            tmp.removeObject(s.Name)
        size *= scale * 0.98
    geo = []
    if it["name"] in BOXED:                  # compass letters: a square ring round the letter
        half = max(tot_h, max_w) / 2 + 0.9
        for hw in (half, half - 0.5):
            p = [V(-hw, -hw, 0), V(hw, -hw, 0), V(hw, hw, 0), V(-hw, hw, 0)]
            geo += [Part.LineSegment(p[k], p[(k + 1) % 4]) for k in range(4)]
    y = tot_h / 2
    for s, b in zip(strings, boxes):
        dx = -(b.XMin + b.XMax) / 2
        dy = y - b.YMax
        y -= b.YLength + gap
        sk = Draft.make_sketch(s, autoconstraints=False)
        tmp.recompute()
        for g in sk.Geometry:
            g = g.copy()
            g.translate(V(dx, dy, 0))
            geo.append(g)
    return geo


def dish(sh, kind):
    """Sphere of the concave top: centre height, radius, and the reach to cover the corners."""
    spec = KEY_TYPES[kind]
    cap = sh.get(spec["cap"])
    dd = sh.get("dish_d")
    if spec.get("d"):
        a = (sh.get(spec["d"]) - 2 * sh.get("wall")) / 2
        reach = a + 0.3
    else:
        a = (sh.get(spec["w"]) - 2 * sh.get("wall")) / 2
        b = (sh.get(spec["h"]) - 2 * sh.get("wall")) / 2
        a, reach = min(a, b), (a * a + b * b) ** 0.5 + 0.3
    r = (a * a + dd * dd) / (2 * dd)
    return dict(zc=cap - dd + r, r=r, reach=reach, top=cap, low=cap - dd)


def sphere_groove(body, name, d, offset, above):
    """Revolve away the material above (above=True) or below the sphere surface lowered
    by `offset`: the surface z(r) = zc - offset - sqrt(R^2 - r^2)."""
    import math
    zc, r, rm = d["zc"] - offset, d["r"], d["reach"]

    def s(x):
        return zc - math.sqrt(r * r - x * x)
    sk, loc, _ = xz_sketch(body, name + "Sk", 0.0)
    zlim = d["top"] + 3.0 if above else d["low"] - offset - 30.0
    a, m, b = loc(0, s(0)), loc(rm / 2, s(rm / 2)), loc(rm, s(rm))
    c, e = loc(rm, zlim), loc(0, zlim)
    sk.addGeometry(Part.Arc(a, m, b), False)
    sk.addGeometry(Part.LineSegment(b, c), False)
    sk.addGeometry(Part.LineSegment(c, e), False)
    sk.addGeometry(Part.LineSegment(e, a), False)
    g = body.newObject("PartDesign::Groove", name)
    g.Profile = sk
    g.ReferenceAxis = ([f for f in body.Origin.OriginFeatures if f.Role == "Z_Axis"][0], [""])
    g.Angle = 360.0
    return g


def text_sketch(body, name, geo, z_expr):
    sk = new_sketch(body, name, z_expr)
    for g in geo:
        sk.addGeometry(g.copy(), False)
    return sk


def make_key_instance(doc, sh, it, masters):
    """One key: links to its type's casing and clear block, and its own top layers: black
    layer with the legend cut through, white legend (top white_t), clear under the legend."""
    kind, name = it["kind"], it["name"]
    spec = KEY_TYPES[kind]
    part = new_part(doc, "K_" + name, "Key " + name)
    part.Placement = App.Placement(V(it["x"], -it["y"], 0), App.Rotation())
    casing, block = masters[kind]
    for tag, src in (("KC_", casing), ("KB_", block)):
        lk = doc.addObject("App::Link", tag + name)
        lk.LinkedObject = src
        part.addObject(lk)
    geo = legend_geometry(sh, it)
    cap, lt, wt = P(spec["cap"]), P("layer_t"), P("white_t")
    d = spec.get("d")
    dished = spec.get("dish", False)

    def outline(sk):
        if d:
            add_circle(sk, "o", f"{P(d)} - 2 * {P('wall')}")
        else:
            add_rect(sk, "o", f"{P(spec['w'])} - 2 * {P('wall')}", f"{P(spec['h'])} - 2 * {P('wall')}")

    surf = f"({cap})" if dished else f"({cap} - {P('legend_gap')})"   # edge of the top surface
    low = f"({surf} - {P('dish_d')})" if dished else surf               # its lowest point
    dk = dish(sh, kind) if dished else None
    # black layer
    black = new_body(doc, part, f"KK_{name}", f"{name} black layer")
    sk = new_sketch(black, f"KKSk_{name}", f"{low} - {lt} - 0.05")
    outline(sk)
    last = pad(black, f"KKPad_{name}", sk, f"{surf} - ({low}) + {lt} + 0.05")
    if dished:
        sphere_groove(black, f"KKTop_{name}", dk, 0.0, above=True)
        last = sphere_groove(black, f"KKBot_{name}", dk, sh.get("layer_t"), above=False)
    else:
        last.setExpression("Length", lt)
        sk.setExpression(".AttachmentOffset.Base.z", f"{surf} - {lt}")
    if geo:
        sk = text_sketch(black, f"KKTxt_{name}", geo, f"{surf} + 1")
        last = black.newObject("PartDesign::Pocket", f"KKCut_{name}")
        last.Profile = sk
        last.Type = "ThroughAll"
    black.Tip = last
    finish(black)
    if not geo:
        return part
    # white legend: the top white_t of the legend
    white = new_body(doc, part, f"KW_{name}", f"{name} legend (white)")
    if dished:
        sk = text_sketch(white, f"KWSk_{name}", geo, f"{low} - {wt} - 0.05")
        pad(white, f"KWPad_{name}", sk, f"{surf} - ({low}) + {wt} + 0.1")
        sphere_groove(white, f"KWTop_{name}", dk, 0.0, above=True)
        last = sphere_groove(white, f"KWBot_{name}", dk, sh.get("white_t"), above=False)
    else:
        sk = text_sketch(white, f"KWSk_{name}", geo, f"{surf} - {wt}")
        last = pad(white, f"KWPad_{name}", sk, wt)
    white.Tip = last
    finish(white)
    # clear under the legend, down to the clear block
    clear = new_body(doc, part, f"KT_{name}", f"{name} legend fill (clear)")
    if dished:
        sk = text_sketch(clear, f"KTSk_{name}", geo, f"{low} - {lt} - 0.05")
        pad(clear, f"KTPad_{name}", sk, f"{surf} - ({low}) + {lt} + 0.05")
        sphere_groove(clear, f"KTTop_{name}", dk, sh.get("white_t"), above=True)
        last = sphere_groove(clear, f"KTBot_{name}", dk, sh.get("layer_t"), above=False)
    else:
        sk = text_sketch(clear, f"KTSk_{name}", geo, f"{surf} - {lt}")
        last = pad(clear, f"KTPad_{name}", sk, f"{lt} - {wt}")
    clear.Tip = last
    finish(clear)
    return part


def make_switch(doc, kind):
    """Placeholder of the tactile under a key: body and actuator."""
    part = new_part(doc, "Switch_" + kind, "Switch " + ("MJTP1243" if kind == "lsk" else "MJTP1230"))
    body = new_body(doc, part, "SwitchBody_" + kind)
    sk = new_sketch(body, "SwBodySk_" + kind, P("pcb_top"))
    if kind == "lsk":
        add_rect(sk, "b", P("lsk_sw_w"), P("lsk_sw_d"))
        h_body, act_d, top = "3", P("lsk_act_d"), P("lsk_sw_h")
    else:
        add_rect(sk, "b", P("sw_body"), P("sw_body"))
        h_body, act_d, top = P("sw_body_h"), P("sw_act_d"), P("sw_h")
    pad(body, "SwBodyPad_" + kind, sk, h_body)
    sk = new_sketch(body, "SwActSk_" + kind, f"{P('pcb_top')} + {h_body}")
    add_circle(sk, "a", act_d)
    body.Tip = pad(body, "SwActPad_" + kind, sk, f"{top} - {h_body}")
    finish(body)
    return part


# ---------------------------------------------------------------- front panel
def rounded_rect(sk, x0, y0, x1, y1, r):
    """Closed outline with arcs at the corners (plain geometry, regenerated by script)."""
    pts = []
    sk.addGeometry(Part.LineSegment(V(x0 + r, y0, 0), V(x1 - r, y0, 0)), False)
    sk.addGeometry(Part.LineSegment(V(x1, y0 + r, 0), V(x1, y1 - r, 0)), False)
    sk.addGeometry(Part.LineSegment(V(x1 - r, y1, 0), V(x0 + r, y1, 0)), False)
    sk.addGeometry(Part.LineSegment(V(x0, y1 - r, 0), V(x0, y0 + r, 0)), False)
    import math
    for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        sk.addGeometry(Part.ArcOfCircle(Part.Circle(V(cx, cy, 0), V(0, 0, 1), r),
                                        math.radians(a0), math.radians(a0 + 90)), False)
    return pts


def plain_rect(sk, cx, cy, w, h):
    p = [V(cx - w / 2, cy - h / 2, 0), V(cx + w / 2, cy - h / 2, 0), V(cx + w / 2, cy + h / 2, 0), V(cx - w / 2, cy + h / 2, 0)]
    for k in range(4):
        sk.addGeometry(Part.LineSegment(p[k], p[(k + 1) % 4]), False)


def island_outline(items, clr, margin):
    """L-shaped island round the function keys and BRT / DIM (layout coordinates):
    the two function rows with BRT / DIM, and the AIRPORT and slew block under the left."""
    def box(kinds, names=None):
        sel = [it for it in items if it["kind"] in kinds and (names is None or it["name"] in names)]
        return (min(it["x"] - it["w"] / 2 for it in sel) - clr - margin,
                min(it["y"] - it["h"] / 2 for it in sel) - clr - margin,
                max(it["x"] + it["w"] / 2 for it in sel) + clr + margin,
                max(it["y"] + it["h"] / 2 for it in sel) + clr + margin)
    rows = ("DIR", "PROG", "PERF", "INIT", "DATA", "BLANK1", "FPLN", "RADNAV", "FUELPRED",
            "SECFPLN", "ATCCOMM", "MENU", "BRT", "DIM")
    a = box(("func", "brtdim"), rows)
    b = box(("func",), ("AIRPORT", "BLANK2", "SLEW_LEFT", "SLEW_UP", "SLEW_RIGHT", "SLEW_DOWN"))
    x0 = min(a[0], b[0])
    return [(x0, a[1]), (a[2], a[1]), (a[2], a[3]), (b[2], a[3]), (b[2], b[3]), (x0, b[3])]


def light_frames(items, f):
    """Outer boxes (x0, y0, x1, y1) of the black frames round the indicator windows,
    merged where two frames overlap (FAIL and FM), each with the windows inside it."""
    boxes = []
    for it in items:
        if it["kind"] != "light":
            continue
        b = [it["x"] - it["w"] / 2 - f, it["y"] - it["h"] / 2 - f,
             it["x"] + it["w"] / 2 + f, it["y"] + it["h"] / 2 + f, [it]]
        for o in boxes:
            if b[0] < o[2] and o[0] < b[2] and b[1] < o[3] and o[1] < b[3]:
                o[0], o[1], o[2], o[3] = min(o[0], b[0]), min(o[1], b[1]), max(o[2], b[2]), max(o[3], b[3])
                o[4].append(it)
                break
        else:
            boxes.append(b)
    return boxes


def make_front_panel(doc, sh, items):
    """Flat 2 mm plate, 45 degree bevel round the window, LSK tick grooves, sensor rings,
    through holes for the front mounting screws; bosses for the board and front screws
    behind. The plate prints face down with no support (2026-11-19, the user).
    The raised island under the rectangular function keys (as the real MCDU) is its own
    body, printed face down too and glued on the plate's face: two locating pins on its
    underside go into blind holes in the plate, hidden under it. Pins only fit at the
    BRT / DIM end (the webs between keys are 1.0 to 1.3); the keys align the rest."""
    g = sh.get
    clr = g("hole_clr")
    part = new_part(doc, "FrontPanel", "Front panel")
    body = new_body(doc, part, "PanelPlate", "Front panel plate")
    sk = new_sketch(body, "PlateSk", f"-{P('pan_t')}")
    rounded_rect(sk, 0, -L.H, L.W, 0, g("unit_r"))
    pad(body, "PlatePad", sk, P("pan_t"))
    # bosses down to the board: board screws and front screws
    sk = new_sketch(body, "BossSk", P("pcb_top"))
    for x, y in BOSSES:
        sk.addGeometry(Part.Circle(V(x, -y, 0), V(0, 0, 1), g("boss_d") / 2), False)
    for x, y in FRONT_SCREWS_LOW:
        sk.addGeometry(Part.Circle(V(x, -y, 0), V(0, 0, 1), g("fs_col_d") / 2), False)
    pad(body, "BossPad", sk, f"-({P('pcb_top')}) - {P('pan_t')}")
    # M2.5 heat-set insert holes in the board bosses, from the boss end (pressed in
    # before the board goes on); the screws come from the board's back, not from the tray
    sk = new_sketch(body, "InsertSk", P("pcb_top"))
    for x, y in BOSSES:
        sk.addGeometry(Part.Circle(V(x, -y, 0), V(0, 0, 1), g("m25_ins_d") / 2), False)
    ins = body.newObject("PartDesign::Pocket", "BoardInserts")
    ins.Profile = sk
    ins.Reversed = True                                   # up into the bosses
    ins.setExpression("Length", P("m25_ins_l"))
    # window bevel in the plate, 45 degrees, narrowing towards the glass
    w0, wy0, w1, wy1 = L.WINDOW
    b = g("bevel")
    sk = new_sketch(body, "BevelSk", z=0.0)
    plain_rect(sk, (w0 + w1) / 2, -(wy0 + wy1) / 2, w1 - w0 + 2 * b, wy1 - wy0 + 2 * b)
    bev = body.newObject("PartDesign::Pocket", "WindowBevel")
    bev.Profile = sk
    bev.setExpression("Length", P("bevel"))
    bev.TaperAngle = BEVEL_TAPER
    # through holes: window, keys, lights, front screws (from above the island)
    sk = new_sketch(body, "HolesSk", P("isl_h"))
    plain_rect(sk, (w0 + w1) / 2, -(wy0 + wy1) / 2, w1 - w0, wy1 - wy0)
    for it in items:
        if it["kind"] == "number":
            sk.addGeometry(Part.Circle(V(it["x"], -it["y"], 0), V(0, 0, 1), it["d"] / 2 + clr), False)
        elif it["kind"] == "light":
            continue                                  # the frame's box, below
        else:
            plain_rect(sk, it["x"], -it["y"], it["w"] + 2 * clr, it["h"] + 2 * clr)
    for x0, y0, x1, y1, _ in light_frames(items, g("light_frame")):
        plain_rect(sk, (x0 + x1) / 2, -(y0 + y1) / 2, x1 - x0, y1 - y0)
    for x, y in FRONT_SCREWS:
        sk.addGeometry(Part.Circle(V(x, -y, 0), V(0, 0, 1), g("fs_hole_d") / 2), False)
    holes = body.newObject("PartDesign::Pocket", "HolesPocket")
    holes.Profile = sk
    holes.Type = "ThroughAll"
    # LSK ticks from each LSK hole to the bevel: slots through the plate, filled with clear
    # and two layers of white on the face (TickWhite, TickClear), lit by the LEDs behind
    tw = g("tick_w")
    ticks = []
    for it in items:
        if it["kind"] != "lsk":
            continue
        if it["x"] < L.CX:
            a, c = it["x"] + it["w"] / 2 + clr + 1.0, w0 - b - 1.0
        else:
            a, c = w1 + b + 1.0, it["x"] - it["w"] / 2 - clr - 1.0
        ticks.append(((a + c) / 2, -it["y"], c - a, tw))
    sk = new_sketch(body, "TickSk", z=0.0)
    for t in ticks:
        plain_rect(sk, *t)
    slots = body.newObject("PartDesign::Pocket", "TickSlots")
    slots.Profile = sk
    slots.Type = "ThroughAll"
    # decorative sensor rings: grooves in the face
    sk = new_sketch(body, "RingSk", z=0.0)
    for x, y in SENSORS:
        sk.addGeometry(Part.Circle(V(x, -y, 0), V(0, 0, 1), 3.0), False)
        sk.addGeometry(Part.Circle(V(x, -y, 0), V(0, 0, 1), 2.2), False)
    rings = body.newObject("PartDesign::Pocket", "RingGrooves")
    rings.Profile = sk
    rings.setExpression("Length", P("tick_dp"))
    # blind holes for the island's locating pins
    sk = new_sketch(body, "PinHoleSk", z=0.0)
    for x, y in ISLAND_PINS:
        sk.addGeometry(Part.Circle(V(x, -y, 0), V(0, 0, 1), g("pin_hole_d") / 2), False)
    ph = body.newObject("PartDesign::Pocket", "PinHoles")
    ph.Profile = sk
    ph.setExpression("Length", P("pin_hole_l"))
    # the thicker back: pan_back more plate, inside the tray walls, and the number key cage
    # (nf_t deep); then one pocket up to pan_t round everything that stops there
    pb, m = P("pan_back"), g("pan_in")
    sk = new_sketch(body, "BackLayerSk", f"-{P('pan_t')} - {pb}")
    rounded_rect(sk, m, -L.H + m, L.W - m, -m, 1.5)
    pad(body, "BackLayer", sk, pb)
    sk = new_sketch(body, "NumCageSk", f"-{P('pan_t')} - {P('nf_t')}")
    pts = [V(x, -y, 0) for x, y in num_frame_outline(sh, items)]
    for k in range(len(pts)):
        sk.addGeometry(Part.LineSegment(pts[k], pts[(k + 1) % len(pts)]), False)
    pad(body, "NumCage", sk, P("nf_t"))
    sk = new_sketch(body, "BackPocketSk", f"-{P('pan_t')}")
    add_faces(sk, back_pockets(sh, items, ticks))
    bp = body.newObject("PartDesign::Pocket", "BackPockets")
    bp.Profile = sk
    bp.setExpression("Length", P("nf_t"))
    # front screws through the thicker plate, countersunk in the face
    sk = new_sketch(body, "FsHoleSk", z=0.0)
    for x, y in FRONT_SCREWS:
        sk.addGeometry(Part.Circle(V(x, -y, 0), V(0, 0, 1), g("fs_hole_d") / 2), False)
    fh = body.newObject("PartDesign::Pocket", "FsHoles")
    fh.Profile = sk
    fh.Type = "ThroughAll"
    sk = new_sketch(body, "FsCskSk", z=0.0)
    for x, y in FRONT_SCREWS:
        sk.addGeometry(Part.Circle(V(x, -y, 0), V(0, 0, 1), g("fs_csk_d") / 2), False)
    fc = body.newObject("PartDesign::Pocket", "FsCountersinks")
    fc.Profile = sk
    fc.setExpression("Length", f"({P('fs_csk_d')} - {P('fs_hole_d')}) / 2")
    fc.TaperAngle = BEVEL_TAPER
    body.Tip = fc
    if POWER_SWITCH:                                      # the tongue in the tray's switch slot
        x, w = g("sw0_x"), g("sw0_slot_w") - 2 * g("sw0_tng_clr")
        y0, y1 = g("sw0_tng_in"), g("case_wall") - g("sw0_tng_in")
        z_end = f"{P('sw0_z')} + {P('sw0_bush_d')} / 2 + {P('sw0_tng_clr')}"
        sk = new_sketch(body, "SwTongueSk", z_end)
        plain_rect(sk, x, -(y0 + y1) / 2, w, y1 - y0)
        pad(body, "SwTongue", sk, f"-{P('pan_t')} - ({z_end})")
        # its root joined to the thicker back, across the gap for the tray wall
        yr = g("pan_in") + 0.2
        sk = new_sketch(body, "SwTongueRootSk", f"-{P('pan_t')} - {P('pan_back')}")
        plain_rect(sk, x, -(y0 + yr) / 2, w, yr - y0)
        body.Tip = pad(body, "SwTongueRoot", sk, P("pan_back"))
    finish(body)
    # the tick fill: white on the face, clear behind it (same plate print, other filaments)
    for name, z, t in (("TickWhite", f"-{P('tick_white_t')}", P("tick_white_t")),
                       ("TickClear", f"-{P('pan_t')}", f"{P('pan_t')} - {P('tick_white_t')}")):
        fb = new_body(doc, part, name, f"LSK tick fill ({'white' if 'White' in name else 'clear'})")
        sk = new_sketch(fb, name + "Sk", z)
        for tk in ticks:
            plain_rect(sk, *tk)
        fb.Tip = pad(fb, name + "Pad", sk, t)
        finish(fb)

    # indicator lights (2026-11-19, the user): the window filled with clear through the
    # plate (unlit it vanishes, white would show), in a black frame 2.5 wide in the grey
    # face, and a grey tube
    # behind, from the plate down to the board round its LED, so the coloured LED and
    # the white key light never mix. Inside the tube: air.
    lights = [it for it in items if it["kind"] == "light"]
    mask = P("light_mask_t")
    texts = {it["name"]: light_legend_geometry(sh, it) for it in lights}
    # clear: the window behind the mask, and the letters in the mask
    fb = new_body(doc, part, "LightFill", "Indicator windows and letters (clear)")
    sk = new_sketch(fb, "LightFillSk", f"-{P('pan_t')}")
    for it in lights:
        plain_rect(sk, it["x"], -it["y"], it["w"], it["h"])
    pad(fb, "LightFillPad", sk, f"{P('pan_t')} - {mask}")
    sk = new_sketch(fb, "LightLettersSk", f"-{mask}")
    for it in lights:
        for gm in texts[it["name"]]:
            sk.addGeometry(gm, False)
    fb.Tip = pad(fb, "LightLettersPad", sk, mask)
    finish(fb)
    # black: the frame round each window through the plate (the face is grey), and the
    # mask over the window on the face with the letters cut out (the blank light: no letters)
    fr = new_body(doc, part, "LightFrame", "Indicator frames and legend masks (black)")
    sk = new_sketch(fr, "LightFrameSk", f"-{P('pan_t')}")
    for x0, y0, x1, y1, its in light_frames(items, g("light_frame")):
        plain_rect(sk, (x0 + x1) / 2, -(y0 + y1) / 2, x1 - x0, y1 - y0)
        for it in its:
            plain_rect(sk, it["x"], -it["y"], it["w"], it["h"])
    pad(fr, "LightFramePad", sk, P("pan_t"))
    sk = new_sketch(fr, "LightMaskSk", f"-{mask}")
    for it in lights:
        plain_rect(sk, it["x"], -it["y"], it["w"], it["h"])
        for gm in texts[it["name"]]:
            sk.addGeometry(gm, False)
    fr.Tip = pad(fr, "LightMaskPad", sk, mask)
    finish(fr)
    tb = new_body(doc, part, "LightTubes", "Indicator light tubes (grey)")
    sk = new_sketch(tb, "LightTubesSk", f"{P('pcb_top')} + {P('tube_gap')}")
    for outer, inner in light_tubes(sh, items):
        for x0, y0, x1, y1 in (outer, inner):
            plain_rect(sk, (x0 + x1) / 2, -(y0 + y1) / 2, x1 - x0, y1 - y0)
    tb.Tip = pad(tb, "LightTubesPad", sk, f"-({P('pcb_top')}) - {P('tube_gap')} - {P('pan_t')} - {P('pan_back')}")
    finish(tb)

    # the island: its own body, glued on the plate's face
    isl = new_body(doc, part, "PanelIsland", "Raised island (print face down, glue on the plate)")
    sk = new_sketch(isl, "IslandSk", z=0.0)
    iclr = g("isl_clr")
    pts = [V(x, -y, 0) for x, y in island_outline(items, iclr, g("isl_margin"))]
    for k in range(len(pts)):
        sk.addGeometry(Part.LineSegment(pts[k], pts[(k + 1) % len(pts)]), False)
    pad(isl, "IslandPad", sk, P("isl_h"))
    sk = new_sketch(isl, "IslandHolesSk", P("isl_h"))
    for it in items:
        if it["kind"] in ("func", "brtdim"):
            plain_rect(sk, it["x"], -it["y"], it["w"] + 2 * iclr, it["h"] + 2 * iclr)
    ih = isl.newObject("PartDesign::Pocket", "IslandHoles")
    ih.Profile = sk
    ih.Type = "ThroughAll"
    sk = new_sketch(isl, "PinSk", z=0.0)
    for x, y in ISLAND_PINS:
        sk.addGeometry(Part.Circle(V(x, -y, 0), V(0, 0, 1), g("pin_d") / 2), False)
    pins = pad(isl, "Pins", sk, P("pin_h"))
    pins.Reversed = True                                  # down into the plate
    isl.Tip = pins
    finish(isl)
    return part


def num_frame_outline(sh, items):
    """Outline (layout coordinates, y down) of the number key frame: the box of the holes
    and tab slots plus nf_margin, the left edge kept nf_gap off the FM light tube, the
    corner by the board boss at (55.5, 222.5) cut square to the boss."""
    g = sh.get
    nums = [it for it in items if it["kind"] == "number"]
    rh = g("num_d") / 2 + g("flange_ext") + g("nf_clr")
    m = g("nf_margin")
    x0 = min(it["x"] for it in nums) - rh - m
    x1 = max(it["x"] for it in nums) + rh + m
    y0 = min(it["y"] for it in nums) - rh - m
    y1 = max(it["y"] for it in nums) + rh + m
    # tab slots point down-left: they may reach further than the holes
    a = math.radians(g("tab_ang"))
    ux, uy = math.cos(a), -math.sin(a)                  # layout: y down
    rt = g("num_d") / 2 + g("flange_ext") + g("tab_l") + g("nf_slot_end")
    hw = g("tab_w") / 2 + g("nf_slot_clr")
    for it in nums:
        for sgn in (-1, 1):
            cx = it["x"] + ux * rt - sgn * uy * hw
            cy = it["y"] + uy * rt + sgn * ux * hw
            x0, x1 = min(x0, cx - m), max(x1, cx + m)
            y0, y1 = min(y0, cy - m), max(y1, cy + m)
    # FM light tube (outer x = light x + w / 2 + tube_t): the edge stays nf_gap clear of it
    fm = [it for it in items if it["name"] == "FM"][0]
    x0 = max(x0, fm["x"] + fm["w"] / 2 + g("tube_t") + g("nf_gap"))
    # board boss near the bottom-right corner: cut the corner square to the boss
    bx, by = min(BOSSES, key=lambda b: (b[0] - x1) ** 2 + (b[1] - y1) ** 2)
    pm = max(nums, key=lambda it: it["x"] + it["y"])
    dx, dy = bx - pm["x"], by - pm["y"]
    n = math.hypot(dx, dy)
    dx, dy = dx / n, dy / n
    c = n - g("boss_d") / 2 - g("nf_boss_gap")                # chamfer line, along the key to boss
    # where the line {p : (p - pm) . u = c} meets the right and bottom edges
    yr = pm["y"] + (c - (x1 - pm["x"]) * dx) / dy
    xb = pm["x"] + (c - (y1 - pm["y"]) * dy) / dx
    pts = [(x0, y0), (x1, y0)]
    if yr < y1 and xb < x1:
        pts += [(x1, yr), (xb, y1)]
    else:
        pts += [(x1, y1)]
    pts += [(x0, y1)]
    return pts


def light_tubes(sh, items):
    """(outer, inner) boxes of the indicator light tubes, layout coordinates."""
    g = sh.get
    t, m, cw = g("tube_t"), g("tube_led_m"), g("case_wall")
    lo_x, lo_y, hi_x, hi_y = cw + 0.3, cw + 0.3, L.W - cw - 0.3, L.H - cw - 0.3   # clear of the tray walls
    out = []
    for it in items:
        if it["kind"] != "light":
            continue
        x0, x1 = it["x"] - it["w"] / 2, it["x"] + it["w"] / 2
        y0, y1 = it["y"] - it["h"] / 2, it["y"] + it["h"] / 2
        led = LIGHT_LED.get(it["name"])
        if led:
            lx, ly, rot = led
            ex, ey = (LED_PADS[1], LED_PADS[0]) if rot else LED_PADS
            x0, x1 = min(x0, lx - ex - m), max(x1, lx + ex + m)
            y0, y1 = min(y0, ly - ey - m), max(y1, ly + ey + m)
        out.append(((max(x0 - t, lo_x), max(y0 - t, lo_y), min(x1 + t, hi_x), min(y1 + t, hi_y)),
                    (x0, y0, x1, y1)))
    return out


def rect_face(x0, y0, x1, y1):
    """Flat face from layout coordinates (y down)."""
    p = [V(x0, -y0, 0), V(x1, -y0, 0), V(x1, -y1, 0), V(x0, -y1, 0)]
    return Part.Face(Part.makePolygon(p + p[:1]))


def disc_face(x, y, r):
    return Part.Face(Part.Wire(Part.makeCircle(r, V(x, -y, 0))))


def union(faces):
    return faces[0].fuse(faces[1:]).removeSplitter()


def add_faces(sk, shape):
    """The outlines of flat faces as sketch geometry (a sketch cannot hold overlapping
    boxes, so they are joined first)."""
    for f in shape.Faces:
        for w in f.Wires:
            for e in w.Edges:
                a, b = e.Vertexes[0].Point, e.Vertexes[-1].Point
                if e.Curve.TypeId == "Part::GeomLine":
                    sk.addGeometry(Part.LineSegment(a, b), False)
                elif len(e.Vertexes) == 1:
                    sk.addGeometry(Part.Circle(e.Curve.Center, V(0, 0, 1), e.Curve.Radius), False)
                else:
                    mid = e.valueAt((e.FirstParameter + e.LastParameter) / 2)
                    sk.addGeometry(Part.Arc(a, mid, b), False)


def back_pockets(sh, items, ticks):
    """What stays pan_t thick: the key flanges (one trench for the function keys and BRT /
    DIM, under the glued island, and one per LSK column: no printable wall fits between), the number key cage's holes and tab
    slots, the glass and the module header's solder, a channel behind each LSK tick, the
    inside of the light tubes."""
    g = sh.get
    m = g("flange_ext") + g("pkt_clr")
    fs = []
    cols = []
    for it in items:
        k = it["kind"]
        if k == "letter":
            fs.append(rect_face(it["x"] - it["w"] / 2 - m, it["y"] - it["h"] / 2 - m,
                                it["x"] + it["w"] / 2 + m, it["y"] + it["h"] / 2 + m))
        elif k in ("func", "brtdim", "lsk"):
            # function keys: the two rows across, then the AIRPORT and slew block
            tag = k + str(it["x"] < L.CX) if k == "lsk" else "low" if it["name"] in FUNC_LOW else "rows"
            b = [tag, it["x"] - it["w"] / 2 - m, it["y"] - it["h"] / 2 - m,
                 it["x"] + it["w"] / 2 + m, it["y"] + it["h"] / 2 + m]
            for c in cols:
                if c[0] == tag:
                    c[1:] = [min(c[1], b[1]), min(c[2], b[2]), max(c[3], b[3]), max(c[4], b[4])]
                    break
            else:
                cols.append(b)
        elif k == "number":
            dh = g("num_d") + 2 * g("flange_ext") + 2 * g("nf_clr") + g("nf_hole_add")
            rt = g("num_d") / 2 + g("flange_ext") + g("tab_l") + g("nf_slot_end")
            slot = rect_face(0, -g("tab_w") / 2 - g("nf_slot_clr"), rt, g("tab_w") / 2 + g("nf_slot_clr"))
            slot.rotate(V(0, 0, 0), V(0, 0, 1), g("tab_ang"))
            slot.translate(V(it["x"], -it["y"], 0))
            fs += [disc_face(it["x"], it["y"], dh / 2), slot]
    fs += [rect_face(*c[1:]) for c in cols]
    q = g("pkt_glass")
    gx, gy = L.MOD_X + 4.91, L.MOD_Y + 1.27
    fs.append(rect_face(gx - q, gy - q, gx + g("glass_w") + q, gy + g("glass_h") + q))
    hy = L.MOD_Y + (39.75 + 19.43) / 2                       # header centre, as in make_display
    fs.append(rect_face(L.MOD_X - 1.0, hy - 12.6, gx, hy + 12.6))
    w0, _, w1, _ = L.WINDOW
    for cx, cy, w, _ in ticks:
        x0, x1 = (cx - w / 2 - 1.5, gx) if cx < L.CX else (gx + g("glass_w"), cx + w / 2 + 1.5)
        fs.append(rect_face(x0, -cy - g("pkt_tick") / 2, x1, -cy + g("pkt_tick") / 2))
    fs += [rect_face(*inner) for _, inner in light_tubes(sh, items)]
    return union(fs)


# ---------------------------------------------------------------- board and parts behind
def simple_body(doc, part, name, w_expr, h_expr, z_expr, t_expr, x=0.0, y=0.0, d_expr=None):
    body = new_body(doc, part, name)
    sk = new_sketch(body, name + "Sk", z_expr)
    if d_expr:
        add_circle(sk, "o", d_expr)
    else:
        add_rect(sk, "o", w_expr, h_expr)
    body.Tip = pad(body, name + "Pad", sk, t_expr)
    finish(body)
    body.Placement = App.Placement(V(x, y, 0), App.Rotation())
    return body


def make_board(doc, sh):
    part = new_part(doc, "MainBoard", "Main board (placeholder)")
    body = new_body(doc, part, "Board", "Main board")
    sk = new_sketch(body, "BoardSk", f"{P('pcb_top')} - {P('pcb_t')}")
    add_rect(sk, "o", P("pcb_w"), P("pcb_h"))
    pad(body, "BoardPad", sk, P("pcb_t"))
    sk = new_sketch(body, "BoardHolesSk", P("pcb_top"))
    for x, y in BOSSES:
        sk.addGeometry(Part.Circle(V(x - L.W / 2, -y + L.H / 2, 0), V(0, 0, 1), 1.35), False)
    for x, y in FRONT_SCREWS:
        if y < 10:   # top corners: notch the board round the column
            plain_rect(sk, x - L.W / 2, -y + L.H / 2, 2 * 5.0, 2 * (y + 3.5))
        else:
            sk.addGeometry(Part.Circle(V(x - L.W / 2, -y + L.H / 2, 0), V(0, 0, 1), sh.get("fs_hole_d") / 2), False)
    # notch in the top edge, in front of the Pico's USB receptacle
    nw, nd = sh.get("usb_notch_w"), sh.get("usb_notch_d")
    top = L.H / 2 - 2.5
    plain_rect(sk, L.CX - L.W / 2, top - nd / 2 + 0.5, nw, nd + 1.0)
    holes = body.newObject("PartDesign::Pocket", "BoardHoles")
    holes.Profile = sk
    holes.Type = "ThroughAll"
    body.Tip = holes
    finish(body)
    body.Placement = App.Placement(V(L.W / 2, -L.H / 2, 0), App.Rotation())
    return part


def make_display(doc, sh):
    """Module as measured: PCB, glass, back parts, header strip and socket J1."""
    part = new_part(doc, "Display", "Display module 3.5in (measured)")
    mx, my = L.MOD_X, L.MOD_Y
    cx, cy = mx + L.MOD_W / 2, -(my + L.MOD_H / 2)
    z_back = f"{P('pcb_top')} + {P('sock_h')} + {P('hdr_strip')} + {P('mod_lift')}"
    mod = simple_body(doc, part, "ModPcb", P("mod_pcb_w"), P("mod_pcb_h"), z_back, P("mod_pcb_t"), cx, cy)
    # its four 2.9 holes (caliper), where the spacer pegs go
    sk = new_sketch(mod, "ModHolesSk", f"{z_back} + {P('mod_pcb_t')}")
    for hxm, hym in ((1.95, 5.55), (92.07, 5.55), (2.15, 53.62), (92.17, 53.72)):
        sk.addGeometry(Part.Circle(V(mx + hxm - cx, -(my + hym) - cy, 0), V(0, 0, 1), 1.45), False)
    hp = mod.newObject("PartDesign::Pocket", "ModHoles")
    hp.Profile = sk
    hp.Type = "ThroughAll"
    mod.Tip = hp
    finish(mod)
    gx = mx + 4.91 + 85.46 / 2
    gy = -(my + 1.27 + 56.63 / 2)
    simple_body(doc, part, "ModGlass", P("glass_w"), P("glass_h"), f"{z_back} + {P('mod_pcb_t')}",
                f"{P('mod_n')} - {P('mod_pcb_t')}", gx, gy)
    # back parts: a 70 x 40 zone under the glass, mod_back tall (FPC, ICs, LDO)
    simple_body(doc, part, "ModBackParts", "70", "40", f"{z_back} - {P('mod_back')}", P("mod_back"), cx + 4, cy)
    # header: pins along the left edge, pin 1 at the bottom (y 39.75 from the module top)
    hx = mx + 1.15
    hy = -(my + (39.75 + 19.43) / 2)
    simple_body(doc, part, "HeaderStrip", "2.54", "22.86", f"{z_back} - {P('hdr_strip')}", P("hdr_strip"), hx, hy)
    # the socket J1 is in the board STEP; the module's header sits mod_lift above it
    # Spacers: one printed body (Params), linked under the other three holes. Screwed to the
    # board from its back (M2.5 self-tapping), a peg in the module's hole on top; they push
    # the module's glass against the panel's back face round the window.
    holes = ((1.95, 5.55), (92.07, 5.55), (2.15, 53.62), (92.17, 53.72))
    sp = new_body(doc, part, "Spacer", "Display spacer (print 4)")
    sk = new_sketch(sp, "SpacerSk", P("pcb_top"))
    add_circle(sk, "d", P("spacer_d"))
    pad(sp, "SpacerPad", sk, f"{P('sock_h')} + {P('hdr_strip')} + {P('mod_lift')}")
    sk = new_sketch(sp, "PegSk", z_back)
    add_circle(sk, "p", P("spacer_peg_d"))
    pad(sp, "PegPad", sk, P("spacer_peg_h"))
    sk = new_sketch(sp, "PilotSk", f"{P('pcb_top')} + {P('spacer_pilot_l')}")
    add_circle(sk, "h", P("spacer_pilot_d"))
    pilot = sp.newObject("PartDesign::Pocket", "PilotHole")
    pilot.Profile = sk
    pilot.setExpression("Length", P("spacer_pilot_l"))
    sp.Tip = pilot
    finish(sp)
    hx0, hy0 = holes[0]
    sp.Placement = App.Placement(V(mx + hx0, -(my + hy0), 0), App.Rotation())
    for i, (hxm, hym) in enumerate(holes[1:], start=2):
        lk = doc.addObject("App::Link", f"Spacer{i}")
        lk.LinkedObject = sp
        lk.Placement = App.Placement(V(mx + hxm, -(my + hym), 0), App.Rotation())
        part.addObject(lk)
    return part


STEP = os.path.normpath(os.path.join(HERE, "..", "..", "MCDU_Main", "MCDU_Main.step"))


def make_board_step(doc, sh):
    """The real main board, KiCad's STEP with every part, in place of the placeholders.
    Exported with: kicad-cli pcb export step --force --user-origin 50x50mm --subst-models
    -o Hardware/MCDU_Main/MCDU_Main.step Hardware/MCDU_Main/MCDU_Main.kicad_pcb
    (an imported vendor shape, not a sketch body: the board is designed in KiCad)."""
    if not os.path.exists(STEP):
        raise SystemExit("export the board STEP first: " + STEP)
    part = new_part(doc, "MainBoard", "Main board (KiCad STEP)")
    shape = Part.read(STEP)
    shape.translate(V(0, 0, sh.get("pcb_top") - sh.get("pcb_t")))   # KiCad: back face at Z 0
    f = doc.addObject("Part::Feature", "BoardSTEP")
    f.Label = "MCDU_Main.step"
    f.Shape = shape
    part.addObject(f)
    return part


def make_pico_and_jack(doc, sh):
    part = new_part(doc, "Pico", "Raspberry Pi Pico (back of the board)")
    # long axis vertical, USB end at the board's top edge (layout y 2.5)
    y_top = PICO_Y_TOP  # the USB receptacle stands 1.3 proud of the Pico end: clear of the wall
    cy = -(y_top + 51.0 / 2)
    z_under = f"{P('pcb_top')} - {P('pcb_t')} - {P('pico_t')}"
    simple_body(doc, part, "PicoPcb", P("pico_w"), P("pico_l"), z_under, P("pico_t"), L.CX, cy)
    simple_body(doc, part, "PicoParts", "18", "45", f"{z_under} - {P('pico_parts')}", P("pico_parts"), L.CX, cy - 2)
    simple_body(doc, part, "PicoUsb", "8", "5.6", f"{z_under} - 2.6", "2.6", L.CX, -(y_top + 2.8 - 1.3))
    jack = new_part(doc, "Jack", "12 V jack PJ-102AH (front of the board)")
    simple_body(doc, jack, "JackBody", P("jack_w"), P("jack_l"), P("pcb_top"), P("jack_h"),
                JACK_X, -(2.5 + 14.4 / 2))
    return part, jack


# ---------------------------------------------------------------- case tray and plugs
def xz_sketch(body, name, y_global):
    """Sketch on the body's XZ plane moved to Y = y_global; returns it, a mapper from
    global (X, Z) to sketch coordinates, and the sign of the sketch normal on Y."""
    xz = [f for f in body.Origin.OriginFeatures if f.Role == "XZ_Plane"][0]
    sk = body.newObject("Sketcher::SketchObject", name)
    sk.AttachmentSupport = [(xz, "")]
    sk.MapMode = "FlatFace"
    n = xz.Placement.Rotation.multVec(V(0, 0, 1))
    sk.AttachmentOffset = App.Placement(V(0, 0, y_global / n.y), App.Rotation())
    sk.Visibility = False
    inv = xz.Placement.multiply(sk.AttachmentOffset).inverse()

    def local(X, Z):
        v = inv.multVec(V(X, y_global, Z))
        return V(v.x, v.y, 0)
    return sk, local, (1 if n.y > 0 else -1)


def usb_z(sh):
    return sh.get("pcb_top") - sh.get("pcb_t") - sh.get("pico_t") - 1.3


def make_case(doc, sh):
    """Tray behind the panel: walls, back, columns with blind M3 inserts for the front screws
    that hold it, M3 mounting bosses for the stand, openings in the top wall for the USB and
    the 12 V plugs. The board is screwed to the panel only (2026-12-23)."""
    g = sh.get
    part = new_part(doc, "Case", "Case tray (back)")
    body = new_body(doc, part, "CaseTray", "Case tray")
    w = g("case_wall")
    sk = new_sketch(body, "BackSk", P("back_out"))
    rounded_rect(sk, 0, -L.H, L.W, 0, g("unit_r"))
    pad(body, "BackPad", sk, P("back_t"))
    sk = new_sketch(body, "WallSk", P("back_in"))
    rounded_rect(sk, 0, -L.H, L.W, 0, g("unit_r"))
    rounded_rect(sk, w, -L.H + w, L.W - w, -w, 1.0)
    pad(body, "WallPad", sk, f"-{P('pan_t')} - {P('back_in')}")
    z_col = f"{P('pcb_top')} - {P('pcb_t')} - {P('fs_tcol_gap')}"
    z_top = f"-{P('pan_t')} - {P('pan_back')} - {P('fs_top_gap')}"
    sk = new_sketch(body, "FsColSk", P("back_in"))
    for x, y in FRONT_SCREWS_LOW:
        sk.addGeometry(Part.Circle(V(x, -y, 0), V(0, 0, 1), g("fs_tcol_d") / 2), False)
    pad(body, "FsColPad", sk, f"{z_col} - {P('back_in')}")
    sk = new_sketch(body, "FsColTopSk", P("back_in"))
    rc = g("fs_tcol_top_d") / 2
    for x, y in FRONT_SCREWS_TOP:                          # filled up to the two walls
        d = 1 if x < L.CX else -1                          # into the unit
        wx, wy = (1.2 if d > 0 else L.W - 1.2), 1.2        # inside the walls' thickness
        fx, fy = x + d * rc, y + rc
        # wall corner, along the side wall, round the screw, back along the top wall
        q = [V(wx, -wy, 0), V(wx, -fy, 0), V(x, -fy, 0), V(fx, -y, 0), V(fx, -wy, 0)]
        mid = V(x + d * rc * math.sqrt(0.5), -(y + rc * math.sqrt(0.5)), 0)
        for a, b in ((0, 1), (1, 2), (3, 4), (4, 0)):
            sk.addGeometry(Part.LineSegment(q[a], q[b]), False)
        sk.addGeometry(Part.Arc(q[2], mid, q[3]), False)
    pad(body, "FsColTopPad", sk, f"{z_top} - {P('back_in')}")
    sk = new_sketch(body, "MntBossSk", P("back_in"))
    for x, y in L.HOLES:
        sk.addGeometry(Part.Circle(V(x, -y, 0), V(0, 0, 1), g("mnt_boss_d") / 2), False)
    pad(body, "MntBossPad", sk, f"{P('pcb_top')} - {P('pcb_t')} - 0.5 - {P('back_in')}")
    # blind M3 insert holes for the front screws, pressed in from the open side
    for tag, z, where, depth in (("Low", z_col, FRONT_SCREWS_LOW, f"{z_col} - {P('back_in')}"),
                                 ("Top", z_top, FRONT_SCREWS_TOP, P("fs_top_ins_l"))):
        sk = new_sketch(body, f"Fs{tag}InsSk", z)
        for x, y in where:
            sk.addGeometry(Part.Circle(V(x, -y, 0), V(0, 0, 1), g("m3_ins_d") / 2), False)
        f = body.newObject("PartDesign::Pocket", f"Fs{tag}Inserts")
        f.Profile = sk
        f.setExpression("Length", depth)
    z_boss = f"{P('pcb_top')} - {P('pcb_t')} - 0.5"
    sk = new_sketch(body, "InsertSk", z_boss)
    for x, y in L.HOLES:
        sk.addGeometry(Part.Circle(V(x, -y, 0), V(0, 0, 1), g("m3_ins_d") / 2), False)
    f = body.newObject("PartDesign::Pocket", "InsertHoles")
    f.Profile = sk
    f.setExpression("Length", P("m3_ins_l"))
    sk = new_sketch(body, "MntHoleSk", z_boss)
    for x, y in L.HOLES:
        sk.addGeometry(Part.Circle(V(x, -y, 0), V(0, 0, 1), g("m3_clear") / 2), False)
    f = body.newObject("PartDesign::Pocket", "MountHoles")
    f.Profile = sk
    f.Type = "ThroughAll"
    z_usb = usb_z(sh)
    sk, loc, _ = xz_sketch(body, "TopOpenSk", -w / 2)
    uw, uh = g("usb_open_w"), g("usb_open_h")
    c = [loc(L.CX - uw / 2, z_usb - uh / 2), loc(L.CX + uw / 2, z_usb - uh / 2),
         loc(L.CX + uw / 2, z_usb + uh / 2), loc(L.CX - uw / 2, z_usb + uh / 2)]
    for k in range(4):
        sk.addGeometry(Part.LineSegment(c[k], c[(k + 1) % 4]), False)
    z_dc = g("pcb_top") + g("jack_pin_z")
    sk.addGeometry(Part.Circle(loc(JACK_X, z_dc), V(0, 0, 1), g("dc_open_d") / 2), False)
    f = body.newObject("PartDesign::Pocket", "TopOpenings")
    f.Profile = sk
    f.Type = "Length"
    if hasattr(f, "SideType"):
        f.SideType = "Symmetric"
    else:
        f.Midplane = True
    f.Length = 3 * w
    body.Tip = f
    if POWER_SWITCH:
        x, zc, r = g("sw0_x"), g("sw0_z"), g("sw0_slot_w") / 2
        sk, loc, _ = xz_sketch(body, "SwSlotSk", -w / 2)  # U open at the wall's top edge
        a, b, c, d = loc(x - r, 0), loc(x - r, zc), loc(x + r, zc), loc(x + r, 0)
        for p, q in ((a, b), (c, d), (d, a)):
            sk.addGeometry(Part.LineSegment(p, q), False)
        sk.addGeometry(Part.Arc(b, loc(x, zc - r), c), False)
        # hole for the locking ring's tab, on the I side
        sk.addGeometry(Part.Circle(loc(x - g("sw0_tab_x"), zc), V(0, 0, 1), g("sw0_tab_d") / 2), False)
        f = body.newObject("PartDesign::Pocket", "SwSlot")
        both_sides(f, sk, 3 * w)
        # marks beside the ring: I towards the corner, 0 towards the USB
        sk, loc, _ = xz_sketch(body, "SwMarkSk", 0.0)
        for rr in (1.75, 1.0):
            sk.addGeometry(Part.Circle(loc(x + 9.0, zc), V(0, 0, 1), rr), False)
        polygon(sk, [loc(x - 9.0 + i, zc + k) for i, k in ((-0.4, -1.75), (0.4, -1.75), (0.4, 1.75), (-0.4, 1.75))])
        f = body.newObject("PartDesign::Pocket", "SwMarks")
        both_sides(f, sk, 2 * g("sw0_mark_t"))
        body.Tip = f
    finish(body)
    return part


def both_sides(f, sk, length):
    """A pocket centred on its sketch, length in all."""
    f.Profile = sk
    f.Type = "Length"
    if hasattr(f, "SideType"):
        f.SideType = "Symmetric"
    else:
        f.Midplane = True
    f.Length = length


def make_power_switch(doc, sh):
    """The 0/1 toggle, E-Switch 100 series DPDT ON-ON, bushing B1, lever T1, solder lugs M1
    (datasheet sizes): body behind the top wall, ring and nut outside, lever drawn on I."""
    g = sh.get
    part = new_part(doc, "PowerSwitch", "0/1 power switch (E-Switch 100DP1T1B1M1QEH)")
    x, zc, wall = g("sw0_x"), g("sw0_z"), g("case_wall")
    body = new_body(doc, part, "SwitchBody", "Switch body, bushing, lugs")

    def block(name, y, length, draw, inwards):
        sk, loc, s = xz_sketch(body, name + "Sk", -y)
        draw(sk, loc)
        f = pad(body, name, sk, length)
        f.Reversed = (s > 0) == inwards                   # inwards: towards -Y
        return f

    hw, ht = g("sw0_w") / 2, g("sw0_t") / 2
    block("SwBody", wall, P("sw0_d"), lambda sk, loc: polygon(
        sk, [loc(x - hw, zc - ht), loc(x + hw, zc - ht), loc(x + hw, zc + ht), loc(x - hw, zc + ht)]), True)
    block("SwBushing", wall, P("sw0_bush_l"), lambda sk, loc: sk.addGeometry(
        Part.Circle(loc(x, zc), V(0, 0, 1), g("sw0_bush_d") / 2), False), False)

    def lugs(sk, loc):
        for i in (-4.70, 0.0, 4.70):
            for k in (-2.415, 2.415):
                polygon(sk, [loc(x + i + a, zc + k + b) for a, b in
                             ((-0.38, -1.015), (0.38, -1.015), (0.38, 1.015), (-0.38, 1.015))])
    # 0.1 into the body, so the solid stays one
    body.Tip = block("SwLugs", wall + g("sw0_d") - 0.1, f"{P('sw0_lug')} + 0.1", lugs, True)
    finish(body)

    body = new_body(doc, part, "SwitchNut", "Locking ring, lock washer and nut")

    def ring(sk, loc):
        for d in (g("sw0_ring_d"), g("sw0_bush_d")):
            sk.addGeometry(Part.Circle(loc(x, zc), V(0, 0, 1), d / 2), False)
    body.Tip = block("SwNut", 0.0, P("sw0_nut_t"), ring, False)
    finish(body)

    # lever: half profile turned round its own axis, tilted 12.5 degrees towards I
    body = new_body(doc, part, "SwitchLever", "Lever (on I)")
    sk = new_sketch(body, "SwLeverSk", P("sw0_z"))
    a = math.radians(12.5)
    ux, uy = -math.sin(a), math.cos(a)
    y0, r, n = g("sw0_bush_l") - wall, 1.46, 10.41

    def at(along, off):
        return V(x + ux * along + uy * off, y0 + uy * along - ux * off, 0)
    q = [at(0.4, 0), at(0.4, r), at(n - r, r), at(n, 0)]
    sk.addGeometry(Part.LineSegment(q[0], q[1]), False)
    sk.addGeometry(Part.LineSegment(q[1], q[2]), False)
    sk.addGeometry(Part.Arc(q[2], at(n - r + r * math.sqrt(0.5), r * math.sqrt(0.5)), q[3]), False)
    sk.addGeometry(Part.LineSegment(q[3], q[0]), False)
    sk.addGeometry(Part.LineSegment(at(0, 0), at(n + 1, 0)), True)       # the axis
    f = body.newObject("PartDesign::Revolution", "SwLever")
    f.Profile = sk
    f.ReferenceAxis = (sk, ["Axis0"])
    f.Angle = 360.0
    body.Tip = f
    finish(body)
    return part


def make_plugs(doc, sh):
    """Cables plugged in, for the check: micro-USB overmold and the 12 V plug body."""
    g = sh.get
    part = new_part(doc, "Plugs", "Plugs (USB, 12 V) for the clearance check")
    z_usb = usb_z(sh)
    body = new_body(doc, part, "UsbPlug", "micro-USB plug overmold")
    sk, loc, s = xz_sketch(body, "UsbPlugSk", -(PICO_Y_TOP - 1.3))
    c = [loc(L.CX - 5.25, z_usb - 3.75), loc(L.CX + 5.25, z_usb - 3.75),
         loc(L.CX + 5.25, z_usb + 3.75), loc(L.CX - 5.25, z_usb + 3.75)]
    for k in range(4):
        sk.addGeometry(Part.LineSegment(c[k], c[(k + 1) % 4]), False)
    f = pad(body, "UsbPlugPad", sk, "25")
    f.Reversed = s < 0
    body.Tip = f
    finish(body)
    body = new_body(doc, part, "DcPlug", "12 V plug body")
    z_dc = g("pcb_top") + g("jack_pin_z")
    sk, loc, s = xz_sketch(body, "DcPlugSk", -2.5)
    sk.addGeometry(Part.Circle(loc(JACK_X, z_dc), V(0, 0, 1), 5.0), False)
    f = pad(body, "DcPlugPad", sk, "25")
    f.Reversed = s < 0
    body.Tip = f
    finish(body)
    return part


# ---------------------------------------------------------------- desk stand
def yz_sketch(body, name, x_global):
    """Sketch on the body's YZ plane moved to X = x_global, a mapper from global (Y, Z) to
    sketch coordinates and the sign of the sketch normal on X."""
    yz = [f for f in body.Origin.OriginFeatures if f.Role == "YZ_Plane"][0]
    sk = body.newObject("Sketcher::SketchObject", name)
    sk.AttachmentSupport = [(yz, "")]
    sk.MapMode = "FlatFace"
    n = yz.Placement.Rotation.multVec(V(0, 0, 1))
    sk.AttachmentOffset = App.Placement(V(0, 0, x_global / n.x), App.Rotation())
    sk.Visibility = False
    inv = yz.Placement.multiply(sk.AttachmentOffset).inverse()

    def local(Y, Z):
        v = inv.multVec(V(x_global, Y, Z))
        return V(v.x, v.y, 0)
    return sk, local, (1 if n.x > 0 else -1)


def polygon(sk, pts):
    for k in range(len(pts)):
        sk.addGeometry(Part.LineSegment(pts[k], pts[(k + 1) % len(pts)]), False)


def make_stand(doc, sh):
    """Two printed side brackets for the desk, like the WinCtrl's: the unit's back screwed
    (M3, countersunk from below) on a flange that follows the back, a side cheek down to the
    desk and a foot on the desk. Everything is a Y-Z profile padded along X.

    Frame: the desk's up direction in unit axes is u = (0, sin a, cos a) (a = stand_angle:
    the face tilted a from the desk, the unit's top end up). The desk plane is u . p = d0,
    stand_h0 under the unit's back at its bottom end."""
    import math
    g = sh.get
    a = math.radians(g("stand_angle"))
    s, c = math.sin(a), math.cos(a)
    back = g("back_out")
    d0 = -L.H * s + back * c - g("stand_h0")

    def z_desk(Y, lift=0.0):                 # Z of the desk plane (raised by lift) at Y
        return (d0 + lift - Y * s) / c

    fz0, fz1 = back - g("stand_flange_t"), back
    part = new_part(doc, "Stand", "Desk stand (print one of each)")
    bodies = []
    for side in ("L", "R"):
        sign = 1 if side == "L" else -1
        x_out = 0.0 if side == "L" else L.W              # the unit's side
        body = new_body(doc, part, "Stand" + side, f"Desk stand {side}")
        fw, cx, ct = g("stand_flange_w"), g("stand_cheek_x"), g("stand_t")
        fx = x_out + sign * fw                            # flange: from the side inwards
        # flange under the back, the unit's whole length
        sk, loc, n = yz_sketch(body, f"FlangeSk{side}", min(x_out, fx))
        polygon(sk, [loc(0, fz0), loc(-L.H, fz0), loc(-L.H, fz1), loc(0, fz1)])
        f = pad(body, f"FlangePad{side}", sk, str(fw))
        f.Reversed = n < 0
        # cheek from the flange down to the desk, with a lightening window
        cx0 = x_out + sign * cx
        cx1 = cx0 + sign * ct
        sk, loc, n = yz_sketch(body, f"CheekSk{side}", min(cx0, cx1))
        outer = [(0, fz0), (-L.H, fz0), (-L.H, z_desk(-L.H)), (0, z_desk(0))]
        polygon(sk, [loc(*q) for q in outer])
        # window: the cheek less a web all round; it ends where it would be under 5 tall
        w, lift = g("stand_web"), g("stand_web") + g("stand_foot_t")
        y_top = -w
        y_end = (d0 + lift - c * (fz0 - w - 5)) / s
        if y_end < y_top - 10:
            polygon(sk, [loc(y_top, fz0 - w), loc(y_end, fz0 - w), loc(y_end, fz0 - w - 5),
                         loc(y_top, z_desk(y_top, lift))])
        f = pad(body, f"CheekPad{side}", sk, str(ct))
        f.Reversed = n < 0
        # foot on the desk, inwards from the cheek
        ft, fwid = g("stand_foot_t"), g("stand_foot_w")
        foot_x0 = cx0                                     # outer face of the cheek, inwards
        sk, loc, n = yz_sketch(body, f"FootSk{side}", min(foot_x0, foot_x0 + sign * (ct + fwid)))
        polygon(sk, [loc(0, z_desk(0)), loc(-L.H, z_desk(-L.H)), loc(-L.H, z_desk(-L.H, ft)), loc(0, z_desk(0, ft))])
        f = pad(body, f"FootPad{side}", sk, str(ct + fwid))
        f.Reversed = n < 0
        # M3 holes at the unit's three holes on this side, countersunk from below
        hx = [hx for hx, hy in L.HOLES if (hx < L.CX) == (side == "L")]
        sk = new_sketch(body, f"StandHoleSk{side}", f"{P('back_out')} + 1")
        for x, y in L.HOLES:
            if (x < L.CX) == (side == "L"):
                sk.addGeometry(Part.Circle(V(x, -y, 0), V(0, 0, 1), g("m3_clear") / 2), False)
        hp = body.newObject("PartDesign::Pocket", f"StandHoles{side}")
        hp.Profile = sk
        hp.setExpression("Length", f"{P('stand_flange_t')} + 1")
        sk = new_sketch(body, f"StandCskSk{side}", f"{P('back_out')} - {P('stand_flange_t')}")
        for x, y in L.HOLES:
            if (x < L.CX) == (side == "L"):
                sk.addGeometry(Part.Circle(V(x, -y, 0), V(0, 0, 1), g("m3_csk_d") / 2), False)
        csk = body.newObject("PartDesign::Pocket", f"StandCsk{side}")
        csk.Profile = sk
        csk.Reversed = True                              # into the flange, upwards
        csk.Length = 1.6                                 # 6.5 at the face, 3.3 at the top
        csk.TaperAngle = -45.0
        body.Tip = csk
        finish(body)
        bodies.append(body)
    return part


# ---------------------------------------------------------------- assembly
def main():
    gui = keep_gui.take(OUT)
    if os.path.exists(OUT):
        os.remove(OUT)
    doc = App.newDocument("MCDU")
    sh = make_sheet(doc)
    items = L.layout()

    masters = doc.addObject("App::DocumentObjectGroup", "Masters")
    masters.Label = "Masters (one per key type, placed by the links)"
    made = {k: make_key(doc, sh, k, spec) for k, spec in KEY_TYPES.items()}
    key_masters = {k: (m[1], m[2]) for k, m in made.items()}
    for p in [m[0] for m in made.values()]:
        masters.addObject(p)
        p.Visibility = False
    doc.recompute()

    keys = doc.addObject("App::DocumentObjectGroup", "Keys")
    for it in items:
        if it["kind"] == "light":
            continue
        keys.addObject(make_key_instance(doc, sh, it, key_masters))

    make_front_panel(doc, sh, items)
    make_board_step(doc, sh)
    make_display(doc, sh)
    make_case(doc, sh)
    make_plugs(doc, sh)
    if POWER_SWITCH:
        make_power_switch(doc, sh)
    make_stand(doc, sh)
    doc.recompute()

    if "doc" in _tmp:
        App.closeDocument(_tmp["doc"].Name)
    bad = [o.Name for o in doc.Objects if "Invalid" in o.State or "Error" in o.State]
    doc.saveAs(OUT)
    keep_gui.put(OUT, gui)
    # the old GUI part hides new objects: bodies, links and parts shown (Masters hidden),
    # each body's tip shown and the rest of it hidden
    import fix_tips
    fix_tips.fix(OUT)
    print("saved", OUT, "objects", len(doc.Objects))
    print("errors:", bad if bad else "none")
    print("pcb_top", sh.get("pcb_top"))


main()
