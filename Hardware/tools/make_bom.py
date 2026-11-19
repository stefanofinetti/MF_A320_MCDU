"""MCDU bill of materials as an Excel sheet for the user's stock count.

  python Hardware/tools/make_bom.py

Reads the schematic through kicad-cli (always the current one, not the stale
production/bom.csv), adds the parts that are not on the board (display, screws, inserts,
cables), and writes BOM_MCDU.xlsx at the repo root. The yellow "Ce l'ho" column is the
user's: a rerun keeps what is typed there, matched by the row's key (column B + C).
"""
import csv
import os
import subprocess
import tempfile

import openpyxl
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
SCH = os.path.join(REPO, "Hardware", "MCDU_Main", "MCDU_Main.kicad_sch")
OUT = os.path.join(REPO, "BOM_MCDU.xlsx")
KICAD_CLI = r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"

# value -> (category, component, mounting, package, details, notes)
DESC = {
    "10uF": ("Condensatore", "Ceramico MLCC", "SMD", "1206", "10 µF, ≥ 10 V, X5R/X7R", "Bypass Pico e 3V3"),
    "100nF": ("Condensatore", "Ceramico MLCC", "SMD", "1206", "100 nF, ≥ 16 V", "Bypass 74HC595, TLC5927"),
    "10uF/25V": ("Condensatore", "Ceramico MLCC", "SMD", "1206", "10 µF, 25 V, X5R/X7R", "Sul 12 V della retroilluminazione: serve il 25 V"),
    "FM1 amber": ("LED", "LED indicatore ambra", "SMD", "1206", "FM1, IND, FM2, FAIL", "Si usano i 1206 marcati Yellow (vengono arancio)"),
    "RDY green": ("LED", "LED indicatore verde", "SMD", "1206", "RDY", ""),
    "FM white": ("LED", "LED indicatore bianco", "SMD", "1206", "FM, MCDU MENU", ""),
    "warm white": ("LED", "LED retroilluminazione bianco caldo", "SMD", "1206", "24 stringhe da 3 sul 12 V", "Nessun LED sotto i due tasti vuoti"),
    "MF-RHT050": ("Protezione", "Fusibile ripristinabile PTC", "THT", "radiale", "0,5 A hold", "Ingresso 12 V"),
    "TFT 3.5in ST7796S": ("Connettore", "Strip femmina 1 × 9", "THT", "passo 2,54 mm, verticale", "Zoccolo del display (alto 8,5)", ""),
    "12V IN": ("Connettore", "Jack alimentazione", "THT", "PJ-102A, 5,5 × 2,1 mm", "Ingresso 12 V", ""),
    "AO3400A": ("Semiconduttore", "MOSFET N logic-level", "SMD", "SOT-23", "PWM low-side della retroilluminazione", ""),
    "AO3401A": ("Semiconduttore", "MOSFET P", "SMD", "SOT-23", "Protezione inversione polarità 12 V", ""),
    "2.2k": ("Resistenza", "Resistenza", "SMD", "1206", "R1 = R-EXT del TLC5927 (≈ 8,6 mA); R307–R310 colonne", ""),
    "10k": ("Resistenza", "Resistenza", "SMD", "1206", "Pull-down / gate", ""),
    "100": ("Resistenza", "Resistenza", "SMD", "1206", "Gate del MOSFET", ""),
    "100k": ("Resistenza", "Resistenza", "SMD", "1206", "Pull-down gate", ""),
    "620": ("Resistenza", "Resistenza stringa LED", "SMD", "1206", "≈ 5,3 mA a 12 V", "Con le 510R: stesso valore su tutte le 24 stringhe"),
    "649": ("Resistenza", "Resistenza stringa LED", "SMD", "1206", "≈ 5,1 mA a 12 V", "Vedi nota 620"),
    "680": ("Resistenza", "Resistenza stringa LED", "SMD", "1206", "≈ 4,9 mA a 12 V", "Vedi nota 620"),
    "4.7k": ("Resistenza", "Resistenza di colonna", "SMD", "1206", "Matrice tasti", ""),
    "Raspberry Pi Pico": ("Modulo", "Raspberry Pi Pico", "SMD", "castellato, sul retro", "RP2040", "Saldato direttamente sulla scheda, senza strip"),
    "74HC595": ("Semiconduttore", "Shift register 8 bit", "SMD", "SOIC-16 3,9 mm", "Colonne della matrice tasti", ""),
    "TLC5927": ("Semiconduttore", "Driver LED 16 canali corrente costante", "SMD", "SOIC-24W", "Indicatori", ""),
}
# amber rows are merged into one line
MERGE = {"IND amber": "FM1 amber", "FM2 amber": "FM1 amber", "FAIL amber": "FM1 amber", "MENU white": "FM white"}

