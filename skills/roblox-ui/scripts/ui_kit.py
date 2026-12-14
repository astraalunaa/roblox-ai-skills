"""The component kit: the design language. Projects supply content; every page
builds its pieces from these functions so a set of screens reads as one game.

Values are tokens (SPACE, TYPE, TOUCH_H, ...); the basis is references/ui-recipes.md.
Built in: dark text on light panels has no stroke, prices are green with the
currency icon, progress fills have no outline, grid cells carry an aspect,
a settings row is the touch target, corners resolve in ui_build ("auto").
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_THEME = HERE.parent / "references" / "theme.json"


def load_theme(path=None) -> dict:
    return json.loads(Path(path or DEFAULT_THEME).read_text(encoding="utf-8"))


# --------------------------------------------------------------------- primitives

# Text colours are theme NAMES, never literals, so components work on any theme.
INK = "ink"          # dark text, for use on a light panel
INK_SOFT = "inkSoft"  # the same, de-emphasised
ON_DARK = "onDark"    # light text, for use on a saturated or dark panel
LIGHT_TEXT = {ON_DARK, "#FFFFFF", "#FFF", "white"}


# ------------------------------------------------------------------ tokens
# Design px at the 1280x720 reference: ~0.6pt on a small phone, 1.5px on 1080p,
# roughly Material 3 dp doubled. Use the names, not numbers.
SPACE = {"xxs": 4, "xs": 8, "sm": 12, "md": 16, "lg": 24, "xl": 32, "xxl": 48}

# Text roles: (font px, label box height). Body is ~35% of a row.
TYPE = {
    "title": (44, 56),     # window titles
    "heading": (36, 44),   # section headers inside a page
    "body": (32, 40),      # row labels, item names
    "label": (28, 36),     # values, captions, secondary text, segment options
}

# Smallest tappable size: 44pt on a 640x360 phone drawn at 0.5 x 1.2 = 0.6.
# (An --layout offset page has no phone boost and needs 88.)
TOUCH_H = 76
ROW_H = TOUCH_H + 12   # 88: a settings/list row; the row is the touch target
CHIP_INSET = 6         # the ring of track round a switch knob or selector chip
WINDOW_PAD = SPACE["xl"]   # inside a modal window (M3 dialog: 24dp)
# Window heights come from window_height() and stay <= MODAL_MAX_H: on a 2:1
# phone a holder draws at 1.2 x 2H/1280, so 533 design px fill the screen.
WINDOW_W = {"sm": 560, "md": 760, "lg": 960}
MODAL_MAX_H = 520
SCROLLBAR = SPACE["xs"]
ROW_PAD = [6, SPACE["lg"]]   # [vertical, horizontal]; the row's own content sets the inset


def apply_theme_tokens(theme: dict) -> None:
    """Let ONE theme file carry spacing and type as well as colour (added
    2026-11-26, Last One Standing S10: "a restyle must be a theme edit plus a
    rebuild"). Optional theme keys:

        "spacing": {"md": 20, ...}          overrides SPACE entries
        "type":    {"body": [30, 40], ...}  overrides TYPE (font px, box px)

    TOUCH_H is NOT themeable: it is the 44pt accessibility floor, and kit
    functions bind it as a default argument at import time.

    Updates the dicts IN PLACE, so every kit function (which reads them at call
    time) picks the new values up. Call it once, before building any page.
    """
    for k, v in (theme.get("spacing") or {}).items():
        if k in SPACE and isinstance(v, (int, float)) and v >= 0:
            SPACE[k] = int(v)
    for k, v in (theme.get("type") or {}).items():
        if k in TYPE and isinstance(v, (list, tuple)) and len(v) == 2:
            TYPE[k] = (int(v[0]), int(v[1]))


def text(t, role="body", w=None, colour=None, align="left", **kw):
    """A label sized by ROLE. w=None fills the parent's width."""
    font, box = TYPE[role]
    size = kw.pop("size", None) or ([1, 0, 0, box] if w is None else [0, w, 0, box])
    return label(t, size, colour or INK, align=align, scale=round(font / box, 3), **kw)


def label(text, size, colour=ON_DARK, align="center", scale=0.62, **kw):
    """Text. Stroke defaults by contrast, not by taste - see the module docstring."""
    kw.setdefault("textStroke", 4 if colour in LIGHT_TEXT else 0)
    return {"type": "label", "text": text, "size": size, "textColour": colour,
            "align": align, "textScale": scale, **kw}


def icon(name, size, **kw):
    return {"type": "icon", "icon": name, "size": size, **kw}


def frame(name, size, colour=None, **kw):
    node = {"type": "frame", "name": name, "size": size, **kw}
    if colour:
        node["colour"] = colour
    else:
        node["transparent"] = True
    return node


def row_layout(gap=8, direction="x", align="start"):
    return {"type": "list", "dir": direction, "gap": gap, "align": align}


def grid_layout(cell, cols=None, gap=12):
    lay = {"type": "grid", "cell": list(cell), "gap": gap}
    if cols:
        lay["cols"] = cols
    return lay


# --------------------------------------------------------------------- readouts

def pill(name, icon_name, text, w=196, h=56, colour="panel"):
    """A currency or stat readout: icon plus number.

    The UIListLayout is the point. It keeps the pair together when the number
    grows from 86 to 1,240, which is the stated use case for a list layout on a
    two-element row.
    """
    return {"type": "panel", "name": name, "colour": colour,
            "size": [0, w, 0, h], "padding": [8, 12],
            "layout": row_layout(8),
            "children": [icon(icon_name, [0, h - 16, 0, h - 16]),
                         label(text, [0, w - h - 16, 0, h - 16], INK,
                               align="left", scale=0.8)]}


def bar(value, w, h=26, colour="green", track="slot"):
    return {"type": "frame", "name": "Track", "colour": track,
            "size": [0, w, 0, h], "corner": 0.5,
            "children": [{"type": "frame", "name": "Fill", "colour": colour,
                          "size": [value, -8, 1, -8], "corner": 0.5,
                          "outline": False,
                          "pos": [0, 4, 0.5, 0], "anchor": [0, 0.5]}]}


def well(size, icon_name=None, colour="slot", **kw):
    """The recessed square an item image sits in. One shape, used by the shop
    tile, the inventory slot and the quest row, which is most of why those three
    look related."""
    kids = []
    if icon_name:
        kids.append(icon(icon_name, [1, -16, 1, -16],
                         pos=[0.5, 0, 0.5, 0], anchor=[0.5, 0.5]))
    return {"type": "frame", "name": "Well", "colour": colour,
            "size": size, "children": kids, **kw}


# --------------------------------------------------------------------- controls

def button(name, colour, size, children=None, **kw):
    return {"type": "button", "name": name, "colour": colour, "size": size,
            "children": children or [], **kw}




def text_button(name, text_, colour, w=None, h=TOUCH_H, role="body"):
    """A button with a caption. w=None fills the parent's width (an action bar
    button); the caption is the `role` type size, white with the text stroke."""
    font, box = TYPE[role]
    return button(name, colour, [1, 0, 0, h] if w is None else [0, w, 0, h],
                  [label(text_, [1, 0, 0, box], scale=round(font / box, 3),
                         pos=[0, 0, 0.5, 0], anchor=[0, 0.5])],
                  padding=[0, SPACE["md"]])


def icon_button(name, icon_name, colour, side=TOUCH_H, pad=16, opens=None):
    """A HUD button. `opens` names the page it toggles, and is emitted as an
    ATTRIBUTE rather than baked into a script, so one controller drives any set of
    pages without knowing their names."""
    kw = {"opens": opens} if opens else {}
    return button(name, colour, [0, side, 0, side],
                  [icon(icon_name, [1, 0, 1, 0])], padding=pad, **kw)


def tab(name, text, active, w=170, h=TOUCH_H, accent="green"):
    return text_button(name, text, accent if active else "panelAlt", w, h)


def price_button(text, w, h=TOUCH_H, currency="coin"):
    """Green, always, and always carrying the currency icon.

    Both are conventions the source states outright: green is the colour of money,
    and the currency icon is there so it is instantly clear what is being spent.
    """
    return button("Buy", "green", [0, w, 0, h], [
        icon(currency, [0, h - 32, 0, h - 32]),
        label(text, [0, w - h - 16, 0, h - 24], scale=0.8)],
        padding=[12, 16], layout=row_layout(8, align="center"))


def switch(on, name="Switch", w=96, h=52):
    """A pill track with a round knob. Visual only: it sits on a row(), which is
    the touch target."""
    knob = h - 2 * 6                    # a 6px ring of track round the knob
    inset = (h - knob) / 2
    return {"type": "frame", "name": name, "colour": "green" if on else "grey",
            "size": [0, w, 0, h], "corner": "pill",
            "children": [{"type": "frame", "name": "Knob", "colour": "cream",
                          "outline": False, "corner": "pill",
                          "size": [0, knob, 0, knob],
                          "pos": [1, -inset, 0.5, 0] if on else [0, inset, 0.5, 0],
                          "anchor": [1, 0.5] if on else [0, 0.5]}]}


def row(name, caption, control=None, h=ROW_H, button=True, colour="panelAlt", **kw):
    """One settings/list row: caption left, control right, the row is the button.
    Grows to fit a touch-height control with a 12px inset."""
    # The caption takes what the control leaves, minus a gap, so the two can
    # never overlap however wide the control is.
    cw = 0
    if control and control.get("size", [1])[0] == 0:
        cw = control["size"][1] + SPACE["lg"]
    # A control of its own touch height (a segmented control, a button) needs
    # the row's 12px content inset round it: grow the row, never squeeze it.
    if control and control.get("size", [0, 0, 1])[2] == 0:
        h = max(h, control["size"][3] + 2 * SPACE["sm"])
    kids = [text(caption, "body", name="Caption", pos=[0, 0, 0.5, 0], anchor=[0, 0.5],
                 size=[1, -cw, 0, TYPE["body"][1]] if cw else [0.6, 0, 0, TYPE["body"][1]])]
    if control:
        kids.append({**control, "pos": [1, 0, 0.5, 0], "anchor": [1, 0.5]})
    return {"type": "button" if button else "panel", "name": name, "colour": colour,
            "size": [1, 0, 0, h], "padding": ROW_PAD, "children": kids, **kw}


def toggle(text_, on, h=ROW_H, name=None):
    """A settings toggle: a row() carrying a switch()."""
    return row(name or f"{_ident(text_)}Row", text_, switch(on), h=h)


def slider(text_, value, h=ROW_H, w=280, name=None, value_text=None):
    """Caption, track with fill + knob, and the value as text.

    The row is a panel, not a button: dragging is read off the Slider frame
    (InputBegan/InputChanged on it). The value is printed so the setting is
    readable without judging a bar length (Apple: never rely on one cue alone).
    """
    track_h, knob = 16, 40
    value_text = value_text if value_text is not None else f"{round(value * 100)}%"
    value_w = 72
    track = {"type": "frame", "name": "Track", "colour": "slot", "corner": "pill",
             "outline": False,
             "size": [1, -(value_w + SPACE["md"] + knob // 2), 0, track_h],
             "pos": [0, knob // 2, 0.5, 0], "anchor": [0, 0.5],
             "children": [
                 {"type": "frame", "name": "Fill", "colour": "blue", "corner": "pill",
                  "outline": False, "size": [value, 0, 1, 0]},
                 {"type": "frame", "name": "Knob", "colour": "cream", "corner": "pill",
                  "size": [0, knob, 0, knob], "pos": [value, 0, 0.5, 0],
                  "anchor": [0.5, 0.5], "overhang": True, "z": 2}]}
    control = {"type": "frame", "name": "Slider", "transparent": True,
               "size": [0, w + value_w + SPACE["md"], 0, knob],
               "children": [track,
                            text(value_text, "label", name="Value", w=value_w, align="right",
                                 colour=INK_SOFT, pos=[1, 0, 0.5, 0], anchor=[1, 0.5])]}
    return row(name or f"{_ident(text_)}Row", text_, control, h=h, button=False)


def segmented(name, options, selected, dispatcher=None, seg_w=None, accent="green"):
    """A segmented selector: one track, the options inside it, the chosen one
    filled (Low | Medium | High).

    Anatomy: a cream track (theme stroke, auto corner) holding one GHOST button per
    option - transparent, full track height, so every option is a TOUCH_H
    target - each with a flat accent chip inset by CHIP_INSET (concentric with
    the track). Text stays INK in both states
    (dark on the accent chip and on the cream track), so a selection change is
    ONE prop per option: `<name><Option>Selected` binds the chip's Visible.
    `dispatcher` wires every option to p.<dispatcher>("<option>").
    """
    font = TYPE["label"][0]
    if seg_w is None:
        longest = max(len(o) for o in options)
        seg_w = max(TOUCH_H, -(-int(longest * font * 0.62 + 2 * SPACE["md"]) // 4) * 4)
    kids = []
    for i, opt in enumerate(options):
        oid = _ident(opt)
        chip = {"type": "frame", "name": "Chip", "colour": accent, "outline": False,
                "size": [1, 0, 1, 0], "visible": opt == selected,
                "bind": {"Visible": f"{name}{oid}Selected"}}
        parts = [chip,
                 text(opt, "label", name="Option", colour=INK, align="center",
                      size=[1, 0, 0, TYPE["label"][1]], pos=[0, 0, 0.5, 0],
                      anchor=[0, 0.5], overhang=True, z=2)]
        seg = {"type": "button", "ghost": True, "name": f"{name}{oid}",
               "component": "SegmentOption",
               "size": [0, seg_w, 0, TOUCH_H], "padding": CHIP_INSET, "children": parts}
        if dispatcher:
            seg["on"] = {"Activated": [dispatcher, opt]}
        kids.append(seg)
    w = len(options) * seg_w
    return {"type": "frame", "name": name, "colour": "cream",
            "inset": CHIP_INSET, "size": [0, w, 0, TOUCH_H],
            "layout": row_layout(0, "x"), "children": kids}


def section(title, name=None, first=False):
    """A section heading inside a window body. Indented by the row padding so
    it lines up with the row captions under it; ink, heading size. It carries
    SPACE["md"] of extra room ABOVE it (none for the first), so a heading sits
    closer to its own rows than to the group before it (proximity grouping)."""
    top = 0 if first else SPACE["md"]
    return {"type": "frame", "name": name or f"{_ident(title)}Heading",
            "transparent": True, "size": [1, 0, 0, TYPE["heading"][1] + top],
            "padding": [top, 0, 0, ROW_PAD[1]],
            "children": [text(title, "heading", name="Heading", colour=INK)]}


def scroll_body(children, name="Body", gap=None):
    """A scrolling window body. Padding clears the 5px stroke and the 7px depth
    shadow, which a ScrollingFrame would otherwise clip; window() bleeds it into
    the window's padding so rows still line up with the header edges."""
    return {"type": "scroll", "name": name, "scrollbar": SCROLLBAR,
            "barColour": "inkSoft",
            "padding": [SPACE["xs"], SPACE["sm"], SPACE["md"], SPACE["sm"]],
            "layout": row_layout(SPACE["md"] if gap is None else gap, "y"),
            "children": children}


def _ident(t):
    return "".join(ch for ch in t.title() if ch.isalnum()) or "Row"


# --------------------------------------------------------------------- collections

def price_tag(text, w, h=46, currency="coin"):
    """A price READOUT. Same look as price_button, no interaction."""
    return {"type": "panel", "name": "Price", "colour": "green",
            "size": [0, w, 0, h], "padding": [6, 12],
            "layout": row_layout(6, align="center"),
            "children": [icon(currency, [0, h - 16, 0, h - 16]),
                         label(text, [0, w - h - 20, 0, h - 16], scale=0.8)]}


def shop_tile(icon_name, name, price, w=210, h=250, currency="coin"):
    return {"type": "button", "name": f"Tile{name}", "colour": "panelAlt",
            "size": [0, w, 0, h], "aspect": round(w / h, 4), "padding": 12,
            "children": [
                well([1, -24, 0, 124], icon_name),
                label(name, [1, -24, 0, 36], INK, scale=0.68,
                      pos=[0, 0, 0, 136]),
                {**price_tag(price, w - 40, currency=currency),
                 "pos": [0.5, 0, 0, 180], "anchor": [0.5, 0]}]}


def slot(icon_name, count, side=104):
    return {"type": "panel", "name": f"Slot{icon_name}", "colour": "slot",
            "size": [0, side, 0, side], "aspect": 1.0, "padding": 12,
            "children": [icon(icon_name, [1, 0, 1, 0]),
                         label(count, [0, 56, 0, 34], ON_DARK, scale=0.92,
                               pos=[1, -4, 1, -4], anchor=[1, 1], textStroke=3)]}


def list_row(icon_name, text, progress=None, reward=None, h=92, text_w=380):
    """The quest / mission row: art, title, optional progress, optional reward."""
    kids = [well([0, 68, 1, -24], icon_name, pos=[0, 0, 0.5, 0], anchor=[0, 0.5]),
            label(text, [0, text_w, 0, 32], INK, align="left", scale=0.74,
                  pos=[0, 84, 0, 6 if progress is not None else 28])]
    if progress is not None:
        kids.append({**bar(progress, text_w, 22,
                           "green" if progress < 1 else "gold"),
                     "pos": [0, 84, 0, 44]})
    if reward:
        reward_icon, reward_text = reward
        kids.append({"type": "panel", "name": "Reward", "colour": "cream",
                     "size": [0, 128, 0, 52], "pos": [1, 0, 0.5, 0],
                     "anchor": [1, 0.5], "padding": 8,
                     "layout": row_layout(6, align="center"),
                     "children": [icon(reward_icon, [0, 34, 0, 34]),
                                  label(reward_text, [0, 60, 0, 30], INK,
                                        scale=0.85)]})
    return {"type": "panel", "name": "Row", "colour": "panelAlt",
            "size": [1, 0, 0, h], "padding": 12, "children": kids}


# --------------------------------------------------------------------- containers

def window(title, w, h, accent, body, close=True, corner="lg", header="flush",
           pad=WINDOW_PAD, footer=None):
    """A modal page. ONE frame, so a scripter toggles one .Visible.

    header="flush" (default): a title bar that is the top of the window, sharing
        its top corners, inset one stroke so the window outline shows. Its
        bottom corners are squared by a filler continuing its gradient (UICorner
        rounds all four), and a stroke-thick rule separates it from the body.
    header="bar"   an accent panel inset inside the window padding
    header="plain" title text straight on the window (M3 dialog style)

    The close button lives IN the header row in every style; nothing overhangs.
    `body` is placed under the header and sized to fill the rest; any size/pos
    it carries is replaced, so window_body()/scroll_body() output works unchanged.
    `footer` is a list of buttons pinned under the body (outside any scroll),
    right-aligned; one button with w=None spans the width (e.g. "Reset").
    """
    from ui_build import pad4, RADIUS_DEFAULT
    on_bar = header in ("bar", "flush")
    head_h = TOUCH_H + 2 * SPACE["sm"] if on_bar else TOUCH_H
    head_kids = [text(title, "title", name="Title", colour=ON_DARK if on_bar else INK,
                      textStroke=4 if on_bar else 0, pos=[0, 0, 0.5, 0], anchor=[0, 0.5],
                      size=[1, -(TOUCH_H + SPACE["md"]) if close else 0, 0, TYPE["title"][1]])]
    if close:
        head_kids.append({**icon_button("Close", "close", "red", pad=SPACE["sm"]),
                          "pos": [1, 0, 0.5, 0], "anchor": [1, 0.5], "closes": True})

    foot_h = TOUCH_H + SPACE["md"] if footer else 0

    def place(b, top):
        b = {**b, "size": [1, 0, 1, -top - foot_h], "pos": [0, 0, 0, top], "anchor": [0, 0]}
        if b.get("type") == "scroll":
            # Bleed the scroll sideways into the padding by its own padding
            # (and the bar on the right) so its rows keep the content edges.
            _, pr_, _, pl = pad4(b.get("padding"))
            bar = b.get("scrollbar", SCROLLBAR)
            b["size"] = [1, pl + pr_ + bar, 1, -top - foot_h]
            b["pos"] = [0, -pl, 0, top]
        return b

    def with_footer(kids):
        if not footer:
            return kids
        return kids + [{"type": "frame", "name": "Footer", "transparent": True,
                        "size": [1, 0, 0, TOUCH_H], "pos": [0, 0, 1, 0], "anchor": [0, 1],
                        "layout": row_layout(SPACE["sm"], "x", "end"), "children": footer}]

    win = {"type": "panel", "name": "Window", "colour": "panel", "modal": True,
           "size": [0, w, 0, h], "pos": [0.5, 0, 0.5, 0], "anchor": [0.5, 0.5],
           "corner": corner}

    if header == "flush":
        # Strokes draw INSIDE (ui_build._stroke), so the bar is inset by one
        # stroke on top and sides, or it would paint over the window's outline.
        st = load_theme().get("stroke", 5)
        head_h += st                           # the bar keeps its full height below the stroke
        r = corner if isinstance(corner, (int, float)) else RADIUS_DEFAULT.get(corner, 24)
        r = max(0, r - st)                     # concentric with the window's curve
        bh = head_h - st                       # the bar's own height under the stroke
        bar_kw = {"colour": accent, "outline": False, "flush": True}
        filler = {"type": "frame", "name": "HeaderBase", **bar_kw, "corner": "none",
                  "overhang": True, "size": [1, -2 * st, 0, r],
                  "pos": [0, st, 0, head_h - r],
                  "gradientSlice": [round((bh - r) / bh, 4), 1]}
        bar = {"type": "frame", "name": "Header", **bar_kw, "corner": r,
               "pos": [0, st, 0, st], "size": [1, -2 * st, 0, bh],
               "padding": [SPACE["sm"], SPACE["sm"], SPACE["sm"], pad],
               "children": head_kids}
        rule = {"type": "frame", "name": "HeaderRule", "colour": "outline", "rule": True,
                "outline": False, "corner": "none", "flush": True, "overhang": True,
                "pos": [0, 0, 0, head_h]}
        content = {"type": "frame", "name": "Content", "transparent": True,
                   "size": [1, 0, 1, -head_h], "pos": [0, 0, 0, head_h],
                   "padding": [SPACE["lg"], pad, pad, pad],
                   "children": with_footer([place(body, 0)])}
        return {**win,
                "children": [filler, bar, rule, content]}

    if on_bar:
        head = {"type": "panel", "name": "Header", "colour": accent,
                "size": [1, 0, 0, head_h], "padding": [SPACE["sm"], SPACE["sm"], SPACE["sm"], SPACE["lg"]],
                "children": head_kids}
    else:
        head = {"type": "frame", "name": "Header", "transparent": True,
                "size": [1, 0, 0, head_h], "children": head_kids}
    return {**win, "padding": pad,
            "children": with_footer([head, place(body, head_h + SPACE["md"])])}


def window_height(body_h, header="flush", pad=WINDOW_PAD, footer=False):
    """The window height that fits a body of body_h (capped by you at MODAL_MAX_H;
    a scroll body uses MODAL_MAX_H directly). Compute it; do not guess."""
    body_h += TOUCH_H + SPACE["md"] if footer else 0
    head_h = TOUCH_H + 2 * SPACE["sm"] if header in ("bar", "flush") else TOUCH_H
    if header == "flush":
        head_h += load_theme().get("stroke", 5)
        return head_h + SPACE["lg"] + body_h + pad
    return 2 * pad + head_h + SPACE["md"] + body_h


def stack_height(heights, gap=SPACE["md"]):
    return sum(heights) + gap * max(0, len(heights) - 1)


def window_body(children, layout=None, top=118, side=52, bottom=134):
    """The area under a window header (a column, md gap). window() places it;
    top/side/bottom only matter when placing a body yourself."""
    layout = layout or row_layout(SPACE["md"], "y")
    node = {"type": "frame", "name": "Body", "transparent": True,
            "size": [1, -side, 1, -bottom], "pos": [0.5, 0, 0, top],
            "anchor": [0.5, 0], "children": children}
    if layout:
        node["layout"] = layout
    return node


def page(name, children=None, theme="default", resolution=(1280, 720),
         kind="page"):
    """kind="hud" is the always-visible overlay; kind="page" starts hidden and is
    opened by a HUD button."""
    return {"name": name, "theme": theme, "resolution": list(resolution),
            "kind": kind, "children": children}


# --------------------------------------------------------------------- components
# Each repeated piece is ONE Fusion component (ui_build --target fusion): every
# instance of a name shares a template, and what differs between instances
# (caption, value, bindings, layout) becomes that component's props.

def _component(name):
    def deco(fn):
        def wrapped(*a, **k):
            node = fn(*a, **k)
            node.setdefault("component", name(*a, **k) if callable(name) else name)
            return node
        wrapped.__name__, wrapped.__doc__ = fn.__name__, fn.__doc__
        return wrapped
    return deco


toggle = _component("ToggleRow")(toggle)
slider = _component("SliderRow")(slider)
section = _component("SectionHeading")(section)
text_button = _component("ActionButton")(text_button)
icon_button = _component("IconButton")(icon_button)
pill = _component("StatPill")(pill)
slot = _component("InventorySlot")(slot)
shop_tile = _component("ShopTile")(shop_tile)
price_button = _component("PriceButton")(price_button)
price_tag = _component("PriceTag")(price_tag)
list_row = _component(lambda icon_name, text, progress=None, reward=None, **k:
                      "QuestRow" + ("Progress" if progress is not None else "")
                      + ("Reward" if reward else ""))(list_row)
