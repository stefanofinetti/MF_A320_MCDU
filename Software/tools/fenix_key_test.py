#!/usr/bin/env python3
"""Can the bridge press an MCDU key through the Fenix GraphQL server? (test, 2026-12-14)

Run it with the sim up, the Fenix powered and the CAPT MCDU on any page but MCDU MENU
(INIT, say). It:

1. subscribes to the CAPT MCDU screen and to the key / brightness names below, and
   prints every change, as the bridge would see it;
2. finds the GraphQL write that the Fenix accepts: the server refuses introspection,
   so the exact mutation is unknown; it tries a short list of forms on
   system.switches.S_CDU1_KEY_MENU, prints each answer verbatim and keeps the first
   one that comes back without errors;
3. presses MENU with it: 1, 150 ms, 0, like a finger. Success = the switch goes 1 then
   0 in the subscription and the screen changes to the MCDU MENU page;
4. release test: writes 1 alone and watches 3 s whether the Fenix puts it back to 0
   itself, then writes 0;
5. brightness: presses BRIGHTNESS_DOWN three times, then BRIGHTNESS_UP three times, and
   prints which brightness name moves (none moved with the sim's own BRT/DIM keys on
   2026-11-18).

The only things it writes: the MENU key and the MCDU brightness, CAPT side. Nothing
else in the sim, nothing in MobiFlight. Every line also goes to
tools/fenix_key_test.log; the summary at the end is what to paste back.

Usage (from Software/bridge, with its venv):
  .venv\\Scripts\\python ..\\tools\\fenix_key_test.py
  .venv\\Scripts\\python ..\\tools\\fenix_key_test.py --no-brightness
"""
import argparse
import asyncio
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

HTTP_URL = "http://127.0.0.1:8083/graphql"   # IPv4 only: "localhost" tries ::1 first
WS_URL = "ws://127.0.0.1:8083/graphql"
HERE = Path(__file__).resolve().parent
LOG = HERE / "fenix_key_test.log"

SCREEN = "aircraft.mcdu1.display"
KEY = "system.switches.S_CDU1_KEY_MENU"
BRT_UP = "system.switches.S_CDU1_BRIGHTNESS_UP"
BRT_DOWN = "system.switches.S_CDU1_BRIGHTNESS_DOWN"
# where the MCDU brightness might show; names that do not exist simply never answer
BRIGHTNESS = ["system.analog.A_CDU1_BRIGHTNESS", "system.analog.N_CDU1_BRIGHTNESS",
              "system.indicators.N_CDU1_BRIGHTNESS", "system.gauges.N_CDU1_BRIGHTNESS",
              "system.analog.N_CDU1_DISPLAY_BRIGHTNESS", "aircraft.mcdu1.brightness"]

# Candidate writes, most likely first (writeInt is named by FlightPadFMC and
# msfs-blind-assist; the wrapping is a guess). $n = name, $v = value.
MUTATIONS = [
    ("dataRef.writeInt", "mutation ($n: String!, $v: Int!) { dataRef { writeInt(name: $n, value: $v) } }", int),
    ("dataRef.writeInt {name value}",
     "mutation ($n: String!, $v: Int!) { dataRef { writeInt(name: $n, value: $v) { name value } } }", int),
    ("writeInt", "mutation ($n: String!, $v: Int!) { writeInt(name: $n, value: $v) }", int),
    ("dataRef.writeFloat", "mutation ($n: String!, $v: Float!) { dataRef { writeFloat(name: $n, value: $v) } }", float),
    ("dataRef.writeBool", "mutation ($n: String!, $v: Boolean!) { dataRef { writeBool(name: $n, value: $v) } }", bool),
    ("dataRef.write", "mutation ($n: String!, $v: String!) { dataRef { write(name: $n, value: $v) } }", str),
]

T0 = time.monotonic()


