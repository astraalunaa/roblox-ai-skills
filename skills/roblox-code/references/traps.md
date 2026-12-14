# Traps

Every one of these was paid for on a real build. They share a shape: **the code
looks right, nothing errors, and the wrong thing happens quietly.**

---

## A remote payload has three ends

Changing a RemoteEvent's arguments means updating **sender, server relay, and
receiver**. Update two and the untouched middle drops every packet silently.
There is no error, no warning, and nothing in Output.

*Symptom:* the feature does nothing, and the sender's own logging says it fired.

*Fix:* before believing any remote change, grep the arity at all three sites.

```bash
grep -rn "FireServer\|FireClient\|FireAllClients\|OnServerEvent\|OnClientEvent" src | grep EventName
```

Check this statically: it costs nothing, and running the game only catches it
if someone plays exactly that path. A server validator must also be re-derived
when the client's value range changes, or the old clamp silently crushes the new
values (found on an arena shooter, 2026-07-26).

---

## Remotes: create eagerly, and the first listener takes the queue

- **Create every RemoteEvent at server start.** A remote first created inside a
  gameplay handler does not exist when a client looks for it; the client's
  `WaitForChild` times out, returns nil and never retries, so the feature is
  dead for the session with no error. Never put input wiring after a network
  wait: background the wait with `task.spawn`.
- **A RemoteEvent fired before any listener is queued and handed to the FIRST
  handler only.** Three controllers each connecting their own State listener
  meant the HUD missed the join State. Use one `StateClient` module that
  connects when first required and replays the latest State to every
  subscriber, plus a server re-send a few seconds after join (found on a
  published physics game, 2026-11-03).
- **A join path that yields needs a guard set BEFORE the yield.** `PlayerAdded`
  and the start-up `for _, p in GetPlayers()` loop both called `_join` on a
  size-1 server, both passed the `if self._profiles[player]` check before either
  set it, and the second save load replaced the first. Set `_joining[player]`
  first.

---

## "Failed to deserialize JSON" on a project file that is valid JSON

`default.project.json` carries `"autoConnect": "matching"`, and **upstream Rojo
7.7.1 rejects the whole file** over that one field - the message names JSON, not
the field, so it reads as a syntax error in a file that parses fine (migration
of a 1.0 project, 2026-12-15). `autoConnect` is a **Roxo** extension. Pin the
Roxo build for both binaries in `rokit.toml`:

```toml
roxo = "rbxrootx/roxo-mcp@7.7.0+roxo.1"
rojo = "rbxrootx/roxo-mcp@7.7.0+roxo.1"
```

Then `rojo --version` prints `Roxo ...`, `rojo build` accepts the file and
`roxo serve` is the same binary. Pinning upstream `rojo` alongside `roxo-mcp` is
the failure: it looks installed, and every gate fails at step 1.

---

## A Start that yields stalls every controller after it

`Lifecycle` runs `Start` in list order, one at a time - not concurrently. A
controller that waits in `Start` (`PlayerGui:WaitForChild` per screen) delays
every controller listed after it, and if the wait never completes the boot never
finishes: the game looks half-started with no error. Wait in `Init` instead, or
`task.spawn` the genuinely async part, or expose a `Ready()` the later
controllers await.

And never cache a miss (`cached = find(...) or false`): every label and button
stays dead for the session while all gates pass (found on an incremental game,
2026-09-18). Cache hits only, retry misses, then PLAY it - no static gate can
see this.

---

## A weak table keyed by Instances loses live entries

`__mode = "k"` keyed by Instances drops entries while the Instance still exists,
because Lua only holds a collectable proxy. A launched game's portal swirls froze
after under a second (2026-10-21). Use a
strong table and remove entries on `DescendantRemoving` / `AncestryChanged` or a
`Parent == nil` check, and re-test after a few seconds, not straight away.

---

## Ragdolls: steer the core, measure the swing

Writing one velocity to every limb each frame holds a ragdoll rigid (limbs swung
14-21 degrees in a Tornado against 60-64 with core-only steering). Write velocity
to the core assembly only and let the limbs hang off their sockets, and prove a
ragdoll by how far each limb swings against the torso, not by motor and socket
state (measured on a physics game, 2026-11-01).

---

## Playtest measurements that lie

