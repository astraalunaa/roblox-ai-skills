#!/usr/bin/env python3
"""Emit ONE execute_luau snippet that writes many disk scripts into Studio,
zstd-compressed and decoded by Studio's own EncodingService.

    push_zstd.py --item src/x/A.luau:ReplicatedStorage.Shared.A [--item ...] --out push.luau
    push_zstd.py $(rbxlx_sources.py ... --items-only)  --out push.luau   # DISK:OLD:PATH accepted too

THE DEFECT THIS EXISTS FOR (Balloon Wars U3, 2026-11-08). Every script reaches
Studio through the agent's own output (Rojo's plugin needs a Connect click and
HTTP from execute_luau is blocked), so the cost of a sync is the size of the
snippet. push_module.py's template compression only matched one indentation of
generated buttons and returned 88 KB for an 88 KB UI component; push_patch.py
sends a new module in full. Generated Fusion components are mostly the same
depth-stack boilerplate, so zstd takes 22 scripts / 329 KB to one 34 KB blob.
Studio decodes it natively: EncodingService:Base64Decode + DecompressBuffer
(Enum.CompressionAlgorithm.Zstd), measured working in Studio edit mode.

What the snippet does: decode the blob to a JSON map {path: source}, then for
each path find the instance (creating a ModuleScript, and Folders on the way,
when it does not exist yet - pass PATH:Class to create another class) and set
Source. It returns {path: #Source} so the caller can compare with the files.

GATE. Before writing the snippet, the blob is decompressed in Python and every
source compared byte for byte with its file; a mismatch exits 1 and writes
nothing. Proven to fail (2026-11-08): flipping one byte of the compressed blob
makes the round trip raise and exit 1.
"""
from __future__ import annotations

import argparse
import base64
import json
import sys
from pathlib import Path

try:
    from compression import zstd  # Python 3.14+
except ImportError:  # pragma: no cover
    sys.exit("push_zstd needs Python 3.14+ (compression.zstd); run it with python3 >= 3.14")


def parse_item(item: str) -> tuple[Path, str, str]:
    """DISK:PATH, DISK:OLD:PATH (rbxlx_sources output) or DISK:OLD:PATH:Class."""
    parts = item.split(":")
    if len(parts) == 2:
        return Path(parts[0]), parts[1], "ModuleScript"
    if len(parts) == 3:
        return Path(parts[0]), parts[2], "ModuleScript"
    if len(parts) == 4:
        return Path(parts[0]), parts[2], parts[3]
    raise SystemExit(f"bad --item {item!r}")


LUA = r'''
local ES = game:GetService("EncodingService")
local HttpService = game:GetService("HttpService")
local blob = ES:Base64Decode(buffer.fromstring("%s"))
local map = HttpService:JSONDecode(buffer.tostring(ES:DecompressBuffer(blob, Enum.CompressionAlgorithm.Zstd)))
local classes = HttpService:JSONDecode([==[%s]==])
local out = {}
for path, src in map do
	local segs = string.split(path, ".")
	local node = game:GetService(segs[1])
	for i = 2, #segs - 1 do
		local nxt = node:FindFirstChild(segs[i])
		if not nxt then
			nxt = Instance.new("Folder")
			nxt.Name = segs[i]
			nxt.Parent = node
		end
		node = nxt
	end
	local leaf = node:FindFirstChild(segs[#segs])
	if not leaf then
		leaf = Instance.new(classes[path] or "ModuleScript")
		leaf.Name = segs[#segs]
		leaf.Parent = node
	end
	leaf.Source = src
	out[path] = #leaf.Source
end
return HttpService:JSONEncode(out)
'''


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--item", action="append", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--level", type=int, default=22)
    ap.add_argument("--corrupt-selftest", action="store_true",
                    help="flip one byte of the blob before the gate (must exit 1)")
    a = ap.parse_args()

    files: dict[str, str] = {}
    classes: dict[str, str] = {}
    for item in a.item:
        disk, path, cls = parse_item(item)
        files[path] = disk.read_text(encoding="utf-8")
        if cls != "ModuleScript":
            classes[path] = cls
    raw = json.dumps(files).encode("utf-8")
    packed = bytearray(zstd.compress(raw, level=a.level))
    if a.corrupt_selftest:
        packed[len(packed) // 2] ^= 0xFF
    blob = base64.b64encode(bytes(packed)).decode("ascii")

    # GATE: decode exactly what the snippet will decode and compare every file.
    try:
        back = json.loads(zstd.decompress(base64.b64decode(blob)).decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        print(f"push_zstd: round trip FAILED ({e}); nothing written")
        return 1
    bad = [p for p in files if back.get(p) != files[p]]
    if bad or set(back) != set(files):
        print(f"push_zstd: round trip mismatch {bad}; nothing written")
        return 1

    Path(a.out).write_text(LUA % (blob, json.dumps(classes)), encoding="utf-8")
    expect = {p: len(s.encode("utf-8")) for p, s in files.items()}
    Path(a.out + ".expect.json").write_text(json.dumps(expect, indent=1), encoding="utf-8")
    print(f"push_zstd: {len(files)} scripts, {len(raw)} bytes -> {len(blob)} byte blob; "
          f"round trip OK. Expected #Source per path: {a.out}.expect.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
