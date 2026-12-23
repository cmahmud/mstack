local selection = game:GetService("Selection")
local toolbar = plugin:CreateToolbar("Authoring Checks")
local button = toolbar:CreateButton("SelectionReport", "Report selection in Output", "", "Selection Report")
button.ClickableWhenViewportHidden = true

local clicked = button.Click:Connect(function()
	local roots = selection:Get()
	local parts = 0
	for _, root in ipairs(roots) do
		if root:IsA("BasePart") then
			parts += 1
		end
	end
	print(string.format("Selection Report | %d selected | %d direct parts", #roots, parts))
end)

plugin.Unloading:Connect(function()
	clicked:Disconnect()
end)
