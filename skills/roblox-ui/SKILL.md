---
name: roblox-ui
description: Build Roblox game UI headlessly - HUD overlays, shops, inventories, quest lists, settings - from a JSON spec, and generate the icon set that goes in it. Emits PNG previews (reference + per-device), Fusion 0.3 page components (the default for every Rojo project) and a Luau preview builder from ONE resolved tree, so the preview cannot drift from what ships; a plain .model.json only on request. Use whenever the user wants a Roblox GUI, menu, shop UI, HUD, inventory screen or UI mockup made rather than clicked together in Studio, wants game icons generated, wants a UI built from a theme file, or asks why their UI looks flat, breaks on mobile, or renders differently in Studio than in the design.
---

# Roblox UI

Paths and tool locations live in `LOCAL.md` (missing: run `roblox-skills-setup`,
or copy `LOCAL.template.md`). Run every script with the Python from `LOCAL.md`.

One JSON spec resolves to one tree. Everything is rendered from that tree:

| Output | Use |
|---|---|
| `Page.png` | The page at the 1280x720 design reference. Sign-off image. |
| `Page.<device>.png` | The page as the runtime places it on `phone` (844x390), `phone-small` (667x375), `tablet`, `desktop`, plus any `--device WxH`. Compare Studio against the file for its viewport. |
| `Page.<Scroll>.unrolled.png` | A scroll body's full content (the page PNG shows only the fold). |
| `fusion/Page.luau`, `fusion/Components/*.luau` | The deliverable: a Fusion 0.3 page that composes reusable components, one file per component name; what differs between instances becomes props (`references/fusion.md`). |
| `Page.lua` | Instance builder for an edit-mode look in Studio (`studio_preview.py`). |
| `Page.model.json` | Only with `--model`, for plain-instance Rojo UI (`references/rojo-and-legacy.md`). |

## Workflow

1. **Detect where UI goes.** `python scripts/detect_ui_framework.py --project <game>`
   returns `ui_dir`, `components_dir` and the Fusion `wally.toml` line if missing.
   Fusion unless the project already uses React or Vide. Read
   `references/fusion.md` before wiring a page or writing Fusion by hand.
2. **Write a spec generator**, a Python script that builds pages from
   `scripts/ui_kit.py` (see "The kit"). Never hand-edit JSON for a whole page set.
   `examples/coin_hud.json` is a minimal complete spec.
3. **Build:**
   ```bash
   python scripts/ui_build.py page.json --out build --icons icons --target fusion \
       --require-path ReplicatedStorage.Packages.Fusion [--icon-map icons.json] [--device 749x381]
   ```
   PNGs and `Page.lua` are always built; `--target` adds the framework page.
   Without `--icon-map` the emitted images are empty (blank buttons in Studio).
4. **Verify until 0 fails**, fixing against the text, not the PNG:
   `python scripts/verify_ui.py page.json --icons icons`. Then look once at
   `Page.png`, the phone PNG and any unrolled scroll.
5. **Install** (into a `roblox-code` scaffold):
   ```bash
   cp build/fusion/Components/*.luau <game>/src/shared/UI/Components/
   cp build/fusion/*.luau <game>/src/client/UI/
   cp references/ScaleLayout.luau <game>/src/shared/UI/ScaleLayout.luau
   python scripts/verify_framework_bindings.py --ui <game>/src/client/UI --client <game>/src
   ```
   `UIController` (a plain ModuleScript in that scaffold - there is no framework)
   mounts pages and must call `ScaleLayout.fit(gui)` after parenting each one, and
   its `Start(services)` is where each page's props are bound to controller
   `State`. A project with no `src/client/Controllers/UIController.luau` uses
   `scripts/emit_mount.py` to write a `UIMount` LocalScript instead.
   Generated files are rebuilt, never edited.
6. **Check in Studio** (Studio MCP): run `python scripts/studio_preview.py build --page Page`
   in the background, send the snippet it prints to `execute_luau` (Edit),
   `screen_capture`, rebuild with `--device <the GUI size it reported>` and compare
   with that PNG, then send `--cleanup` and stop the server. The capture is not at
   GUI scale: crop both images to the window and scale them to the same width, and
   measure `AbsoluteSize`/`TextBounds` in Luau rather than eyeballing.

