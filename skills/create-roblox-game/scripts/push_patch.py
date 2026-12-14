#!/usr/bin/env python3
"""Emit ONE execute_luau snippet that applies diff hunks to several Studio scripts.

    push_patch.py --item src/server/Services/X.luau:old/X.luau:ServerScriptService.Server.Services.X \\
                  [--item ...] --out patch.luau

Each --item is DISK:OLD:INSTANCE_PATH. DISK is the truth, OLD is the copy Studio
holds now (for example extracted from the last saved .rbxlx), INSTANCE_PATH is
dot-separated. A path whose OLD is "-" is created in full (a new module).

THE DEFECT THIS EXISTS FOR (Balloon Wars U2, 2026-11-08). push_module.py's
--against mode is a line-for-line map and refuses any edit that changes a
file's line count - which is nearly every real edit. Its full mode pastes the
whole module, so syncing fourteen edited services meant emitting ~150 KB of
source through the agent's own output. This sends only the changed hunks
(difflib opcodes, applied bottom-up), all modules in ONE call.

SAFETY. The snippet checks, per module, that Studio's current Source has exactly
OLD's length and that the first line of every replaced block is what OLD says,
and refuses that module (nothing written) when either differs - so a patch can
never be applied to a copy it was not made against.

GATE. Before writing anything, every module's patch is applied headlessly by
`lune` to OLD and compared byte for byte with DISK. Any mismatch exits 1 and
writes no snippet. Proven to fail: corrupting one hunk's insert text makes this
exit 1 (2026-11-08).
"""
from __future__ import annotations

import argparse
import difflib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def lit(s: str) -> str:
    eq = "=="
    while f"]{eq}]" in s or s.endswith("]" + eq[:-1]):
        eq += "="
    return f"[{eq}[\n{s}]{eq}]"


def parent_expr(path: str) -> tuple[str, str]:
    segs = path.split(".")
    parent = "game" + "".join(
        f":GetService({segs[0]!r})" if i == 0 else f":WaitForChild({s!r})"
        for i, s in enumerate(segs[:-1])
    )
    return parent, segs[-1]


def hunks(old: str, new: str) -> list[tuple[int, int, list[str], str | None]]:
    a, b = old.split("\n"), new.split("\n")
    out = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        out.append((i1 + 1, i2 - i1, b[j1:j2], a[i1] if i2 > i1 else None))
    return out


SPLICE = """local function splice(L, i, del, first, ins)
	if first ~= nil and L[i] ~= first then
		return false
	end
	for _ = 1, del do
		table.remove(L, i)
	end
	for k = #ins, 1, -1 do
		table.insert(L, i, ins[k])
	end
	return true
end
"""


def apply_body(old: str, new: str, src_expr: str) -> str:
    """Luau that leaves the patched text in local `out` (or nil + reason)."""
    lines = [
        f"local cur = {src_expr}",
        "local out, why = nil, nil",
        f"if #cur ~= {len(old)} then why = ('Studio copy is ' .. #cur .. ' chars, patch made against {len(old)}') else",
        '\tlocal L = string.split(cur, "\\n")',
        "\tlocal ok = true",
    ]
    for start, dele, ins, first in reversed(hunks(old, new)):
        ins_lua = "{" + ", ".join(lit(x) for x in ins) + "}"
        first_lua = lit(first) if first is not None else "nil"
        lines.append(f"\tok = ok and splice(L, {start}, {dele}, {first_lua}, {ins_lua})")
    lines += [
        '\tif ok then out = table.concat(L, "\\n") else why = "a hunk did not match the Studio copy" end',
        "end",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--item", action="append", required=True, help="DISK:OLD:INSTANCE_PATH (OLD '-' = new module)")
    ap.add_argument("--class", dest="cls", default="ModuleScript", help="class for NEW modules")
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()

    lune = shutil.which("lune")
    if not lune:
        sys.exit("push_patch: lune not on PATH - the round-trip gate cannot run")

    blocks = [SPLICE, "local result = {}"]
    total_new = 0
    for item in a.item:
        disk, old_path, inst = item.split(":", 2)
        new = Path(disk).read_text()
        total_new += len(new.encode())
        parent, name = parent_expr(inst)
        if old_path == "-":
            body = f"local out = {lit(new)}\nlocal why = nil\n"
            old = ""
        else:
            old = Path(old_path).read_text()
            body = apply_body(old, new, "m.Source")
        # ONE block text, used verbatim live and in the gate. Never indent it:
        # the long-bracket literals inside would gain the indentation (U2 bug,
        # caught 2026-11-08 - the first version tested an unindented copy).
        tail = (
            f"if not m then\nresult[{name!r}] = 'missing in Studio'\nelse\n{body}"
            f"if out then m.Source = out; result[{name!r}] = #m.Source "
            f"else result[{name!r}] = 'REFUSED: ' .. tostring(why) end\nend\nend\n"
        )
        create = "" if old_path != "-" else f"if not m then m = Instance.new({a.cls!r}); m.Name = {name!r}; m.Parent = parent end\n"
        live = f"do\nlocal parent = {parent}\nlocal m = parent:FindFirstChild({name!r})\n{create}{tail}"
        test = f"do\nlocal m = {{ Source = {lit(old)} }}\nMOCK = m\n{tail}"
        with tempfile.TemporaryDirectory() as td:
            got = Path(td) / "got.txt"
            t = Path(td) / "t.luau"
            t.write_text(SPLICE + "local result = {}\n" + test
                         + f'\nrequire("@lune/fs").writeFile({str(got)!r}, if type(result[{name!r}]) == "number" then MOCK.Source else ("FAIL " .. tostring(result[{name!r}])))\n')
            r = subprocess.run([lune, "run", str(t)], capture_output=True, text=True)
            if r.returncode != 0 or not got.exists() or got.read_text() != new:
                sys.exit(f"push_patch: ROUND-TRIP FAILED for {inst}, nothing written\n{r.stderr[-800:]}")
        blocks.append(live)
        print(f"  {inst}: round-trip OK, expect #Source {len(new)}")
    blocks.append("return result")
    a.out.write_text("\n".join(blocks) + "\n")
    print(f"push_patch: {a.out} ({a.out.stat().st_size} bytes for {total_new} bytes of modules)")


if __name__ == "__main__":
    main()
