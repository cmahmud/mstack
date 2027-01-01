--!strict

local Math = {}

function Math.add(a: number, b: number): number
	return a + b
end

function Math.clampInt(value: number, minVal: number, maxVal: number): number
	if value < minVal then
		return minVal
	elseif value > maxVal then
		return maxVal
	end
	return math.floor(value)
end

return Math