## Design tokens

Design px are at the 1280x720 reference. One px is ~0.6pt on a small phone and
1.5px on a 1080p monitor, so values are roughly Material 3 dp doubled. Use the
names from `ui_kit`; a number that is not a token needs a reason.

| Token | Value | Basis |
|---|---|---|
| `SPACE` | xxs 4, xs 8, sm 12, md 16, lg 24, xl 32, xxl 48 | 4px grid (M3) |
| `TYPE` (font px, box) | title 44/56, heading 36/44, body 32/40, label 28/36 | body ~35% of a row |
| `TOUCH_H` | 76 | 44pt on a 640x360 phone (0.5 x 1.2 phone boost) |
| `ROW_H`, `ROW_PAD` | 88, [6, 24] | the row is the touch target |
| `WINDOW_PAD`, `WINDOW_W` | 32; sm 560, md 760, lg 960 | M3 dialog padding 24dp |
| `MODAL_MAX_H` | 520 | tallest holder that fits a 2:1 phone with the boost |
| theme `radius` | xs 6, sm 10, md 16, lg 24, xl 32, `pill` | M3 corner scale |
| theme `stroke`, `shadowOffset` | 5, 7 | one stroke weight per screen |

## Rules

- **Padding comes from the surface's size**: content sits >= 24px inside a
  window/panel (short side >= 240), >= 12px inside a card/row/button (>= 72),
  >= 6px inside a chip (>= 40). Add padding; never shrink the surface to fit.
- **Corners are a pixel scale, not a fraction.** `"corner": "auto"` (default)
  takes 18% of the short side snapped to a token, capped at `lg`, never rounder
  than its parent, concentric when it hugs the parent's edge (inner = outer - gap).
  `"pill"` for round ends. Radius over 30% of the short side is a defect.
- **Size controls to their content; put the touch target on what the player
  aims at.** A settings row is the button, so its switch is switch-sized.
  A choice among options is one `segmented` track, not separate buttons.
- **Compute container heights** with `window_height()` / `stack_height()`.
  Holders stay <= `MODAL_MAX_H` tall; longer content goes in `scroll_body` with
  the window at `MODAL_MAX_H`, and actions that must stay reachable go in the
  window `footer`, not at the end of the scroll.
- **Every element is a token**: padding/gaps from `SPACE`, text from `TYPE`,
  colours from theme names (`ink`, `inkSoft`, `onDark` - never a literal).
- **Dynamic text ships as `"<unbound>"`** with `"samples"` (the longest real
  strings, which `text_fit` measures). Never `--`, `0` or `""`: those look like
  real values when a binding is dead.
- **Depth stack on every panel and button** (shadow offset down and hue-shifted,
  top-lit gradient, one outer stroke weight). Text on light panels has no stroke.
- **Keep the thumbstick zone (bottom-left), jump zone (bottom-right), Roblox top
  bar and player list clear** for HUD elements; modal windows are exempt.
- Green price buttons carrying the currency icon. Grid cells carry `aspect`.
  Never rotate an element inside a clipping parent (Roblox does not clip it).

## The kit (`scripts/ui_kit.py`)

| Function | Builds |
|---|---|
| `page(name, children, theme, kind="page"\|"hud")` | a page; `hud` is always visible, `page` starts hidden |
| `window(title, w, h, accent, body, header="flush"\|"bar"\|"plain", footer=[...])` | modal window; `flush` = title bar across the top edge sharing its corners, close button in the bar; `footer` pins buttons under the body |
| `window_height(body_h, footer=False)`, `stack_height(heights)` | heights that fit; `WINDOW_W`, `MODAL_MAX_H` |
| `window_body(children)`, `scroll_body(children)` | the body under the header (column, md gap); the scroll version clears stroke + shadow and lines its rows up with the header |
| `section(title, first=False)` | group heading aligned with row captions |
| `row(name, caption, control)`, `toggle`, `slider` | settings rows; `slider` prints its value |
| `segmented(name, options, selected, dispatcher)` | one track, a filled chip on the choice; prop `<Name><Option>Selected` per option |
| `switch(on)` | 96x52 pill switch (visual; the row is the target) |
| `text_button(name, text, colour, w=None)` | captioned button; `w=None` spans the width |
| `text(t, role)`, `label`, `icon`, `frame`, `button`, `icon_button`, `tab` | primitives |
| `pill`, `bar`, `well`, `slot`, `shop_tile`, `price_button`, `price_tag`, `list_row` | HUD, shop, inventory and quest pieces |
| `row_layout(gap, dir, align)`, `grid_layout(cell, cols, gap)` | layouts (`align` is the main axis) |

