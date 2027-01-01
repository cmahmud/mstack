--!strict

local ReplicatedStorage = game:GetService("ReplicatedStorage")
local Math = require(ReplicatedStorage.Math)

local initialSum: number = Math.add(2, 3)
print(`__PROJECT_NAME__ server ready (check={initialSum})`)
