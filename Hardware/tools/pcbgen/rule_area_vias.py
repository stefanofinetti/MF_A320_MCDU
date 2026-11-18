"""Remove GND vias that stitch.py / fence.py dropped inside a rule area forbidding vias
(they do not read rule areas), then the DRC has no items_not_allowed.

    python.exe tools/pcbgen/rule_area_vias.py board.kicad_pcb
"""
import sys
import pcbnew

PCB = sys.argv[1]
b = pcbnew.LoadBoard(PCB)
areas = [z for z in b.Zones() if z.GetIsRuleArea() and z.GetDoNotAllowVias()]
bad = []
for t in b.GetTracks():
    if t.GetClass() != "PCB_VIA" or t.GetNetname() != "GND":
        continue
    r = t.GetWidth(pcbnew.F_Cu) // 2
    for z in areas:
        if z.Outline().Collide(t.GetPosition(), r):
            bad.append(t)
            break
for t in bad:
    b.Remove(t)
b.Save(PCB)
print("removed %d GND vias inside no-via rule areas" % len(bad))
