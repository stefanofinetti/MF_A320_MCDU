#!/usr/bin/env python3
"""Rasterise a monospaced TTF into the MCDU glyph tables used by the RP2040 firmware.

Every glyph fills one 20 x 22 px character cell (24 columns x 14 rows on a 480 x 320
landscape panel) at 2 bits per pixel (4 anti-aliasing levels), in two sizes:
large (normal MCDU text) and small (the Fenix 's' format code).

Output:
  firmware/src/font_data.h   glyph tables for the firmware
  bridge/font_data.bin       the same tables, used by the bridge's PC preview
  tools/font_preview.png     every glyph, large row above small row, for a visual check

Usage:
  python tools/make_font.py [--font PATH] [--large-cap PX] [--small-cap PX]
Default font: B612 Mono (the open-source cockpit font Airbus commissioned), falling back
to Consolas when it is not installed.
"""
import argparse
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

CELL_W, CELL_H = 20, 22
LEVELS = 4  # 2 bpp

# Character codes shared with bridge/mcdu_bridge.py and firmware/src/protocol.h.
# 0x20..0x7E are plain ASCII; 0x80.. are the MCDU symbols.
SPECIALS = {
    0x80: "\u2610",  # ballot box (amber boxes of mandatory fields)
    0x81: "\u2191",  # up arrow
    0x82: "\u2193",  # down arrow
    0x83: "\u2192",  # right arrow
    0x84: "\u2190",  # left arrow
    0x85: "\u0394",  # delta (overfly)
    0x86: "\u00b0",  # degree
}
FIRST_CODE, LAST_CODE = 0x20, 0x86

ROOT = Path(__file__).resolve().parent.parent
FONT_CANDIDATES = [
    Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/Windows/Fonts/B612Mono-Regular.ttf",
    Path("C:/Windows/Fonts/B612Mono-Regular.ttf"),
    Path("C:/Windows/Fonts/consola.ttf"),
]


def code_to_char(code):
    if code in SPECIALS:
        return SPECIALS[code]
    if 0x20 <= code <= 0x7E:
        return chr(code)
    return None


def has_glyph(font, ch):
    """True when the font draws ch differently from its missing-glyph box."""
    if ch == " ":
        return True
    missing = font.getmask("\ue000")
    mask = font.getmask(ch)
    if mask.getbbox() is None:
        return False
    return mask.size != missing.size or bytes(mask) != bytes(missing)


def fit_size(font_path, cap_px):
    """Largest size whose 'M' is at most cap_px tall and whose advance fits the cell."""
    size = 4
    while True:
        f = ImageFont.truetype(str(font_path), size + 1)
        _, t, _, b = f.getbbox("M")
        if b - t > cap_px or f.getlength("M") > CELL_W:
            return ImageFont.truetype(str(font_path), size)
        size += 1


def draw_fallback(draw, ch, x0, y0, w, h):
    """Simple vector shapes for symbols the font does not have."""
    cx, cy = x0 + w / 2, y0 + h / 2
    a = min(w, h) * 0.4
    if ch == "\u2610":
        draw.rectangle([x0, y0, x0 + w - 1, y0 + h - 1], outline=255, width=2)
    elif ch in "\u2191\u2193":
        up = ch == "\u2191"
        tip, tail = (y0, y0 + h) if up else (y0 + h, y0)
        draw.line([cx, tip, cx, tail], fill=255, width=2)
        d = a if up else -a
        draw.polygon([(cx, tip), (cx - a, tip + d), (cx + a, tip + d)], fill=255)
    elif ch in "\u2192\u2190":
        right = ch == "\u2192"
        tip, tail = (x0 + w, x0) if right else (x0, x0 + w)
        draw.line([tail, cy, tip, cy], fill=255, width=2)
        d = -a if right else a
        draw.polygon([(tip, cy), (tip + d, cy - a), (tip + d, cy + a)], fill=255)
    elif ch == "\u0394":
        draw.polygon([(cx, y0), (x0, y0 + h), (x0 + w, y0 + h)], outline=255, width=2)
    elif ch == "\u00b0":
        draw.ellipse([cx - a / 2, y0, cx + a / 2, y0 + a], outline=255, width=2)


