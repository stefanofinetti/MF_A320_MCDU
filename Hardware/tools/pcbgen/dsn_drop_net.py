"""Thin out one net in a Specctra DSN, so Freerouting leaves most of it to the pours.

    python tools/pcbgen/dsn_drop_net.py in.dsn out.dsn [GND [U]]

Freerouting 2.5.0 does not finish a board whose GND reaches dozens of pads: its
passes oscillate and stop with GND and a few signals open. GND is better made by
the pours on both layers and stitching vias (stitch.py) anyway. But the GND pins
of fine-pitch ICs end up boxed in by the tracks of their neighbours, where no
pour gets in, so the net keeps the pins of the parts whose reference starts with
the given prefix (default U; several as U,C2- : C2- is the part C2 alone): the router
ties those together first. With no such pins the net is dropped entirely.
"""
import re, sys

src, dst = sys.argv[1], sys.argv[2]
net = sys.argv[3] if len(sys.argv) > 3 else "GND"
keep = sys.argv[4] if len(sys.argv) > 4 else "U"
t = open(src, encoding="utf-8").read()
m = re.search(r'\(net "?%s"?\s' % re.escape(net), t)
if not m:
    raise SystemExit(f"net {net} not in {src}")
i, d = m.start(), 0
for j in range(i, len(t)):
    if t[j] == "(":
        d += 1
    elif t[j] == ")":
        d -= 1
        if d == 0:
            break
block = t[i:j + 1]
pm = re.search(r"\(pins ([^)]*)\)", block)
keeps = [k for k in keep.split(",") if k]
pins = [p for p in pm.group(1).split() if any(p.startswith(k) for k in keeps)] if pm else []
if len(pins) >= 2:
    t = t[:i] + block[:pm.start()] + "(pins " + " ".join(pins) + ")" + block[pm.end():] + t[j + 1:]
    print(f"{net}: kept {len(pins)} pins of {keep}* parts")
else:
    t = t[:i] + t[j + 1:]
    t = re.sub(r'(\(class [^()]*?)\s"?%s"?(?=[\s)])' % re.escape(net), r"\1", t)   # and from its net class
    print("dropped", net)
open(dst, "w", encoding="utf-8").write(t)
