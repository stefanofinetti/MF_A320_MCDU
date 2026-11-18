"""Clean up what route_board.sh leaves, from its final DRC report.

    python.exe tools/pcbgen/finish_board.py board.kicad_pcb drc.json

* dangling vias and dangling stubs shorter than 0.5 mm are removed;
* every GND SMD pad the DRC lists as unconnected, or left in a pour fragment cut off
  from the rest, gets a short track to the nearest
  GND via or pour (astar_route.py). THT pads are only listed: astar_route.py would
  drop its via onto the pad's own hole.
Then refill and run the DRC again (kicad-cli pcb drc --refill-zones --save-board).
"""
import json, os, re, subprocess, sys
import pcbnew

PCB, DRC = sys.argv[1], sys.argv[2]
d = json.load(open(DRC))
b = pcbnew.LoadBoard(PCB)
here = lambda i: pcbnew.VECTOR2I(int(i["pos"]["x"] * 1e6), int(i["pos"]["y"] * 1e6))

# one snapshot of the tracks: after a Remove, KiCad 10's GetTracks() returns untyped wrappers
tracks = list(b.GetTracks())
gone = []
for v in d["violations"]:
    kind = {"via_dangling": "PCB_VIA", "track_dangling": "PCB_TRACK"}.get(v["type"])
    if not kind:
        continue
    for i in v["items"]:
        p = here(i)
        for t in tracks:
            if t.GetClass() == kind and t not in gone and t.HitTest(p, 2000)                     and (kind == "PCB_VIA" or t.GetLength() < 5e5):
                gone.append(t)
                break
for t in gone:
    b.Remove(t)
b.Save(PCB)
print(f"removed {len(gone)} dangling vias and stubs")

pads = []
for v in d["unconnected_items"]:
    for i in v["items"]:
        m = re.match(r"(PTH )?[Pp]ad (\S+) \[GND\] of (\S+)", i["description"])
        if m and m.group(1):
            print(f"THT {m.group(3)}.{m.group(2)} not joined to the pour: route it by hand")
        elif m and (m.group(3), m.group(2)) not in pads:
            pads.append((m.group(3), m.group(2)))
# GND SMD pads in a pour fragment cut off from the rest: the DRC lists those only as
# zone-to-zone, so find them here. Fragments form a graph joined by GND vias and THT
# pads (across layers), GND tracks and SMD pads (on their layer).
gnd = b.FindNet("GND").GetNetCode()
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
fr = []
for z in [b.GetArea(i) for i in range(b.GetAreaCount())]:
    if not z.GetIsRuleArea() and z.GetNetCode() == gnd:
        ps = z.GetFilledPolysList(z.GetLayer())
        fr += [(z.GetLayer(), ps.Outline(i)) for i in range(ps.OutlineCount())]
par = list(range(len(fr)))


def root(a):
    while par[a] != a:
        a = par[a]
    return a


def where(pt, layer=None):
    return [k for k, (l, o) in enumerate(fr) if (layer is None or l == layer) and o.PointInside(pt)]


def join(ks):
    for k in ks[1:]:
        par[root(k)] = root(ks[0])


for t in b.GetTracks():
    if t.GetNetCode() == gnd:
        join(where(t.GetPosition()) if t.GetClass() == "PCB_VIA" else where(t.GetStart(), t.GetLayer()) + where(t.GetEnd(), t.GetLayer()))
smd = []
for fp in b.GetFootprints():
    for q in fp.Pads():
        if q.GetNetCode() == gnd:
            if q.HasHole():
                join(where(q.GetPosition()))
            else:
                ks = where(q.GetPosition(), pcbnew.B_Cu if fp.IsFlipped() else pcbnew.F_Cu)
                join(ks)
                smd.append((fp.GetReference(), q.GetNumber(), ks))
if fr:
    main = root(max(range(len(fr)), key=lambda k: fr[k][1].Area()))
    for ref, num, ks in smd:
        if ks and root(ks[0]) != main and (ref, num) not in pads:
            pads.append((ref, num))
here_dir = os.path.dirname(os.path.abspath(__file__))
for ref, pad in pads:
    r = subprocess.run([sys.executable, "-u", os.path.join(here_dir, "astar_route.py"), PCB, ref, pad, "0.25", "0.25"],
                       capture_output=True, text=True)
    last = [l for l in r.stdout.splitlines() if l.strip() and "#" not in l and "." not in l[:3]]
    print(f"{ref}.{pad}:", (last or ["?"])[-1])