Repeated kit pieces are named components (`ToggleRow`, `SliderRow`, `SectionHeading`,
`SegmentOption`, `ActionButton`, `IconButton`, `ShopTile`, `InventorySlot`,
`StatPill`, `PriceButton`, `PriceTag`, `QuestRow*`). Mark your own repeated
pieces the same way with `"component": "Name"`.

## Spec reference

Elements: `panel`, `button`, `frame`, `label`, `icon`, `textbox`, `scroll`.
Sizes and positions are UDim2 `[sx, ox, sy, oy]` with `anchor`, in design px.

| Key | Meaning |
|---|---|
| `padding` | `n`, `[v, h]` or `[t, r, b, l]` |
| `layout` | `{type: list\|grid, dir, gap, align, cell, cols}` |
| `corner` | `"auto"`, token, `"pill"`, px |
| `colour`, `alpha`, `transparent`, `outline`, `pattern`, `gradientSlice` | surface look (`pattern` from `patterns.py`) |
| `text`, `textScale`, `textColour`, `textStroke`, `align`, `wrap`, `samples` | text |
| `bind: {Prop: "PropName"}`, `on: {Event: "Prop"\|["Prop", arg]}` | Fusion props; listed in the page's `-- @unbound:` header and gated by `verify_framework_bindings.py` |
| `component: "Name"\|true` | a Fusion component; every node with the same name shares one template |
| `animate: {Prop: {spring: [speed, damping]}\|{tween: [time, style, dir]}}` | wrap that property in `scope:Spring` / `scope:Tween` (opt-in; nothing animates by default) |
| `opens`, `closes`, `toggles`, `modal`, `enabled`, `visible` | page behaviour (attributes for `UIController`) |
| `ghost` | button with no surface (a hit area inside a control) |
| `inset` | a control's own anatomy inset, replacing the padding tier |
| `flush`, `overhang` | deliberately edge-to-edge / proud of its parent (skips gap and inset checks) |
| `rule` | a divider exactly one stroke thick |
| `phone: {anchor, pos}`, `keepPosition`, `zoneOk`, `centre` | placement overrides (see responsive layout) |
| `wrapperClass`, `captionName`, `selfFace`, `paintable` | how a button's named instance is built, for controllers that recolour it |

## Responsive layout

Pages are designed in offset at 1280x720 and ship in scale (`scale_layout.py` +
`references/ScaleLayout.luau`). The CanvasFrame fills the screen, clamped to 2:1.
Each top-level element is a holder: RelativeXX size, anchored to the screen edge
it sits on, margins multiplied by `k = canvasWidth / 1280`. Strokes, corners and
text caps scale by `k` too. Screens under 800 wide or 500 tall are phones: each
holder's `DeviceScale` is 1.2, shrunk if the holder would leave the screen.
`"phone": {anchor, pos}` gives an edge pin used only on phones (e.g. to clear the
top bar, which covers x 16..164, y 10..58 px). `ui_build` refuses any offset left
inside a holder. `--layout offset` keeps the old single-UIScale page.

The emitter already handles the Roblox behaviours the preview has to match:
`TextSize` is line height (1.22 em for Fredoka), UIStrokes are drawn `Inner`,
children are measured against the padded content box, vertical lists align on
their main axis, scroll list cells keep design px scaled at runtime, and text caps
include the phone boost. Hand-written UI must do the same or it will not match.

## Checks (`verify_ui.py`)

