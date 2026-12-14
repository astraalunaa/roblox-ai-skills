#!/usr/bin/env python3
"""Extract every script Source from a saved .rbxlx and list what disk changed.

    python rbxlx_sources.py --rbxlx <game>/place.rbxlx --game <game> --out <dir>
        # writes <dir>/<Instance.Path>.luau for every script in the place, then
        # prints one push_patch.py --item per Rojo-mapped script whose disk
        # source differs (DISK:OLD:PATH), and DISK:-:PATH for scripts the place
        # does not have yet.
    python push_patch.py $(python rbxlx_sources.py ... --items-only) --out patch.luau

THE GAP THIS FILLS (Balloon Wars U3, 2026-11-08). push_patch.py needs the copy
of each script that Studio holds NOW ("OLD"), so it can send only diff hunks and
refuse to patch a copy it was not made against. Every session got OLD by
re-typing a throwaway extraction snippet; U2's handoff literally said "this
session's transcript has the snippet", which a cleared session does not have.
The last `rojo build` of the place IS that copy, so this reads it.

Mapping disk -> instance path reuses verify_sync.walk_tree (init.* names its
folder, .server/.client suffixes dropped), so the two tools cannot disagree.
Compared after trimming trailing whitespace, as Studio drops the final newline.
"""
from __future__ import annotations

import argparse
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from verify_sync import walk_tree  # noqa: E402

SCRIPT_CLASSES = {"Script", "LocalScript", "ModuleScript"}


def extract(rbxlx: Path) -> dict[str, str]:
    """Instance path -> Source for every script in the place file."""
    root = ET.parse(rbxlx).getroot()
    out: dict[str, str] = {}

    def name_of(item) -> str:
        props = item.find("Properties")
        if props is not None:
            for p in props:
                if p.get("name") == "Name":
                    return p.text or ""
        return item.get("class", "?")

    def visit(item, path: list[str]):
        here = path + [name_of(item)]
        if item.get("class") in SCRIPT_CLASSES:
            props = item.find("Properties")
            for p in props if props is not None else []:
                if p.get("name") == "Source":
                    out[".".join(here)] = p.text or ""
        for child in item.findall("Item"):
            visit(child, here)

    for top in root.findall("Item"):
        visit(top, [])
    return out


def norm(s: str) -> str:
    return s.replace("\r\n", "\n").rstrip()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rbxlx", required=True)
    ap.add_argument("--game", required=True)
    ap.add_argument("--project", default="default.project.json")
    ap.add_argument("--out", required=True, help="folder for the extracted OLD sources")
    ap.add_argument("--skip", action="append", default=["ReplicatedStorage.Packages"])
    ap.add_argument("--items-only", action="store_true", help="print only the --item arguments")
    a = ap.parse_args()

    game = Path(a.game)
    old = extract(Path(a.rbxlx))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for path, src in old.items():
        (out / f"{path}.luau").write_text(src, encoding="utf-8")

    proj = json.loads((game / a.project).read_text(encoding="utf-8"))
    files: dict[str, Path] = {}
    walk_tree(proj["tree"], [], game, files)
    files = {k: v for k, v in files.items()
             if not any(k == s or k.startswith(s + ".") for s in a.skip)}

    items, changed, new = [], 0, 0
    for path in sorted(files):
        disk = files[path]
        if path not in old:
            items.append(f"{disk}:-:{path}")
            new += 1
        elif norm(disk.read_text(encoding="utf-8")) != norm(old[path]):
            items.append(f"{disk}:{out / (path + '.luau')}:{path}")
            changed += 1
    if a.items_only:
        print(" ".join(f"--item {i}" for i in items))
    else:
        print(f"{len(old)} scripts in the place, {len(files)} on disk: "
              f"{changed} changed, {new} new")
        for i in items:
            print(f"  --item {i}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
