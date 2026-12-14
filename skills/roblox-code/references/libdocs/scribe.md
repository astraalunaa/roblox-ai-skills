# Scribe 2.6 (`ericplane/scribe@2.6.1`)

Player data: typed template, ProfileStore inside (session lock, saves), auto replication to owner, Commands (client→server requests), purchases, ServerStore (round state), GDPR tools.
Docs: https://ericplane.github.io/Scribe/ · guides source: repo `docgen/guides/*.md` (values, templates, visibility, server-store, commands, monetization, profiles, configuration, testing, lifecycle). API pages: `/api/server/`, `/api/client/`, `/api/value/`.
Project rules: the roblox-code SKILL.md 'Data: Scribe' section. This file = how to call it.

## Bundle (one module, both realms) — `src/shared/Data/GameData.luau`
```lua
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local RunService = game:GetService("RunService")
local Scribe = require(ReplicatedStorage.Packages.Scribe)
local Config = require(ReplicatedStorage.Shared.Config)
local template = {
	Coins = Scribe.Int(0, { Min = 0 }),
	Carried = Scribe.Session(Scribe.Int(0, { Min = 0 })),        -- not saved, owner sees
	EquippedPets = Scribe.Shared(Scribe.ArrayOf(Scribe.String("", { MaxLength = 32 }), { MaxItems = Config.Pets.MaxEquipped })),
	-- one declarator per field; Session(...) for per-match values
}
return Scribe({
	Template = template,
	ProfileStoreIndex = Config.Data.ProfileStoreIndex,
	ProfileKeyPrefix = Config.Data.ProfileKeyPrefix,
	Mode = if RunService:IsStudio() then Config.Data.StudioMode else "Live",   -- StudioMode default "Mock"
	ServerStore = { Phase = Scribe.Enum("Waiting", { "Waiting", "Playing", "Ended" }) },  -- round state
	Products = {},  -- only when monetisation is in scope
	Migrations = {},
})
-- server: require(GameData).Server   client: require(GameData).Client   (client MUST require it or no data arrives)
```

## Declarators (templates guide)
`Scribe.Int(default, {Min,Max})` · `Scribe.Number(default, {Min,Max,Precision})` · `Scribe.String(default, {MaxLength})` (bytes) · `Scribe.Enum(default, members)` (default must be member) · `Scribe.Optional(inner)` · `Scribe.Dynamic(factory)` · `Scribe.Flags(members)` (≤32) · `Scribe.ArrayOf(shape, {MaxItems})` · `Scribe.DictOf(shape, {MaxKeys, MaxKeyLength})` · `Scribe.MapOf(keyType, value, opts)` · `Scribe.SetOf(element, opts)` · `Scribe.Derived(output, inputs, compute)` · `Scribe.Timed(default)` · `Scribe.Big(...)`.
Visibility wrappers (visibility guide): `Scribe.Session(x)` not saved; `Scribe.Shared(x)` all clients see; `Scribe.ServerOnly(x)` nobody sees. One per axis, combine across axes: `Scribe.Shared(Scribe.Session(x))` ok. `Shared` costs ~N² frames when it changes often → keep small, slow.
Out-of-range write = clamped (default `BoundsPolicy`). Wrong type = rejected.
Reserved root names: accessor methods (`Get`, `Set`, `Count`, `Insert`, ...), client API names (`Owns`, `Request`, `Mock`, `Raw`, `IsReady`, `Stop`), `_Scribe*`.

## Values (values guide)
```lua
local Data = require(GameData).Server
local data = Data.WaitForData(player)   -- nil if player left → return
if not data then return end
data.Coins.Get() ; data.Coins.Set(100) ; data.Coins.Increment(50) ; data.Coins.Decrement(5)
data.Upgrades.BulkPlace.Update(function(current) return current + 1 end)
local stop = data.Coins.Observe(function(v) end)    -- fires now + every change; returns disconnect
data.Coins.Changed(function(new, old) end)         -- changes only
```
Table field `Get()` returns stored table: never mutate it. Write through field methods.
Server-side accessor without waiting: `Data[player]` / `Data.Get(player)` (nil until ready).

