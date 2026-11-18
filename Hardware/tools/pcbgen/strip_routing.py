"""Remove every track, via and copper pour (rule areas stay) from a board, to route it again
from its placement with route_board.sh.

    python.exe tools/pcbgen/strip_routing.py board.kicad_pcb
"""
import sys
import pcbnew

PCB = sys.argv[1]
b = pcbnew.LoadBoard(PCB)
tracks = list(b.GetTracks())
pours = [z for z in b.Zones() if not z.GetIsRuleArea()]
for t in tracks:
    b.Remove(t)
for z in pours:
    b.Remove(z)
b.Save(PCB)
print("removed %d tracks/vias, %d pours" % (len(tracks), len(pours)))
