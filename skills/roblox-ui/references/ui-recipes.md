# UI recipes: the design basis

Where the kit's values come from. Read before inventing a value or a new component.

## Identity and depth

Good Roblox UI has **identity** (colour, shape, type, texture that make panels
look related) and **depth** (what turns a rectangle into a physical button).
Flat UI reads as outdated.

**The depth stack**, built for every panel and button, back to front:

| Layer | Construction |
|---|---|
| Shadow | The element's shape offset straight down (`shadowOffset`), filled the face colour darkened and hue-shifted toward blue (a green button gets a blue-green shadow). |
| Face | `UIGradient` of one hue, brighter at the top, `Rotation = -90`. |
| Stroke | One near-black `UIStroke` weight on every element of a screen. Mixed weights are the clearest tell of beginner or generated UI. |

The shadow and face live inside one wrapper so a layout sees one item. An inset
highlight (inner bright stroke) is optional (`highlight`): it reads as a second
border at Roblox stroke weights. Text on saturated panels gets a stroke with
`LineJoinMode = Bevel`; dark text on light panels gets none.

## Structure

- `ScreenGui > CanvasFrame (1x1, centred, transparent) > holders`. One page =
  one frame, so a script toggles one `Visible`.
- `CanvasGroup` clips a whole subtree with its corners; `ClipsDescendants` does
  not clip rotated children (draw angles as a `UIGradient` hard stop instead).
- Grid cells carry a `UIAspectRatioConstraint`. Grids run about 4x4 on desktop,
  3x3 on phones.
- `UIStroke` has no Scale; the runtime multiplies stroke, corner and text caps
  by the canvas factor instead.

## Colour

- Saturated, brightest toward the top of any gradient.
- Page grounds are white-with-details or semi-transparent black, leaving the
  accent colours free. Casual games suit a light theme.
- Green means money: price buttons are green and carry the currency icon.
- Text colours come from the theme (`ink`, `inkSoft`, `onDark`). Contrast at
  least 4.5:1 for body text, 3:1 for large or bold text.

## Typography

Fredoka One is the house font. Labels are transparent, `TextScaled`, capped by a
`UITextSizeConstraint` at the role size. Hierarchy comes from the `TYPE` steps,
not ad-hoc sizes. Never below 11pt on the smallest phone.

## Shop composition

A standout top bar that opens the shop; a neutral background; the hero item
biggest and first, cheaper items after it; each tile has the name, a large item
image, a short description if it bundles things, and a green price button with
the currency icon; category tabs along the top built from the same depth stack.

## Icons

Two schools, chosen by role:

- **Functional glyphs** (close, tick, lock, arrows, gear): drawn geometry, white
  and tinted with `ImageColor3` so one asset serves every state.
- **Content icons** (items, animals, currency): generated in full colour. Change
  only the subject noun between prompts and keep the style anchor identical.
  No baked drop shadow; the UI adds depth procedurally.

## Material 3 and Apple HIG, mapped to Roblox

A design px is ~0.6pt on a 640x360 phone (UIScale 0.5 x phone boost 1.2), so
dp/pt values map to about 1.7-2x design px.

| Rule | Material 3 | Apple HIG | Kit |
|---|---|---|---|
| Corner scale | 4 / 8 / 12 / 16 / 28dp, full | concentric corners (inner = outer - gap) | `radius` 6 / 10 / 16 / 24 / 32, `pill`, `"auto"` |
| Dialog | 24dp padding, 28dp corner, 280-560dp wide | ~24pt round unbezelled content | `WINDOW_PAD` 32, `lg` corner, `WINDOW_W` |
| Spacing | 4dp grid; 8dp between dialog buttons | ~12pt round bezelled controls | `SPACE`, >= 8px between siblings |
| List row | 56 / 72 / 88dp, 16dp side padding | switches live in list rows | `ROW_H` 88, `ROW_PAD`, the row is the button |
| Switch | 52x32dp track, round handle | position plus colour, never colour alone | `switch()` 96x52 |
| Segmented | one container, selected segment filled | one control, not separate buttons | `segmented()` |
| Touch target | 48dp | 44x44pt | `TOUCH_H` 76 |
| Type | body 16sp, title 22sp | body 17pt, min 11pt; games: no light weights | `TYPE` |
| Primary action | - | one or two prominent buttons per view; destructive never primary | one accent button per window |
| Layout | adapt per window size | design for 16:10, 19.5:9, 4:3 | ScaleLayout + device previews |

## 11. What Roblox added in 2025-26, and what public guides teach

Read from the DevForum announcements themselves, with the property names and types checked against
rbx-dom's reflection database (v745). Every row here is LIVE (publishable) unless marked.