## ServerStore (round state, not saved, replicated to all)
```lua
Data.ServerStore.Phase.Set("Building")      -- server
Data.ServerStore.Phase.Observe(fn)          -- client (read-only)
```
`Scribe.ServerOnly(x)` hides a store root (RNG seed). Store writes inside `Data.Transaction` refused.

## Commands (client asks server) — commands guide
```lua
-- server, register once at startup
Data.Command("BuyUpgrade", {
	Args = { Scribe.Enum("BulkPlace", Config.Economy.UpgradeIds), Scribe.Int(1, { Min = 1, Max = Config.Economy.MaxLevelsPerBuy }) },
}, function(player, upgradeId, levels)
	return { Ok = true, Code = "Ok" }
end)
Data.Command("Hatch", { Idempotent = true, Args = {...} }, handler)
-- client
local result, reason, failed = Data.Request("BuyUpgrade", "BulkPlace", 1)
if failed == Scribe.RequestFailed then --[[ framework refusal: reason = Scribe.RequestReason.* ]] end
local r2 = Data.RequestOnce("Hatch", HttpService:GenerateGUID(false), "MarshHatchery", 1)  -- key per intent
```
Args checked by shape before handler; bad = `bad-args`, never clamped. Default rate 20/s/player (`CommandRateLimit`). Client timeout 10 s (`RequestTimeout`); handler keeps running after timeout. Return tables `{Ok, Code}`, never bare `false, "reason"`. Max 16 args, 8 return values. No Roblox datatypes over the wire.

## Purchases
Soft currency (atomic debit + grant + log):
```lua
local ok, reason = Data.Purchase(player, {
	Cost = { Path = "Coins", Amount = cost },
	Category = "Upgrade", ItemId = upgradeId,
	IdempotencyKey = key,                    -- optional, ≤64 bytes
	Grant = function(d) d.Upgrades.BulkPlace.Increment(1) end,   -- never yields; throw = rollback
})
-- reason ∈ Scribe.PurchaseReason.* (InsufficientFunds, DataNotLoaded, ...)
```
Robux dev products: declare in bundle `Products = { AutoPlacePack = { Id = Config.Products.AutoPlacePackId, Category = "AutoPlace", Grant = function(d) ... end } }`. Scribe owns `ProcessReceipt`. Grant never yields. Client prompt: `Data.PromptPurchase("AutoPlacePack")` (after our confirm UI). Price display: client `Data.ObserveProductInfo(name, cb)` (`info.PriceInRobux`). Server cannot know discounted price.

## GDPR / admin (server, yields, userId, player offline for writes) — profiles guide
`Data.Export(userId)` → JSON? · `Data.Erase(userId)` → ok, reason (resumable) · `Data.GetOffline(userId)` · `Data.UpdateOffline(userId, fn, { Validate = true })` · `Data.ListVersions` / `GetVersion` / `RestoreVersion`.

## Modes (configuration guide)
`Live` (default, real, saves) · `Mock` (in-memory) · `NoSave` (read real, never write). Studio uses `Config.Data.StudioMode` (default `Mock`; set `Live` only for save tests in dev experience). Live servers always `Live`. Studio MCP test runs use `Mock`.

## Migrations
`Migrations = { [2] = function(data) ... end }` consecutive from 2. Never edit shipped step. Check old field, not new (defaults backfilled first).

## Pitfalls
- Grant/Batch/Transaction callbacks must not yield.
- `Data.WaitForData` nil handling mandatory.
- Typed autocomplete wants new Luau solver. "Code is too complex" → name options table, cast call (templates guide last section).
- `Session` + `Shared` on a hot field = bandwidth N². `Carried` = Session only.
- Fusion adapter: LIBDOCS/fusion.md (Scribe bridge).