SWITCH = {
    "Button_Switch_THT:SW_PUSH_1P1T_6x3.5mm_H4.3_APEM_MJTP1243":
        ("Pulsante", "Tattile 6 × 3,5", "THT", "6 × 3,5 mm", "12 LSK", "MJTP1243"),
    "MCDU:Switch_Tactile_THT_6x6mm_MJTP1230":
        ("Pulsante", "Tattile 6 × 6, alto 5 mm", "THT", "6 × 6 mm", "62 tasti", "MJTP1230"),
}

# parts not on the board: (category, component, value, mounting, package, details, qty, notes)
EXTRA = [
    ("Scheda", "PCB principale", "MCDU_Main", "-", "141 × 223 mm, 2 strati", "JLCPCB", 1, "≈ 46 € con spedizione e dazi"),
    ("Modulo", "Display TFT 3,5\"", "ST7796S SPI 320 × 480", "-", "Tenstar, strip 9 pin", "", 1, ""),
    ("Connettore", "Strip maschio 1 × 9", "9 poli", "THT", "passo 2,54 mm", "Sul retro del display, verso lo zoccolo J1", 1, ""),
    ("Ferramenta", "Vite M2,5 testa cilindrica", "M2,5 × 12", "-", "testa Ø4,5", "Vassoio e scheda sulle torrette del frontale", 8, "Testa nella lamatura Ø5 × 1,8 del fondo; 3 mm nell'inserto, punta 1,3 dal fondo del foro"),
    ("Ferramenta", "Inserto a caldo M2,5", "M2,5, Ø3,5 × 3", "-", "foro Ø3,35 × 5", "Nelle 8 torrette del frontale, dal lato scheda", 8, "Foro provato sul Glareshield"),
    ("Ferramenta", "Vite M2,5 testa cilindrica", "M2,5 × 8", "-", "testa Ø4,5", "Distanziali del display, dal retro della scheda", 4, "Si fa il filetto nel PLA, foro Ø2,2 × 8 come sul Glareshield"),
    ("Ferramenta", "Inserto a caldo M3", "M3, Ø4,6 × 5,7", "-", "foro Ø4,2 × 5,7", "Nel vassoio, ai 6 fori WinCtrl, dall'interno", 6, "Foro provato sul Glareshield (inserti in basso dell'FCU)"),
    ("Ferramenta", "Vite M3 testa svasata", "M3 × 10, DIN 7991", "-", "svasata 90°", "Supporti da scrivania nel vassoio", 6, "3,7 mm nell'inserto, punta 2 sotto la torretta"),
    ("Ferramenta", "Vite M3", "M3 × 30", "-", "", "Fissaggio a pannello (facoltativo)", 0, "Solo se un giorno lo monti a pannello"),
    ("Cavo", "Cavo micro-USB dati", "", "-", "", "Pico ↔ PC", 1, ""),
    ("Cavo", "Spina 5,5 × 2,1 + cavo 12 V", "", "-", "", "Dall'alimentatore 12 V", 1, ""),
]

HEAD = ["Categoria", "Componente", "Valore / Codice", "Montaggio", "Package", "Riferimenti",
        "Dettagli tecnici", "Quantità", "Ce l'ho", "Da ordinare", "Note"]
WIDTH = [14, 34, 22, 11, 24, 30, 42, 10, 10, 12, 46]


