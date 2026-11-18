#!/usr/bin/env python3
"""Look inside the Fenix A320 GraphQL server (run it with the sim up and the Fenix loaded).

1. Introspects the schema and writes it to tools/fenix_schema.json, with a readable
   summary of every query, mutation and subscription (and their arguments) printed
   and saved to tools/fenix_schema.txt.
2. Reads a list of candidate datarefs (MCDU, brightness, electrical power, pedestal
   lighting) and prints the ones that answer, with their values.
3. With --watch, subscribes to the candidates that answered and prints every change:
   press BRT/DIM, switch the batteries or turn the pedestal light knob in the sim and
   see which name moves.

Usage (from Software/bridge, with its venv):
  .venv\\Scripts\\python ..\\tools\\fenix_probe.py
  .venv\\Scripts\\python ..\\tools\\fenix_probe.py --watch
  .venv\\Scripts\\python ..\\tools\\fenix_probe.py --names system.switches.S_OH_ELEC_BAT1 ...
"""
import argparse
import asyncio
import json
import urllib.error
import urllib.request
from pathlib import Path

# The Fenix server listens on IPv4 only: "localhost" first tries ::1 and waits.
HTTP_URL = "http://127.0.0.1:8083/graphql"
WS_URL = "ws://127.0.0.1:8083/graphql"
HERE = Path(__file__).resolve().parent

INTROSPECTION = """
query {
  __schema {
    queryType { name } mutationType { name } subscriptionType { name }
    types {
      kind name
      fields { name args { name type { kind name ofType { kind name ofType { kind name ofType { kind name } } } } }
               type { kind name ofType { kind name ofType { kind name } } } }
      inputFields { name type { kind name ofType { kind name } } }
      enumValues { name }
    }
  }
}
"""

# Guesses, from the naming seen so far: aircraft.mcduN.display (GraphQL) and
# system.switches.S_CDU1_KEY_* (key writes); the S_/I_/N_/A_ prefixes are the Fenix LVars.
CANDIDATES = [
    "aircraft.mcdu1.display",
    "aircraft.mcdu1.brightness", "aircraft.mcdu1.power", "aircraft.mcdu1.powered",
    "system.switches.S_CDU1_KEY_BRT", "system.switches.S_CDU1_KEY_DIM",
    "system.switches.S_CDU1_KEY_LSK1L", "system.switches.S_CDU1_KEY_A",
    "system.switches.S_CDU1_BRIGHTNESS", "system.switches.S_CDU1_DIM_BRT",
    "system.indicators.I_CDU1_FAIL", "system.indicators.I_CDU1_FM", "system.indicators.I_CDU1_MCDU_MENU",
    "system.switches.S_OH_ELEC_BAT1", "system.switches.S_OH_ELEC_BAT2",
    "system.switches.S_OH_ELEC_EXT_PWR", "system.indicators.I_OH_ELEC_EXT_PWR_L",
    "system.switches.S_PED_LIGHTING_PEDESTAL", "system.analog.N_PED_LIGHTING_PEDESTAL",
    "system.switches.A_PED_LIGHTING_PEDESTAL", "system.analog.A_PED_LIGHTING_PEDESTAL",
    "system.indicators.N_PED_LIGHTING_PEDESTAL", "system.gauges.N_PED_LIGHTING_PEDESTAL",
    "system.switches.S_PED_RMP1_POWER",
    "aircraft.electrical.acEssBus", "aircraft.electrical.dcEssBus", "aircraft.electrical.batteries",
]


def post(query, variables=None):
    body = json.dumps({"query": query, "variables": variables or {}}).encode()
    req = urllib.request.Request(HTTP_URL, body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read())


def type_name(t):
    if t is None:
        return "?"
    if t["kind"] == "NON_NULL":
        return type_name(t["ofType"]) + "!"
    if t["kind"] == "LIST":
        return "[" + type_name(t["ofType"]) + "]"
    return t["name"]


def summarise(schema):
    lines = []
    types = {t["name"]: t for t in schema["types"]}
    for role in ("queryType", "mutationType", "subscriptionType"):
        root = schema.get(role)
        if not root:
            lines.append(f"{role}: none")
            continue
        lines.append(f"{role}: {root['name']}")
        for f in types[root["name"]]["fields"] or []:
            args = ", ".join(f"{a['name']}: {type_name(a['type'])}" for a in f["args"])
            lines.append(f"  {f['name']}({args}) -> {type_name(f['type'])}")
    lines.append("")
    lines.append("Object types:")
    for t in schema["types"]:
        if t["name"].startswith("__") or t["kind"] not in ("OBJECT", "INPUT_OBJECT", "ENUM"):
            continue
        if t["name"] in [schema[r]["name"] for r in ("queryType", "mutationType", "subscriptionType") if schema.get(r)]:
            continue
        if t["kind"] == "ENUM":
            lines.append(f"  enum {t['name']}: {', '.join(v['name'] for v in t['enumValues'] or [])}")
        else:
            fields = t["fields"] or t["inputFields"] or []
            lines.append(f"  {t['kind'].lower()} {t['name']} {{ " +
                         ", ".join(f"{f['name']}: {type_name(f['type'])}" for f in fields) + " }")
    return "\n".join(lines)


