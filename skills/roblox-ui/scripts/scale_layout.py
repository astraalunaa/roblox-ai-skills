"""Scale layout: the DEFAULT page layout ui_build.py emits (since 2026-11-07).

WHY. Pages used to ship laid out in OFFSET at a 1280x720 reference with one
UIScale on the canvas. On anything not 16:9 the whole canvas letterboxed: on a
4:3 iPad the HUD floated in a band in the middle of the screen (Balloon Wars,
user review, 2026-11-07). The user's layout, which is how most large Roblox
games scale, replaces it:

  * CanvasFrame (main frame) is Size 1,1, centred, with a
    UIAspectRatioConstraint "AspectClamp". The runtime sets its AspectRatio to
    min(screen aspect, MaxAspect=2) on every resize, so an ultrawide gets a
    centred 18:9 canvas (FitWithinMaxSize keeps it inside the screen).
  * Every top-level element is a HOLDER: Size in scale with SizeConstraint
    RelativeXX (both axes relative to the canvas WIDTH, so it keeps its shape),
    AnchorPoint from the screen edge it sits on (top/left 0, centre 0.5,
    bottom/right 1, per axis), Position = that anchor in scale. Its margin from
    the edge is design px (BaseOffsetX/Y) that the runtime multiplies by
    k = canvasWidth / RefWidth - so margins follow width exactly like sizes.
    (Scaling the margin with canvas HEIGHT instead sank a bottom tab on 4:3.)
  * Everything INSIDE a holder is scale relative to its parent (RelativeXY):
    Size, Position, UIPadding, UIListLayout.Padding.
  * Values that can only be pixels keep their design value as an attribute and
    the runtime multiplies by k: UIStroke.Thickness (BaseThickness), offset
    UICorner radius (BaseCorner), UITextSizeConstraint.MaxTextSize
    (BaseMaxTextSize).
  * A full-canvas node (a dim backdrop) stays 1x1 RelativeXY; ITS children
    become the holders.
  * Each holder carries a UIScale "DeviceScale" the runtime raises on phones,
    so touch-sized elements grow, anchored at their screen edge.
  * PHONE PLACEMENT: a spec node may carry
    "phone": {"anchor": [1, 0], "pos": [1, -24, 0, 14]} - an edge pin used
    instead when the screen is a phone (GUI area under 800 px wide OR under 500 px tall,
    the user's definition). Stored as PhoneAnchorX/Y + PhoneOffsetX/Y; the default
    placement is kept as BaseAnchorX/Y. Example: a top bar centred on desktop
    and tablet, pinned top-right on phones to clear Roblox's top bar.

The runtime is references/ScaleLayout.luau (copy it to src/shared/UI/).
The PNG mockup is still drawn at the reference resolution - it is the 16:9
case of the same layout.

GATE: offset_leaks() lists every Size/Position/padding OFFSET left inside a
holder after the transform. ui_build refuses a page with any: one leaked
offset is a piece of UI that will not scale.
"""
import json



def instance(name, cls, props=None):
    # Same node shape as ui_build.instance; local so ui_build can import this
    # module without a circular import.
    n = {"className": cls, "name": name}
    if props:
        n["properties"] = props
    return n

PX_ATTRS = {("UIStroke", "Thickness"): "BaseThickness",
            ("UITextSizeConstraint", "MaxTextSize"): "BaseMaxTextSize"}


def udim2(v):
    (sx, ox), (sy, oy) = v["UDim2"]
    return sx, ox, sy, oy


def to_scale_udim2(v, pw, ph):
    sx, ox, sy, oy = udim2(v)
    return {"UDim2": [[round(sx + ox / pw, 5), 0], [round(sy + oy / ph, 5), 0]]}


def px_size(node, pw, ph):
    p = node.get("properties") or {}
    if "Size" not in p:
        return pw, ph
    sx, ox, sy, oy = udim2(p["Size"])
    return sx * pw + ox, sy * ph + oy


def content_box(node, w, h):
    """The px box a node's CHILDREN are measured against: its size minus its
    UIPadding. Roblox resolves a child's scale against the PADDED content area;
    converting against the full size shrank every padded child by
    (h - pads) / h, compounding per level - a segment label inside a padded
    button inside a padded row came out at 11px instead of 19 (Studio render,
    2026-11-26). Read before the UIPadding itself is converted to scale."""
    for ch in node.get("children") or []:
        if ch["className"] == "UIPadding":
            pr = ch.get("properties") or {}
            def off(k):
                v = pr.get(k)
                return v["UDim"][1] if v else 0
            return (max(1, w - off("PaddingLeft") - off("PaddingRight")),
                    max(1, h - off("PaddingTop") - off("PaddingBottom")))
    return w, h


