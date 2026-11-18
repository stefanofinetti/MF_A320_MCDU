#!/usr/bin/env python3
"""Fenix A320 MCDU -> Raspberry Pi Pico SPI display bridge.

Subscribes to the Fenix GraphQL server (ws://localhost:8083/graphql/), turns each MCDU
screen into a 14 x 24 grid of [char code, attribute] cells and sends it to the Pico over
USB serial, only when it changes. Protocol: ../firmware/src/protocol.h.
Design notes: ../../docs/architecture.md.

  python mcdu_bridge.py                     follow the CAPT MCDU
  python mcdu_bridge.py --side 2            follow the F/O MCDU
  python mcdu_bridge.py --demo              demo pages, no sim needed
  python mcdu_bridge.py --demo --no-device --preview mcdu.png
                                            no Pico needed: draws the screen to a PNG
  python mcdu_bridge.py --demo --madctl 0xE8 --invert 0
                                            first power-on tuning, applied live
  python mcdu_bridge.py --test              show the firmware's test page
  python mcdu_bridge.py --white             whole active area white, to measure it

The panel is dark unless the aircraft is powered, and without the sim or the bridge
(requirement 3 in architecture.md).
"""
import argparse
import asyncio
import logging
import threading
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import serial
import serial.tools.list_ports

ROWS, COLS = 14, 24
CELLS = ROWS * COLS

# Attribute byte (protocol.h): bits 0..2 colour, bit 3 small, bit 4 inverse.
WHITE, CYAN, GREEN, AMBER, MAGENTA, YELLOW, RED, GREY = range(8)
ATTR_SMALL = 0x08
ATTR_INVERSE = 0x10

# Fenix inline format codes (lower case: MCDU text is upper case only).
FENIX_COLOURS = {"w": WHITE, "c": CYAN, "g": GREEN, "a": AMBER, "m": MAGENTA, "y": YELLOW}
# Fenix stand-in characters -> our symbol codes (font 0x80..0x86).
FENIX_SYMBOLS = {"#": 0x80, "¤": 0x81, "¥": 0x82, "¢": 0x83, "£": 0x84, "&": 0x85, "°": 0x86}

PICO_VID = 0x2E8A
# IPv4 on purpose: the Fenix listens on IPv4 only, and "localhost" tries ::1 first.
DEFAULT_URL = "ws://127.0.0.1:8083/graphql"

log = logging.getLogger("mcdu")

Grid = list  # CELLS tuples (code, attr)


# --------------------------------------------------------------------------- parsing

def blank_grid():
    return [(0x20, WHITE)] * CELLS


def parse_row(text):
    """One Fenix row -> COLS cells. Every row starts large and white."""
    cells, colour, small = [], WHITE, False
    for ch in text or "":
        if ch == "s":
            small = True
        elif ch == "l":
            small = False
        elif ch in FENIX_COLOURS:
            colour = FENIX_COLOURS[ch]
        else:
            if ch in FENIX_SYMBOLS:
                code = FENIX_SYMBOLS[ch]
            elif 0x20 <= ord(ch) <= 0x7E:
                code = ord(ch)
            else:
                log.debug("unknown character %r", ch)
                code = ord("?")
            cells.append((code, colour | (ATTR_SMALL if small else 0)))
    cells = cells[:COLS]
    cells += [(0x20, WHITE)] * (COLS - len(cells))
    return cells


def parse_display(xml_text):
    """The Fenix aircraft.mcduN.display value (XML, one child per row) -> grid."""
    root = ET.fromstring(xml_text)
    rows = [parse_row(child.text) for child in list(root)[:ROWS]]
    rows += [parse_row("")] * (ROWS - len(rows))
    return [cell for row in rows for cell in row]


def grid_payload(grid):
    out = bytearray()
    for code, attr in grid:
        out += bytes((code, attr))
    return bytes(out)


