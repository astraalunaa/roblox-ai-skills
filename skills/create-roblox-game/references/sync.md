# Syncing disk to Studio: Roxo first, Rojo second, MCP patch last

Disk is the only source of truth. This file is the ONE procedure for getting the
code on disk into the open Studio place. Every other skill points here.

Try the rungs in order. Drop to the next rung only when the current one has
**actually failed** (the failure signs are listed for each rung), and write the
drop in the run's ledger as a fallback.

| Rung | What | Needs a human? |
|---|---|---|
| 1 | **Roxo** auto-connect (`roxo serve` or the `roxo` MCP) | no |
| 2 | **Rojo plugin, manual connect** (same server, auto-connect off) | yes, one click |
| 3 | **MCP patch**: `push_patch.py` then `multi_edit` or `execute_luau` | no |

Whichever rung synced, the **proof is the same**: `verify_sync.py` (every
script's Source in Studio matches disk) plus the build stamp in Output. Roxo's
`studioConnected: true` is much better evidence than Rojo's plugin icon, but it
is still not the proof, because it says the session is live, not that every
file landed.

---

## What Roxo is

`rbxrootx/roxo-mcp` is a drop-in Rojo fork: same project format, same port
(34872), same protocol, same Studio plugin filename. On top of that it adds:

- **Auto-connect.** The plugin scans ports 34872-34881 and attaches by itself,
  but only to a server that proves it owns the open place. This is what removes
  the Connect click that used to block every unattended run.
- **A session registry** in `~/.roxo/sessions` (`ROXO_HOME` moves it), so
  `roxo sessions` / `roxo status` find servers without scanning.
- **Honest status.** `studioConnected` means a live subscription, not that
  something once pinged the server. `roxo wait --for studio` blocks until it is.
- **An MCP server** (`roxo mcp`, stdio) with `roxo_sessions`, `roxo_status`,
  `roxo_wait_for_studio`, `roxo_serve_start`, `roxo_serve_stop`, `roxo_build`,
  `roxo_sourcemap`.

**It does not talk to Studio itself.** The roxo MCP only manages the serve
process. It is NOT a second Studio MCP, so the "two connected MCP servers is a
deadlock" rule (which is about Studio MCP servers) does not apply to it.

---

## Project setup (once per game)

`rokit.toml`: pin Roxo under BOTH names, so every `rojo ...` command, editor
task and script keeps working:

```toml
roxo = "rbxrootx/roxo-mcp@7.7.0+roxo.1"
rojo = "rbxrootx/roxo-mcp@7.7.0+roxo.1"
```

(Pin only `roxo` and the `rojo` shim fails with "Failed to find tool 'rojo' in
any project manifest": rokit names shims by the key, not by the binary.)

`default.project.json`, top level:

```json
"autoConnect": "matching",
"servePlaceIds": [<place id>, <test place id>]
```

- `matching` = attach only when the open place is in `servePlaceIds` (or the
  project's `gameId` matches, or the user paired them by hand once).
- An **unpublished** place (`placeId 0`) has nothing to match. Use
  `roxo serve --auto-connect always` for that run only. Never commit `"always"`
  for a published game.
- Two servers that both match the same place: the plugin connects to
  **neither**. That is the one-server rule enforced for you.

`.mcp.json` at the game root:

```json
{ "mcpServers": { "roxo": { "command": "roxo", "args": ["mcp"] } } }
```

Claude Code only loads it in a new session and asks the user to approve it.

Studio plugin, once per machine: `roxo plugin install` (it replaces Rojo's
plugin file, so there are never two). No Studio restart.

---

## Rung 1: Roxo

With the MCP loaded (tools appear as `mcp__roxo__*`):

1. `roxo_sessions`. If a session for this project is already running, reuse it.
   Never start a second one.
2. Otherwise `roxo_serve_start` for the game folder.
3. `roxo_wait_for_studio` (give it about 60 s).
4. `roxo_status`. Check `studioConnected: true`, `clientCount: 1`, and that the
   client's `matchReason` is the one you expect (`servePlaceIds`, `gameId`,
   paired, declared).

Without the MCP, use the CLI (run serve in the background):

```bash
roxo serve                                   # background
roxo wait --for studio --timeout 60
roxo status --require-studio --json          # exit 0 only if Studio is attached
```

Then `verify_sync.py`, and look for the build stamp.

**Rung 1 has failed when:**
- `roxo` is not installed or not on PATH (the game's `rokit.toml` does not pin it);
- `roxo wait --for studio` / `roxo_wait_for_studio` times out;
- `roxo status` shows Studio not connected after the wait;
- the open place is not in `servePlaceIds` and cannot be added (for example a
  one-off place you do not own).

Before dropping: `get_studio_state` / `list_roblox_studios` to confirm the
place you expect is open (auto-connect cannot match a Start Page), and that
`servePlaceIds` has its id. A wrong id is a config fix, not a fallback.

**Stop, do not fall back, when** `clientCount` is 2 or more. That is two
connections, and it duplicates every new file (see the Rojo traps below). Fix
it first.

---

## Rung 2: Rojo plugin, manual connect

Same server, auto-connect turned off, a human clicks once:

```bash
roxo serve --auto-connect off      # or plain `rojo serve` if Roxo is not installed
```

Ask the user to click **Connect** in the Rojo/Roxo plugin and **accept** the
"Would you like to connect?" prompt. Then `roxo status --require-studio` (if
Roxo) and `verify_sync.py`.

This is the old way and it carries the old traps: an unaccepted prompt blocks
syncing while the TCP connection looks established; a second connect duplicates
every file. Use it when Roxo cannot match the place, or when Roxo's plugin
misbehaves. Turning auto-connect off in the plugin's settings makes it behave
exactly like Rojo.

**Rung 2 has failed when** no human is available to click, or the connect
succeeds and `verify_sync.py` still fails.

---

## Rung 3: MCP patch (no plugin at all)

`scripts/push_patch.py` builds ONE `execute_luau` snippet that applies diff
hunks to many scripts at once, checking each module's current Source before
touching it. Alternative: the built-in MCP's `multi_edit` tool, one hunk per
script (new scripts: className plus empty `old_string`). The OLD copy is the
last saved `.rbxlx` (`scripts/rbxlx_sources.py`).

`push_sources.py` (serve plus HttpService pull) is **dead** since Studio's MCP
added the HTTP allowlist (2026-11-08). Do not use it.

Then `verify_sync.py`, the same as every rung.

Rung 3 is the last resort, because nothing keeps Studio in sync afterwards:
every later edit needs another push.

---

## Traps that hold on every rung

- **One server, one connection.** Two connections create each new ModuleScript
  twice, and because the boot requires modules by name, `require` silently picks
  one of the two. `roxo sessions` before starting anything.
- **Rojo/Roxo owns its subtree.** A runtime child of a synced container is
  deleted on the next connect, by design.
- **Stale attributes.** A sync updates properties but may not remove attributes
  that no longer exist in the source. Only a live probe sees that.
- **`execute_luau` caches `require`.** Verify through `.Source`, never by
  re-requiring.
