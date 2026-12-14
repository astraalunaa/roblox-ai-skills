#!/usr/bin/env python3
"""Scaffold a Roblox game project that is green on the first commit.

Emits the layout, the pinned Rokit toolchain, the boot pair (plain ModuleScript
services and controllers run through Shared/Core/Lifecycle - there is NO service
framework, see the note on Knit below), the typed Network transport, a Config
module, the
Scribe data bundle (player data + round state), the Fusion UI layer (a
Scribe->Fusion bridge, a UIController that mounts the pages roblox-ui generates
into src/client/UI), two pure Core modules with passing specs, the headless test
runner, and LIBDOCS/ for Fusion 0.3 and Scribe. `check.py` passes on a freshly
scaffolded project, which is the point:
step 0 of any build order is "the gates are green with nothing in the game yet",
and a scaffold that cannot clear its own gates hides the first real failure.

    new_project.py "Coin Dash" --dir ~/Projects/CoinDash

WHY THERE IS NO FRAMEWORK. Knit was archived on 2024-07-31, and its author's own
ARCHIVAL.md is the argument: services "can already work in this way out of the
box" as ModuleScripts, and Knit's design "cannot fully benefit from types, and
thus does not have good intellisense". A service locator also bought nothing
this pipeline needed - it already refuses Knit's remotes (Network.luau) and its
lifecycle is two ordered loops. So the scaffold ships the 30 lines instead:
Core/Lifecycle.luau, which runs every Init then every Start, in an explicit
order, and has a spec pinning that order.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

# Rokit, never Aftman. Rokit reads rokit.toml FIRST, so a project carrying both
# files silently ignores aftman.toml - measured 2026-11-07: a scaffold wrote its
# selene/stylua pins to aftman.toml next to Rojo's default rokit.toml, and every
# lint gate reported "Failed to find tool 'selene' in any project manifest".
ROKIT = """# {title} - pinned toolchain. Run `rokit install`.
# Add a tool with `rokit add <owner/repo>`; never keep an aftman.toml beside this.
[tools]
# Roxo is a drop-in Rojo with auto-connect and an MCP server. Pinned under both
# names so `rojo ...` keeps working. To go back to plain Rojo, set rojo to
# "rojo-rbx/rojo@7.7.1" and delete the roxo line.
roxo = "rbxrootx/roxo-mcp@7.7.0+roxo.1"
rojo = "rbxrootx/roxo-mcp@7.7.0+roxo.1"
wally = "UpliftGames/wally@0.3.2"
selene = "Kampfkarren/selene@0.32.0"
stylua = "JohnnyMorganz/StyLua@2.6.0"
lune = "lune-org/lune@0.11.0"
# Gate 7 (check_types.py): unknown global, bad require, deprecated API only.
luau-lsp = "JohnnyMorganz/luau-lsp@1.70.1"
"""

WALLY = """[package]
name = "{scope}/{pkg}"
version = "0.1.0"
registry = "https://github.com/UpliftGames/wally-index"
realm = "shared"

[dependencies]
Signal = "sleitnick/signal@2.0.3"
Trove = "sleitnick/trove@1.8.0"
Fusion = "elttob/fusion@0.3.0"
Scribe = "ericplane/scribe@2.6.1"
TypedRemote = "sleitnick/typed-remote@1.0.0"
"""

SELENE = """std = "roblox"

