---
name: roblox-code
description: Write the Luau for a Roblox game the way it survives contact with a real playtest - server-authoritative, plain ModuleScript services and controllers booted in an explicit order (NO framework: Knit was archived in 2024 and is not used), Scribe for player data and round state, Fusion 0.3 for UI state, one typed Network module (TypedRemote) for transient events, every tunable in Config, every rule that can be pure written as a pure Core module with a headless spec - and PROVE it on disk before Studio ever sees it, through four gates (rojo build, lune run test, selene, stylua) that run in about a second and need no Studio at all. Scaffolds a complete project that is green on all four before a line of game code exists. Toolchain is Rokit (rokit.toml), never Aftman. Use whenever the user wants Roblox game code written, a game project set up, Rojo/Wally/Rokit wired up, services or controllers scaffolded, player data or round state stored (Scribe), Fusion state or UI controllers written, gameplay systems built, code reviewed for exploitability or replication bugs, asks whether to use Knit or a service framework (answer: no - archived, plain modules), or asks why their remote fires but nothing happens, why a script edit had no effect, why duplicate modules appeared, or why the character fights their own movement code.
---

# Roblox code that can be proven without Studio

> **First time on this machine?** Read `LOCAL.md` in this folder. If it does not exist, run the
> `roblox-skills-setup` skill (or copy `LOCAL.template.md` to `LOCAL.md` and fill it in).
> `LOCAL.md` holds your paths and tool locations; it is yours and is never shared.

The hard constraint on this platform is not the language, it is **feedback**. A
running Roblox game is slow and partial to inspect from outside. Studio's built-in
MCP can read it: `execute_luau` with `datamodel_type: "Server"` or `"Client"` sees
the running game's instances, attributes, HUD text and LogService, and
`screen_capture` and the input tools work in Play (measured 2026-10-07). But every
round trip takes seconds, a call over about 30 s times out, and the game's *module
state* is out of reach: a probe's `require` returns its own copy of a module (or
nil), never the table the live boot is using. The cheapest complete channel is still what the game prints to
`LogService`. (The older "play mode cannot be inspected at all" was true of the
third-party MCP server, retired 2026-09-28.)

Everything below follows from that. Because the running game is expensive and
partial to watch, **as much of it as possible must be decidable while it sits still.**

```
write code on disk
  -> rojo build      does it parse and assemble?         ~1s
  -> lune run test    does the pure logic still hold?     no engine, no Studio
  -> luau-lsp analyze  certain bugs: unknown global, bad require, deprecated API
  -> selene           lint
  -> stylua --check   format
  -> sync            Studio sees it     <- the FIRST time Studio is involved
                     (Roxo auto-connect -> Rojo manual connect -> MCP patch)
  -> playtest         a human, plus LogService
```

The gates before Studio. `scripts/check.py` runs them (plus two no-tool checks and
the luau-lsp type gate) and stops at the first build failure, because a project that will not build makes every later message
noise rather than signal.

---

## The seven standing rules

These came out of a v1 post-mortem on a real game that had to be rebuilt. They
are not style preferences.

**1. Disk is the only source of truth.** Studio syncs from disk (Roxo first,
Rojo as fallback: `~/.claude/skills/create-roblox-game/references/sync.md`). Never
edit a script inside Studio, never `set_script_source` over MCP. MCP is for
geometry, inspection and screenshots. (v1 died of Studio-to-disk drift.)

**2. Pure logic lives in `src/shared/Core/`, Instances live at the edges.** If a
function can be written without touching an Instance, it must be. That is the
only reason any of this is testable at all.

**3. Transient gameplay events go through one `Network.luau`**: one table of
typed remotes, every one declared in one place with the comment that says who
sends it, who receives it and why it is not its neighbour (effects, feeds,
one-shot cues). Services and Controllers own state and rules; neither is
transport. **State is not an event:** anything a client must be able to READ
goes through Scribe (rule 6).

