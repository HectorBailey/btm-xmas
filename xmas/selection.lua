-- The box round a selected unit is a Christmas shape instead: a gold star that twinkles round one that moves, and a tree with
-- a star on top round a building.
-- A shape's places are measured from the unit's middle, right and down; 1 is as far as the corners of its box.

-- places in the game's palette
local GOLD, LEMON, WHITE, GREEN = 209, 193, 255, 250
-- the right half of the tree, from the top down
local TREE = { { 0, -1.7 }, { 0.65, -0.85 }, { 0.35, -0.85 }, { 1.05, 0.05 }, { 0.6, 0.05 }, { 1.45, 1.1 }, { 0.25, 1.1 }, { 0.25, 1.45 }, { 0, 1.45 } }

local floor = math.floor

local function line(ax, ay, bx, by, color)
  Draw.line(floor(ax + 0.5), floor(ay + 0.5), floor(bx + 0.5), floor(by + 0.5), color)
end

local function star(x, y, outer, inner, colors)
  local clock = Client.tick() // 10
  local ax, ay
  for i = 0, 10 do
    local r = i % 2 == 0 and outer or inner
    local a = math.pi * (i / 5 - 0.5)
    local bx, by = x + r * math.cos(a), y + r * math.sin(a)
    if ax then line(ax, ay, bx, by, colors[(i + clock) % #colors + 1]) end
    ax, ay = bx, by
  end
end

-- which of the units in view are buildings, worked out once a tick
local buildings, seen = {}, -1

local function building(unit)
  if seen ~= Client.tick() then
    buildings, seen = {}, Client.tick()
    local all = View.units({ "id", "type" })
    for i = 1, all.n do buildings[all.id[i]] = not UnitDefs[all.type[i]].mobile end
  end
  return buildings[unit]
end

Client.on("selection", function(box)
  local x, y, r = box.x, box.y, box.radius
  if not building(box.unit) then
    star(x, y + 0.08 * r, 1.75 * r, 0.95 * r, { GOLD, GOLD, LEMON, GOLD, WHITE })
    return true
  end
  for i = 2, #TREE do
    local a, b = TREE[i - 1], TREE[i]
    line(x + a[1] * r, y + a[2] * r, x + b[1] * r, y + b[2] * r, GREEN)
    line(x - a[1] * r, y + a[2] * r, x - b[1] * r, y + b[2] * r, GREEN)
  end
  star(x, y - 1.95 * r, 0.42 * r, 0.18 * r, { GOLD, LEMON })
  return true
end)