[rules]
unused_variable = "warn"
deprecated = "deny"
shadowing = "warn"
"""

STYLUA = """column_width = 100
indent_type = "Tabs"
quote_style = "AutoPreferDouble"
"""

LUAURC = """{
  "languageMode": "strict"
}
"""

GITIGNORE = """Packages/
ServerPackages/
DevPackages/
*.rbxlx.lock
sourcemap.json
"""

# selene must not lint vendored or generated code it cannot fix.
# Generated Fusion pages (roblox-ui) are rebuilt from a spec, never edited, so
# linting or reformatting them only produces noise nobody can act on.
SELENE_EXCLUDE = "exclude = [\"Packages/*\", \"src/client/UI/*\", \"src/shared/UI/Components/*\"]\n"
STYLUAIGNORE = "src/client/UI/\nsrc/shared/UI/Components/\n"

PROJECT = {
    "name": "",
    # Roxo: the Studio plugin attaches by itself, but only to a place listed in
    # servePlaceIds (add the ids once the place is published).
    "autoConnect": "matching",
    "tree": {
        "$className": "DataModel",
        "ReplicatedStorage": {
            "Packages": {"$path": "Packages"},
            "Shared": {"$path": "src/shared"},
        },
        "ServerScriptService": {"Server": {"$path": "src/server"}},
        "StarterPlayer": {
            "StarterPlayerScripts": {"Client": {"$path": "src/client"}}
        },
        "Workspace": {"$properties": {"FilteringEnabled": True}},
        "Lighting": {"$properties": {"Technology": "Future"}},
    },
}

SERVER_BOOT = '''--!strict
-- {title} - server entry point.
--
-- There is no framework. A Service is a plain ModuleScript returning a table
-- with a Name and optional Init/Start functions. This file lists them in
-- dependency order; Lifecycle runs every Init, then every Start.

local ReplicatedStorage = game:GetService("ReplicatedStorage")

local Lifecycle = require(ReplicatedStorage.Shared.Core.Lifecycle)

-- Scribe boots on require: player data loads, ServerStore replicates. Require it
-- BEFORE services start so every service can WaitForData.
require(ReplicatedStorage.Shared.Data.GameData)

-- DEPENDENCY ORDER. A Service may use anything ABOVE it in Start(); nothing
-- below it, and nothing at all in Init. Adding a service means adding a line
-- here, which is the point: the order is a fact you can read, not an accident
-- of folder enumeration.
Lifecycle.run({{
\trequire(script.Services.ExampleService),
}})

-- BUILD STAMP. If this exact line is not in Output on Play, Studio is NOT
-- running the code on disk. Check the Rojo plugin is actually CONNECTED
-- and syncing before debugging anything else - an established connection
-- is not the same as an accepted one.
print("[{title}] Server started - BUILD scaffold-1")
'''

CLIENT_BOOT = '''--!strict
-- {title} - client entry point.
--
-- Same shape as the server: plain Modules with Name/Init/Start, listed in
-- dependency order. Controllers own input and display, never game state.

local ReplicatedStorage = game:GetService("ReplicatedStorage")

local Lifecycle = require(ReplicatedStorage.Shared.Core.Lifecycle)

-- The client half of Scribe MUST be required or no data ever arrives.
require(ReplicatedStorage.Shared.Data.GameData)

Lifecycle.run({{
\trequire(script.Controllers.ExampleController),
\t-- UIController LAST: it binds every other controller's State into pages.
\trequire(script.Controllers.UIController),
}})

-- BUILD STAMP - see the note in the server boot.
print("[{title}] Client started - BUILD scaffold-1")
'''

NETWORK = '''--!strict
-- Network - every remote in the game, in ONE typed table.
--
-- TypedRemote (sleitnick/typed-remote) gives each entry a payload type, so a
-- wrong argument at the call site is a type error and OnClientEvent /
-- OnServerEvent callbacks receive the right parameters instead of `unknown`.
--
-- Typing is a COMPILE-TIME cast of an Instance, not validation. The types are
-- erased at runtime and a client can send anything it likes, so the server
-- still checks every payload: type, then range, then ownership (ExampleService
-- shows the shape).
--
-- Nothing reflects over a folder and no framework creates remotes. The server
-- makes the folder and its remotes once, at boot; the client waits for the
-- folder. Every remote is DECLARED RIGHT HERE and nowhere else, with a comment
-- saying who sends it, who receives it, and why it is not its neighbour.

local ReplicatedStorage = game:GetService("ReplicatedStorage")
local RunService = game:GetService("RunService")

local TypedRemote = require(ReplicatedStorage.Packages.TypedRemote)

local FOLDER_NAME = "{slug}Network"
local CLIENT_WAIT_SECONDS = 10

--- The parent every remote lives under. Server creates it; client waits for it.
--- Passing the folder to TypedRemote.parent is not optional: its default parent
--- is TypedRemote's own script, which would bury the remotes inside Packages/.
local function remoteParent(): Instance
	if RunService:IsServer() then
		local existing = ReplicatedStorage:FindFirstChild(FOLDER_NAME)
		if existing then
			return existing
		end
		local created = Instance.new("Folder")
		created.Name = FOLDER_NAME
		created.Parent = ReplicatedStorage
		return created
	end
	local found = ReplicatedStorage:WaitForChild(FOLDER_NAME, CLIENT_WAIT_SECONDS)
	-- The one deliberate error in the client boot. Without the folder no typed
	-- remote can exist, and a silent nil table would fail much later, somewhere
	-- unrelated. Name the cause once, here.
	assert(
		found,
		`[Network] no {{FOLDER_NAME}} replicated after {{CLIENT_WAIT_SECONDS}}s - is the server boot erroring?`
	)
	return found
end

-- TypedRemote's exported types do not survive Wally's alias module (the alias
-- returns the inner module; it does not re-export its types), so the three
-- shapes are restated here ONCE, in a dozen lines. Every remote below is
-- checked against them, in this project and in Studio. Keep them in step if
-- typed-remote ever changes.
type Event<T...> = Instance & {{
	OnClientEvent: RBXScriptSignal<(T...) -> ()>,
	OnServerEvent: RBXScriptSignal<(Player, T...) -> ()>,
	FireClient: (self: Event<T...>, player: Player, T...) -> (),
	FireAllClients: (self: Event<T...>, T...) -> (),
	FireServer: (self: Event<T...>, T...) -> (),
}}

type UnreliableEvent<T...> = Event<T...>

type Function<T... = (), R... = ()> = Instance & {{
	OnServerInvoke: ((player: Player, T...) -> R...)?,
	InvokeServer: (self: Function<T..., R...>, T...) -> R...,
}}

-- RF = RemoteFunction, RE = RemoteEvent, URE = UnreliableRemoteEvent.
-- selene: allow(unused_variable) -- RF and URE are used by the commented
-- examples below; delete this line with them.
local RF, RE, URE = TypedRemote.parent(remoteParent())

local Network = {{
	-- client -> server: a string, capped by the handler. Proves the round trip;
	-- delete it once a real remote exists. If you need a reply you must wait
	-- for, that is a RemoteFunction (see RF below), not this.
	Ping = RE("Ping") :: Event<string>,

	-- server -> all clients, unreliable: visual only (impact sparks, hit
	-- flash). URE<T...>("Name") drops late packets on purpose - never gameplay.
	-- Impact = URE("Impact") :: UnreliableEvent<Vector3>,
}}

-- A RemoteFunction, when a client genuinely needs an answer before continuing.
-- The caller YIELDS until the server returns: give it a timeout at the call
-- site, rate-limit it on the server, and never use it to change state.
--   server: Network.GetServerTime.OnServerInvoke = function(player) return ... end
--   client: local ok, t = pcall(function() return Network.GetServerTime:InvokeServer() end)
-- Network.GetServerTime = RF("GetServerTime") :: Function<(), (number)>

table.freeze(Network)

return Network
'''

CONFIG = '''--!strict
-- GameConfig - every tunable in the game, in one place.
--
-- A number that a designer might want to change must live here, never inline in
-- a Service or Controller. This is what makes a balance pass a data edit.

export type Config = {{
\tRespawnSeconds: number,
\tMaxPlayers: number,
\tData: {{
\t\tProfileStoreIndex: string,
\t\tProfileKeyPrefix: string,
\t\tStudioMode: "Live" | "Mock" | "NoSave",
\t}},
}}

local GameConfig: Config = {{
\tRespawnSeconds = 3,
\tMaxPlayers = 4,
\t-- Scribe persistence. Bump the store index only with a migration plan.
\tData = {{
\t\tProfileStoreIndex = "{slug}_v1",
\t\tProfileKeyPrefix = "PLAYER_",
\t\t-- Studio and MCP test runs never touch real DataStores. Set "Live" only
\t\t-- for a deliberate save test in a dev experience.
\t\tStudioMode = "Mock",
\t}},
}}

return GameConfig
'''

CORE = '''--!strict
-- Health - a worked example of what belongs in Core: pure functions over
-- numbers and tables, no Instances, no services, no yielding.
--
-- If a rule can be written without touching an Instance, it MUST be, because
-- that is what makes it testable when play-mode introspection is unreachable.
-- Delete this module once the game has real ones - but keep the shape.

local Health = {{}}

--- Clamp a damage application. Returns the new health, never below zero.
function Health.applyDamage(current: number, amount: number, max: number): number
\tif amount <= 0 then
\t\treturn math.clamp(current, 0, max)
\tend
\treturn math.clamp(current - amount, 0, max)
end

--- Fraction of maximum, for a health bar. Guards a zero max rather than
--- returning inf, because a UI reading inf is a crash and a UI reading 0 is a
--- visible bug.
function Health.fraction(current: number, max: number): number
\tif max <= 0 then
\t\treturn 0
\tend
\treturn math.clamp(current / max, 0, 1)
end

return Health
'''

SPEC = '''--!strict
-- Spec files are required BY the runner, so this path is relative to tests/.
local Health = require("../src/shared/Core/Health")

return {{
\t["damage never drops below zero"] = function()
\t\tassert(Health.applyDamage(10, 999, 100) == 0, "expected a floor at 0")
\tend,

\t["negative damage cannot heal"] = function()
\t\tassert(Health.applyDamage(50, -25, 100) == 50, "negative damage must be inert")
\tend,

\t["fraction guards a zero maximum"] = function()
\t\t-- The interesting case: 0/0 is nan and nan silently poisons every UI it
\t\t-- reaches, so this must be 0 and not merely "not an error".
\t\tassert(Health.fraction(0, 0) == 0, "expected 0, not nan")
\tend,
}}
'''

LIFECYCLE = '''--!strict
-- Lifecycle - the whole "framework", and it is 30 lines.
--
-- Knit was archived on 2024-07-31. Its author's ARCHIVAL.md says why, and it is
-- the design brief for this file: services "can already work in this way out of
-- the box" as ModuleScripts, and Knit "cannot fully benefit from types, and thus
-- does not have good intellisense". Nothing here reflects over a folder, injects
-- a proxy or builds a locator - the boot lists the modules in order and this
-- runs them.
--
-- The one rule worth enforcing, enforced once, with a spec: EVERY Init runs
-- before ANY Start. A service that reaches another service in Init gets a
-- half-built one, and that failure is invisible until something unrelated breaks.
--
--   Lifecycle.run({ require(script.Services.FlockService), ... }) -> services
--
-- A module is `{ Name: string, Init: ((services) -> any)?, Start: ((services) -> any)? }`
-- plus whatever else it wants on its own table. A return value is allowed and
-- ignored, which is also why pcall's (ok, err) pair types cleanly here.

export type Services = { [string]: any }

export type Module = {
\tName: string,
\tInit: ((services: Services) -> any)?,
\tStart: ((services: Services) -> any)?,
}

local Lifecycle = {}

local function fail(module: Module, phase: string, err: any): never
\terror(`[Lifecycle] {module.Name}.{phase} failed: {err}`, 0)
end

--- Run every module's Init, then every module's Start, in the order given.
--- Returns the name -> module table that every module was handed.
function Lifecycle.run(modules: { Module }): Services
\tlocal services: Services = {}
\tfor _, module in modules do
\t\tlocal name = module.Name
\t\t-- "Not found" must never pass quietly: a module with no Name would be
\t\t-- unreachable by every other module and silently never called.
\t\tassert(type(name) == "string" and name ~= "", "[Lifecycle] a module has no Name")
\t\tassert(services[name] == nil, `[Lifecycle] two modules are both named {name}`)
\t\tservices[name] = module
\tend

\tfor _, module in modules do
\t\tlocal init = module.Init
\t\tif init then
\t\t\tlocal ok, err = pcall(init, services)
\t\t\tif not ok then
\t\t\t\tfail(module, "Init", err)
\t\t\tend
\t\tend
\tend

\tfor _, module in modules do
\t\tlocal start = module.Start
\t\tif start then
\t\t\tlocal ok, err = pcall(start, services)
\t\t\tif not ok then
\t\t\t\tfail(module, "Start", err)
\t\t\tend
\t\tend
\tend

\treturn services
end

return Lifecycle
'''

LIFECYCLE_SPEC = '''--!strict
-- Pins the ONE thing Lifecycle exists to guarantee. If this suite is green, the
-- ordering is a fact rather than a comment.
local Lifecycle = require("../src/shared/Core/Lifecycle")

local function recorder(name: string, log: { string })
\treturn {
\t\tName = name,
\t\tInit = function()
\t\t\ttable.insert(log, `{name}:Init`)
\t\tend,
\t\tStart = function()
\t\t\ttable.insert(log, `{name}:Start`)
\t\tend,
\t}
end

return {
\t["every Init runs before any Start"] = function()
\t\tlocal log = {}
\t\tLifecycle.run({ recorder("A", log), recorder("B", log) })
\t\tassert(table.concat(log, ",") == "A:Init,B:Init,A:Start,B:Start")
\tend,

\t["a module can see every other module, even ones listed after it"] = function()
\t\tlocal saw = false
\t\tLifecycle.run({
\t\t\t{
\t\t\t\tName = "First",
\t\t\t\tStart = function(services)
\t\t\t\t\tsaw = services.Second ~= nil
\t\t\t\tend,
\t\t\t},
\t\t\t{ Name = "Second" },
\t\t})
\t\tassert(saw, "registration must be complete before Start")
\tend,

\t["a module with no Name is refused"] = function()
\t\t-- Silent is the failure mode being prevented: an unnamed module is
\t\t-- reachable by nothing and would simply never be called.
\t\tlocal ok = pcall(Lifecycle.run, { {} :: any })
\t\tassert(not ok, "expected an assertion")
\tend,

\t["two modules with one Name are refused"] = function()
\t\tlocal ok = pcall(Lifecycle.run, { { Name = "A" }, { Name = "A" } })
\t\tassert(not ok, "expected an assertion")
\tend,

\t["a failing Init names the module and the phase"] = function()
\t\tlocal ok, err = pcall(Lifecycle.run, {
\t\t\t{
\t\t\t\tName = "Broken",
\t\t\t\tInit = function()
\t\t\t\t\terror("boom")
\t\t\t\tend,
\t\t\t},
\t\t})
\t\tassert(not ok)
\t\tassert(string.find(tostring(err), "Broken.Init", 1, true), `expected a named failure, got {err}`)
\tend,
}
'''

SERVICE = '''--!strict
-- ExampleService - the shape every server Service takes.
--
-- A Service is a plain ModuleScript returning a table: a Name, optional Init and
-- Start functions, and whatever state and methods it wants. There is no base
-- class, no registration and no service locator - the boot lists the module and
-- Lifecycle hands every module the same `services` table.
--
-- The server owns game state. Anything a client sends is a REQUEST, validated
-- here before it changes anything.

local ReplicatedStorage = game:GetService("ReplicatedStorage")

local Network = require(ReplicatedStorage.Shared.Network)

local ExampleService = {{
\tName = "ExampleService",
}}

--- Init: construct what other modules will look for. Remotes go here so they
--- exist before any client asks for them. Do NOT call another service from Init
--- - its Init may not have run yet, and its Start certainly has not.
function ExampleService.Init(_services: any)
\tExampleService._ping = Network.Ping
end

--- Start: everything on the list has run Init, so other services are safe to
--- use now. Cross-service calls belong here and nowhere earlier.
function ExampleService.Start(_services: any)
\tlocal ping = ExampleService._ping
\tping.OnServerEvent:Connect(function(player: Player, payload: string)
\t\t-- The type above is documentation, NOT a check: TypedRemote casts an
\t\t-- Instance, and an exploiter can fire any value at it. Validate every
\t\t-- client input anyway - type first, then range, then ownership.
\t\tif type(payload) ~= "string" or #payload > 64 then
\t\t\treturn
\t\tend
\t\tprint(`[ExampleService] {{player.Name}} says {{payload}}`)
\tend)
end

return ExampleService
'''

CONTROLLER = '''--!strict
-- ExampleController - the shape every client Controller takes.
--
-- Identical to a Service: a plain ModuleScript with a Name and optional
-- Init/Start, listed in the client boot. Clients own input and display. They
-- ask; they never decide.
--
-- UI CONTRACT: a controller exposes `State`, a table of Fusion StateObjects
-- (read-only to UI) holding RAW values - numbers, booleans, ids - never
-- formatted text. UIController passes them to the generated pages as props.
-- Writes happen only inside the controller. Actions return {{ Ok, Code }}.

local ReplicatedStorage = game:GetService("ReplicatedStorage")

local Fusion = require(ReplicatedStorage.Packages.Fusion)
local Network = require(ReplicatedStorage.Shared.Network)
local GameData = require(ReplicatedStorage.Shared.Data.GameData)
local ScribeFusion = require(script.Parent.Parent.Vendor.ScribeFusion)

local scope = Fusion.scoped(Fusion)
local useScribe = ScribeFusion(Fusion, scope)

-- Player data (Scribe template) and round state (Scribe ServerStore), as Fusion state.
local wins = useScribe(GameData.Client.Wins)
local phase = useScribe(GameData.Client.ServerStore.Phase)

local ExampleController = {{
\tName = "ExampleController",
\tState = {{
\t\tWins = wins :: Fusion.StateObject<number>,
\t\tPhase = phase :: Fusion.StateObject<string>,
\t}},
}}

function ExampleController.Start(_services: any)
\t-- No lookup, no nil check: Network built this table at require time, so the
\t-- entry exists and its payload type is known. (If the server boot failed,
\t-- Network already errored at require naming that, once.)
\tNetwork.Ping:FireServer("hello")

\t-- Server -> this client. OnClientEvent carries no Player argument, because
\t-- the client already knows who it is.
\t-- Network.Impact.OnClientEvent:Connect(function(position: Vector3)
\t--\tspawnImpact(position)
\t-- end)
end

return ExampleController
'''

GAMEDATA = '''-- GameData - the ONE Scribe bundle: persistent player data, per-match session
-- values and the replicated round state (ServerStore). Required by both boots.
--
--   server: require(GameData).Server     client: require(GameData).Client
--
-- Rules (LIBDOCS/scribe.md):
--   - Saved fields are plain declarators. Per-match values are Scribe.Session(...)
--     so they are never written to a DataStore.
--   - Scribe.Shared(...) replicates to EVERY client - keep it small and slow.
--   - Round/match state shared by all players lives in ServerStore, written only
--     by server Services.
--   - Client -> server requests that change data are Data.Command handlers, not
--     RemoteEvents. Network.luau stays for transient gameplay events (effects, feeds).

local ReplicatedStorage = game:GetService("ReplicatedStorage")
local RunService = game:GetService("RunService")

local Scribe = require(ReplicatedStorage.Packages.Scribe)
local Config = require(ReplicatedStorage.Shared.Config.GameConfig)

local template = {{
\tWins = Scribe.Int(0, {{ Min = 0 }}),
}}

return Scribe({{
\tTemplate = template,
\tProfileStoreIndex = Config.Data.ProfileStoreIndex,
\tProfileKeyPrefix = Config.Data.ProfileKeyPrefix,
\tMode = if RunService:IsStudio() then Config.Data.StudioMode else "Live",
\tServerStore = {{
\t\tPhase = Scribe.Enum("Waiting", {{ "Waiting", "Playing", "Ended" }}),
\t}},
\tMigrations = {{}},
}})
'''

SCRIBE_FUSION = '''--!strict
-- ScribeFusion - Scribe accessor -> Fusion 0.3 Value, kept in sync.
--
--   local useScribe = ScribeFusion(Fusion, scope)
--   local coins = useScribe(GameData.Client.Coins)   -- a Fusion Value
--
-- One Value per accessor, written from accessor.Observe (fires now and on every
-- change). The disconnect is registered in the scope, so doCleanup(scope) stops
-- it. Expose the result as StateObject<T>: UI reads it, never sets it.
-- (Fusion is taken for parity with Scribe's own bridge signature; the scope
-- already carries its methods.)

-- Scribe accessors observe with ONE argument: accessor:Observe(fn) returns the
-- disconnect function. (A two-argument signature here types as an argument-count
-- mismatch — luau-lsp catches it.)
type Accessor = {{ Observe: ((value: any) -> ()) -> () -> () }}

return function(_Fusion: any, scope: any)
\treturn function(accessor: any, initial: any?)
\t\tlocal value = scope:Value(initial)
\t\tlocal disconnect = (accessor :: Accessor).Observe(function(v)
\t\t\tvalue:set(v)
\t\tend)
\t\ttable.insert(scope, disconnect)
\t\treturn value, disconnect
\tend
end
'''

UI_CONTROLLER = '''--!strict
-- UIController - mounts every generated Fusion page under PlayerGui.
--
-- Pages are GENERATED by the roblox-ui skill (`ui_build.py --target fusion`)
-- into src/client/UI/<Page>.luau. Never hand-edit them: change the spec and
-- rebuild. Each page is `function(props, scope) -> (ScreenGui, scope)`, and every
-- dynamic label is a prop listed in the page's `-- @unbound:` header.
--
-- Bind each prop HERE, to a controller's State (or a Computed over it that does
-- the formatting). A prop left unbound renders "<unbound>" in game and fails
-- verify_framework_bindings.py - that is deliberate.
--
-- This controller is listed LAST in the client boot, so every other controller
-- has already run Init and is present in `services`.

local Players = game:GetService("Players")
local ReplicatedStorage = game:GetService("ReplicatedStorage")

local Fusion = require(ReplicatedStorage.Packages.Fusion)
-- Runtime half of roblox-ui's SCALE page layout (aspect clamp, margins, strokes,
-- text caps, phone DeviceScale). Fit AFTER parenting: AbsoluteSize is 0 before.
local ScaleLayout = require(ReplicatedStorage.Shared.UI.ScaleLayout)

local UIController = {{
\tName = "UIController",
}}

local scope = Fusion.scoped(Fusion)

-- PageName -> props builder. `services` is the same table every module got, so
-- a controller is reached as services.RoundController - no locator call.
local function buildProps(_services: any): {{ [string]: {{ [string]: any }} }}
\t-- local Round = services.RoundController
\treturn {{
\t\t-- Hud = {{
\t\t--\tTimerLabel = scope:Computed(function(use)
\t\t--\t\tlocal s = use(Round.State.SecondsRemaining)
\t\t--\t\treturn string.format("%d:%02d", s // 60, s % 60)
\t\t--\tend),
\t\t-- }},
\t}}
end

function UIController.Start(services: any)
\tlocal uiFolder = script.Parent.Parent:FindFirstChild("UI")
\tif not uiFolder then
\t\treturn
\tend
\tlocal playerGui = Players.LocalPlayer:WaitForChild("PlayerGui")
\tlocal props = buildProps(services)
\tfor _, module in uiFolder:GetChildren() do
\t\tif not module:IsA("ModuleScript") then
\t\t\tcontinue
\t\tend
\t\t-- A broken page costs that page, never the client.
\t\tlocal ok, err = pcall(function()
\t\t\tlocal page = require(module) :: any
\t\t\tlocal gui = page(props[module.Name] or {{}}, Fusion.innerScope(scope))
\t\t\tgui.Parent = playerGui
\t\t\tScaleLayout.fit(gui)
\t\tend)
\t\tif not ok then
\t\t\twarn(`[UIController] page {{module.Name}} failed: {{err}}`)
\t\tend
\tend
end

return UIController
'''

RUNNER = '''--!strict
-- Headless test runner: `lune run test`
--
-- Runs every tests/*.spec.luau as a plain Luau module returning
-- {{ [testName]: () -> () }}. A test passes unless it errors (use assert).
-- Pure modules in src/shared/Core are required directly - no Roblox engine, no
-- Studio, no play mode.

local fs = require("@lune/fs")
local process = require("@lune/process")

local TESTS_DIR = "tests"

local passed, failed = 0, 0

if not fs.isDir(TESTS_DIR) then
\tprint("No tests/ directory - nothing to run.")
\tprocess.exit(0)
end

for _, fileName in fs.readDir(TESTS_DIR) do
\tif not fileName:match("%.spec%.luau$") then
\t\tcontinue
\tend
\tlocal specPath = `{{TESTS_DIR}}/{{fileName}}`
\t-- Lune 0.10+ resolves require relative to THIS FILE (lune/test.luau) and
\t-- demands a ./ ../ or @ prefix; a bare "tests/x" path errors with "require
\t-- path must start with a valid prefix". fs.readDir above is still CWD-relative,
\t-- so run from the project root.
\tlocal requirePath = `../{{TESTS_DIR}}/{{fileName:gsub("%.luau$", "")}}`
\tlocal ok, specOrErr = pcall(require, requirePath)
\tif not ok then
\t\tfailed += 1
\t\tprint(`FAIL {{specPath}} (could not load): {{specOrErr}}`)
\t\tcontinue
\tend
\tfor testName, testFn in specOrErr :: {{ [string]: () -> () }} do
\t\tlocal testOk, err = pcall(testFn)
\t\tif testOk then
\t\t\tpassed += 1
\t\t\tprint(`PASS {{fileName}} :: {{testName}}`)
\t\telse
\t\t\tfailed += 1
\t\t\tprint(`FAIL {{fileName}} :: {{testName}}\\n     {{err}}`)
\t\tend
\tend
end

print(`\\n{{passed}} passed, {{failed}} failed`)
process.exit(if failed > 0 then 1 else 0)
'''

README = """# {title}