**4. Cosmetics can never break gameplay.** Effects resolve async, fail inert,
every one pcall-isolated. (v1's grapple was killed by a tracer.)

**5. Every tunable lives in `src/shared/Config/`.** A balance pass must be a data
edit, never a code edit.

**6. Data: Scribe, one bundle.** `src/shared/Data/GameData.luau` is the only
place state that replicates or persists is declared. Read `LIBDOCS/fusion.md`
and `LIBDOCS/scribe.md` (copied into every scaffold; masters in
`references/libdocs/`) before touching either library.

| what | where in the bundle |
|---|---|
| saved player data | a plain declarator in `Template` (`Scribe.Int(0, {Min = 0})`) |
| per-match player values (health, ammo, lives) | `Scribe.Session(...)` - never saved, owner sees it |
| one player's value every client must see | `Scribe.Shared(Scribe.Session(...))` - small and slow only, it costs N^2 |
| round / match state everyone reads (phase, timer end, scores) | `ServerStore`, written only by server Services |
| a client asking the server to change data | `Data.Command(name, {Args = {...}}, handler)`; client `Data.Request`. Never a RemoteEvent |
| a soft-currency purchase | `Data.Purchase` - atomic debit + grant |

Studio always runs `Mode = Config.Data.StudioMode` (default `"Mock"`), so MCP
playtests never touch a real DataStore. `Data.WaitForData(player)` returns nil
if the player left - handle it, every time. Grant/Transaction callbacks never
yield. A game whose plan declines `data_saving` still uses Scribe - for
`Session` values and `ServerStore` - it just has no saved fields.

**7. UI: Fusion 0.3, scoped, and generated.** Controllers expose `State`: a
table of Fusion `StateObject`s holding RAW values (numbers, booleans, ids),
read-only to UI, written only inside the controller (`value:set`). Actions
return `{ Ok = boolean, Code = string? }`. Page modules are GENERATED by the
`roblox-ui` skill (`ui_build.py --target fusion`) and never hand-edited. The UI
is COMPONENT-BASED like React: reusable components in
`src/shared/UI/Components/` (`function(scope, props) -> Instance`), pages in
`src/client/UI/` that only compose them, and NO controller ever builds UI; `UIController.buildProps()` binds each page's `@unbound`
props to controller State (formatting happens in a `scope:Computed` there).
Scribe values reach Fusion through `src/client/Vendor/ScribeFusion.luau`. The
UI never requires Scribe, Network or a remote. **The big trap:** model memory is
Fusion 0.2. In 0.3 everything takes a scope - `scope:Value(0)`, `scope:Computed(function(use) return use(x) end)`,
`peek(x)` not `x:get()`, `Fusion.doCleanup(scope)`. 0.2 code looks right and
errors with `scopeMissing` at runtime.

---

## Services and Controllers are plain modules. There is no framework.

**Knit is archived.** It was read-only from 2024-07-31, and its own ARCHIVAL.md
is the argument, not a mood: services "can already work in this way out of the
box" as ModuleScripts, and Knit's design "cannot fully benefit from types, and
thus does not have good intellisense". Every workaround for that cost is a near
re-implementation of Knit. So the scaffold does not use it, and neither does a
new project.

A Service is a ModuleScript returning a table. So is a Controller.

```lua
-- src/server/Services/FlockService.luau
local FlockService = {
	Name = "FlockService",
	_sheep = {} :: { [number]: Sheep },
}

function FlockService.Init(services) end          -- construct; no sibling calls
function FlockService.Start(services)              -- use siblings; everything exists
	local WolfService = services.WolfService
	WolfService.Killed:Connect(function(id) FlockService._remove(id) end)
end

return FlockService
```

The boot lists them in dependency order and `Shared/Core/Lifecycle.luau` runs
**every Init, then every Start**:

```lua
Lifecycle.run({
	require(script.Services.WolfService),
	require(script.Services.FlockService),   -- may use anything ABOVE it
})
```

Five things this buys, each of which Knit cost:

- **Intellisense.** `services.WolfService` is the module's real type, so Studio
  completes its methods and checks the call. Knit's service objects could not
  carry their own types - its author names exactly that as the reason it was
  archived.
- **A readable order.** The boot is the dependency graph. Knit enumerated the
  folder, so the order was whatever the filesystem said.
- **No cycles.** Two services requiring each other is a recursive `require`,
  which errors in Roblox. Here siblings are handed in, never required.
- **No reflection.** No `AddServices(folder)`, no name magic, no duplicate-name
  throw from a framework you do not control. Listing a module twice is caught by
  `Lifecycle.run` with your own message.
- **A testable rule.** "Every Init before any Start" is a spec in
  `tests/Lifecycle.spec.luau`, not a comment. It is the one ordering mistake that
  produces a half-built service and surfaces somewhere unrelated.

`services` is a name -> module map (`Lifecycle.Services`), passed to both phases.
Reach a sibling as `services.OtherThing`. Never in `Init`, always in `Start`.

For one service to announce something to another, put a `Signal` on its own
table (`FlockService.SheepLost = Signal.new()`): a Signal is a small utility, not a
framework, and it costs no types. Anything crossing to a client still goes through
`Network.luau`.

---

## Server authority

> The server owns the game. Clients own the display.

| Responsibility | Lives on |
|---|---|
| Game state: health, inventory, score, ownership | **Server** |
| Game logic: damage, purchases, spawning, scoring | **Server** |
| Validation and anti-cheat | **Server** |
| Input, camera, local UI, visual feedback | Client |

Every value that arrives from a client is a **request**. Validate type, then
range, then ownership, before it changes anything:

```lua
remote.OnServerEvent:Connect(function(player: Player, target: unknown)
	if typeof(target) ~= "Vector3" then return end
	local char = player.Character
	if not char or not char.PrimaryPart then return end
	if (target - char.PrimaryPart.Position).Magnitude > MAX_REACH then return end
	-- only now is it a fact
end)
```

The exception worth naming: movement in a fast first-person game is usually
client-authoritative because server-authoritative movement feels awful. That is
a deliberate, documented trade, not an oversight - but it means the *consequences*
of movement (scoring, elimination, rewards) must stay on the server.

---

## Start a project

```bash
python ~/.claude/skills/roblox-code/scripts/new_project.py "Coin Dash" \
    --dir ~/Projects/CoinDash
cd ~/Projects/CoinDash
rokit install && wally install
python ~/.claude/skills/roblox-code/scripts/check.py
```

That last command must print **all gates green** before any game code is written.
Verified on a clean scaffold: rojo build, 3 tests, selene and stylua all pass.
A scaffold that cannot clear its own gates hides the first real failure behind
noise, so step 0 of every build order is "the gates are green with nothing in
the game yet".

What the scaffold gives you: a pinned `rokit.toml` (Roxo 7.7.0+roxo.1 under both
`roxo` and `rojo`, wally 0.3.2,
selene 0.32.0, stylua 2.6.0, lune 0.11.0), Signal + Trove +
Fusion 0.3.0 + Scribe 2.6.1 (and **no service framework** - see above), the boot
pair (both require the Scribe bundle and run `Core/Lifecycle` over an explicit
module list), `Network.luau`, `GameConfig` (with `Data` settings),
`Data/GameData.luau`, the `ScribeFusion` bridge, `UIController` (mounts
`src/client/UI/*` pages, which compose components from
`src/shared/UI/Components/`), an example Service and Controller in the plain-module
shape, `Core/Health` and `Core/Lifecycle` each with its own spec, the headless
runner, `LIBDOCS/`, and a build stamp in both boot scripts. Verified green on
2026-12-15 (8 specs, including the five that pin the Init/Start ordering).

**Rokit only.** Rokit reads `rokit.toml` first, so a stray `aftman.toml` is
silently ignored - that is how selene and stylua went "missing" on a project
whose Rojo-default `rokit.toml` listed only rojo and wally. The scaffolder
deletes any `aftman.toml` it finds. Add a tool with `rokit add <owner/repo>`.

**Lune 0.10+ require rule.** `require` resolves relative to the REQUIRING FILE
and needs a `./`, `../` or `@` prefix. The runner (`lune/test.luau`) therefore
requires `../tests/<x>.spec`, and specs require `../src/shared/Core/<X>`.

---

## Check it

```bash
python ~/.claude/skills/roblox-code/scripts/check.py            # all gates
python ~/.claude/skills/roblox-code/scripts/check.py --fix      # let stylua rewrite
python ~/.claude/skills/roblox-code/scripts/check.py --skip-lint  # build + tests only
```

`rojo build` is the single highest-value command in Roblox development and it is
under-used: it parses every file and assembles the whole tree in about a second,
so it catches a syntax error, a bad `$path`, a file Rojo will not accept, and a
malformed instance file, all without Studio open.

---

## Writing a Core module and its spec

This is the shape that makes the gates worth having. Rules go in, Instances stay
out, and the spec pins the *intent*, not the implementation:

```lua
-- src/shared/Core/Flock.luau
-- Positions come in as flat x/z scalars, NOT Vector3. See the rule below.
function Flock.strays(xs: { number }, zs: { number }, cx: number, cz: number, radius: number): { number }
```

```lua
-- tests/Flock.spec.luau
local Flock = require("../src/shared/Core/Flock")

return {
	["a sheep exactly on the radius is not a stray"] = function()
		-- The boundary is the whole question: off by one here means the wolf
		-- takes a sheep the player was told was safe.
		assert(#Flock.strays({ 10 }, { 0 }, 0, 0, 10) == 0)
	end,
}
```

**Core modules take plain numbers, not Roblox datatypes.** Measured: `Vector3`
and `CFrame` are not globals in Lune, so a Core module that uses them cannot be
required by a spec at all. `require("@lune/roblox")` does provide them, but
importing it into the module under test defeats the point of Core being pure.
Pass `(x, y, z)` scalars across the boundary and build the `Vector3` at the edge,
in the Service or Controller. Every Core module on the reference project follows
this and it is the reason the suite runs at all.

A spec that restates the implementation is worth nothing. A spec that pins the
boundary a designer argued about is worth the whole suite.

More patterns, including the Service and Controller shapes and the Network
transport: `references/patterns.md`.

---

## The traps that cost real days

Full detail with symptoms in `references/traps.md`. The short list, because
knowing these exist is most of the value:

**A remote payload has THREE ends.** Sender, server relay, receiver. Change the
arguments at one and the untouched middle silently drops every packet - no error
anywhere. Grep the arity across all three before believing a fix.

**Two Rojo/Roxo connections duplicate every new file.** Two plugin connections create
each new ModuleScript twice - and because the boot requires modules **by name**
(`script.Services.FlakService`), a doubled folder hands `require` two identical
children of that name and it picks one. Your edit can be in the other one, and the
symptom is "the edit did nothing", not "there is a duplicate file". One server,
one connect. With Roxo, `roxo sessions` before starting a server, and
`clientCount` must be 1.

**ROJO OWNS ITS SUBTREE. A RUNTIME CHILD OF ONE IS DELETED ON THE NEXT CONNECT.**
Anything that must survive a sync has to live in the SOURCE Rojo serves - not in
code that creates it at runtime. This is not intermittent; it is what
reconciliation *is*. Measured 2026-09-09: a service dressed the map at runtime,
replacing 897 prop boxes with MeshParts. It worked - correct kinds, correct
placement, the map finally looked like a map. Then Rojo reconnected and every
tree vanished, because `Workspace.Map` is sourced from a file, and 897 instances
that are in the game and in no source file are, correctly, stale instances to
remove. It reads exactly like "Rojo is broken" and it is the opposite.

The trap underneath it: **`MeshId` is not settable from a Rojo `.model.json`
property table**, which is what pushes people to a runtime step in the first
place. The way out is not runtime - it is `.rbxmx`, Roblox's own XML model
format, where `MeshId` and `TextureID` are ordinary `<Content>` properties:

```xml
<Item class="MeshPart" referent="RBX1"><Properties>
  <Vector3 name="InitialSize"><X>5</X><Y>8.2</Y><Z>5</Z></Vector3>
  <Vector3 name="size"><X>10</X><Y>16.4</Y><Z>10</Z></Vector3>
  <Content name="MeshId"><url>rbxassetid://YOUR_MESH_ID</url></Content>
  <Content name="TextureID"><url>rbxassetid://YOUR_IMAGE_ID</url></Content>
</Properties></Item>
```

`InitialSize` is the mesh's NATURAL size and is what Roblox scales `size`
against; omit it and the mesh is stretched by whatever the importer guessed.
And **edit an rbxmx with an XML parser, never a regex** - a part carrying a
PointLight has a nested `<Item>`, so a flat scan produces unbalanced XML.
`rojo build` catches that, and is the reason to run it after any file rewrite.

**Rojo silently drops a `Position` property.** It does not serialize, so a generated
`.model.json` that places parts with it stacks the whole map at the origin, with every gate
and a live play green (2026-10-31). Use `CFrame`. `check.py` now fails on it
(`check_placement.py`). The only other detector is a screenshot.

**One bad item must not stop a service tick.** A bare `while true` loop dies on its first
error, and a guarded one still aborts everything after the bad item, every tick. A dummy that
lost a limb left 18 of 23 stuck on the ground for the rest of a session. Guard the loop and
audit each item.

**`ScaleTo` is a `Model` method, not a `MeshPart` one.** A MeshPart scales by
setting `.Size`. `clone:ScaleTo(n)` on a MeshPart throws on the first one it
touches - and no static check sees it, because it is a runtime member lookup.

**An established TCP connection is not a synced session.** An unaccepted "Would
you like to connect?" prompt blocked syncing for an entire session while
everything looked connected. That is what the build stamp in the boot scripts is
for: if that exact line is not in Output, Studio is not running your code and no
edit you make can possibly matter. Roxo auto-connect removes the prompt, and
`roxo status --require-studio` reports a live subscription honestly, but the
build stamp and `verify_sync.py` are still the proof.

**A field and a method sharing a name are one slot.** `service.Foo` and
`service:Foo()` collide, so a caller asking for data gets a function. Silent,
type-checks fine.

**A `services` lookup for a module you never listed returns nil.** There is no
folder scanning to save you: `services.Foo` is nil unless `Foo` is in the boot
list, and the failure is a nil index three layers away.

**A bare `pcall` hides the throw.** Always capture and warn the error, or the
failure becomes invisible and you debug the wrong layer for an hour.

**A grounded Humanoid brakes scripted velocity to a stop.** Setting WalkSpeed to
0 is itself a brake, and `ChangeState(Freefall)` loses to the 240Hz state
machine. `SetStateEnabled(Running, false)` with a guaranteed restore is the only
thing that holds.

**`execute_luau` drops all output if the script yields.** Split it into two
calls, or schedule with `task.delay` and return immediately.

**A verifier that cannot find its target must FAIL, not pass.** A check scoped to
the wrong name reported green while 361 defects shipped underneath it. "Not
found" is a failure result.

**Silent runtime traps, each green on every gate** (full detail in `traps.md`):
create every remote at server start and never wire input after a network wait; a
remote fired before any listener goes to the FIRST handler only, so replay State
from one module; `Start` runs one at a time, so a controller that yields in Start
stalls every controller after it - wait in `Init`, or `task.spawn`, or expose a
`Ready()`, and a lookup must never cache a miss; a weak table keyed by
Instances loses live entries; a ragdoll steered by writing every limb's velocity
goes rigid (steer the core); and an `execute_luau` loop whose replacement contains
its search text freezes Studio for good. Never bind an action to right click: it
turns the camera (`references/input.md`).

---

## Anti-patterns

| Anti-pattern | Why it bites | Instead |
|---|---|---|
| `wait()`, `spawn()`, `delay()` | Deprecated scheduler, imprecise | `task.wait/spawn/delay/defer` |
| A number hardcoded in a Service | Balance passes become code changes | `src/shared/Config/` |
| Remote names as bare strings | Typos fail silently | Declared in `Network.luau`, typed |
| Knit, or any DI/service framework | Archived 2024; costs types and intellisense for a locator you can write in 30 lines | Plain Module + `Lifecycle.run` |
| Client-stored state | Exploitable by definition | Server |
| `require` inside a loop | Repeated resolution | Cache the reference |
| Deep `require` chains between siblings | Circular dependency hell | Siblings handed in as `services.X` |
| Calling another service in `Init` | It may not have run yet | `Start` |
| Unbounded `RunService.Heartbeat` work | Frame cost scales with players | Budget it, or use tags |

---

## Reference files

Read the one that matches the job before writing that code. Each follows the rules above; where
its source disagreed, it says so and this skill wins.

- `references/patterns.md` - layout, Service and Controller shapes, `Network` (typed remotes), Core + spec, Trove.
- `references/traps.md` - the silent failures in full, with symptoms.
- `references/datastores.md` - any save/load code, or when saves load twice, lose data, duplicate
  after a teleport, or throttle: session locking, `UpdateAsync`, `BindToClose`, retry, budgets,
  ordered-store leaderboards.
- `references/simulator-economy.md` - upgrade prices, income per second, rebirths, offline pay,
  big-number display, paid egg odds. Ships `snippets/EconomyMath.luau` + its spec.
- `references/physics-and-ownership.md` - anything unanchored, hit detection, collision groups,
  BodyMover migration, and who owns an assembly (and what an exploiter can do with it).
- `references/roblox-official-skills.md` - which Roblox `rbx-*` skill to load when, and the limits.
- `references/performance.md` - lag, stutter, memory growth, "optimise this": measure-first
  triage, MicroProfiler, Script Profiler, Developer Console, StreamingEnabled, pooling, network.

Gameplay systems (added 2026-12-02; each ships snippets proven green in a fresh scaffold, none yet
played in a live server, so the play matrix still decides):

- `references/npc-ai.md` - NPCs, enemies, pets, and BOTS that stand in for players (rule: a
  game that needs other people fills with bots): FSM vs utility, pathfinding (8 s MoveTo timeout,
  Blocked, stuck), server ownership, think budget by distance, crowd rigs, perception with
  hysteresis. Ships `NpcBrain.luau` + spec, `NpcConfig.luau`, `NpcService.luau`.
- `references/purchases.md` - developer products and game passes: ProcessReceipt that grants
  exactly once (PurchaseId saved under the session lock before PurchaseGranted). Ships
  `ReceiptLedger.luau` + spec and `Purchases.server.luau`. Then run Roblox's
  `rbx-process-receipt-misuse` over it.
- `references/text-filtering.md` - ANY player-written text another player sees (pet names, signs,
  nametags): fail-closed filtering, TextChatService rules. Unfiltered text gets a game removed.
  Ships `TextFilter.luau`.
- `references/teleport.md` - lobby to round server (`TeleportOptions.ReservedServerId`;
  `ReserveServer` is deprecated), parties, untrusted teleport data, capped retries, MemoryStore
  matchmaking. Ships `Matchmaking.luau` + spec and `MatchService.luau`.
- `references/game-feel.md` - hit-stop, shake, FOV punch, flash and knockback in GAMEPLAY, with
  the player's shake/flash settings honoured. Ships `Juice` + `JuiceMath` (+ spec) + `FeelConfig`.
- `references/combat-timing.md` - a move's anticipation / active / recovery / cancel windows as
  data; the server validates hits against the active window. Ships `CombatWindows` (+ spec),
  `CombatConfig`, `CombatService`.
- `references/camera.md` - one gameplay camera driver: follow, shoulder, lock-on, recoil with no
  drift, hand-off to cutscene and VFX cameras. Ships `GameCamera`.
- `references/input.md` - actions, not keys: keyboard, gamepad and touch, PreferredInput
  switching, rebinding. Ships `InputActions`.

Copy controllers WITHOUT the `.client` suffix (`Juice.luau`, not `Juice.client.luau`): Rojo
makes a `.client` file a LocalScript, and the boot only `require`s ModuleScripts, so it would
never be loaded - silently.

---

## The type gate (luau-lsp), and what it will not fail on

`scripts/check_types.py` (run by `check.py`, about 3 s) generates `sourcemap.json`,
loads Roblox's current type definitions (cached in `defs/`, refreshed weekly) and
runs `luau-lsp analyze` over `src/`. It FAILS only on four classes, each one a real
bug every time it appeared in four real projects (2026-12-02):

| Class | Real example it caught |
|---|---|
| Unknown global | An obby connected `handleUseLifeRequest` 166 lines BEFORE its `local function` - the handler was nil |
| Unknown require | Another obby required `ReplicatedStorage.shared.Config`; the folder is `Shared` |
| DeprecatedApi | `Humanoid:LoadAnimation`, `wait()`, `SetPrimaryPartCFrame`, `Player:LoadCharacter` (message names the fix) |
| SyntaxError | anything that does not parse |

Every other type error is ADVISORY (counted, `check_types.py --verbose` lists
them). Do not turn them into failures: most are children found by name
(`char.HumanoidRootPart`) and library generics the analyzer cannot resolve,
40-150 per project. That includes a **wrong remote payload** - your typed
`Network` catches it as an advisory, so read `--verbose` when a remote misbehaves;
the gate will not stop the build for it.
Read the advisory list when hunting a bug; a "Key 'Postion' not found in external
type 'Part'" there is a typo. `lune/` and `tests/` are not type-checked (Lune
requires and globals are not Roblox ones); gate 2 proves them by running them.
`--skip-types` turns the gate off; needs `luau-lsp` (pinned in the scaffold's
rokit.toml, or `rokit add JohnnyMorganz/luau-lsp@1.70.1`).

