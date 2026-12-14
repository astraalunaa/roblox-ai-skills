--!strict
-- fitCanvas(gui) - fit a generated page's CanvasFrame to the ScreenGui.
--
-- Pages are laid out in offset at RefWidth x RefHeight (CanvasFrame attributes,
-- default 1280x720) with a UIScale named "Scale" on the canvas. This pins the
-- canvas to that size, centres it, and scales it to the ScreenGui's AbsoluteSize.
--
-- DEFECT it exists for (Balloon Wars, 2026-11-07): fitting Camera.ViewportSize
-- ignores the top-bar inset when IgnoreGuiInset is false, so the canvas
-- overflowed the GUI area and bottom-anchored HUD was cut off. Call AFTER the
-- gui is parented to PlayerGui (AbsoluteSize is 0 before that).

local MAX_SCALE = 1.25

return function(gui: ScreenGui, maxScale: number?)
	local canvas = gui:FindFirstChild("CanvasFrame") :: Frame?
	if not canvas then
		return
	end
	local w = canvas:GetAttribute("RefWidth") or 1280
	local h = canvas:GetAttribute("RefHeight") or 720
	canvas.Size = UDim2.fromOffset(w, h)
	canvas.AnchorPoint = Vector2.new(0.5, 0.5)
	canvas.Position = UDim2.fromScale(0.5, 0.5)
	local uiScale = canvas:FindFirstChild("Scale") :: UIScale?
	if not uiScale then
		return
	end
	local cap = maxScale or MAX_SCALE
	local function apply()
		local area = gui.AbsoluteSize
		if area.X > 0 and area.Y > 0 then
			uiScale.Scale = math.min(area.X / w, area.Y / h, cap)
		end
	end
	apply()
	gui:GetPropertyChangedSignal("AbsoluteSize"):Connect(apply)
end