## The seven standing rules

1. **Disk is the only source of truth.** Studio syncs via Roxo (`roxo serve`, auto-connect), with `rojo serve` + manual Connect as fallback. Never
   edit scripts inside Studio, never `set_script_source` over MCP. MCP is for
   building geometry, inspection and screenshots only.
2. **Pure logic lives in `src/shared/Core/`, Instances live at the edges.** If a
   function can be written without touching an Instance, it must be. That is
   what makes it testable when play mode cannot be inspected.
3. **State goes through Scribe** (`src/shared/Data/GameData.luau`): saved player
   data, per-match `Session` values, round state in `ServerStore`, and
   client->server data requests as `Data.Command`s. Transient gameplay events
   (effects, feeds) use `src/shared/Network.luau` (one typed table, TypedRemote).
4. **No framework.** A Service and a Controller are both just ModuleScripts with
   a `Name` and optional `Init`/`Start`, listed in dependency order in the boot.
   `Core/Lifecycle.luau` runs every `Init`, then every `Start`, and hands each
   module the same `services` table. Do not add a service locator: reach a
   sibling as `services.OtherService`, and never from `Init`.
5. **Every tunable lives in `src/shared/Config/`.** Never hardcode a number in a
   Service or Controller. A balance pass must be a data edit.
6. **Cosmetics can never break gameplay.** Effects resolve async, fail inert,
   and every one is pcall-isolated.