def render(font, cap_px, ch):
    """CELL_W x CELL_H 'L' image of ch; every size shares the same baseline."""
    img = Image.new("L", (CELL_W, CELL_H), 0)
    draw = ImageDraw.Draw(img)
    big_cap = cap_px if cap_px > 0 else 1
    baseline = BASELINE
    # The font's ballot box is much smaller than the MCDU's cap-height boxes: always draw it.
    if ch != "☐" and has_glyph(font, ch):
        ascent = font.getmetrics()[0]
        x = (CELL_W - font.getlength(ch)) / 2
        draw.text((x, baseline - ascent), ch, font=font, fill=255)
    else:
        w = big_cap * 0.8
        draw_fallback(draw, ch, (CELL_W - w) / 2, baseline - big_cap, w, big_cap)
    return img


def pack(img):
    """2 bpp, row-major, 4 pixels per byte, first pixel in the high bits."""
    px = [min(LEVELS - 1, (v * LEVELS) // 256) for v in img.tobytes()]
    out = bytearray()
    for i in range(0, len(px), 4):
        b = 0
        for p in px[i:i + 4]:
            b = (b << 2) | p
        out.append(b)
    return out


BASELINE = 0  # set in main() from the large cap height


def main():
    global BASELINE
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--font", type=Path, help="TTF/OTF file (monospaced)")
    ap.add_argument("--large-cap", type=int, default=16, help="cap height of large glyphs, px")
    ap.add_argument("--small-cap", type=int, default=12, help="cap height of small glyphs, px")
    args = ap.parse_args()

    font_path = args.font or next((p for p in FONT_CANDIDATES if p.is_file()), None)
    if font_path is None or not font_path.is_file():
        raise SystemExit("No font found: pass --font PATH")

    # Large caps centred in the cell; small glyphs sit on the same baseline.
    BASELINE = (CELL_H + args.large_cap) // 2
    sizes = {"large": args.large_cap, "small": args.small_cap}
    fonts = {k: fit_size(font_path, cap) for k, cap in sizes.items()}

    codes = list(range(FIRST_CODE, LAST_CODE + 1))
    tables, previews = {}, {}
    for kind, font in fonts.items():
        data, imgs = bytearray(), []
        for code in codes:
            ch = code_to_char(code)
            img = render(font, sizes[kind], ch) if ch else Image.new("L", (CELL_W, CELL_H), 0)
            imgs.append(img)
            data += pack(img)
        tables[kind], previews[kind] = data, imgs

    glyph_bytes = CELL_W * CELL_H // 4
    lines = [
        "// Generated by tools/make_font.py - do not edit.",
        f"// Font: {font_path.name}, large cap {sizes['large']} px, small cap {sizes['small']} px",
        "#pragma once",
        "#include <stdint.h>",
        "",
        f"#define FONT_CELL_W {CELL_W}",
        f"#define FONT_CELL_H {CELL_H}",
        f"#define FONT_FIRST 0x{FIRST_CODE:02X}",
        f"#define FONT_LAST 0x{LAST_CODE:02X}",
        f"#define FONT_GLYPH_BYTES {glyph_bytes}",
        "",
    ]
    for kind in ("large", "small"):
        data = tables[kind]
        lines.append(f"static const uint8_t font_{kind}[{len(data)}] = {{")
        for i in range(0, len(data), glyph_bytes):
            code = codes[i // glyph_bytes]
            chunk = ",".join(f"0x{b:02X}" for b in data[i:i + glyph_bytes])
            lines.append(f"  {chunk}, // 0x{code:02X}")
        lines.append("};")
        lines.append("")
    out_h = ROOT / "firmware/src/font_data.h"
    out_h.write_text("\n".join(lines), encoding="ascii")
    (ROOT / "bridge/font_data.bin").write_bytes(bytes(tables["large"] + tables["small"]))

    per_row, scale = 26, 2
    rows = (len(codes) + per_row - 1) // per_row
    sheet = Image.new("L", (per_row * CELL_W, rows * CELL_H * 2), 40)
    for k, kind in enumerate(("large", "small")):
        for i, img in enumerate(previews[kind]):
            r, c = divmod(i, per_row)
            sheet.paste(img, (c * CELL_W, (r * 2 + k) * CELL_H))
    sheet = sheet.resize((sheet.width * scale, sheet.height * scale), Image.NEAREST)
    sheet.save(ROOT / "tools/font_preview.png")

    missing = [hex(c) for c in SPECIALS
               if c == 0x80 or not has_glyph(fonts["large"], SPECIALS[c])]
    print(f"{font_path.name}: large {fonts['large'].size} px, small {fonts['small'].size} px, "
          f"{len(codes)} glyphs x 2 sizes, {len(tables['large']) * 2} bytes")
    print(f"symbols drawn as fallback shapes: {missing or 'none'}")


if __name__ == "__main__":
    main()
