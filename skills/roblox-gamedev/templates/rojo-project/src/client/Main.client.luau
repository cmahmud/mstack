--!strict

local ReplicatedStorage = game:GetService("ReplicatedStorage")
local Math = require(ReplicatedStorage.Math)

local initialSum: number = Math.add(1, 2)
print(`__PROJECT_NAME__ client ready (check={initialSum})`)