7. **UI is Fusion 0.3, generated.** roblox-ui writes pages into
   `src/client/UI/`; controllers expose Fusion `State`; `UIController` binds
   state to page props. Read `LIBDOCS/fusion.md` before writing any Fusion -
   0.2-style code (no scope) looks right and is wrong.

## Layout

```
src/shared/Core/        pure Luau, headless-tested   - no Instances
src/shared/Config/      every design tunable         - data only
src/shared/Network.luau transient gameplay events    - one typed remote table
src/shared/Data/        Scribe bundle (GameData)     - player data + round state
src/client/UI/          generated Fusion pages (compose components only) - never hand-edited
src/shared/UI/Components/ generated Fusion components (function(scope, props)) - never hand-edited
src/client/Vendor/      ScribeFusion bridge
LIBDOCS/                Fusion 0.3 + Scribe how-to   - read before using either
src/server/Services/    server-authoritative logic   - plain Modules, Name + Init/Start
src/client/Controllers/ input, camera, rendering     - plain Modules, Name + Init/Start
tests/                  *.spec.luau, headless        - `lune run test`
```

## Commands

```sh
rokit install                  # pinned tools (rokit.toml)
wally install                  # Signal, Trove, Fusion, Scribe, TypedRemote -> Packages/
roxo serve                     # live-sync to Studio (auto-connects; fallback: rojo serve + Connect)
lune run test                  # headless test suite
selene src                     # lint
stylua src lune                # format
python ~/.claude/skills/roblox-code/scripts/check.py   # all gates, from this folder
```
"""


def slugify(name: str) -> str:
    """PascalCase, for Luau identifiers and instance names."""
    return re.sub(r"[^A-Za-z0-9]", "", name.title()) or "Game"


def packagename(name: str) -> str:
    """Wally is strict: lowercase, digits and hyphens only."""
    kebab = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return kebab or "game"


def write(path: Path, text: str) -> None:
    # newline="" stops Python translating line endings on Windows. StyLua
    # normalises to LF, so without this every generated file comes back as
    # entirely unformatted - a confusing thing for a first gate to report.
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("title", help='game name, e.g. "Coin Dash"')
    ap.add_argument("--dir", required=True, help="target directory (created if absent)")
    ap.add_argument("--scope", default=None,
                    help="wally package scope (default: $WALLY_SCOPE, else your login name)")
    ap.add_argument("--force", action="store_true", help="write into a non-empty directory")
    a = ap.parse_args()

    root = Path(a.dir).expanduser()
    if root.exists() and any(root.iterdir()) and not a.force:
        raise SystemExit(f"{root} is not empty. Pass --force if you meant to write into it.")

    import getpass
    import os
    scope = a.scope or os.environ.get("WALLY_SCOPE") or re.sub(r"[^a-z0-9-]", "", getpass.getuser().lower()) or "dev"
    title = a.title
    slug = slugify(title)
    fmt = {"title": title, "slug": slug, "pkg": packagename(title), "scope": scope}

    project = json.loads(json.dumps(PROJECT))
    project["name"] = title

    write(root / "rokit.toml", ROKIT.format(**fmt))
    stale = root / "aftman.toml"
    if stale.exists():
        stale.unlink()  # rokit.toml wins anyway; a second manifest only misleads
    write(root / "wally.toml", WALLY.format(**fmt))
    write(root / "selene.toml", SELENE_EXCLUDE + SELENE)
    write(root / "stylua.toml", STYLUA)
    write(root / ".styluaignore", STYLUAIGNORE)
    write(root / ".luaurc", LUAURC)
    write(root / ".gitignore", GITIGNORE)
    write(root / "README.md", README.format(**fmt))
    write(root / "default.project.json", json.dumps(project, indent=2) + "\n")
    mcp = root / ".mcp.json"
    if not mcp.exists():  # never clobber a project's other MCP servers
        write(mcp, json.dumps({"mcpServers": {"roxo": {"command": "roxo", "args": ["mcp"]}}}, indent=2) + "\n")

    write(root / "lune" / "test.luau", RUNNER.format(**fmt))
    write(root / "src" / "shared" / "Network.luau", NETWORK.format(**fmt))
    write(root / "src" / "shared" / "Config" / "GameConfig.luau", CONFIG.format(**fmt))
    write(root / "src" / "shared" / "Core" / "Health.luau", CORE.format(**fmt))
    write(root / "src" / "shared" / "Core" / "Lifecycle.luau", LIFECYCLE)
    write(root / "tests" / "Health.spec.luau", SPEC.format(**fmt))
    write(root / "tests" / "Lifecycle.spec.luau", LIFECYCLE_SPEC)
    write(root / "src" / "server" / "init.server.luau", SERVER_BOOT.format(**fmt))
    write(root / "src" / "server" / "Services" / "ExampleService.luau", SERVICE.format(**fmt))
    write(root / "src" / "client" / "init.client.luau", CLIENT_BOOT.format(**fmt))
    write(root / "src" / "client" / "Controllers" / "ExampleController.luau", CONTROLLER.format(**fmt))
    write(root / "src" / "client" / "Controllers" / "UIController.luau", UI_CONTROLLER.format(**fmt))
    write(root / "src" / "client" / "Vendor" / "ScribeFusion.luau", SCRIBE_FUSION.format(**fmt))
    write(root / "src" / "client" / "UI" / ".gitkeep", "")
    # Fusion is component-based: generated components live in Shared/UI/Components.
    write(root / "src" / "shared" / "UI" / "Components" / ".gitkeep", "")
    # roblox-ui pages ship in SCALE layout; its runtime lives beside the components.
    scale_rt = Path(__file__).resolve().parents[2] / "roblox-ui" / "references" / "ScaleLayout.luau"
    if scale_rt.exists():
        write(root / "src" / "shared" / "UI" / "ScaleLayout.luau", scale_rt.read_text())
    else:
        print(f"WARN: {scale_rt} not found - copy roblox-ui references/ScaleLayout.luau "
              "to src/shared/UI/ before mounting pages")
    write(root / "src" / "shared" / "Data" / "GameData.luau", GAMEDATA.format(**fmt))
    libdocs = Path(__file__).resolve().parent.parent / "references" / "libdocs"
    for doc in sorted(libdocs.glob("*.md")):
        write(root / "LIBDOCS" / doc.name, doc.read_text(encoding="utf-8"))

    print(f"scaffolded {title} -> {root}")
    print("\nnext, from that directory:")
    print("  rokit install")
    print("  wally install")
    print("  python ~/.claude/skills/roblox-code/scripts/check.py")
    print("\nonce the place is published, add its id to servePlaceIds in default.project.json")
    print("so Roxo auto-connects (see create-roblox-game/references/sync.md).")
    print("\nthe scaffold is green on all gates before you write a line of game code.")
    print("if it is not, the toolchain is broken and nothing after this is trustworthy.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