def convert_children(node, w, h):
    cw, ch_ = content_box(node, w, h)
    for ch in node.get("children") or []:
        if ch["className"] == "UIPadding":
            convert_inside(ch, w, h)      # padding scale is of the node itself
        else:
            convert_inside(ch, cw, ch_)


def convert_inside(node, pw, ph):
    """Convert one node (inside a holder) whose PARENT is pw x ph px."""
    cls = node["className"]
    props = node.setdefault("properties", {})
    attrs = node.setdefault("attributes", {})
    w, h = px_size(node, pw, ph)
    if "Size" in props:
        props["Size"] = to_scale_udim2(props["Size"], pw, ph)
    if "Position" in props:
        props["Position"] = to_scale_udim2(props["Position"], pw, ph)
    if cls == "UIPadding":
        for k, d in (("PaddingLeft", pw), ("PaddingRight", pw), ("PaddingTop", ph), ("PaddingBottom", ph)):
            if k in props:
                s, o = props[k]["UDim"]
                props[k] = {"UDim": [round(s + o / d, 5), 0]}
    if cls == "UIListLayout" and "Padding" in props:
        horiz = "Horizontal" in json.dumps(props.get("FillDirection", ""))
        s, o = props["Padding"]["UDim"]
        props["Padding"] = {"UDim": [round(s + o / (pw if horiz else ph), 5), 0]}
    # A grid's CellSize/CellPadding are UDim2 measured against the grid's own
    # container, exactly like a child's Size. Missed until 2026-11-08: a 4x5 dev
    # panel grid kept 169x88 px cells inside a window scaled to 0.77, so the
    # buttons overflowed it (Balloon Wars, Studio play at 981x552).
    if cls == "UIGridLayout":
        for k in ("CellSize", "CellPadding"):
            if k in props:
                props[k] = to_scale_udim2(props[k], pw, ph)
    if cls == "UICorner":
        s, o = props["CornerRadius"]["UDim"]
        if o:
            attrs["BaseCorner"] = o
    for (c, k), a in PX_ATTRS.items():
        if cls == c and k in props:
            attrs[a] = props[k]
    if not attrs:
        node.pop("attributes")
    # SCROLL CONTENT STAYS IN DESIGN PIXELS (2026-11-13, Balloon Wars U4 shop).
    # Inside a ScrollingFrame, scale is measured against the CANVAS, and with
    # AutomaticCanvasSize the canvas is measured from the content: a scale cell
    # would size itself from itself. So the frame's own layout and padding keep
    # their pixel values as Base* attributes and ScaleLayout.luau sets them to
    # design px * k. Everything INSIDE a cell is scale again, against the cell.
    if cls == "ScrollingFrame":
        # The runtime scales the content by (real width / design width) of THIS
        # frame, not by the canvas k: a scale size inside a padded parent comes
        # out smaller than its design px * k (measured 2026-11-13: 634 px where
        # k predicted 664), and four k-sized cells then wrapped to three columns.
        node.setdefault("attributes", {})["BaseScrollW"] = w
        sw, _ = content_box(node, w, h)
        sw -= (node.get("properties") or {}).get("ScrollBarThickness", 0) or 0
        for ch in node.get("children") or []:
            keep_design_px(ch)
            if ch["className"] not in ("UIGridLayout", "UIListLayout", "UIPadding"):
                orig = (ch.get("properties") or {}).get("Size")
                convert_inside(ch, *px_size(ch, sw, h))
                # A LIST cell's own Size matters (a grid ignores it). Converted
                # against itself it became {1,0},{1,0} and every row filled the
                # whole scroll (found in a Studio render, 2026-11-26). Keep it in
                # design px: width scale stays (the canvas width is real), the px
                # parts are Base* attrs the runtime multiplies by f in fitScroll.
                if orig:
                    sx, ox, sy, oy = udim2(orig)
                    ch["properties"]["Size"] = {"UDim2": [[sx, ox], [0, sy * h + oy]]}
                    ch["properties"]["Position"] = {"UDim2": [[0, 0], [0, 0]]}
                    ch.setdefault("attributes", {}).update(
                        {"BaseSizeX": ox, "BaseSizeY": round(sy * h + oy, 2)})
        return
    # children are measured against this node's PADDED px box
    convert_children(node, w, h)