| Feature | Released | Properties | What it replaces |
|---|---|---|---|
| **UIShadow** | 2026-06-23 | `BlurRadius` UDim (up to 1000), `Color`, `Transparency`, `Offset` UDim2, `Spread` UDim2, `ZIndex` (negative only), `Enabled`; several per element; does not affect layout | the duplicate Shadow frame (which needed a wrapper so a UIListLayout would not lay it out) |
| UIShadow upgrade | 2026-11-05 | `Mode` = `ApplyShadowMode.Text` (shadow follows the glyphs), `Inset` (shadow inside: wells, pressed states), `ShowBehindParent = false` (knockout, for glass), a child `UIGradient` tints the shadow | text-shadow hacks, recessed-slot images |
| **Per-corner radius** | 2026-06-23 | `UICorner.TopLeftRadius/TopRightRadius/BottomRightRadius/BottomLeftRadius` (UDim); `CornerRadius` sets all four. Do not set both in one StyleRule | tab headers, speech bubbles, one-sided callouts as images |
| **UIStroke improvements** | 2025-12-04 | `BorderStrokePosition` Outer (default) / Center / Inner; `BorderOffset` UDim; `StrokeSizingMode` FixedSize / ScaledSize; **multiple border strokes per object** (only one contextual); give stacked strokes different `ZIndex` or their order is undefined; keep under ~300 on screen | the invisible frames used for layered outlines; the skill's old Highlight frame |
| **UIGradient types** | 2026-10-29 | `Type` Linear / Radial / Conical / Elliptical, `TileMode` Clamp / Repeat / Mirror, `Scale`. Radial and Elliptical: time 0 is the centre. Known issue at release: banding on dark gradients | glow images, radial progress rings (Conical), vignettes |
| **ClipsDescendants clips rotated children** | phase 2 on 2026-09-24, permanent from November 2026 | `StarterGui.ClipsDescendantsSupportsRotation` (being removed). A rotated PARENT still cannot clip its children unless it is inside a CanvasGroup | trap #3 in SKILL.md, now mostly gone |
| **ParticleEmitter2D** | **STUDIO BETA 2026-11-19, cannot publish** | Rate, Speed, SpreadAngle, Acceleration, Drag, Lifetime, Color/Size/Transparency sequences, Squash, flipbooks, `:Emit(n)` | 3D ParticleEmitter in screen space, hand-made flipbooks |
| **UI Styling** | 2026-01-20 (StyleQuery 2026-04-09, transitions 2026-05-21) | StyleSheet + StyleRule, `$Token`s, themes, `:hover`, `.tag` selectors, StyleLink | per-instance property copies; a re-skin becomes a theme swap |

Rare caveats from the release notes:
- A UIStroke with `LineJoinMode` Bevel or Miter on an element that has a UICorner is forced to Round. This
  is a border-stroke issue; the skill's Bevel is on CONTEXTUAL text strokes.
- UIShadow looks jagged on elements with a large corner radius.
- Keep under ~100 UIShadows on screen.
- **Rojo**: 7.4.1 and 7.6.1 both refuse a `.model.json` with these properties (measured). The Luau builder
  works today. `ui_build.py` warns when a model needs a newer Rojo.

**From public UI guides**:

| Claim | Source | Status |
|---|---|---|
| A bright INNER rim, 3-5px at 1080p, in a lighter tint of the face's own colour (bright yellow on gold, not white), is on every coloured face | cartoony and stud Figma guides | EXAMPLE. The old inset Highlight frame failed because of its GAP; the native Inner stroke is flush. Now `"rim"` |
| Hard text shadow: offset Y 3-4, blur 0, black at 100% | a stud-style guide | EXAMPLE. Now `"textShadow"` |
| Text stroke scales with text size: about 5 on titles, 3 on buttons, 2 on small labels | two guides | EXAMPLE. Set `textStroke` per label; the theme default is a heading value |
| Text stroke join: Round (one guide) vs Miter fine (another) vs Bevel (this file, section 2) | conflicting | UNSETTLED. Keep Bevel until a Studio render of small stroked text compares the three |
| Official Roblox button: stroke white Thickness 4 Transparency 0.5 Border, CornerRadius 0.2, UIPadding 0.1, MaxTextSize 40, AutoButtonColor off when a custom hover exists | Roblox Creators "How to style your UI" | EXAMPLE (Roblox's own demo). A translucent light rim is a valid premium look |
| Rounded progress bar: the track is a CanvasGroup with the fill inside, or a small fill pokes out as a pill | a UI tips guide | EXAMPLE |
| `UIGradient` on text MULTIPLIES TextColor3: set the text white for the gradient to show | an icon guide | consistent with the skill's own white-under-gradient rule |
| Gloss = a translucent white band over the top ~35% of a face, not a stroke | a UI guide | observed |
| Hover grow `TweenInfo.new(0.3, Back, Out)`, return `TweenInfo.new(0.15, Sine, Out)`; hover and click sounds on every button | a button-motion guide | one guide's numbers; the theme's motion values stay the default |
| Menus slide up from Y 1.2 in 0.15-0.2s, Back easing, with a background blur | a UI guide | OPINION. Many games open menus instantly; offer as an option only |
| Battlegrounds games: dark translucent circles/pills with white icons as the top-left meta buttons (TopbarPlus) | a battlegrounds UI guide | observed |

---

## Sources

- Roblox DevForum: *Designing UI: Tips and Best Practices* (Roblox Engine UI
  team), *The Ultimate UI Design Guide*, *UI Design Objects & Tips*, and four
  community guides on improving Roblox UI.
- Material 3: m3.material.io (shape, dialogs, lists, switch, segmented buttons)
  and the androidx `compose/material3/tokens` sources.
- Apple Human Interface Guidelines: Layout, Buttons, Typography, Accessibility,
  Toggles, Lists and tables, Designing for games.
