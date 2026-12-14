"""Show a built page in the open Roblox Studio place, fitted like the game.

    python studio_preview.py <build dir> --page Settings      (run in the background)

Serves <build dir> on localhost and prints a short Luau snippet. Send the snippet
to the Studio MCP's execute_luau (datamodel_type "Edit"): it fetches the page's
instance builder and ScaleLayout over HttpService (works from Studio's plugin
context with HttpEnabled off; use "localhost", not 127.0.0.1), builds the
ScreenGui into StarterGui, enables it, runs ScaleLayout.fit and returns every
holder's on-screen rect. Compare a screen_capture with <Page>.<WxH>.png built
with --device <the reported GUI size>. Send the --cleanup snippet when done.
"""

from __future__ import annotations

import argparse
import functools
import http.server
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent

LOADER = '''local H = game:GetService("HttpService")
local function load(file)
	local m = Instance.new("ModuleScript")
	m.Name = "_UiPreview"
	m.Source = H:GetAsync("http://localhost:{port}/" .. file .. "?t=" .. os.clock())
	m.Parent = game:GetService("ServerStorage")
	local ok, res = pcall(require, m)
	m:Destroy()
	assert(ok, res)
	return res
end
load("{page}.lua")
local SL = load("_ScaleLayout.luau")
local gui = game:GetService("StarterGui"):WaitForChild("{page}")
gui.Enabled = true
task.wait()
SL.fit(gui)
task.wait(0.2)
local out = {{("gui %dx%d"):format(gui.AbsoluteSize.X, gui.AbsoluteSize.Y)}}
for _, d in gui:GetDescendants() do
	if d:IsA("GuiObject") and d:GetAttribute("UIHolder") then
		table.insert(out, ("%s %dx%d at %d,%d"):format(d.Name, d.AbsoluteSize.X, d.AbsoluteSize.Y, d.AbsolutePosition.X, d.AbsolutePosition.Y))
	end
	if d:IsA("ScrollingFrame") then d.CanvasPosition = Vector2.zero end
end
return table.concat(out, "\\n")'''

CLEANUP = '''local g = game:GetService("StarterGui"):FindFirstChild("{page}")
if g then g:Destroy() end
return "removed {page}"'''


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("build")
    ap.add_argument("--page", required=True)
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--cleanup", action="store_true", help="print the cleanup snippet and exit")
    a = ap.parse_args()
    if a.cleanup:
        print(CLEANUP.format(page=a.page))
        return 0
    build = Path(a.build)
    if not (build / f"{a.page}.lua").exists():
        raise SystemExit(f"{build / (a.page + '.lua')} not found - build with ui_build.py first")
    shutil.copy(HERE.parent / "references" / "ScaleLayout.luau", build / "_ScaleLayout.luau")
    print("---- send to execute_luau (Edit) ----")
    print(LOADER.format(port=a.port, page=a.page))
    print("---- serving; stop this process when done ----", flush=True)
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(build))
    http.server.ThreadingHTTPServer(("127.0.0.1", a.port), handler).serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