def frame(kind, payload=b""):
    head = bytes((ord(kind), len(payload) & 0xFF, len(payload) >> 8))
    checksum = 0
    for b in head + payload:
        checksum ^= b
    return b"\xA5\x5A" + head + payload + bytes((checksum,))


# --------------------------------------------------------------------------- device

class Device:
    """The Pico on USB serial. Reopens itself when unplugged; resends the state."""

    def __init__(self, port, config, backlight):
        self.port_arg = port
        self.config = config  # (madctl, invert) or None
        self.backlight = backlight
        self.ser = None
        self.last_frame = None  # last 'G', 'O' or 'T' frame, resent after a reconnect
        self.warned = False

    def find_port(self):
        if self.port_arg:
            return self.port_arg
        for p in serial.tools.list_ports.comports():
            if p.vid == PICO_VID:
                return p.device
        return None

    def ensure_open(self):
        if self.ser is not None:
            return True
        port = self.find_port()
        if port is None:
            if not self.warned:
                log.warning("Pico not found (USB VID 0x2E8A); waiting. Use --port COMx to choose.")
                self.warned = True
            return False
        try:
            self.ser = serial.Serial(port, 115200, timeout=0.2, write_timeout=1)
        except serial.SerialException as ex:
            log.warning("cannot open %s: %s", port, ex)
            return False
        self.warned = False
        log.info("Pico on %s", port)
        threading.Thread(target=self._reader, args=(self.ser,), daemon=True).start()
        if self.config:
            self._write(frame("C", bytes(self.config)))
        if self.backlight is not None:
            self._write(frame("L", bytes((self.backlight,))))
        if self.last_frame is not None:
            self._write(self.last_frame)
        self._write(frame("P"))
        return True

    def _reader(self, ser):
        while self.ser is ser:
            try:
                line = ser.readline()
            except (serial.SerialException, OSError, TypeError):
                break
            if line:
                log.info("Pico: %s", line.decode(errors="replace").strip())

    def _write(self, data):
        try:
            self.ser.write(data)
            return True
        except (serial.SerialException, OSError) as ex:
            log.warning("Pico lost: %s", ex)
            try:
                self.ser.close()
            except Exception:
                pass
            self.ser = None
            return False

    def _send_state(self, data):
        self.last_frame = data
        if self.ensure_open():
            self._write(data)

    def send_grid(self, grid):
        """Draw the grid and light the panel."""
        self._send_state(frame("G", grid_payload(grid)))

    def send_off(self):
        """Aircraft unpowered or no sim: panel dark."""
        self._send_state(frame("O"))

    def send_test(self):
        self._send_state(frame("T"))

    def ping(self):
        if self.ensure_open():
            self._write(frame("P"))


# --------------------------------------------------------------------------- preview

PALETTE = [(255, 255, 255), (0, 215, 255), (30, 255, 30), (255, 165, 0),
           (255, 70, 255), (255, 255, 0), (255, 40, 40), (150, 150, 150)]
CELL_W, CELL_H, FONT_FIRST, FONT_LAST = 20, 22, 0x20, 0x86
GLYPH_BYTES = CELL_W * CELL_H // 4
LSK_PAIR_PX = 46


def row_y(row):
    """Same row placement as the firmware's rowY(): label/data pairs 46 px apart."""
    if row == 0:
        return 0
    if row == ROWS - 1:
        return 320 - CELL_H
    k = (row - 1) // 2
    return CELL_H + k * LSK_PAIR_PX + (LSK_PAIR_PX - CELL_H if (row - 1) % 2 else 0)


