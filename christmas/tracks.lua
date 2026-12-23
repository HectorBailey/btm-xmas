-- Tracks in the settled snow: treads behind tanks and footprints behind robots, which the falling snow slowly fills in. Units that
-- hover, float or fly leave none, and neither does anything off the snow. Only units in the player's sight make them, so they
-- tell nothing the player hasn't seen. xmas/settle.lua calls this right after it has laid the snow.

-- The ticks (30 a second) a mark lasts, and the most that are kept.
local LAST, MOST = 30 * 50, 9000
-- The most prints looked at in a tick. A large army makes more, and then its units take turns.
local BUSY = 250
-- From fresh to nearly gone, in the game's palette.
local SHADES = { 117, 116, 115, 115, 114, 113 }

local FEET, TREADS = 1, 2
-- what the game's categories don't say: walkers on many legs, vehicles that are called none, and a robot that hovers
local ODD = { armspid = FEET, armscorp = FEET, corscorp = FEET, armscab = TREADS, cormabm = TREADS, armamph = false }

local floor, abs, sqrt = math.floor, math.abs, math.sqrt
local kinds, last = {}, {}
-- the marks, oldest first and round again: place on the flat picture of the map, and tick
local mx, my, mt = {}, {}, {}
local first, count = 1, 0
local seen, turn = -1, 0

local function kind_of(type)
  local k = kinds[type]
  if k == nil then
    local d = UnitDefs[type]
    k = ODD[d.unitname:lower()]
    if k == nil then
      local c = d.categories
      k = d.mobile and not d.flying and ((c.KBOT or d.unitname:upper():find("COM$")) and FEET or c.TANK and TREADS) or false
    end
    -- how far from the middle line the marks are, and how many prints wide
    k = k and { k, k == FEET and 3 + d.footprintX or 3 * d.footprintX + 1, d.footprintX > 2 and 2 or 1 }
    kinds[type] = k
  end
  return k
end

-- One print, where there is snow or a gap of a few pixels in it: a tread packs what it runs over together.
local AROUND = { { 0, 0 }, { 5, 0 }, { -5, 0 }, { 0, 5 }, { 0, -5 } }
local function mark(x, z, tick, snow)
  x, z = floor(x + 0.5), floor(z + 0.5)
  local high = Map.height(x, z)
  local y = z - high // 2
  local found = 0
  for i = 1, #AROUND do
    if snow(x + AROUND[i][1], y + AROUND[i][2], high) then found = found + 1 end
  end
  if found < 2 then return end
  local at = (first + count - 1) % MOST + 1
  if count == MOST then first = first % MOST + 1 else count = count + 1 end
  mx[at], my[at], mt[at] = x, y, tick
end

local function walk(tick, snow)
  local u = View.units({ "id", "type", "x", "z", "building" })
  local looked, from = 0, turn
  for k = 0, u.n - 1 do
    local i = (from + k) % u.n + 1
    local kind = kind_of(u.type[i])
    if kind and not u.building[i] then
      local id, x, z = u.id[i], u.x[i], u.z[i]
      local p = last[id]
      if not p or p[4] ~= u.type[i] or abs(x - p[1]) + abs(z - p[2]) > 60 then
        last[id] = { x, z, 1, u.type[i] }
      else
        local dx, dz = x - p[1], z - p[2]
        local far = sqrt(dx * dx + dz * dz)
        local step = kind[1] == FEET and 9 or 2
        if far >= step then
          local ax, az = dx / far, dz / far
          looked = looked + 2 * kind[3]
          for wide = 0, kind[3] - 1 do
            local out = kind[2] + 2 * wide
            if kind[1] == FEET then
              -- a foot is longer than it is wide
              for long = 0, 1 do mark(x - az * out * p[3] + ax * 2 * long, z + ax * out * p[3] + az * 2 * long, tick, snow) end
            else
              mark(x - az * out, z + ax * out, tick, snow)
              mark(x + az * out, z - ax * out, tick, snow)
            end
          end
          p[3] = -p[3]
          p[1], p[2] = x, z
          if looked >= BUSY then
            turn = i
            return
          end
        end
      end
    end
  end
end

-- vx, vy: what brings a place on the flat picture of the map to the screen; snow(x, y): whether snow lies there.
function Tracks(view, vx, vy, snow)
  local tick = Client.tick()
  if tick ~= seen then
    seen = tick
    walk(tick, snow)
    while count > 0 and tick - mt[first] > LAST do first, count = first % MOST + 1, count - 1 end
  end
  local x0, y0 = view.viewX - 4, view.viewY - 4
  local x1, y1 = x0 + view.viewW + 8, y0 + view.viewH + 8
  local xs, ys, colors, n = {}, {}, {}, 0
  for k = 0, count - 1 do
    local at = (first + k - 1) % MOST + 1
    local x, y = mx[at] + vx, my[at] + vy
    if x > x0 and x < x1 and y > y0 and y < y1 then
      n = n + 1
      xs[n], ys[n], colors[n] = x, y, SHADES[(tick - mt[at]) * #SHADES // (LAST + 1) + 1]
    end
  end
  Draw.dots(xs, ys, colors, 2)
end