Evaluated at the reference and four devices. **fail**: `touch_target` (44pt),
`text_fit` (>= 55% of design and >= 11pt), `viewport_fit`, `safe_zone`,
`rotated_clip`, `missing_icon`, `sibling_overlap`, `off_centre`, `corner_ratio`,
`content_inset`. **warn**: `overflow`, `sibling_gap` (< 8px), `wrapper_box`,
`stroke_mix`, `grid_aspect`, `corner_size`, `corner_nesting`, `phone_fit`,
`text_shrunk` (under 90% of its role size, so it reads smaller than its siblings).
**info**: `offset_size`, `off_grid`. `--self-test` proves each check can go red.
Dead-label gates: `verify_framework_bindings.py` (Fusion), `verify_labels.py`
(plain instances).

## Icons

- **Symbols are drawn, not generated**: `python scripts/glyphs.py --out icons --size 256`
  (close, tick, plus, heart, star, lock, arrows, gear, ...; `--white` for tintable).
- **Content icons** (items, currency) are generated on Cloudflare Workers AI
  (`CF_ACCOUNT_ID`, `CF_API_TOKEN`; ~70 images/day free):
  `gen_icons_cf.py --manifest m.json --out raw`, then
  `icon_cutout.py --in raw --out icons --size 256 --sheet sheet.png`. Keep the
  manifest's style anchor identical and prompts under 77 CLIP tokens, framing
  first. Look at the sheet; reroll anything REJECTed (multiple objects, cut by
  the frame) and look at anything SALVAGED. Never chroma-key; the cutout flood
  fills from the border. LOOK at the cut icons over a dark AND a light colour,
  not on the checkerboard sheet: that is where cut-out highlights and rim dots
  show. Interior regions are cleared only when they match the backdrop exactly
  (white glints and paper survive) and rims are unmixed into soft alpha. Ask
  for a green-screen backdrop (FLUX often ignores it; a saturated key also
  clears its own shadows by hue). Menu/UI icons (profile, shop, daily) are
  content icons too: users found drawn glyphs "chopped" next to generated art.
  An image that already has transparency (ChatGPT exports) is never cut, only
  trimmed/centred/resized: flattening it to RGB made the transparent area black
  and the cut then removed the dark outlines.
- **Upload** with `upload_icons.py` as assetType **Image** (a Decal id renders
  nothing), pass the map to `--icon-map`. `badge_icon.py` makes a 512px circular
  badge image from an icon.
- Copy files one by one into cloud-synced folders; replacing a directory makes
  the sync client keep stale copies.

## Themes

`"theme"` is `"default"` (`references/theme.json`), a path, or an inline object.
Keys: `stroke`, `textStroke`, `corner`, `radius`, `shadowOffset`, `outline`,
`palette` (named colours), `font` (`FredokaOne` previews exactly; `BuilderSans`,
`SourceSans`, `Merriweather`, `Montserrat` preview approximately), `fontStyle`,
`flat` (solid fills), `highlight` (inset highlight), `motion` (hover/press/open
numbers played by `references/UIController.client.lua`), and preview-only
`backdrop` / `backdropImage`.

## 9-slice frames: one small image, every size

When a surface is ART (a glass card, a frame with an inner edge light, a painted
button) rather than the drawn depth stack, ship it as a 9-slice: one small source
that `ScaleType = Slice` stretches to any size while its corners stay intact.

```json
"slice": {"image": "frame_glass", "center": [22, 22, 24, 24], "scale": 1.0}
```

- Goes on an `icon` (the image itself is sliced) or a `panel`/`button` (the FACE is
  the sliced image; no shadow, gradient or stroke is drawn, in the PNG or the model,
  because the art carries them). Children, caption, motion and `opens` work as usual.
- `image` is an icon name (found in `--icons`, id from `--icon-map`, `IconName`
  attribute like any icon) or a `.png` path relative to the spec.
- `center` IS `Rect.new(x0, y0, x1, y1)`: the centre region's min and max corners
  in SOURCE pixels. Not insets. A 40px source with 19px corners is `[19, 19, 21, 21]`.
- `scale` is `SliceScale`. The node's `colour` is the `ImageColor3` tint (default
  white, the art untouched) and `alpha` its `ImageTransparency`.