class Preview:
    """Draws the grid as the panel would, with the firmware's own font tables."""

    def __init__(self, path):
        from PIL import Image
        self.Image = Image
        self.path = Path(path)
        data = (Path(__file__).parent / "font_data.bin").read_bytes()
        half = len(data) // 2
        self.fonts = (data[:half], data[half:])  # large, small

    def draw(self, grid):
        img = self.Image.new("RGB", (480, 320), (0, 0, 0))
        px = img.load()
        for i, (code, attr) in enumerate(grid):
            if not FONT_FIRST <= code <= FONT_LAST:
                code = ord("?")
            glyph = self.fonts[1 if attr & ATTR_SMALL else 0]
            base = (code - FONT_FIRST) * GLYPH_BYTES
            colour = PALETTE[attr & 0x07]
            inverse = bool(attr & ATTR_INVERSE)
            row, col = divmod(i, COLS)
            for p in range(CELL_W * CELL_H):
                level = (glyph[base + p // 4] >> (6 - 2 * (p % 4))) & 0x03
                k = (3 - level) if inverse else level
                px[col * CELL_W + p % CELL_W, row_y(row) + p // CELL_W] = \
                    tuple(c * k // 3 for c in colour)
        img.save(self.path)


# --------------------------------------------------------------------------- sources

DEMO_INIT = """<mcdu>
<line>          INIT         ¢</line>
<line>s CO RTE         FROM/TO</line>
<line>a##########    ####/####</line>
<line>sALTN/CO RTE</line>
<line>c----/---------</line>
<line>sFLT NBR</line>
<line>a########</line>
<line></line>
<line>              ALIGN IRS¢</line>
<line>sCOST INDEX</line>
<line>c---           wWIND/TEMP¢</line>
<line>sCRZ FL/TEMP        TROPO</line>
<line>c-----/---°         36090</line>
<line></line>
</mcdu>"""

DEMO_SYMBOLS = """<mcdu>
<line>       DEMO PAGE 2</line>
<line>s UTC</line>
<line>g {clock}</line>
<line>s COLOURS</line>
<line>wWHITE cCYAN gGREEN aAMBER</line>
<line>mMAGENTA yYELLOW</line>
<line>s SYMBOLS</line>
<line>a###  w¤¥  ¢£  &amp;OVFY 180°</line>
<line>s SMALL lLARGE sSMALL lLARGE</line>
<line></line>
<line></line>
<line>c&lt;RETURN</line>
<line>s0123456789ABCDEFGHIJKLMN</line>
<line>l0123456789ABCDEFGHIJKLMN</line>
</mcdu>"""


async def demo_source(publish):
    log.info("demo mode: two pages, 5 s each, clock every second")
    start = time.monotonic()
    while True:
        page = int((time.monotonic() - start) // 5) % 2
        if page == 0:
            publish(parse_display(DEMO_INIT))
        else:
            clock = time.strftime("%H:%M:%S", time.gmtime())
            publish(parse_display(DEMO_SYMBOLS.replace("{clock}", clock)))
        await asyncio.sleep(1)


SUBSCRIPTION = """
subscription OnDataRefChanged($names: [String!]!) {
  dataRefs(names: $names) { name value }
}
"""


def is_blank(grid):
    return all(code == 0x20 for code, _ in grid)


def truthy(value):
    """A Fenix dataref value as on/off: numbers non-zero, 'true', non-empty text."""
    text = str(value).strip().lower()
    try:
        return float(text) != 0
    except ValueError:
        return text not in ("", "false", "off", "none")


async def fenix_source(url, side, power_refs, publish):
    """Publishes the MCDU grid while the aircraft is powered, None (panel dark) otherwise.

    Powered = any of power_refs is non-zero; without power_refs, a blank MCDU screen
    counts as unpowered (architecture.md, requirement 3). The status of the link goes to
    the log only: without the sim the panel stays dark.
    """
    from gql import Client, gql
    from gql.transport.websockets import WebsocketsTransport

    name = f"aircraft.mcdu{side}.display"
    subscription = gql(SUBSCRIPTION)
    power = {ref: False for ref in power_refs}
    grid = None

    def update():
        powered = any(power.values()) if power_refs else (grid is not None and not is_blank(grid))
        publish(grid if powered and grid is not None else None)

    while True:
        try:
            transport = WebsocketsTransport(url=url)
            async with Client(transport=transport, fetch_schema_from_transport=False) as session:
                log.info("connected to the Fenix at %s, following %s", url, name)
                async for result in session.subscribe(
                        subscription, variable_values={"names": [name, *power_refs]}):
                    refs = result.get("dataRefs")
                    for ref in refs if isinstance(refs, list) else [refs]:
                        if not ref:
                            continue
                        if ref.get("name") == name and ref.get("value"):
                            try:
                                grid = parse_display(ref["value"])
                            except ET.ParseError as ex:
                                log.warning("bad MCDU XML: %s", ex)
                                continue
                        elif ref.get("name") in power:
                            power[ref["name"]] = truthy(ref.get("value"))
                            log.info("power %s = %s", ref["name"], ref.get("value"))
                        update()
        except asyncio.CancelledError:
            raise
        except Exception as ex:
            log.warning("Fenix not reachable (%s); panel dark, retrying in 3 s", ex)
            grid = None
            publish(None)
        await asyncio.sleep(3)


async def white_source(publish):
    """Every cell inverse white: the active area lit edge to edge, for measuring it."""
    publish([(0x20, WHITE | ATTR_INVERSE)] * CELLS)
    await idle_source()


async def idle_source():
    while True:
        await asyncio.sleep(3600)


# --------------------------------------------------------------------------- main

def parse_int(text):
    return int(text, 0)


async def run(args):
    config = None
    if args.madctl is not None or args.invert is not None:
        config = (args.madctl if args.madctl is not None else 0x28,
                  args.invert if args.invert is not None else 0)
    device = None if args.no_device else Device(args.port, config, args.backlight)
    preview = Preview(args.preview) if args.preview else None
    last = {"grid": "unset"}

    def publish(grid):
        """grid: the screen to show, or None for a dark panel."""
        if grid == last["grid"]:
            return
        last["grid"] = grid
        if device:
            device.send_grid(grid) if grid is not None else device.send_off()
        if preview:
            preview.draw(grid if grid is not None else blank_grid())

    async def keepalive():
        while True:
            if device:
                device.ping()
            await asyncio.sleep(5)

    if args.test:
        log.info("test page on the panel; Ctrl+C to stop (the panel goes dark 15 s later)")
        if device:
            device.send_test()
        source = idle_source()
    elif args.white:
        log.info("whole active area white (measuring); Ctrl+C to stop")
        source = white_source(publish)
    elif args.demo:
        source = demo_source(publish)
    else:
        source = fenix_source(args.url, args.side, args.power_ref or [], publish)
    await asyncio.gather(source, keepalive())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--side", type=int, choices=(1, 2), default=1, help="1 = CAPT, 2 = F/O MCDU")
    ap.add_argument("--url", default=DEFAULT_URL, help="Fenix GraphQL WebSocket")
    ap.add_argument("--port", help="serial port of the Pico (default: found by USB VID)")
    ap.add_argument("--demo", action="store_true", help="demo pages instead of the Fenix")
    ap.add_argument("--test", action="store_true", help="show the firmware's test page")
    ap.add_argument("--white", action="store_true", help="light the whole active area white (to measure it)")
    ap.add_argument("--power-ref", nargs="+", metavar="DATAREF",
                    help="Fenix datarefs meaning 'aircraft powered' (any non-zero = on); "
                         "default: a blank MCDU screen means off")
    ap.add_argument("--no-device", action="store_true", help="do not look for the Pico")
    ap.add_argument("--preview", metavar="PNG", help="also draw the screen to this PNG file")
    ap.add_argument("--madctl", type=parse_int, help="panel MADCTL, e.g. 0x28 (live test)")
    ap.add_argument("--invert", type=int, choices=(0, 1), help="panel inversion (live test)")
    ap.add_argument("--backlight", type=int, help="backlight 0..255")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()

    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    for noisy in ("gql", "websockets"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    try:
        asyncio.run(run(args))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