---

## Roblox's own skills: load them, don't guess

The Studio MCP serves Roblox-written `rbx-*` skills (perf profiling, streaming
conversion, ProcessReceipt audit, device and network simulation, runtime
debugging, unit tests for Instance-touching modules, analytics, live configs,
Open Cloud, docs search). They hold the CURRENT engine facts; this skill holds
the workflow. `references/roblox-official-skills.md` says which to load at which
moment and where they stop. Rule of thumb: before using an API you are not sure
is current, load `rbx-docs-search`; before calling a bug or lag "fixed", load
`rbx-debug` / `rbx-perf-profiling` and measure.

---

## When Studio is finally involved

Sync by `~/.claude/skills/create-roblox-game/references/sync.md`: `roxo serve` (or the `roxo` MCP's
`roxo_serve_start`), `roxo wait --for studio`, and fall back to `rojo serve`
plus a manual Connect, then an MCP patch, only when the rung above has failed.
Then check the build stamp in Output. After that, the Studio MCP is for
inspection only: `get_script_source` to confirm what Studio actually holds,
`grep_scripts` to find call sites, `get_output_log` for errors.

Two things to know about the boundary:

- `execute_luau`'s `require` is **cached**, so a changed module keeps running the
  old code. Verify via `.Source`, not by re-requiring.
- Play mode can be READ (`execute_luau` on the Server/Client DataModel: instances,
  attributes, LogService; not module state), so probe it for facts. The seams and
  input traps are in `create-roblox-game/references/mcp.md` rule 5. A human
  playtest is still evidence a probe cannot replace - on a previous build, the only
  defect that mattered came from a playtest, not from any automated verification,
  because the test stage was not a faithful stand-in for a live player character.
  Every gate here runs in edit mode and answers "is it there", never "does it
  work".
- **Read the Output before the first playtest of a session** (`get_console_output`).
  A runtime error is invisible everywhere else: the game keeps running and the
  only symptom is something not appearing. One Output line named a defect that
  rounds of screenshot guessing had missed (2026-09-18).
- **The user may be testing in the same Studio.** `get_studio_state` before every
  `start_stop_play`; stop every playtest you started as soon as your checks finish;
  never stop one you did not start. When the user reports a feel bug mid-play, attach a
  passive input recorder instead of touching their session (`traps.md`).
