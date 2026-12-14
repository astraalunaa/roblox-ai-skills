"""publish_store.py - put a game's store page and badges live from one JSON file.

Written 2026-11-14 (Balloon Wars U7, "publish to the world"). Before this the
store name, description, server size and badges were set by hand on the
Creator Dashboard, so nothing on disk said what the live page should read and a
place could ship with server size 50 for a 12-player game.

    python publish_store.py design/store.json            # dry run: diff only
    python publish_store.py design/store.json --apply    # PATCH + create badges

The store file: universe_id, place_id, group_id, displayName, description,
serverSize, badges [{key, name, description, icon}]. Created badge ids are
written to <store>.badges.json as {key: badgeId} (keys already there are skipped,
so a re-run only makes the missing ones).

Needs ROBLOX_API_KEY with: universe:write, universe.place:write, and for
badges legacy-universe.badge:manage-and-spend-robux. Measured 2026-11-14:
creating a badge with only legacy-universe.badge:write answers 403 "Scope not
authorized" even inside the free quota; the spend scope is required, and
expectedCost 0 is what keeps it from spending (a paid badge is refused).

MONEY: badges cost Robux beyond the universe's free daily quota. This script
only ever creates FREE badges (expectedCost 0) and stops when the quota is used
up; the rest wait for tomorrow. It never spends.
"""

import argparse
import json
import mimetypes
import os
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path

API = "https://apis.roblox.com"


def call(method: str, url: str, key: str, body: bytes | None = None, ctype: str | None = None):
    req = urllib.request.Request(url, data=body, method=method, headers={"x-api-key": key})
    if ctype:
        req.add_header("Content-Type", ctype)
    try:
        with urllib.request.urlopen(req) as r:
            raw = r.read()
            return r.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raw = e.read().decode(errors="replace")
        return e.code, raw


def multipart(fields: dict, file_field: str, path: Path) -> tuple[bytes, str]:
    b = uuid.uuid4().hex
    out = bytearray()
    for k, v in fields.items():
        out += f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()
    ct = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    out += f"--{b}\r\nContent-Disposition: form-data; name=\"{file_field}\"; filename=\"{path.name}\"\r\nContent-Type: {ct}\r\n\r\n".encode()
    out += path.read_bytes() + b"\r\n" + f"--{b}--\r\n".encode()
    return bytes(out), f"multipart/form-data; boundary={b}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("store")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    key = os.environ.get("ROBLOX_API_KEY", "")
    if not key:
        print("FAIL ROBLOX_API_KEY not set")
        return 1
    storep = Path(a.store)
    s0 = json.loads(storep.read_text())
    # A PLACE description is capped at 1000 characters (UTF-16 units; the
    # universe takes more). Measured 2026-11-14: the universe PATCH passed and
    # the place PATCH failed 400, leaving the two half-applied.
    n = len(s0["description"].encode("utf-16-le")) // 2
    if n > 1000:
        print(f"FAIL description is {n} UTF-16 units, the place limit is 1000")
        return 1
    root = storep.parent.parent  # <game>/design/store.json -> <game>
    s = json.loads(storep.read_text())
    u, p = s["universe_id"], s["place_id"]
    idsp = storep.with_suffix(".badges.json")
    have = json.loads(idsp.read_text()) if idsp.exists() else {}

    st, uni = call("GET", f"{API}/cloud/v2/universes/{u}", key)
    st2, place = call("GET", f"{API}/cloud/v2/universes/{u}/places/{p}", key)
    if st != 200 or st2 != 200:
        print(f"FAIL read universe/place: {st} {uni if st != 200 else ''} {st2} {place if st2 != 200 else ''}")
        return 1
    changes = []
    if uni["displayName"] != s["displayName"]:
        changes.append(("name", uni["displayName"], s["displayName"]))
    if uni["description"] != s["description"]:
        changes.append(("description", f"{len(uni['description'])} chars", f"{len(s['description'])} chars"))
    if place.get("serverSize") != s["serverSize"]:
        changes.append(("serverSize", place.get("serverSize"), s["serverSize"]))
    todo = [b for b in s.get("badges", []) if b["key"] not in have]
    for c in changes:
        print(f"CHANGE {c[0]}: {c[1]!r} -> {c[2]!r}")
    for b in todo:
        print(f"BADGE  {b['key']}: {b['name']}")
    if not changes and not todo:
        print("PASS store page and badges already match")
        return 0
    if not a.apply:
        print("dry run - pass --apply to make these changes")
        return 0

    body = json.dumps({"displayName": s["displayName"], "description": s["description"]}).encode()
    st, r = call("PATCH", f"{API}/cloud/v2/universes/{u}?updateMask=displayName,description", key, body, "application/json")
    print(f"universe PATCH {st}" + ("" if st == 200 else f" {r}"))
    if st != 200:
        return 1
    body = json.dumps({"displayName": s["displayName"], "description": s["description"], "serverSize": s["serverSize"]}).encode()
    st, r = call("PATCH", f"{API}/cloud/v2/universes/{u}/places/{p}?updateMask=displayName,description,serverSize", key, body, "application/json")
    print(f"place PATCH {st}" + ("" if st == 200 else f" {r}"))
    if st != 200:
        return 1

    if todo:
        st, q = call("GET", f"https://badges.roblox.com/v1/universes/{u}/free-badges-quota", key)
        quota = q if isinstance(q, int) else 0
        print(f"free badge quota today: {quota}")
        for b in todo[:quota]:
            fields = {
                "name": b["name"],
                "description": b["description"],
                "paymentSourceType": 2 if s.get("group_id") else 1,
                "expectedCost": 0,
                "isActive": "true",
            }
            data, ct = multipart(fields, "files", root / b["icon"])
            st, r = call("POST", f"{API}/legacy-badges/v1/universes/{u}/badges", key, data, ct)
            if st == 200 and isinstance(r, dict) and r.get("id"):
                have[b["key"]] = r["id"]
                idsp.write_text(json.dumps(have, indent=1) + "\n")
                print(f"badge {b['key']} -> {r['id']}")
            else:
                print(f"FAIL badge {b['key']}: {st} {r}")
                return 1
        if len(todo) > quota:
            print(f"WAIT {len(todo) - quota} badge(s) left for tomorrow's free quota (never paid)")
    print(f"ids: {idsp}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
