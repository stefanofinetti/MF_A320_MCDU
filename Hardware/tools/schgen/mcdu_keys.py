"""The MCDU's 74 keys in the WinCtrl MCDU-32 manual's numbering (page 10), and its lights.

Shared by mcdu_circuit.py (schematic) and ../mcdu_layout.py (key positions).
Names follow the Fenix style (S_CDU1_KEY_<name>); the Fenix's own names are still to be
confirmed from its GraphQL schema.
"""
KEYS = (["LSK1L", "LSK2L", "LSK3L", "LSK4L", "LSK5L", "LSK6L",
         "LSK1R", "LSK2R", "LSK3R", "LSK4R", "LSK5R", "LSK6R",
         "DIR", "PROG", "PERF", "INIT", "DATA", "BLANK1", "BRT",
         "FPLN", "RADNAV", "FUELPRED", "SECFPLN", "ATCCOMM", "MENU", "DIM",
         "AIRPORT", "BLANK2", "SLEW_LEFT", "SLEW_UP", "SLEW_RIGHT", "SLEW_DOWN",
         "1", "2", "3", "4", "5", "6", "7", "8", "9", "DOT", "0", "PLUSMINUS"]
        + [chr(c) for c in range(ord("A"), ord("Z") + 1)]
        + ["SLASH", "SP", "OVFY", "CLR"])
assert len(KEYS) == 74

INDICATORS = ["FM1", "IND", "RDY", "FM2", "FAIL", "FM", "MENU"]
