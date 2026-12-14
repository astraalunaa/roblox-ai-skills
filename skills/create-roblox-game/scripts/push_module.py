#!/usr/bin/env python3
"""Emit ONE small execute_luau snippet that writes a disk module into Studio.

    push_module.py --file src/x/Big.luau --path ReplicatedStorage.Shared.UI.Components.Big --out push.luau
    push_module.py --file new.luau --against old.luau --path <inst> --out patch.luau   # line patch

THE DEFECT THIS EXISTS FOR (Balloon Wars U1, 2026-11-08). Rojo's plugin needs a
Connect click and push_sources.py's HTTP is blocked by the MCP allowlist, so every
script reaches Studio through the agent's OWN OUTPUT (multi_edit / execute_luau).
A generated UI component is 20-60 KB of near-identical buttons: pasting it costs
tens of thousands of output tokens, and a hand-typed copy drifts. Two modes:

  * full (default): the file is split into repeated blocks (default: generated
    `scope:New("TextButton")` children); the first block is a line template and
    every other block is stored as {line index = replacement}. A 37 KB tab became
    an 11 KB snippet.
  * --against OLD: the snippet rewrites only the lines that changed, as an
    old-line -> new-line map applied across the module. Refused when that is
    ambiguous (one old line maps to two new ones, or a changed old line also
    occurs unchanged, or line counts differ) - use full mode then.

GATE. Before writing anything, the snippet is round-tripped through `lune` (the
reconstruction runs headless and is compared byte for byte with the file). A
mismatch exits 1 and writes nothing. The snippet returns `#Source` after the
write, so compare that against the file's length (verify_sync.py does it for all).
Long brackets swallow a leading newline: every literal is written `[==[\\n...]==]`.
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SPLIT = r'(?=\t\t\tscope:New\("(?:TextButton|Frame|TextLabel)"\)\(\{\n\t\t\t\tName = )'


def lit(s: str) -> str:
    eq = "=="
    while f"]{eq}]" in s:
        eq += "="
    return f"[{eq}[\n{s}]{eq}]"


def full_body(src: str, split: str) -> str:
    parts = re.split(split, src)
    head, blocks = parts[0], parts[1:]
    if len(blocks) < 3:
        return f"local src = {lit(src)}"
    t = blocks[0].split("\n")
    n = len(t)
    tail = ""
    shaped = []
    for i, b in enumerate(blocks):
        bl = b.split("\n")
        if i == len(blocks) - 1 and len(bl) > n:
            tail = "\n".join(bl[n - 1 :])
            bl = bl[: n - 1] + [""]
        if len(bl) != n:
            return f"local src = {lit(src)}"
        shaped.append(bl)
    out = ["local T = {"] + [lit(x) + "," for x in t] + ["}", "local B = {"]
    for bl in shaped:
        ov = [f"[{i + 1}]={lit(bl[i])}" for i in range(n) if bl[i] != t[i]]
        out.append("{" + ", ".join(ov) + "},")
    out += [
        "}",
        f"local parts = {{{lit(head)}}}",
        'for _, o in B do local c = table.clone(T) for i, v in o do c[i] = v end table.insert(parts, table.concat(c, "\\n")) end',
        f"local src = table.concat(parts) .. {lit(tail)}",
    ]
    return "\n".join(out)


def patch_pairs(old: str, new: str) -> dict[str, str]:
    a, b = old.split("\n"), new.split("\n")
    if len(a) != len(b):
        sys.exit("push_module: line counts differ; use full mode")
    pairs: dict[str, str] = {}
    for x, y in zip(a, b):
        if x != y:
            if pairs.get(x, y) != y:
                sys.exit(f"push_module: ambiguous patch for line {x!r}; use full mode")
            pairs[x] = y
    if any(x == y and x in pairs for x, y in zip(a, b)):
        sys.exit("push_module: a changed line also occurs unchanged; use full mode")
    return pairs


def patch_apply_luau(pairs: dict[str, str], source_expr: str) -> str:
    rows = ", ".join("{" + lit(k) + ", " + lit(v) + "}" for k, v in pairs.items())
    return (
        f"local P = {{{rows}}}\nlocal map = {{}}\nfor _, p in P do map[p[1]] = p[2] end\n"
        f'local lines = string.split({source_expr}, "\\n")\n'
        "for i, l in lines do if map[l] then lines[i] = map[l] end end\n"
        'local src = table.concat(lines, "\\n")'
    )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", required=True, type=Path, help="the module on disk (the truth)")
    ap.add_argument("--path", required=True, help="instance path, e.g. ReplicatedStorage.Shared.Net")
    ap.add_argument("--against", type=Path, help="the version Studio holds now: emit a line patch")
    ap.add_argument("--class", dest="cls", default="ModuleScript")
    ap.add_argument("--split", default=SPLIT, help="regex that starts each repeated block")
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()

    src = a.file.read_text()
    segs = a.path.split(".")
    parent = "game" + "".join(f":GetService({segs[0]!r})" if i == 0 else f":WaitForChild({s!r})" for i, s in enumerate(segs[:-1]))
    name = segs[-1]

    if a.against:
        pairs = patch_pairs(a.against.read_text(), src)
        build_test = f"local OLD = {lit(a.against.read_text())}\n" + patch_apply_luau(pairs, "OLD")
        build_live = f"local m = {parent}:FindFirstChild({name!r})\nassert(m, 'not in Studio: {name}')\n" + patch_apply_luau(pairs, "m.Source")
    else:
        build_test = build_live = full_body(src, a.split)

    lune = shutil.which("lune")
    if not lune:
        sys.exit("push_module: lune not on PATH - the round-trip gate cannot run")
    with tempfile.TemporaryDirectory() as td:
        got = Path(td) / "got.txt"
        test = Path(td) / "t.luau"
        test.write_text(build_test + f'\nrequire("@lune/fs").writeFile({str(got)!r}, src)\n')
        r = subprocess.run([lune, "run", str(test)], capture_output=True, text=True)
        if r.returncode != 0 or not got.exists() or got.read_text() != src:
            sys.exit(f"push_module: ROUND-TRIP FAILED, nothing written\n{r.stderr[-800:]}")

    write = (
        f"\nlocal parent = {parent}\nlocal m = parent:FindFirstChild({name!r}) or Instance.new({a.cls!r})\n"
        f"m.Name = {name!r}\nm.Source = src\nm.Parent = parent\nreturn #m.Source"
    )
    a.out.write_text(build_live + write)
    print(f"push_module: {a.out} ({a.out.stat().st_size} bytes for a {len(src.encode())}-byte module); round-trip OK, expect #Source {len(src)}")


if __name__ == "__main__":
    main()
