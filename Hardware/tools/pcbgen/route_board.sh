#!/bin/sh
# Route a placed board: Freerouting for everything but GND, then GND pours, stitching
# vias and a DRC. Run from the repository root:
#   sh tools/pcbgen/route_board.sh Hub_Power/Hub_Power.kicad_pcb [workdir]
# The board must be unrouted (straight from the placement script). For the FCU,
# which needs its keepouts and the Korry fence, pass FENCE=fcu (keepouts already on the board). A board with
# Korry cases (EFIS) runs keepouts.py first and passes FENCE=<geo.json>: the fence
# vias then go in after the routing, before the pours.
set -e
PCB=$1
W=${2:-$(mktemp -d)}
KPY="C:/Program Files/KiCad/10.0/bin/python.exe"
KCLI="/c/Program Files/KiCad/10.0/bin/kicad-cli.exe"
FR=$(ls /c/Users/sfine/Documents/KiCad/10.0/3rdparty/plugins/app_freerouting_kicad-plugin/jar/freerouting-*.jar | tail -1)
D=$(cd "$(dirname "$0")" && pwd)
Q='image handler\|duplicate image\|memory leak\|destructor'
mkdir -p "$W"
"$KPY" -c "import pcbnew; b=pcbnew.LoadBoard(r'$PCB'); pcbnew.ExportSpecctraDSN(b, r'$W/board.dsn')" 2>&1 | grep -v "$Q" || true
python "$D/dsn_drop_net.py" "$W/board.dsn" "$W/nognd.dsn" GND "${KEEP-}"
# no optimizer: on the EFIS boards Freerouting 2.5.0 finishes the routing, then hangs in
# its optimizer and never writes the session (2026-11-03)
java -jar "$FR" --gui.enabled=false --router.optimizer.enabled=false -de "$W/nognd.dsn" -do "$W/board.ses" -mp ${MP:-40} > "$W/fr.log" 2>&1
grep -E "Auto-routing stage completed" "$W/fr.log" | sed 's/.*completed: /freerouting: /'
"$KPY" -u "$D/ses_import.py" "$PCB" "$W/board.ses" 2>&1 | grep -v "$Q"
# FENCE=fcu: the FCU's own Korry cavities (built into fence.py)
if [ "${FENCE-}" = fcu ]; then "$KPY" -u "$D/fence.py" "$PCB" 2>&1 | grep -v "$Q"
elif [ -n "${FENCE-}" ]; then "$KPY" -u "$D/fence.py" "$PCB" "$FENCE" 2>&1 | grep -v "$Q"; fi
"$KPY" -u "$D/stitch.py" "$PCB" 4 2>&1 | grep -v "$Q"
"$KPY" -u "$D/pour.py" "$PCB" 2>&1 | grep -v "$Q" | tail -1
"$KPY" -u "$D/stitch.py" "$PCB" 4 2>&1 | grep -v "$Q"
"$KCLI" pcb drc --format json --schematic-parity --refill-zones --save-board -o "$W/drc0.json" "$PCB" > /dev/null 2>&1 || true
# GND SMD pads the pours cannot reach (boxed in by tracks): a short track to the nearest GND via
python - "$W/drc0.json" > "$W/gndpads.txt" <<'PYEOF'
import json, re, sys
seen = set()
for v in json.load(open(sys.argv[1]))["unconnected_items"]:
    for i in v["items"]:
        m = re.match(r"Pad (\S+) \[GND\] of (\S+) on", i["description"])
        if m and (m.group(2), m.group(1)) not in seen:
            seen.add((m.group(2), m.group(1)))
            print(m.group(2), m.group(1))
PYEOF
while read REF PAD; do
    "$KPY" -u "$D/astar_route.py" "$PCB" "$REF" "$PAD" 0.25 0.2 2>&1 | grep -v "$Q" | tail -1 | sed "s/^/$REF.$PAD: /"
done < "$W/gndpads.txt"
"$KCLI" pcb drc --format json --schematic-parity --refill-zones --save-board -o "$W/drc.json" "$PCB" > /dev/null 2>&1 || true
python - "$W/drc.json" <<'EOF'
import json, sys, collections
d = json.load(open(sys.argv[1]))
for k in ("violations", "unconnected_items", "schematic_parity"):
    v = d.get(k, [])
    print(k, len(v), collections.Counter(x["type"] for x in v).most_common(8))
EOF
