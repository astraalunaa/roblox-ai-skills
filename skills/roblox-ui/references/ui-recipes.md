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

## Sources

- Roblox DevForum: *Designing UI: Tips and Best Practices* (Roblox Engine UI
  team), *The Ultimate UI Design Guide*, *UI Design Objects & Tips*, and four
  community guides on improving Roblox UI.
- Material 3: m3.material.io (shape, dialogs, lists, switch, segmented buttons)
  and the androidx `compose/material3/tokens` sources.
- Apple Human Interface Guidelines: Layout, Buttons, Typography, Accessibility,
  Toggles, Lists and tables, Designing for games.