def keep_design_px(node):
    """A ScrollingFrame's own layout/padding: offsets stay, Base* attrs record them."""
    cls = node["className"]
    props = node.get("properties") or {}
    attrs = {}
    if cls == "UIGridLayout":
        _, cw, _, ch = udim2(props["CellSize"])
        _, gx, _, gy = udim2(props.get("CellPadding", {"UDim2": [[0, 0], [0, 0]]}))
        attrs = {"BaseCellW": cw, "BaseCellH": ch, "BaseGapX": gx, "BaseGapY": gy}
    elif cls == "UIListLayout" and "Padding" in props:
        attrs = {"BasePadding": props["Padding"]["UDim"][1]}
    elif cls == "UIPadding":
        for k in ("PaddingTop", "PaddingBottom", "PaddingLeft", "PaddingRight"):
            if k in props:
                attrs[f"Base{k}"] = props[k]["UDim"][1]
    if attrs:
        node.setdefault("attributes", {}).update(attrs)





def anchor_for(centre):
    """Anchor by where the element sits on screen: near 0 -> 0, middle -> 0.5,
    near 1 -> 1 (the user's rule, both axes)."""
    if centre < 0.34:
        return 0
    if centre > 0.66:
        return 1
    return 0.5


def convert_holder(node, rw, rh):
    props = node.setdefault("properties", {})
    w, h = px_size(node, rw, rh)
    sx, ox, sy, oy = udim2(props.get("Position", {"UDim2": [[0, 0], [0, 0]]}))
    ax, ay = (props.get("AnchorPoint") or {"Vector2": [0, 0]})["Vector2"]
    # where the element's box is, in px, at the reference resolution
    left = sx * rw + ox - ax * w
    top = sy * rh + oy - ay * h
    # An EXPLICIT edge anchor wins: AnchorPoint equal to the Position scale on
    # an axis (e.g. AnchorPoint 1,0 at Position 1,y) says "pinned to that edge"
    # - deriving it from the box centre picked 0.5 for a top bar pushed right
    # to clear Roblox's top bar (Balloon Wars, 2026-11-07). Else derive it.
    nax = ax if ax == sx and ax in (0, 0.5, 1) else anchor_for((left + w / 2) / rw)
    nay = ay if ay == sy and ay in (0, 0.5, 1) else anchor_for((top + h / 2) / rh)
    # The holder sits at its screen-edge anchor (scale nax, nay) and its margin
    # from that edge is a design-px offset the runtime multiplies by
    # k = canvasWidth / RefWidth, so margins follow the width like sizes do.
    # (Scaling the margin with canvas HEIGHT sank the bottom tab on 4:3.)
    offx = (left + nax * w) - nax * rw
    offy = (top + nay * h) - nay * rh
    props["AnchorPoint"] = {"Vector2": [nax, nay]}
    props["Position"] = {"UDim2": [[nax, round(offx)], [nay, round(offy)]]}
    props["Size"] = {"UDim2": [[round(w / rw, 5), 0], [round(h / rw, 5), 0]]}
    props["SizeConstraint"] = "SizeConstraint.RelativeXX"
    attrs = node.setdefault("attributes", {})
    attrs["UIHolder"] = True
    attrs["BaseOffsetX"] = round(offx, 2)
    attrs["BaseOffsetY"] = round(offy, 2)
    convert_children(node, w, h)
    node.setdefault("children", []).append(instance("DeviceScale", "UIScale", {"Scale": 1}))


def is_full(node):
    p = node.get("properties") or {}
    return "Size" in p and udim2(p["Size"]) == (1, 0, 1, 0)


def phone_attrs(node, phone):
    """Attach a phone-only edge pin. The pin must be an edge anchor (anchor ==
    position scale per axis); its offset is the margin in design px."""
    anchor, pos = phone["anchor"], phone["pos"]
    sx, ox, sy, oy = pos
    if (anchor[0], anchor[1]) != (sx, sy) or sx not in (0, 0.5, 1) or sy not in (0, 0.5, 1):
        raise ValueError(f"{node.get('name')}: phone placement must be an edge pin "
                         f"(anchor == position scale), got anchor {anchor} pos {pos}")
    a = node.setdefault("attributes", {})
    ax, ay = node["properties"]["AnchorPoint"]["Vector2"]
    a.update({"BaseAnchorX": ax, "BaseAnchorY": ay, "PhoneAnchorX": sx, "PhoneAnchorY": sy,
              "PhoneOffsetX": ox, "PhoneOffsetY": oy})


def spec_index(spec):
    out = {}

    def walk(n):
        if isinstance(n, dict):
            if n.get("name"):
                out[n["name"]] = n
            for c in n.get("children") or []:
                walk(c)
    for c in (spec or {}).get("children") or []:
        walk(c)
    return out