- **An unfocused or minimised Studio can throttle a playtest** (once 2 s of game
  time in 65 s of wall clock), which looks exactly like a broken loop. Behind
  other windows it has also run at full speed (2026-11-04). Sample a known
  interval twice before timing anything. Do not bring Studio to the front
  yourself (never take over the user's screen); ask, or measure game time against
  `os.clock`.
- **A client-written GUI value never replicates to the server.** Reading a label
  from the server shows the shipped placeholder forever. Probe the client.
- **Mockup placeholder text must be something live code can never produce**
  (`--`, `PLACEHOLDER`), so an unwritten label is visibly unwritten.
- **A label with the right text can still be invisible.** Walk `.Visible` (and
  `.Enabled` on a ScreenGui) up every parent in play; a hidden parent hides a
  correct child (gate: `roblox-ui/scripts/verify_shown.py`).

---

## When the user reports a feel bug, record their real input

Do not guess and do not touch their session: connect a passive recorder in the
Client DataModel through `execute_luau` (connections survive the call; give it an
id attribute so a newer one stops the old) that logs each press with its distance
to the target and `processed`, time to the first 12 px of movement, and the
camera's per-frame step. Read it back later from an attribute. On a physics game
the player's log found in 36 seconds that presses 2-24 px from a dummy became camera drags
(2026-11-01). A control that needs the
player to hold still first is a bug: start the action on the first movement. A
modal page blocks injected clicks, so check `GetGuiObjectsAtPosition` before
blaming input. Driving input over MCP: two clicks arrive about 0.36 s apart, and
input positions start below the topbar (use `ScreenPointToRay` /
`WorldToScreenPoint`, not the Viewport pair).

---

## Never run an unbounded loop in execute_luau

Plugin Luau has no timeout and the MCP has no interrupt. A find-and-replace loop
whose replacement contains its own search text ran forever on Studio's main
thread, every later MCP call timed out, and all unsaved work was stranded
(2026-11-19). Replace once (or resume
the search after the inserted text), save the place before any bulk edit, and
keep every install on disk as a re-runnable script.

---

## Two Rojo/Roxo connections duplicate every new file

Two or more connected Rojo plugin sessions create each **new** file twice.
Duplicate ModuleScripts appear, and because the boot requires modules **by name**
(`script.Controllers.ExampleController`), a doubled folder gives `require` two
children of that name and it runs one of them - possibly not the one you edited.
The symptom is "all my changes stopped taking effect", not "there is a duplicate
file". `Lifecycle.run` still catches two modules listed under one `Name`, but it
cannot see a duplicate that replaced a file.

*Fix:* one server, one plugin connect. With Roxo, run `roxo sessions` before
starting a server and check `clientCount: 1` in `roxo status`; two servers that
both match a place make the plugin connect to neither. After adding new files, count them
in Studio before debugging anything else.

---

## An established connection is not a synced session

An unaccepted "Would you like to connect?" notification in Studio blocked syncing
for an entire session while the TCP connection looked established from outside.
Every edit went nowhere and every theory about why was wrong.

Roxo auto-connect removes that prompt for places listed in `servePlaceIds`, and
`roxo wait --for studio` waits for a real subscription. That is the first rung
now, but it does not replace the stamp below.

*Fix:* the scaffold puts a **build stamp** in both boot scripts:

```lua
print("[Game] Server started - BUILD scaffold-1")
```

If that exact line is not in Output on Play, Studio is not running the code on
disk, and no edit can possibly take effect. Change the stamp text whenever you
need certainty about which build is live. Checking `script_read` for a
line you just wrote proves the same thing without a playtest.

---

## A field and a method sharing a name are one slot

If a service has a field `FlockService.Foo` and a method `FlockService:Foo()`,
the lookup resolves to whichever was assigned last, and the caller getting a
function where it expected data type-checks fine and fails somewhere unrelated.

*Fix:* prefix internal state with an underscore. `FlockService._foo` and
`FlockService:Foo()` cannot collide.

---

## A `services` lookup for an unlisted module is nil, silently

`services.Foo` exists only because the boot listed `Foo`. There is no folder scan
to fall back on, so a new service that nobody added to the boot list is nil at
every use site, and the first symptom is an index error far from the cause.

*Fix:* adding a Service means adding a line to the boot list, in dependency
order. If a lookup reads odd, grep the boot before anything else:

```bash
grep -n "Lifecycle.run" -A10 src/server/init.server.luau
```

---

## A bare pcall hides the throw

```lua
pcall(function() risky() end)              -- the error is gone forever
```

```lua
local ok, err = pcall(risky)
if not ok then warn(`[Thing] failed inert: {err}`) end
```

Failing inert is correct for cosmetics (standing rule 4). Failing **silently** is
never correct: it turns one broken effect into an hour of debugging the wrong
layer.

---

## A grounded Humanoid fights scripted velocity

The Humanoid state machine runs at 240Hz and it will win.

- Writing `AssemblyLinearVelocity` on a grounded character gets braked to a stop.
- Setting `WalkSpeed = 0` is itself a brake, not a neutral.
- `ChangeState(Enum.HumanoidStateType.Freefall)` is overridden immediately.

*The only thing that holds:* `Humanoid:SetStateEnabled(Enum.HumanoidStateType.Running, false)`
while the impulse is in flight, **with a guaranteed restore** (a Trove entry, or
a `task.delay` set up before the impulse rather than after). Forget the restore
and the player can never walk again, which reads as a completely different bug.

---

## execute_luau drops all output if the script yields

Any `task.wait`, any `PreloadAsync`, any yielding call at all, and the prints and
the return value both vanish. The call reports success.

*Fix:* either split into two calls (do, then read), or schedule the slow part
with `task.delay` and return immediately.

---

## execute_luau caches require

A module required once in plugin context keeps running the old code even after
the file changes. You will "fix" something five times and watch the old
behaviour five times.

*Fix:* verify through `.Source`, not by re-requiring. To force new code, clone
the ModuleScript under a new name, or restart the plugin.

---

## Play mode is slow and partial to inspect

History: on the third-party MCP server (retired 2026-09-28) play mode really was
unreachable - screenshots were edit-only and `execute_luau` only reached the edit
DataModel. On Studio's built-in MCP that is no longer true. Studio's built-in MCP CAN read a running game (measured 2026-10-07): `execute_luau` with `datamodel_type: "Server"` or `"Client"` sees its instances, attributes, HUD text and LogService.
What is still out of reach is the game's **module state**: a probe's `require`
returns its own copy of the module (or nil), never the table the live boot is
running, so `services.SomeService` from a probe is not the running service. The seam is a
Studio-only `BindableFunction` (or an attribute-driven service) that the game
creates under `RunService:IsStudio()`; instances are shared, so `execute_luau` on
the Server DataModel can `:Invoke` it. Calls over about 30 s time out.
`get_console_output` reads the Output log. Input traps (GUI-inset Y, CoreGui-bound
keys, prompts only on screen): `create-roblox-game/references/mcp.md` rule 5.

*Consequence:* probe what you can, and still have a human verify anything that
only exists at runtime; what they report is real evidence. On a previous build, the single defect that
mattered came from a playtest, not from any automated check, because the test
stage was not a faithful stand-in for a live player character (a whole-model
`Clone()` returns nil on a non-archivable instance, which a stage dummy never
exposed).

---

## A verifier that cannot find its target must fail

A check hardcoded to `MAP = "SkyCitadel"` never ran, reported green, and 361
defective parts shipped underneath it.

**"Not found" is a FAILURE result, never a pass.** Every check must assert that
its target exists before asserting anything about it, and a newly written check
must be scoped and confirmed to be looking at the right thing before its output
is trusted.

Related: a statistic that measures "something happened" is not a statistic that
measures "the right thing happened". Both are green. Only one is true.

---

## Rig and welding traps

- **Motor6D, not Weld**, for anything the Animation Editor must pose. A Weld is
  ignored by animation.
- **Never move a welded model by setting part CFrames.** Clone it unparented,
  then `PivotTo`.
- **Make `C0` idempotent.** A weld routine that runs twice and compounds its own
  offset drifts a little further every respawn.
- `PivotTo` ignores `WorldPivot` when `PrimaryPart` is set, and `ScaleTo` is
  absolute and uniform, not a multiplier.

---

## Luau specifics worth knowing

- `task.wait()` returns the elapsed time; `wait()` is deprecated and less precise.
- `continue` exists in Luau loops. `goto` does not.
- String interpolation is backticks: `` `hit {n} times` ``.
- `+=`, `-=`, `*=` exist. `++` does not.
- **Validate remote payloads with `typeof()`, never `type()`.** Measured in
  Studio: `type(Vector3.new())` is `"vector"`, while `type(CFrame.new())` and
  `type(Color3.new())` are both `"userdata"` - so a `type()` check cannot tell a
  CFrame from a Color3, and an exploiter sending the wrong one passes. `typeof()`
  returns the real class name for all three.
- `--!strict` at the top of every file. The scaffold sets `languageMode: strict`
  in `.luaurc` so the whole project is checked, not just the annotated parts.