- Emitted as `ScaleType` `"Slice"` + `SliceCenter` `{"Rect": [[x0, y0], [x1, y1]]}`
  + `SliceScale` in the .model.json (Rojo 7.4.1 builds it to a `Rect2D`), and
  `Enum.ScaleType.Slice`, `Rect.new(...)` in the Luau builder (ran clean under
  Lune's Roblox library). The PNG draws it with `ui_build.nine_slice()`.

**Make the source with `scripts/nineslice.py`, not an image model.** It draws WHITE
(tintable) frames with known insets and prints the `slice` block to paste:

```bash
python scripts/nineslice.py gen --style panel     --radius 14 --border 3 --out icons/frame_panel.png
python scripts/nineslice.py gen --style edgelight --radius 16 --border 3 --light 2 --out icons/frame_edgelight.png
python scripts/nineslice.py gen --style glass     --radius 18 --border 2 --out icons/frame_glass.png
python scripts/nineslice.py check icons/frame_glass.png --center 22 22 24 24 --element 300 200
python scripts/nineslice.py selftest
```

Each corner cell is radius + border + line + 2px of antialiasing, transparent pixels
are white at alpha 0 (no dark fringe when sampled), and the generator refuses to
write a source its own strip check fails. Upload them with the icons.
`references/nineslice-example.json` builds a panel and a button from these at two
sizes each.

**Two traps, both from a creator's build:**

1. **A DARK STRIP DOWN ONE SIDE.** The slice line sat inside the rounded corner or
   the border, so an edge or centre cell held a column of border pixels. Stretching
   does not blur a column, it WIDENS it into a band the length of the panel. Nothing
   in an edge cell may vary along the axis it stretches on, and nothing in the
   centre may vary at all. Keep the art flat and put a gradient in a `UIGradient`.
2. **FRAMES SIZED TO THE PICTURE.** An image model hands back 1024px art and the
   panel gets sized to fit it. Slicing turns that round: the art is tiny and the
   LAYOUT decides the size. And an element smaller than its two corners x
   `SliceScale` cannot be drawn: Roblox crops slices rather than squashing them.

`verify_ui.py` gates all of it on every sliced node: `slice_bounds` (centre outside
the source), `slice_center` (zero or negative centre, the insets-not-Rect mistake),
`slice_small` (element under its corners) and `slice_strip` (a cell that varies
along its stretch axis by more than 8/255, premultiplied). `--self-test` sabotages
each one, and checks that a correct sliced panel trips none.

**What the docs say (read 2026-12-01).** Roblox Creator Docs, "9-slice design"
(create.roblox.com/docs/ui/9-slice): corners are not scaled, top/bottom edges scale
horizontally, left/right edges vertically, the centre both ways; the Studio editor's
offsets "are different from the UI object's SliceCenter property values". ImageLabel
reference: `SliceCenter` is a `Rect` that "sets the slice boundaries"; `SliceScale`
"Scales the 9-slice edges by the specified ratio", default 1.0; `ImageColor3` white
means no colourisation; `ScaleType.Slice` is enum value 1. Rojo v7 property docs:
`Rect` has no implicit form, only `{"Rect": [[minX, minY], [maxX, maxY]]}`.

**What the docs do NOT say, so treat as unverified until a Studio render:** that
`SliceCenter` is in source pixels as min/max corners (it comes from a 2015 DevForum
tutorial, 48px image with 6px borders = `Rect(6, 6, 42, 42)`, and one later post
claims the top-left pixel is (1, 1), which would shift it by one); what an element
smaller than BOTH corners looks like (the renderer keeps each corner's outer part,
a guess, and `slice_small` fails it so it never ships); and which part of a
cropped edge is kept. The crop itself is from a reply speaking for Roblox on the
DevForum thread "Why does 9-slicing look like this?" (2022-11-28): Slice "doesn't
squash any of the 9 image sections ... it crops instead". With uniform strips the
last two cannot show, which is one more reason for the strip rule.

## References

- `references/ui-recipes.md` - the design basis: depth stack, colour, shop
  composition, icon schools, Material 3 / Apple HIG mapping, sources.
- `references/rojo-and-legacy.md` - plain-instance `.model.json` route, icon bank,
  file-based gates.
- `references/studio_checks.luau` - live checks run inside Studio.
