--!strict
-- ScaleLayout - runtime half of the SCALE page layout (roblox-ui default since
-- 2026-11-07; emitted by scripts/scale_layout.py via ui_build.py). Copy to
-- src/shared/UI/ScaleLayout.luau and call ScaleLayout.fit(gui) AFTER the gui is
-- parented to PlayerGui (UIController does this for Layout = "scale" pages).
--
-- The page is: CanvasFrame 1x1 (centred) + UIAspectRatioConstraint
-- "AspectClamp"; top-level HOLDERS sized in scale with SizeConstraint
-- RelativeXX and anchored to the screen edge they sit on; everything inside a
-- holder in scale. This module does the parts that cannot be scale:
--
--   * AspectClamp.AspectRatio = min(area aspect, MaxAspect) - an ultrawide
--     screen gets an 18:9 canvas (FitWithinMaxSize keeps it inside the screen).
--   * k = canvasWidth / RefWidth. Holder margins (BaseOffsetX/Y), stroke
--     thickness (BaseThickness), offset corners (BaseCorner) and text caps
--     (BaseMaxTextSize) are design pixels and become design px * k.
--   * DeviceScale (a UIScale per holder) grows the UI on phones, anchored at the
--     holder's screen edge, so touch-sized elements do not shrink with width.
--   * Phone-only edge pins (PhoneAnchorX/Y, PhoneOffsetX/Y) replace a holder's
--     placement on phones (e.g. a top bar pinned right to clear Roblox's top bar).
--
-- Measured against the ScreenGui's own AbsoluteSize (the area under the top
-- bar), never Camera.ViewportSize.

local UserInputService = game:GetService("UserInputService")

local ScaleLayout = {}

-- PHONE = a GUI area under 800 px wide OR under 500 px tall (the user's
-- definition, chosen from Studio's device emulator list; no touch test, so a
-- small desktop window gets the phone layout too). Phones grow their UI (DeviceScale) and use any
-- phone-only edge pins (PhoneAnchorX/Y, PhoneOffsetX/Y).
local PHONE_MAX_WIDTH = 800
local PHONE_MAX_HEIGHT = 500
local PHONE_SCALE = 1.2

function ScaleLayout.isPhone(area: Vector2): boolean
	return area.X < PHONE_MAX_WIDTH or area.Y < PHONE_MAX_HEIGHT
end

-- ScrollingFrame content (scale_layout.keep_design_px, 2026-11-13). Inside a
-- ScrollingFrame scale is measured against the CANVAS, which grows with the
-- content, so the frame's own layout and padding are design px. They are scaled
-- by THIS frame's real width over its design width (BaseScrollW), not by the
-- canvas k: a scale size inside a padded parent comes out a few % under
-- design * k, and k-sized cells then wrapped to one column fewer. A UIScale
-- above (DeviceScale) is divided out, because it also scales the offsets.
function ScaleLayout.fitScroll(sf: ScrollingFrame)
	local baseW = sf:GetAttribute("BaseScrollW") :: number?
	if not baseW or sf.AbsoluteSize.X <= 0 then
		return
	end
	local ui = 1
	local p: Instance? = sf
	while p do
		-- only the layout's own UIScale: an animation UIScale ("AnimScale")
		-- is transient and must never be baked into a size
		local s = p:FindFirstChild("DeviceScale")
		if s and s:IsA("UIScale") then
			ui *= s.Scale
		end
		p = p.Parent
	end
	local f = sf.AbsoluteSize.X / (baseW * ui)
	for _, d in sf:GetChildren() do
		-- a list cell keeps its design-px size (BaseSizeX/Y); width scale stays
		local bh = d:GetAttribute("BaseSizeY")
		if bh ~= nil and d:IsA("GuiObject") then
			d.Size = UDim2.new(
				d.Size.X.Scale,
				math.floor((d:GetAttribute("BaseSizeX") or 0) * f),
				0,
				math.floor(bh * f)
			)
		end
		local cw = d:GetAttribute("BaseCellW")
		if cw ~= nil and d:IsA("UIGridLayout") then
			-- floor: a fraction of a pixel over must never wrap a column
			d.CellSize = UDim2.fromOffset(
				math.floor(cw * f),
				math.floor((d:GetAttribute("BaseCellH") or 0) * f)
			)
			d.CellPadding = UDim2.fromOffset(
				math.floor((d:GetAttribute("BaseGapX") or 0) * f),
				math.floor((d:GetAttribute("BaseGapY") or 0) * f)
			)
		end
		local lp = d:GetAttribute("BasePadding")
		if lp ~= nil and d:IsA("UIListLayout") then
			d.Padding = UDim.new(0, math.floor(lp * f))
		end
		if d:IsA("UIPadding") then
			for _, side in { "PaddingTop", "PaddingBottom", "PaddingLeft", "PaddingRight" } do
				local v = d:GetAttribute("Base" .. side)
				if v ~= nil then
					(d :: any)[side] = UDim.new(0, math.floor(v * f))
				end
			end
		end
	end
	local sb = sf:GetAttribute("BaseScrollBar")
	if sb ~= nil then
		sf.ScrollBarThickness = math.max(4, math.round(sb * f))
	end