def kicad_rows():
    tmp = os.path.join(tempfile.gettempdir(), "mcdu_bom.csv")
    subprocess.run([KICAD_CLI, "sch", "export", "bom", "--fields",
                    "Reference,Value,Footprint,${QUANTITY}", "--group-by", "Value,Footprint",
                    "--ref-range-delimiter", "-", "-o", tmp, SCH], check=True, capture_output=True)
    groups = {}
    with open(tmp, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            val, fp, n = r["Value"], r["Footprint"], int(r["QUANTITY"])
            if fp in SWITCH:
                key, desc = fp, SWITCH[fp]
            else:
                key = MERGE.get(val, val)
                desc = DESC[key]
            g = groups.setdefault(key, {"desc": desc, "refs": [], "n": 0, "value": key})
            g["refs"].append(r["Reference"])
            g["n"] += n
    rows = []
    for key, g in groups.items():
        cat, comp, mount, pkg, det, note = g["desc"]
        value = g["value"]
        if key in SWITCH:
            value, note = "APEM " + note, ""
        if key == "FM1 amber":
            value = "Yellow 1206"
        elif key == "FM white":
            value = "bianco 1206"
        elif key == "RDY green":
            value = "verde 1206"
        refs = ", ".join(g["refs"]).replace(",", ", ").replace(",  ", ", ")
        if key in SWITCH:                        # consecutive, kicad-cli does not range them
            nums = sorted(int(x[2:]) for x in refs.split(", "))
            refs = f"SW{nums[0]}-SW{nums[-1]}"
        value = {"TFT 3.5in ST7796S": "9 poli", "12V IN": "PJ-102A"}.get(value, value)
        rows.append((cat, comp, value, mount, pkg, refs, det, g["n"], note))
    order = ["Semiconduttore", "Modulo", "LED", "Resistenza", "Condensatore", "Protezione", "Connettore", "Pulsante"]
    rows.sort(key=lambda r: (order.index(r[0]), r[1], r[2]))
    return rows


def main():
    have = {}
    if os.path.exists(OUT):                      # keep the user's stock counts
        old = openpyxl.load_workbook(OUT)["Lista acquisti"]
        for r in old.iter_rows(min_row=6):
            if r[1].value and r[8].value is not None:
                have[(r[1].value, r[2].value)] = r[8].value

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Lista acquisti"
    base = Font(name="Arial", size=10)
    bold = Font(name="Arial", size=10, bold=True)
    yellow = PatternFill("solid", fgColor="FFFF00")
    grey = PatternFill("solid", fgColor="D9D9D9")
    thin = Side(style="thin", color="BFBFBF")
    box = Border(left=thin, right=thin, top=thin, bottom=thin)

    ws["A1"] = "BOM — MCDU A320 (una unità)"
    ws["A1"].font = Font(name="Arial", size=14, bold=True)
    ws["A2"] = ("Le celle gialle (Ce l'ho) sono da compilare: scrivi quanti pezzi hai in casa, un numero intero "
                "(0 se non ne hai). \"Da ordinare\" si calcola da solo e diventa rosso quando manca qualcosa. "
                "Schema 0.3, componenti letti dallo schema KiCad.")
    ws["A2"].font = base
    ws["A2"].alignment = Alignment(wrap_text=True, vertical="top")
    ws.merge_cells("A2:K3")
    ws.row_dimensions[2].height = 18
    ws.row_dimensions[3].height = 18

    hr = 5
    for c, (h, w) in enumerate(zip(HEAD, WIDTH), start=1):
        cell = ws.cell(hr, c, h)
        cell.font = bold
        cell.fill = yellow if h == "Ce l'ho" else grey
        cell.border = box
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions[openpyxl.utils.get_column_letter(c)].width = w

    rows = [(cat, comp, val, mnt, pkg, refs, det, n, note) for cat, comp, val, mnt, pkg, refs, det, n, note in kicad_rows()]
    rows += [(cat, comp, val, mnt, pkg, "", det, n, note) for cat, comp, val, mnt, pkg, det, n, note in EXTRA]
    r = hr + 1
    for cat, comp, val, mnt, pkg, refs, det, n, note in rows:
        vals = [cat, comp, val, mnt, pkg, refs, det, n, have.get((comp, val)), f"=MAX(0,H{r}-I{r})", note]
        for c, v in enumerate(vals, start=1):
            cell = ws.cell(r, c, v)
            cell.font = bold if c == 10 else base
            cell.border = box
            cell.alignment = Alignment(vertical="top", wrap_text=c in (2, 6, 7, 11),
                                       horizontal="center" if c in (4, 8, 9, 10) else None)
        ws.cell(r, 9).fill = yellow
        r += 1
    last = r - 1
    ws.cell(r, 7, "Totale pezzi").font = bold
    ws.cell(r, 8, f"=SUM(H{hr + 1}:H{last})").font = bold
    ws.cell(r, 10, f"=SUM(J{hr + 1}:J{last})").font = bold
    ws.cell(r + 1, 7, "Righe con qualcosa da ordinare").font = bold
    ws.cell(r + 1, 10, f'=COUNTIF(J{hr + 1}:J{last},">0")').font = bold
    for rr in (r, r + 1):
        ws.cell(rr, 8).alignment = ws.cell(rr, 10).alignment = Alignment(horizontal="center")
    ws.conditional_formatting.add(f"J{hr + 1}:J{last}", CellIsRule(
        operator="greaterThan", formula=["0"], fill=PatternFill("solid", fgColor="FFC7CE"),
        font=Font(name="Arial", size=10, bold=True, color="9C0006")))
    ws.freeze_panes = f"C{hr + 1}"
    ws.auto_filter.ref = f"A{hr}:K{last}"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    wb.save(OUT)
    print(f"{OUT}: {last - hr} rows, {len(have)} stock counts kept")


if __name__ == "__main__":
    main()
