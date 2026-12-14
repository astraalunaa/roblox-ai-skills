"""Generate a roblox-map spec from a game's own Luau layout module.

    python scripts/maplayout_to_spec.py --game <project> --module src/shared/Config/MapLayout.luau \
        --header work/Map/spec_header.json --out work/Map/Map.json [--team Red]

WHY THIS EXISTS. When a game builds its map at runtime from a pure-data Luau
module (MapService instantiating `MapLayout.blocks()`), the prover must check
THAT data, not a hand-retyped copy of it. A retyped spec is a second source of
truth: the first edit to the module that is not mirrored into the JSON makes
the prover prove a map that no longer ships. This runs the module itself under
lune, serialises what it returns, and converts it, so the spec cannot drift.
Written for Balloon Wars' Sky Harbor (section 3), kept generic.

What the module must provide:
  blocks()  -> list of { name, size {x,y,z}, centre {x,y,z}, kind, role,
                         collide?, transparency?, shape? ("Cylinder" = a part
                         rolled 90 degrees about Z, so size.X is its HEIGHT) }
  Props     -> optional list of { mesh, position {x,y,z}, rotationY, scaleStuds }

What the header JSON provides (everything else in it is copied into the spec):
  roleMap       role -> {"roles": [...], plus any of "decor", "barrier",
                "visible", "solid"} - how each block role reads to the prover
  palette       kind -> [r,g,b] (plan colours; optional)
  teamColors    team -> [r,g,b] used for kind "Team" (optional)
  spawnsFrom    team -> name pattern ("RedSpawn*"); a spawn is put `spawnLift`
                studs above the top of each matching block
  intentFromRoles  {"reachable": ["surface"], ...} - add every block of those
                roles to that intent list (by name)
  propBoxes     mesh -> {"size": [x,y,z] at scaleStuds 1 OR "unit": [x,y,z]
                scaled so its longest side = scaleStuds, "anchor": "base"|"centre",
                "solid": bool, "roles": [...]} - props become mesh parts
  profile       a path is resolved against the header's folder

--team keeps only that team's spawns, so reachability can be proven from each
side separately (a joint flood from both docks can hide a one-sided route).
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import shutil
import subprocess
import sys
import tempfile

DUMP = """
local serde = require("@lune/serde")
local M = require("{req}")
local out = {{ blocks = M.blocks(), props = M.Props or {{}} }}
print(serde.encode("json", out))
"""


def dump_module(game: str, module: str, lune: str) -> dict:
    mod_abs = os.path.abspath(os.path.join(game, module))
    if not os.path.isfile(mod_abs):
        raise SystemExit(f"no such module: {mod_abs}")
    tmp = tempfile.mkdtemp(prefix="maplayout_dump_")
    try:
        script = os.path.join(tmp, "dump.luau")
        rel = os.path.relpath(os.path.splitext(mod_abs)[0], tmp)
        if not rel.startswith("."):
            rel = "./" + rel
        with open(script, "w", encoding="utf-8") as f:
            f.write(DUMP.format(req=rel.replace(os.sep, "/")))
        r = subprocess.run([lune, "run", script], cwd=game, text=True,
                           capture_output=True)
        if r.returncode != 0:
            raise SystemExit(f"lune failed:\n{r.stderr}{r.stdout}")
        return json.loads(r.stdout)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def convert(data: dict, header: dict, header_dir: str, team: str | None) -> dict:
    spec = {k: v for k, v in header.items()
            if k not in ("roleMap", "palette", "teamColors", "spawnsFrom",
                         "spawnLift", "intentFromRoles", "propBoxes")}
    if isinstance(spec.get("profile"), str) and not os.path.isabs(spec["profile"]):
        cand = os.path.join(header_dir, spec["profile"])
        if os.path.exists(cand):
            spec["profile"] = os.path.abspath(cand)
    role_map = header.get("roleMap", {})
    palette = header.get("palette", {})
    team_colors = header.get("teamColors", {})

    parts, by_role, tops = [], {}, {}
    for blk in data["blocks"]:
        role = blk.get("role", "surface")
        rm = role_map.get(role)
        if rm is None:
            raise SystemExit(f"{blk['name']}: role '{role}' has no roleMap entry in the header")
        sx, sy, sz = blk["size"]
        part = {"id": blk["name"], "pos": list(blk["centre"]),
                "roles": list(rm.get("roles", [role])), "material": "Plastic"}
        if blk.get("shape") == "Cylinder":
            # rolled 90 degrees about Z: size.X is the height, min(Y, Z) the diameter
            d = min(sy, sz)
            part["size"] = [d, sx, d]
            part["shape"] = "cylinder"
        else:
            part["size"] = [sx, sy, sz]
        for flag in ("decor", "barrier", "visible", "solid"):
            if flag in rm:
                part[flag] = rm[flag]
        if blk.get("collide") is False:
            part["solid"] = False
        if (blk.get("transparency") or 0) >= 1:
            part["visible"] = False
        kind = blk.get("kind")
        if kind == "Team" and blk.get("team") in team_colors:
            part["color"] = team_colors[blk["team"]]
        elif kind in palette:
            part["color"] = palette[kind]
        parts.append(part)
        by_role.setdefault(role, []).append(blk["name"])
        tops[blk["name"]] = (blk["centre"], part["size"][1] / 2)

    prop_boxes = header.get("propBoxes", {})
    for i, p in enumerate(data.get("props") or [], start=1):
        pb = prop_boxes.get(p["mesh"])
        if pb is None:
            continue
        unit = pb.get("unit")
        if unit:
            k = p["scaleStuds"] / max(unit)
            size = [round(v * k, 3) for v in unit]
        else:
            size = list(pb["size"])
        x, y, z = p["position"]
        cy = y + size[1] / 2 if pb.get("anchor", "base") == "base" else y
        part = {"id": f"{p['mesh']}{i}", "mesh": p["mesh"], "size": size,
                "pos": [x, cy, z], "yaw": p.get("rotationY", 0),
                "roles": list(pb.get("roles", ["prop"])), "decor": True}
        if pb.get("solid") is False:
            part["solid"] = False
        parts.append(part)

    spec["parts"] = parts

    lift = float(header.get("spawnLift", 3.0))
    spawns = []
    for t, pat in (header.get("spawnsFrom") or {}).items():
        if team and t != team:
            continue
        for name, (c, half_h) in tops.items():
            if fnmatch.fnmatch(name, pat):
                spawns.append([c[0], c[1] + half_h + lift, c[2]])
    if spawns:
        spec["spawns"] = spawns
    if team:
        spec["name"] = f"{spec.get('name', 'map')}_{team}"

    intent = dict(spec.get("intent") or {})
    for key, roles in (header.get("intentFromRoles") or {}).items():
        names = list(intent.get(key, []))
        for r in roles:
            names += by_role.get(r, [])
        intent[key] = sorted(set(names))
    spec["intent"] = intent
    return spec


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--game", required=True, help="project root (lune runs from here)")
    ap.add_argument("--module", required=True, help="layout module, relative to --game")
    ap.add_argument("--header", required=True, help="spec header JSON (see docstring)")
    ap.add_argument("--out", required=True, help="spec JSON to write")
    ap.add_argument("--team", help="keep only this team's spawns")
    ap.add_argument("--lune", default=shutil.which("lune") or "lune")
    a = ap.parse_args(argv)

    with open(a.header, encoding="utf-8") as f:
        header = json.load(f)
    data = dump_module(os.path.abspath(a.game), a.module, a.lune)
    spec = convert(data, header, os.path.dirname(os.path.abspath(a.header)), a.team)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(spec, f, indent=1)
    print(f"{a.out}: {len(spec['parts'])} parts "
          f"({len(data['blocks'])} blocks + {len(spec['parts']) - len(data['blocks'])} props), "
          f"{len(spec.get('spawns', []))} spawns")
    return 0


if __name__ == "__main__":
    sys.exit(main())