def read_names(names):
    """Try the usual shape of a dataRefs query; report which names answer."""
    for query in ("query ($names: [String!]!) { dataRefs(names: $names) { name value } }",
                  "query ($names: [String!]!) { dataRef(names: $names) { name value } }"):
        try:
            res = post(query, {"names": names})
        except urllib.error.HTTPError as ex:
            res = json.loads(ex.read() or b"{}")
        if res.get("data"):
            refs = res["data"].get("dataRefs") or res["data"].get("dataRef") or []
            return refs if isinstance(refs, list) else [refs], res.get("errors")
        last = res.get("errors")
    return [], last


async def snapshot(names, seconds=4):
    """Current values: the dataRefs subscription sends each name once on subscribe."""
    from gql import Client, gql
    from gql.transport.websockets import WebsocketsTransport

    sub = gql("subscription ($names: [String!]!) { dataRefs(names: $names) { name value } }")
    got = {}
    async with Client(transport=WebsocketsTransport(url=WS_URL), fetch_schema_from_transport=False) as s:
        async def run():
            async for result in s.subscribe(sub, variable_values={"names": names}):
                refs = result.get("dataRefs")
                for ref in refs if isinstance(refs, list) else [refs]:
                    if ref:
                        got[ref.get("name")] = ref
        try:
            await asyncio.wait_for(run(), seconds)
        except asyncio.TimeoutError:
            pass
    return [got[n] for n in names if n in got]


async def watch(names):
    from gql import Client, gql
    from gql.transport.websockets import WebsocketsTransport

    sub = gql("subscription ($names: [String!]!) { dataRefs(names: $names) { name value } }")
    async with Client(transport=WebsocketsTransport(url=WS_URL), fetch_schema_from_transport=False) as s:
        print(f"watching {len(names)} names; change things in the sim, Ctrl+C to stop")
        async for result in s.subscribe(sub, variable_values={"names": names}):
            refs = result.get("dataRefs")
            for ref in refs if isinstance(refs, list) else [refs]:
                value = str(ref.get("value"))
                print(f"{ref.get('name')} = {value[:120]}{'...' if len(value) > 120 else ''}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--names", nargs="+", help="datarefs to read instead of the built-in guesses")
    ap.add_argument("--watch", action="store_true", help="then print every change of the names that answered")
    args = ap.parse_args()

    try:
        res = post(INTROSPECTION)
    except urllib.error.HTTPError as ex:
        # The Fenix answers 400 "Introspection is not allowed" (seen 2026-11-18): the
        # server is up, it just will not list its schema.
        res = json.loads(ex.read() or b"{}")
    except (urllib.error.URLError, OSError) as ex:
        raise SystemExit(f"Fenix GraphQL not reachable at {HTTP_URL}: {ex}\n"
                         "Start the sim, load the Fenix, and try again.")
    if "data" not in res or not res["data"]:
        print("introspection refused:", res.get("errors"))
    else:
        schema = res["data"]["__schema"]
        (HERE / "fenix_schema.json").write_text(json.dumps(schema, indent=1), encoding="utf-8")
        text = summarise(schema)
        (HERE / "fenix_schema.txt").write_text(text, encoding="utf-8")
        print(text)
        print(f"\nschema saved to {HERE / 'fenix_schema.json'} and fenix_schema.txt\n")

    names = args.names or CANDIDATES
    # No HTTP query returns datarefs on the Fenix (dataRef is a namespace with unknown
    # fields); the subscription sends every name's current value first, so read that.
    refs, errors = asyncio.run(snapshot(names)), None
    answered = [r for r in refs if r and r.get("value") is not None]
    print(f"{len(answered)} of {len(names)} names answered:")
    for r in answered:
        value = str(r["value"])
        print(f"  {r['name']} = {value[:100]}{'...' if len(value) > 100 else ''}")
    if errors:
        print("errors:", json.dumps(errors)[:600])

    if args.watch:
        to_watch = [r["name"] for r in answered] or names
        try:
            asyncio.run(watch(to_watch))
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
