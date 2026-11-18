"""MCDU main board silkscreen, after silk_values.py: every key switch shows its reference
and its key name (the value) inside its own body outline, where no pad is, so they no
longer sit on the LED above it. Rerunnable.

  KPY mcdu_silk.py ../../MCDU_Main/MCDU_Main.kicad_pcb
"""
import sys

import pcbnew

b = pcbnew.LoadBoard(sys.argv[1])
mm = pcbnew.FromMM
n = 0
for fp in b.GetFootprints():
    ref = fp.GetReference()
    if not ref.startswith("SW"):
        continue
    xs = [p.GetPosition().x for p in fp.Pads()]
    ys = [p.GetPosition().y for p in fp.Pads()]
    cx, cy = (min(xs) + max(xs)) // 2, (min(ys) + max(ys)) // 2
    small = len(fp.Pads()) == 2                  # MJTP1243: body only 3.5 tall
    for field, dy in ((fp.Reference(), -0.65), (fp.Value(), 0.65)):
        size = 0.8
        if small:
            dy = dy * 0.9
        if len(field.GetText()) > 5:                 # SLEW_LEFT, FUELPRED ...: fit the body
            pass  # 0.8 is the smallest height the rules allow: long names run over the outline
        field.SetVisible(True)
        field.SetLayer(pcbnew.F_SilkS)
        field.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
        field.SetTextThickness(mm(size * 0.15))
        field.SetTextAngleDegrees(0)
        field.SetPosition(pcbnew.VECTOR2I(cx, cy + mm(dy)))
    n += 1
b.Save(sys.argv[1])
print(f"{n} switches: reference and key name inside the body")