end

function ScaleLayout.fit(gui: GuiBase2d)
	local canvas = gui:FindFirstChild("CanvasFrame") :: Frame?
	if not canvas or canvas:GetAttribute("Layout") ~= "scale" then
		return
	end
	local refW = canvas:GetAttribute("RefWidth") or 1280
	local maxAspect = canvas:GetAttribute("MaxAspect") or 2
	local clamp = canvas:FindFirstChild("AspectClamp") :: UIAspectRatioConstraint?

	local function apply()
		local area = gui.AbsoluteSize
		if area.X <= 0 or area.Y <= 0 then
			return
		end
		if clamp then
			clamp.AspectRatio = math.min(area.X / area.Y, maxAspect)
		end
		-- canvas width after the clamp, without waiting for a layout pass
		local width = math.min(area.X, area.Y * maxAspect)
		local k = width / refW
		local phone = ScaleLayout.isPhone(area)
		-- A page may set its own phone boost (spec "phoneScale" -> canvas
		-- attribute PhoneScale): a 1920-wide reference with 1.8 draws desktop
		-- 1.5x smaller than 1280 + 1.2 while phones stay the same size.
		-- A TOUCH screen that is not a phone (a tablet) may get its own boost
		-- (spec "tabletScale" -> TabletScale), so a page drawn smaller for
		-- mouse desktops keeps tablet touch targets at 44pt.
		local dev = if phone
			then (canvas:GetAttribute("PhoneScale") or PHONE_SCALE)
			elseif UserInputService.TouchEnabled then (canvas:GetAttribute("TabletScale") or 1)
			else 1
		for _, d in canvas:GetDescendants() do
			local bx = d:GetAttribute("BaseOffsetX")
			if bx ~= nil and d:IsA("GuiObject") then
				-- A holder sits at its anchor (scale) plus a design-px margin * k.
				-- Phones swap in the phone pin when the holder has one.
				local ax, ay = d.AnchorPoint.X, d.AnchorPoint.Y
				local ox, oy = bx, d:GetAttribute("BaseOffsetY") or 0
				if d:GetAttribute("PhoneAnchorX") ~= nil then
					if phone then
						ax, ay = d:GetAttribute("PhoneAnchorX"), d:GetAttribute("PhoneAnchorY")
						ox, oy = d:GetAttribute("PhoneOffsetX"), d:GetAttribute("PhoneOffsetY")
					else
						ax, ay = d:GetAttribute("BaseAnchorX"), d:GetAttribute("BaseAnchorY")
					end
					d.AnchorPoint = Vector2.new(ax, ay)
				end
				-- A holder authored with keepPosition carries its own scale
				-- (BaseScaleX/Y); otherwise the scale is its edge anchor.
				local sx, sy = ax, ay
				if not phone and d:GetAttribute("BaseScaleX") ~= nil then
					sx, sy = d:GetAttribute("BaseScaleX"), d:GetAttribute("BaseScaleY")
				end
				-- BoostMargins (pages with their own PhoneScale/TabletScale): the
				-- boost grows the margins too, so holders stacked by margin (a
				-- status row under a top bar) never collide on a boosted device.
				local mk = if canvas:GetAttribute("BoostMargins") then dev else 1
				d.Position = UDim2.new(sx, ox * k * mk, sy, oy * k * mk)
				-- showOn holders (ui_build "showOn"): one per device class, swapped
				-- by the same isPhone rule as DeviceScale, so a phone rotating or a
				-- window resizing re-picks without any game code.
				local showOn = d:GetAttribute("ShowOn")
				if showOn == "phone" then
					d.Visible = phone
				elseif showOn == "notPhone" then
					d.Visible = not phone
				end
				local s = d:FindFirstChild("DeviceScale") :: UIScale?
				if s then
					-- NEVER LARGER THAN THE SCREEN (2026-11-26, Studio render): the
					-- phone boost took a 600px modal to 421px on a 380px-tall GUI.
					-- Wide phones (2:1) draw a holder at ~0.73 of design, not 0.6.
					-- Shrink this holder's boost (below 1 if it must) to fit.
					local margin = 2 * 12 * k
					local hw = d.Size.X.Scale * width + d.Size.X.Offset
					local hh = d.Size.Y.Scale * width + d.Size.Y.Offset
					local fitS = dev
					if hh > 0 then
						fitS = math.min(fitS, (area.Y - margin) / hh)
					end
					if hw > 0 then
						fitS = math.min(fitS, (area.X - margin) / hw)
					end
					s.Scale = math.max(0.5, fitS)
				end
			end
			local t = d:GetAttribute("BaseThickness")
			if t ~= nil and d:IsA("UIStroke") then
				d.Thickness = t * k
			end
			local c = d:GetAttribute("BaseCorner")
			if c ~= nil and d:IsA("UICorner") then
				d.CornerRadius = UDim.new(0, c * k)
			end
			if d:IsA("ScrollingFrame") and d:GetAttribute("BaseScrollW") ~= nil then
				ScaleLayout.fitScroll(d)
				if not d:GetAttribute("ScrollFitBound") then
					d:SetAttribute("ScrollFitBound", true)
					d:GetPropertyChangedSignal("AbsoluteSize"):Connect(function()
						ScaleLayout.fitScroll(d)
					end)
				end
			end
			local m = d:GetAttribute("BaseMaxTextSize")
			if m ~= nil and d:IsA("UITextSizeConstraint") then
				-- MaxTextSize caps the FINAL on-screen size: an ancestor UIScale
				-- (the holder's DeviceScale) grows the frames but NOT text held
				-- at its cap. Without this factor phone text stayed 1/1.2 of the
				-- design while every box grew 1.2x - "the frames look 1.2x too
				-- fat" (Studio, 2026-11-26). Holders come before their
				-- descendants in GetDescendants, so DeviceScale is already set.
				local ui = 1
				local p: Instance? = d.Parent
				while p and p ~= canvas do
					-- DeviceScale only: an "AnimScale" (ui_build "animScale") is
					-- mid-animation at fit time, and 0 would cap text at 1px.
					local sc = p:FindFirstChild("DeviceScale")
					if sc and sc:IsA("UIScale") then
						ui *= sc.Scale
					end
					p = p.Parent
				end
				d.MaxTextSize = math.max(1, math.round(m * k * ui))
			end
		end
	end
	apply()
	gui:GetPropertyChangedSignal("AbsoluteSize"):Connect(apply)
	-- A DISABLED ScreenGui reports a placeholder AbsoluteSize (800x600 measured),
	-- and overlays mount disabled: refit the moment one is shown.
	if gui:IsA("ScreenGui") then
		gui:GetPropertyChangedSignal("Enabled"):Connect(function()
			if gui.Enabled then
				task.defer(apply)
			end
		end)
	end
end

return ScaleLayout