def convert_level(nodes, rw, rh, specs=None):
    """A full-canvas node (a dim backdrop) stays 1x1 RelativeXY; ITS children
    become the holders. Anything else is a holder."""
    for ch in nodes:
        if ch["className"] in ("UIScale",):
            continue
        if ch["className"].startswith("UI"):
            continue
        if is_full(ch):
            for k in [k for k in ch.get("children") or [] if k["className"].startswith("UI")]:
                convert_inside(k, rw, rh)
            convert_level(ch.get("children") or [], rw, rh, specs)
        else:
            spec = (specs or {}).get(ch.get("name"), {})
            props0 = ch.get("properties") or {}
            pos0 = udim2(props0.get("Position", {"UDim2": [[0, 0], [0, 0]]}))
            anc0 = (props0.get("AnchorPoint") or {"Vector2": [0, 0]})["Vector2"]
            convert_holder(ch, rw, rh)
            if spec.get("keepPosition"):
                # The author's Position is the design (user, Balloon Wars s4 review,
                # 2026-11-08: "Y scale 0.09, keep the offset"). Keep its scale and
                # AnchorPoint; the offset stays a design-px margin the runtime
                # multiplies by k. BaseScaleX/Y tell the runtime not to use the anchor.
                sx, ox, sy, oy = pos0
                ch["properties"]["AnchorPoint"] = {"Vector2": list(anc0)}
                ch["properties"]["Position"] = {"UDim2": [[sx, ox], [sy, oy]]}
                ch["attributes"].update({"BaseScaleX": sx, "BaseScaleY": sy,
                                         "BaseOffsetX": ox, "BaseOffsetY": oy})
            phone = spec.get("phone")
            if phone:
                phone_attrs(ch, phone)
            # "showOn": "phone" | "notPhone" (added 2026-11-26, Last One Standing
            # S10: a category rail that is horizontal on desktop and vertical on
            # phones is TWO holders, one per device class). ScaleLayout.luau
            # sets the holder's Visible from the same isPhone() rule it uses
            # for DeviceScale, so the swap needs no game code. A showOn holder
            # must not also bind Visible (the runtime owns it).
            show_on = spec.get("showOn")
            if show_on in ("phone", "notPhone"):
                ch.setdefault("attributes", {})["ShowOn"] = show_on


def transform(root, rw, rh, spec=None):
    canvas = next(c for c in root["children"] if c.get("name") == "CanvasFrame")
    assert canvas.get("name") == "CanvasFrame", canvas.get("name")
    # the canvas UIScale is replaced by per-holder DeviceScale + the aspect clamp
    kids = [ch for ch in canvas.get("children") or [] if ch["className"] != "UIScale"]
    convert_level(kids, rw, rh, spec_index(spec))
    kids.append(instance("AspectClamp", "UIAspectRatioConstraint",
                           {"AspectRatio": round(rw / rh, 4)}))
    canvas["children"] = kids
    canvas.setdefault("attributes", {})["Layout"] = "scale"
    canvas["attributes"]["MaxAspect"] = 2
    return root




def offset_leaks(root):
    """Every non-zero OFFSET inside a scale page that the runtime does not own.

    Allowed: the CanvasFrame's own props, a holder's Position offset (it is
    BaseOffsetX/Y, rewritten by the runtime), and the pixel values that carry a
    Base* attribute. Anything else is a fixed pixel size on a scaling page."""
    bad = []

    def walk(node, path, holder_pos_ok):
        here = f"{path}/{node.get('name', node.get('className'))}"
        props = node.get("properties") or {}
        attrs = node.get("attributes") or {}
        owned = {"CellSize": "BaseCellW", "CellPadding": "BaseGapX", "Padding": "BasePadding",
                 "PaddingLeft": "BasePaddingLeft", "PaddingRight": "BasePaddingRight",
                 "PaddingTop": "BasePaddingTop", "PaddingBottom": "BasePaddingBottom"}
        for k in ("Size", "Position", "CellSize", "CellPadding"):
            v = props.get(k)
            if isinstance(v, dict) and "UDim2" in v:
                _, ox, _, oy = udim2(v)
                if (ox or oy) and not (k == "Position" and attrs.get("UIHolder")) \
                        and owned.get(k) not in attrs \
                        and not (k == "Size" and "BaseSizeY" in attrs):
                    bad.append(f"{here}.{k}")
        for k in ("PaddingLeft", "PaddingRight", "PaddingTop", "PaddingBottom", "Padding"):
            v = props.get(k)
            if isinstance(v, dict) and "UDim" in v and v["UDim"][1] and owned.get(k) not in attrs:
                bad.append(f"{here}.{k}")
        for ch in node.get("children") or []:
            walk(ch, here, False)

    canvas = next(c for c in root["children"] if c.get("name") == "CanvasFrame")
    for ch in canvas.get("children") or []:
        walk(ch, f"/{root.get('name')}/CanvasFrame", True)
    return bad
