"""Make an .FCStd show what it should, without FreeCAD: every PartDesign Body, App::Link
and App::Part visible (the Masters group and the parts in it hidden), each body's Tip
visible and its sketches and other features hidden. Reads Document.xml, edits
GuiDocument.xml. Close the file in FreeCAD first.

  python Hardware/tools/freecad/fix_tips.py "3D Files/MCDU.FCStd"
"""
import os
import re
import shutil
import sys
import tempfile
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import keep_gui  # noqa: E402


def objects_of(path):
    """name -> (type, xml of the object's properties)."""
    with zipfile.ZipFile(path) as z:
        d = z.read("Document.xml").decode("utf-8")
    types = dict((n, t) for t, n in re.findall(r'<Object type="([^"]+)" name="([^"]+)"', d))
    props = {m.group(1): m.group(2) for m in re.finditer(r'<Object name="([^"]+)"[^>]*>(.*?)</Object>', d, re.S)}
    return {n: (types.get(n, ""), props.get(n, "")) for n in types}


def links_in(prop_xml, prop):
    m = re.search(r'<Property name="%s"[^>]*>\s*<LinkList count="\d+">(.*?)</LinkList>' % prop, prop_xml, re.S)
    return re.findall(r'<Link value="([^"]+)"', m.group(1)) if m else []


def bodies_of(objs):
    out = {}
    for n, (t, x) in objs.items():
        if t == "PartDesign::Body":
            tip = re.search(r'<Property name="Tip"[^>]*>\s*<Link value="([^"]*)"', x)
            if tip and tip.group(1):
                out[n] = (tip.group(1), links_in(x, "Group"))
    return out


def containers_visibility(objs):
    """Bodies, links and parts shown; the Masters group and the parts in it hidden."""
    hidden = set()
    if "Masters" in objs:
        hidden = {"Masters", *links_in(objs["Masters"][1], "Group")}
    want = {}
    for n, (t, _) in objs.items():
        if t in ("PartDesign::Body", "App::Link", "App::Part", "App::DocumentObjectGroup"):
            want[n] = n not in hidden
    return want


def set_visibility(path, want):
    with zipfile.ZipFile(path) as z:
        xml = z.read("GuiDocument.xml").decode("utf-8")
    vis = re.compile(r'(<Property name="Visibility" type="App::PropertyBool"[^>]*>\s*<Bool value=")(true|false)')
    n = 0
    for name, on in want.items():
        m = re.search(r'<ViewProvider name="%s"[^>]*>.*?</ViewProvider>' % re.escape(name), xml, re.S)
        if not m:
            continue
        vp = m.group(0)
        new = vis.sub(lambda q: q.group(1) + ("true" if on else "false"), vp, count=1)
        if new != vp:
            xml = xml.replace(vp, new, 1)
            n += 1
    fd, tmp = tempfile.mkstemp(suffix=".FCStd", dir=os.path.dirname(os.path.abspath(path)))
    os.close(fd)
    with zipfile.ZipFile(path) as src, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as dst:
        for item in src.infolist():
            data = xml.encode("utf-8") if item.filename == "GuiDocument.xml" else src.read(item.filename)
            dst.writestr(item, data)
    shutil.move(tmp, path)
    return n


def fix(path):
    objs = objects_of(path)
    bodies = bodies_of(objs)
    a = keep_gui.show_tips(path, bodies)
    b = set_visibility(path, containers_visibility(objs))
    return len(bodies), a, b


if __name__ == "__main__":
    nb, a, b = fix(sys.argv[1])
    print(f"{nb} bodies: {a} tip / feature view providers and {b} body / link / part ones changed")
