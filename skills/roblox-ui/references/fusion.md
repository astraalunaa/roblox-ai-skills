# Fusion 0.3: generated components, wiring, animation

Read before writing or wiring Fusion by hand. Source: the Fusion 0.3 docs
(best practices: components, instance handling; animation: tweens, springs;
cookbook: button component, animated computed, light/dark theme).

## What ui_build emits

- `Components/<Name>.luau`: `return function(scope, props): Instance`. One file
  per component NAME. Every instance of a name shares the template; what differs
  between instances (caption, value, colours, bindings) is a prop. Root layout
  props (`Name`, `Size`, `Position`, `AnchorPoint`, `LayoutOrder`, `ZIndex`,
  `Visible`) are always accepted, defaulting to the design value. The file's
  `-- @props:` header lists them.
- `<Page>.luau`: `return function(props, parentScope?) -> (ScreenGui, scope)`.
  It builds `Fusion.scoped(Fusion, components)` (or `parentScope:innerScope(components)`)
  and composes calls like `scope:ToggleRow { CaptionText = "Music", ... }`.
  Its `-- @unbound:` header lists the page props a controller must pass.
- Names: give the spec node `"component": "Name"` (the kit does this for rows,
  buttons, tiles, slots, pills, headings, segment options). Instances of one name
  must share their structure; give a variant its own name.

## Wiring a page (controller side)

Props come down as plain values or state; callbacks come down as functions.
Keep raw state in the controller and derive in `scope:Computed`.

```lua
local scope = Fusion.scoped(Fusion)
local quality = scope:Value("Medium")
local function selected(q)
	return scope:Computed(function(use) return use(quality) == q end)
end
local gui = SettingsPage({
	QualityLowSelected = selected("Low"),
	QualityMediumSelected = selected("Medium"),
	QualityHighSelected = selected("High"),
	OnQuality = function(q) quality:set(q) end,
}, scope)
gui.Parent = Players.LocalPlayer.PlayerGui
ScaleLayout.fit(gui)
-- on teardown: Fusion.doCleanup(scope)
```

`peek(x)` reads state outside a Computed; `use(x)` inside one. Connections and
custom teardown go into the scope: `table.insert(scope, conn)`.

## Writing a component by hand

Follow the generated shape: scope first, one props table, return one instance.

```lua
type Props = {
	Layout: { LayoutOrder: UsedAs<number>?, Position: UsedAs<UDim2>?, Size: UsedAs<UDim2>? }?,
	Text: UsedAs<string>?,
	Disabled: UsedAs<boolean>?,
	OnClick: (() -> ())?,
	[typeof(Children)]: Fusion.Child?,
}
return function(scope: Fusion.Scope, props: Props): Fusion.Child
	return scope:New "TextButton" {
		Text = props.Text,
		[OnEvent "Activated"] = function()
			if props.OnClick and not peek(props.Disabled) then props.OnClick() end
		end,
		[Children] = { scope:New "UICorner" {}, props[Children] },
	}
end
```

Always call constructors on the scope (`scope:New`, `scope:Value`, `scope:Computed`).
Private helpers: `local scope = scope:innerScope { Thing = Thing }`.

## Animation (opt-in; the skill picks no motion for you)

- `scope:Spring(goal, speed?, damping?)`: follows `goal` (state or constant),
  keeps velocity when the goal changes, so it suits hover/press/toggles.
  Damping 1 = no overshoot, < 1 = bouncy. Doubling speed halves the time.
  `spring:setPosition(v)` snaps, `spring:setVelocity(v)` kicks.
- `scope:Tween(goal, TweenInfo?)`: fixed-duration easing, restarts on each goal
  change (no velocity); suits opening panels and fades.
- Animatable: number, UDim, UDim2, Vector2/3, Color3, CFrame, Rect, NumberRange
  and the like. A `ColorSequence` (a gradient's `Color`) is not: animate the
  frame's colour or transparency instead.

**From the spec**: any node may carry
`"animate": {"Position": {"spring": [30, 1]}}` or
`"animate": {"BackgroundTransparency": {"tween": [0.2, "Quad", "Out"]}}`.
The emitter wraps that property: `Position = scope:Spring(props.KnobPosition, 30, 1)`.
It applies to the element's named instance (a button's clickable wrapper).

**From the controller**: pass animated state as the prop instead, e.g.
`KnobPosition = scope:Spring(scope:Computed(function(use) return if use(on) then ON else OFF end), 30, 1)`.

Hover and press feedback for every button already exists as data: the theme's
`motion` block is emitted as attributes and played by `references/UIController.client.lua`.
