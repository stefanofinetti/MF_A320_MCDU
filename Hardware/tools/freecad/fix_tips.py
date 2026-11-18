"""Show the Tip of every PartDesign Body in an .FCStd (and hide its sketches and other
features), without FreeCAD: reads the tips from Document.xml and edits GuiDocument.xml
through keep_gui.show_tips. Close the file in FreeCAD first.

  python Hardware/tools/freecad/fix_tips.py "3D Files/MCDU.FCStd"
"""
import os
import re
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import keep_gui  # noqa: E402


def bodies_of(path):
    with zipfile.ZipFile(path) as z:
        d = z.read("Document.xml").decode("utf-8")
    out = {}
    for m in re.finditer(r'<Object name="([^"]+)"[^>]*>(.*?)</Object>', d, re.S):
        tip = re.search(r'<Property name="Tip"[^>]*>\s*<Link value="([^"]*)"', m.group(2))
        if not tip:
            continue
        group = re.search(r'<Property name="Group"[^>]*>\s*<LinkList count="\d+">(.*?)</LinkList>', m.group(2), re.S)
        feats = re.findall(r'<Link value="([^"]+)"', group.group(1)) if group else []
        out[m.group(1)] = (tip.group(1), feats)
    return out


if __name__ == "__main__":
    path = sys.argv[1]
    bodies = bodies_of(path)
    n = keep_gui.show_tips(path, bodies)
    print(f"{len(bodies)} bodies, {n} view providers changed or added")
