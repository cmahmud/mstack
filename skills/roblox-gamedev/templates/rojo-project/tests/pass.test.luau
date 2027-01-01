--!strict

local Math = require("../src/shared/Math")

assert(Math.add(2, 3) == 5, "expected 2 + 3 == 5")
assert(Math.clampInt(15, 0, 10) == 10, "expected clampInt upper bound")
assert(Math.clampInt(-3, 0, 10) == 0, "expected clampInt lower bound")
assert(Math.clampInt(4.9, 0, 10) == 4, "expected clampInt floor")
