"""Bring the router's thin neck-downs up to the board's minimum track width (0.15 mm).
Freerouting leaves a few 0.125 mm stubs at pads; the DRC flags them as track_width.
Run after finish_board.py, then the DRC again (it checks the clearance of the result).

  KPY min_width.py ../../MCDU_Main/MCDU_Main.kicad_pcb
"""
import sys

import pcbnew

b = pcbnew.LoadBoard(sys.argv[1])
n = 0
for t in b.GetTracks():
    if t.Type() == pcbnew.PCB_TRACE_T and t.GetWidth() < pcbnew.FromMM(0.15):
        t.SetWidth(pcbnew.FromMM(0.15))
        n += 1
b.Save(sys.argv[1])
print("tracks widened to 0.15:", n)
