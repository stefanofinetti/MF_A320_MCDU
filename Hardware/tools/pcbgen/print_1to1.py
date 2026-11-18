"""1:1 paper prints of every board, to lay the real parts on before ordering.

    "C:/Program Files/KiCad/10.0/bin/python.exe" print_1to1.py OUT_DIR

For each board, a copy is centred on an A4 landscape page with a 50 mm bar to
check the printer scale, then kicad-cli plots two pages:
  NAME_front.pdf  F.Cu, F.Silkscreen, F.Fab, Edge.Cuts, holes at true size;
  NAME_back.pdf   the same for the back, mirrored, as seen from the back.
Print at 100 % ("actual size", never "fit to page"), measure the bar, then put
the parts on the paper: pins in the holes, bodies inside their outlines.
The boards themselves are not touched.
"""
import os
import subprocess
import sys
import pcbnew

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CLI = os.path.join(os.path.dirname(sys.executable), "kicad-cli.exe")
OUT = os.path.abspath(sys.argv[1])
TMP = os.path.join(OUT, "_tmp")
os.makedirs(TMP, exist_ok=True)
mm = pcbnew.FromMM
PAGE_W, PAGE_H = 297.0, 210.0
BOARDS = ["FCU", "EFIS_Left", "EFIS_Right", "EFIS_Back_L", "EFIS_Back_R", "Hub_Power", "OLED_Carrier",
          "OLED_Carrier_1", "PushPull_Buttons", "PushPull_Encoder"]


def text(b, s, x, y, size=3.0):
    t = pcbnew.PCB_TEXT(b)
    t.SetText(s)
    t.SetLayer(pcbnew.Margin)
    t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
    t.SetTextThickness(mm(size * 0.15))
    t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_LEFT)
    t.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
    b.Add(t)


def seg(b, x0, y0, x1, y1):
    s = pcbnew.PCB_SHAPE(b)
    s.SetShape(pcbnew.SHAPE_T_SEGMENT)
    s.SetLayer(pcbnew.Margin)
    s.SetWidth(mm(0.3))
    s.SetStart(pcbnew.VECTOR2I(mm(x0), mm(y0)))
    s.SetEnd(pcbnew.VECTOR2I(mm(x1), mm(y1)))
    b.Add(s)


for name in BOARDS:
    b = pcbnew.LoadBoard(os.path.join(REPO, name, name + ".kicad_pcb"))
    # every board file is already on A4, landscape (KiCad's default)
    e =b.GetBoardEdgesBoundingBox()
    d = pcbnew.VECTOR2I(mm(PAGE_W / 2) - e.GetCenter().x, mm(PAGE_H / 2 - 10) - e.GetCenter().y)
    for it in list(b.GetFootprints()) + list(b.GetDrawings()) + list(b.GetTracks()) + list(b.Zones()):
        it.Move(d)
    # scale check and title, below the board
    y = PAGE_H / 2 - 10 + pcbnew.ToMM(e.GetHeight()) / 2 + 12
    x = 20.0
    seg(b, x, y, x + 50, y)
    seg(b, x, y - 3, x, y + 3)
    seg(b, x + 50, y - 3, x + 50, y + 3)
    text(b, "50 mm: print at 100 %, measure this", x + 55, y)
    tmp = os.path.join(TMP, name + ".kicad_pcb")
    b.Save(tmp)
    for side, layers, extra in (("front", "F.Cu,F.Silkscreen,F.Fab,Edge.Cuts,Margin", []),
                                ("back", "B.Cu,B.Silkscreen,B.Fab,Edge.Cuts,Margin", ["--mirror"])):
        out = os.path.join(OUT, "%s_%s.pdf" % (name, side))
        subprocess.run([CLI, "pcb", "export", "pdf", "--mode-single", "--layers", layers, "--drill-shape-opt", "2",
                        "--scale", "1", "--include-border-title", "-o", out] + extra + [tmp],
                       check=True, capture_output=True)
        print(out)
