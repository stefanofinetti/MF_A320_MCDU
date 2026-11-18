"""Height map views of a binary STL: top (looking down -Z), plus bbox and Z levels."""
import struct
import sys

import numpy as np
from PIL import Image

args = [a for a in sys.argv[1:] if not a.startswith("--")]
path, out, axis = args[0], args[1], (args[2] if len(args) > 2 else "z")
overlay = sys.argv[sys.argv.index("--overlay") + 1] if "--overlay" in sys.argv else None
if overlay in args:
    args.remove(overlay)


def load(path):
    data = open(path, "rb").read()
    n = struct.unpack("<I", data[80:84])[0]
    return n, np.frombuffer(data[84:84 + n * 50], dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))["v"].astype(float)


data = open(path, "rb").read()
n = struct.unpack("<I", data[80:84])[0]
tri = np.frombuffer(data[84:84 + n * 50], dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))["v"].astype(float)
lo, hi = tri.reshape(-1, 3).min(0), tri.reshape(-1, 3).max(0)
print("triangles", n, "bbox min", lo.round(2), "max", hi.round(2), "size", (hi - lo).round(2))
# view axis: project along `axis`, keep the max coordinate (closest to the viewer)
ax = "xyz".index(axis[-1])
sign = -1 if axis.startswith("-") else 1
u, v = [i for i in range(3) if i != ax]
S = 5.0  # px per mm
W, H = int((hi[u] - lo[u]) * S) + 2, int((hi[v] - lo[v]) * S) + 2
zbuf = np.full((H, W), -np.inf)
for t in tri:
    pu = (t[:, u] - lo[u]) * S
    pv = (hi[v] - t[:, v]) * S
    pz = sign * t[:, ax]
    x0, x1 = int(max(pu.min(), 0)), int(min(pu.max() + 1, W - 1))
    y0, y1 = int(max(pv.min(), 0)), int(min(pv.max() + 1, H - 1))
    if x1 < x0 or y1 < y0:
        continue
    xs, ys = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
    d = (pv[1] - pv[2]) * (pu[0] - pu[2]) + (pu[2] - pu[1]) * (pv[0] - pv[2])
    if abs(d) < 1e-12:
        continue
    a = ((pv[1] - pv[2]) * (xs - pu[2]) + (pu[2] - pu[1]) * (ys - pv[2])) / d
    b = ((pv[2] - pv[0]) * (xs - pu[2]) + (pu[0] - pu[2]) * (ys - pv[2])) / d
    c = 1 - a - b
    m = (a >= -1e-6) & (b >= -1e-6) & (c >= -1e-6)
    z = a * pz[0] + b * pz[1] + c * pz[2]
    sub = zbuf[y0:y1 + 1, x0:x1 + 1]
    np.maximum(sub, np.where(m, z, -np.inf), out=sub)
valid = np.isfinite(zbuf)
zmin, zmax = zbuf[valid].min(), zbuf[valid].max()
levels = np.unique(np.round(zbuf[valid], 1), return_counts=True)
top = sorted(zip(levels[1], levels[0]), reverse=True)[:12]
print("most common heights (px count, height):", [(int(c), float(h)) for c, h in top])
img = np.zeros((H, W, 3), np.uint8)
g = np.zeros_like(zbuf)
g[valid] = 40 + 215 * (zbuf[valid] - zmin) / max(zmax - zmin, 1e-6)
img[..., 0] = img[..., 1] = img[..., 2] = g.astype(np.uint8)
img[~valid] = (30, 60, 120)
# simple hillshade for edges
gy, gx = np.gradient(np.where(valid, zbuf, zmin))
shade = np.clip(1 - 0.15 * (gx + gy), 0.3, 1.2)
img = (img * shade[..., None]).clip(0, 255).astype(np.uint8)
img[~valid] = (30, 60, 120)
if overlay:
    # paint the overlay (white legends) where its surface is the top one
    _, otri = load(overlay)
    obuf = np.full((H, W), -np.inf)
    for t3 in otri:
        pu = (t3[:, u] - lo[u]) * S
        pv = (hi[v] - t3[:, v]) * S
        pz = sign * t3[:, ax]
        x0, x1 = int(max(pu.min(), 0)), int(min(pu.max() + 1, W - 1))
        y0, y1 = int(max(pv.min(), 0)), int(min(pv.max() + 1, H - 1))
        if x1 < x0 or y1 < y0:
            continue
        xs, ys = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        d = (pv[1] - pv[2]) * (pu[0] - pu[2]) + (pu[2] - pu[1]) * (pv[0] - pv[2])
        if abs(d) < 1e-12:
            continue
        a = ((pv[1] - pv[2]) * (xs - pu[2]) + (pu[2] - pu[1]) * (ys - pv[2])) / d
        b = ((pv[2] - pv[0]) * (xs - pu[2]) + (pu[0] - pu[2]) * (ys - pv[2])) / d
        m = (a >= -1e-6) & (b >= -1e-6) & (1 - a - b >= -1e-6)
        z = a * pz[0] + b * pz[1] + (1 - a - b) * pz[2]
        sub = obuf[y0:y1 + 1, x0:x1 + 1]
        np.maximum(sub, np.where(m, z, -np.inf), out=sub)
    on = np.isfinite(obuf) & (obuf >= zbuf - 0.02)
    img[~on & valid] = (img[~on & valid] * 0.35).astype(np.uint8)   # black keys and panel darker
    img[on] = (250, 250, 250)
Image.fromarray(img).save(out)
print("saved", out, W, H, "height range", round(zmin, 2), round(zmax, 2))