def log(text):
    line = f"{time.monotonic() - T0:7.2f}  {text}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def post(query, variables):
    body = json.dumps({"query": query, "variables": variables}).encode()
    req = urllib.request.Request(HTTP_URL, body, {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as ex:
        try:
            return json.loads(ex.read() or b"{}") | {"http": ex.code}
        except ValueError:
            return {"http": ex.code, "errors": [{"message": "HTTP %d, no JSON" % ex.code}]}


def title_of(xml):
    """First non-blank row of the screen XML, enough to tell one page from another."""
    import xml.etree.ElementTree as ET
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        return "(unreadable XML)"
    for child in root:
        text = (child.text or "").strip()
        if text:
            return text
    return "(blank screen)"


class Watch:
    def __init__(self):
        self.values = {}
        self.history = []          # (time, name, value)
        self.error = None

    async def run(self, names):
        try:
            await self._run(names)
        except asyncio.CancelledError:
            raise
        except Exception as ex:                # no sim, Fenix not loaded, link dropped
            self.error = ex

    async def _run(self, names):
        from gql import Client, gql
        from gql.transport.websockets import WebsocketsTransport

        sub = gql("subscription ($names: [String!]!) { dataRefs(names: $names) { name value } }")
        async with Client(transport=WebsocketsTransport(url=WS_URL), fetch_schema_from_transport=False) as s:
            async for result in s.subscribe(sub, variable_values={"names": names}):
                refs = result.get("dataRefs")
                for ref in refs if isinstance(refs, list) else [refs]:
                    if not ref:
                        continue
                    name, value = ref.get("name"), ref.get("value")
                    self.values[name] = value
                    self.history.append((time.monotonic(), name, value))
                    shown = "screen: " + title_of(value) if name == SCREEN else f"{name} = {value}"
                    log("  seen  " + shown)

    def changes(self, name, since):
        return [v for t, n, v in self.history if n == name and t >= since]


async def write(form, name, value):
    label, query, cast = form
    res = await asyncio.to_thread(post, query, {"n": name, "v": cast(value)})
    return res


async def find_mutation():
    """Try each form with value 0 on the key (0 = released: harmless if it works)."""
    for form in MUTATIONS:
        res = await write(form, KEY, 0)
        errors = res.get("errors")
        log(f"try {form[0]}: {json.dumps(res)[:400]}")
        if not errors and res.get("data") is not None:
            return form
    return None


async def press(form, name, hold=0.15):
    await write(form, name, 1)
    await asyncio.sleep(hold)
    await write(form, name, 0)


async def test(args):
    LOG.write_text("", encoding="utf-8")
    w = Watch()
    names = [SCREEN, KEY, BRT_UP, BRT_DOWN] + BRIGHTNESS
    task = asyncio.create_task(w.run(names))
    await asyncio.sleep(3)                     # first values arrive on subscribe
    summary = []
    if SCREEN not in w.values:
        why = f" ({type(w.error).__name__}: {w.error})" if w.error else ""
        raise SystemExit("The Fenix GraphQL server sent no screen" + why +
                         ". Start the sim, load the Fenix, retry.")
    before = title_of(w.values[SCREEN])
    summary.append(f"page before: {before}")
    present = [n for n in names if n in w.values]
    summary.append("names that answer: " + ", ".join(n.split(".")[-1] for n in present))

    log("1) looking for the write the Fenix accepts")
    form = await find_mutation()
    if not form:
        summary.append("RESULT: no write form accepted (see the 'try' lines in the log)")
        return summary
    summary.append(f"write accepted: {form[0]}")

    log("2) pressing MENU: 1, 150 ms, 0")
    t = time.monotonic()
    await press(form, KEY)
    await asyncio.sleep(2.0)
    key_seen = w.changes(KEY, t)
    after = title_of(w.values[SCREEN])
    summary.append(f"MENU switch seen: {key_seen or 'no change'}")
    summary.append(f"page after: {after}")
    worked = after != before
    summary.append("RESULT: the key press WORKS" if worked else
                   "RESULT: write accepted but the page did not change")

    log("3) release test: 1 alone, 3 s")
    t = time.monotonic()
    await write(form, KEY, 1)
    await asyncio.sleep(3.0)
    seen = w.changes(KEY, t)
    summary.append(f"release test (1 alone, 3 s): {seen or 'no change'}")
    await write(form, KEY, 0)
    await asyncio.sleep(0.5)

    if not args.no_brightness:
        log("4) brightness: DOWN x3, then UP x3")
        t = time.monotonic()
        for name in [BRT_DOWN] * 3 + [BRT_UP] * 3:
            await press(form, name)
            await asyncio.sleep(0.6)
        await asyncio.sleep(1.0)
        moved = {n.split(".")[-1]: w.changes(n, t) for n in BRIGHTNESS if w.changes(n, t)}
        summary.append(f"brightness names that moved: {moved or 'none'}")

    task.cancel()
    return summary


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-brightness", action="store_true", help="skip the BRIGHTNESS_UP / DOWN part")
    args = ap.parse_args()
    try:
        summary = asyncio.run(test(args))
    except (OSError, ConnectionError) as ex:
        raise SystemExit(f"Fenix GraphQL not reachable ({ex}). Start the sim, load the Fenix, retry.")
    text = "\n".join(["", "==== SUMMARY (paste this back) ===="] + summary + ["===================================", ""])
    print(text)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(text)


if __name__ == "__main__":
    main()
